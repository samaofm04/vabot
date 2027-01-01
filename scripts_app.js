/* scripts_app.js — l'écran Scripts (menu Vault) : la page Scripts d'OnlyChat,
   refaite sur le site. Le serveur (scripts_site.py) garde et envoie ; ici, on
   dessine. En bleu : les messages pour les chatteurs (l'IA d'OnlyChat n'a que les après-médias). */
(function () {
  'use strict';
  var root = document.getElementById('sco-root');
  if (!root || root.dataset.pret) { return; }
  root.dataset.pret = '1';
  var EN = root.dataset.langue === 'en';

  var FR_T = {
    po_coupee: 'Copie vers MyPuls éteinte',
    taux: 'Taux d’achat', tauxIA: 'Taux d’achat de l’IA', tauxSource: 'Seules les ventes de l’IA sont comptées, pas celles des chatteurs.',
    semaine: 'Cette semaine', derniere: 'Semaine dernière', mois: 'Ce mois', dates: 'Choisir les dates', moisAvant: 'Mois dernier', tauxAvant: 'Période précédente', periode: 'Période choisie',
    tauxDebut: 'Début', tauxFin: 'Fin', tauxDates: 'Du lundi au dimanche, heure de Paris', tauxLimite: 'Choisis de 1 à 366 jours inclus, heure de Paris.', tauxVoir: 'Afficher',
    objectif: 'Objectif', evolution: 'Évolution', point: 'point', points: 'points', tauxCourbe: '8 dernières semaines', tauxVide: 'Aucune offre', tauxPanne: 'Pas de chiffre',
    achat: 'achat', achats: 'achats', offre: 'offre', offres: 'offres', tauxCompte: '{n} {achat} sur {m} {offre}', tauxPetit: 'Moins de 10 offres', tauxBas: 'Sous l’objectif', tauxHaut: 'Objectif atteint',
    blocages: 'Où les fans bloquent', blocLecture: 'Lecture en cours…', blocRien: 'Aucun blocage détecté sur cette période.',
    blocPriorites: 'À réparer, le plus important d’abord', blocPeu: 'Pas assez d’envois pour juger', blocMarche: 'Ça marche',
    blocPremier: '1er envoi payant', blocNumero: 'Étape {n} sur OnlyChat', blocJamais: '0 envoi', blocSansOffre: '0 envoi payant',
    blocChute: '{n} sur {m} n’y arrivent pas', blocSuite: 'Envois par étape jusqu’au 1er envoi payant', envoi: 'envoi', envois: 'envois',
    voirScript: 'Voir le script', blocConseil: 'Conseil', blocFin: 'Une seule réparation à la fois, puis on compare après 2 semaines.',
    conseil_prix: 'Baisser le prix ou refaire le message. Tester un seul changement à la fois.', conseil_message: 'Refaire le message.',
    conseil_chute: 'Réduire le nombre d’envois gratuits ou écrire des messages qui donnent envie de répondre.',
    conseil_hausse: 'Essayer un prix un peu plus haut.', conseil_attendre: 'Attendre, ne rien changer.',
    scripts: 'Scripts', medias: 'Médias', filtre: 'Filtrer par nom…', nouveauDossier: 'Nouveau dossier OnlyChat', nouveau: 'Nouveau script',
    actif: 'Actif', allumeSur: 'Allumé ou éteint', actifOC: 'Allumé sur OnlyChat', nom: 'Nom', etapes: 'Étapes', sansDossier: 'Sans dossier', lesOC: 'Scripts ONLYCHAT', horsDossier: 'Pas dans un dossier OnlyChat',
    script: 'script', script_s: 'scripts', gratuit: 'Gratuit', modifier: 'Modifier', copier: 'Copier', ranger: 'Ranger dans un dossier',
    effacer: 'Effacer', premier: 'Premier script pour les nouveaux fans', rien: 'Aucun script pour l’instant.', trouves: '{n} avec ce nom', rienTrouve: 'Aucun script avec « {t} » dans son nom.', toutRevoir: 'Effacer la recherche', litCourt: 'Lecture…',
    pareil: 'Comme sur OnlyChat', a_envoyer: 'Changé ici, à envoyer sur OnlyChat', conflit: 'Pas pareil sur OnlyChat : à choisir', site: 'Pas encore sur OnlyChat', prive: 'Seulement sur YouLab', absent: 'Effacé sur OnlyChat',
    mp_pareil: 'Comme sur MyPuls', mp_different: 'Pas pareil que MyPuls', mp_conflit: 'Pas pareil sur MyPuls : à choisir', mp_absent: 'Effacé sur MyPuls',
    mpAllume: 'MyPuls : allumé', mpEteint: 'MyPuls : éteint', mpLecture: 'L’interrupteur de MyPuls se règle sur MyPuls. Ici, il se lit seulement.',
    po_pareil: 'Comme sur MyPuls', po_a_porter: 'Changé ici, à envoyer sur MyPuls', po_en_cours: 'Part sur MyPuls…', po_refus: 'Pas parti sur MyPuls', po_conflit: 'Pas pareil sur MyPuls : à choisir', po_absent: 'Effacé sur MyPuls', po_sans_copie: 'Pas encore sur MyPuls', po_allume: 'Allumé sur MyPuls : à confirmer', po_brouillon: 'Changé ici, pas encore envoyé',
    mpCreer: 'Copier aussi sur MyPuls', mpCreerAide: 'Un script envoyé à OnlyChat se crée et se met à jour tout seul sur MyPuls. Aucun script n’y est supprimé ; un message retiré ici l’est aussi là-bas.', mpCreerOui: 'Copier aussi sur MyPuls ?', mpCrees: 'Créés tout de suite, éteints ({n}) : {l}.', mpMaj: 'Mis à jour tout de suite ({n}) : {l}.', mpIncomplet: 'S’il manque quelque chose à l’un d’eux, il ne part pas et le site dit pourquoi.', mpVa: 'Rien à envoyer pour l’instant. Les prochains scripts partiront tout seuls après leur envoi à OnlyChat.', mpCreerNon: 'Arrêter la copie vers MyPuls ?', mpCreerNonTexte: 'La création et les mises à jour s’arrêtent pour cette model. Les demandes en cours reprendront à la réactivation.', activer: 'Activer', couper: 'Couper',
    envoyerPartout: 'Enregistrer et envoyer partout', envoyerPartoutAide: 'Sur OnlyChat et sur MyPuls', garderIci: 'Enregistrer ici seulement', envoyePartout: 'Envoyé sur OnlyChat. La copie MyPuls se fait toute seule.', memeChoseMp: 'OnlyChat a déjà cette version. MyPuls se met à jour.', mpDeja: 'MyPuls a déjà cette version.', mpParti: 'C’est parti sur MyPuls.', mpCeQuiPart: 'Ce qui change sur MyPuls', mpActif: 'Ce script est allumé sur MyPuls : il sert déjà avec les fans, il change pendant l’envoi.', mpJamais: 'MyPuls a une étape que le site n’a jamais eue : elle sera retirée là-bas.', mpEnvoyer: 'Envoyer sur MyPuls', mpReessayer: 'Réessayer', mpVoir: 'Voir et envoyer', ordre: 'L’ordre des messages change', bleueAjout: 'message ajouté', bleueRetrait: 'message retiré', bleueChange: 'message changé', bleuePlace: 'message déplacé', memesMedias: 'les mêmes, dans un autre ordre', autreMedia: '1 remplacé par un autre', autresMedias: '{n} remplacés par d’autres', mediasFlous: 'peut-être pas les mêmes : à vérifier', dontNeufs: 'dont {n} en plus ou à la place',
    regle: 'Seulement les scripts qui ont ONLYCHAT dans leur titre sur MyPuls. Ils arrivent ici tout seuls.', duAu: 'Du {a} au {b}', duAuAide: 'Changer l’ordre de la liste',
    rienMarque: 'Aucun script avec ONLYCHAT dans le titre. Ajoute ONLYCHAT au titre d’un script sur MyPuls : il arrive ici tout seul.',
    sansMarque: '{n} scripts sans ONLYCHAT dans le titre', sansMarque1: '1 script sans ONLYCHAT dans le titre', sansMarque0: 'Aucun script sans ONLYCHAT dans le titre', dontAllumes: 'dont {n} allumés sur OnlyChat', dontAllume1: 'dont 1 allumé sur OnlyChat', lesVoir: 'Les voir', lesCacher: 'Les cacher', voirVault: 'Voir le vault',
    nouveauAide: 'ONLYCHAT s’ajoute tout seul à la fin du titre : cette liste ne montre que ceux qui le portent.', gardeMarque: 'Garde ONLYCHAT dans le titre : sans lui, le script sort de cette liste.', ajouteMarque: 'Ce script ne se voit pas dans la liste : ajoute ONLYCHAT à son titre pour l’y mettre.',
    choixMpTitre: 'Changé ici et sur MyPuls', choixMpTexte: 'Ce script a changé ici et sur MyPuls. Laquelle garder ?', gardeMP: 'Prendre celle de MyPuls', mypuls: 'MyPuls', nMedias: '{n} médias',
    vault: 'Dans le vault, pas encore en script', ajouter: '+ Ajouter', photos: 'photos', videos: 'vidéos', autres: 'Voir les autres dossiers', moins: 'Seulement les scripts',
    cleTitre: 'Relier OnlyChat', cleTexte: 'La clé se crée dans OnlyChat, avec le compte du propriétaire : Account › API Keys. Elle commence par oc_live_.', cleBouton: 'Relier',
    cles: 'Clés OnlyChat', lu: 'Mis à jour', jamais: 'jamais', relire: 'Relire MyPuls et OnlyChat', relit: 'Lecture de MyPuls et d’OnlyChat…',
    pasRelie: 'Cette model n’est pas dans l’organisation OnlyChat de la clé.', horsOC: 'Marché US : pas branché sur OnlyChat. Les dossiers, les médias et les scripts viennent de MyPuls.', retour: 'Retour', editer: 'Modifier le script', guide: 'Guide des champs', guideSous: 'Chaque champ de cette page, expliqué.', lire: 'Lire le guide',
    description: 'Description', generer: 'Écrire avec l’IA', descAide: 'Quand l’envoyer, l’ambiance, ce que raconte le script, pour quel fan. C’est ce que l’IA d’OnlyChat lit pour choisir ce script.',
    qui: 'Qui peut recevoir ce script', tous: 'Tout le monde', depensiers: 'Dépensiers seulement', quiAide: 'Crée d’abord un palier de dépensiers dans OnlyChat, sinon personne ne le reçoit.',
    strict: 'Garder la pause même quand tout le script est acheté', strictAide: 'Si activé, la pause s’applique aussi quand le fan a tout acheté.',
    heures: 'Abandon du script après (heures)', heuresAide: 'Sans échange pendant ce temps, le bot sort du script.', etapesTitre: 'Étapes du script', etape: 'Étape',
    message: 'Message', mediasL: 'Médias', glisser: 'Glisse pour changer l’ordre. Les médias partent dans cet ordre.',
    attendre: 'Attendre avant d’envoyer la vidéo ou l’audio', attendreAide: 'Si activé, la vidéo part après un délai égal à sa durée. Sinon elle part tout de suite, sans message avant.',
    prix: 'Prix', promo: 'Activer le prix réduit', prixPromo: 'Prix réduit', rythme: 'Messages environ entre cette étape et la suivante',
    instant: 'Tout de suite (~0–1)', few: 'Peu (~2–3)', normal: 'Normal (~4–5)', many: 'Beaucoup (~6–9)',
    suite: 'Si c’est payé, passer à l’étape suivante', suiteAide: 'Si le fan paie sans répondre, le bot saute la relance habituelle et envoie l’étape suivante.',
    avant: 'Message avant le média (facultatif)', avantAide: 'Envoyé tout de suite quand l’étape a une vidéo ou un audio. Le message principal attend au moins la durée du média.',
    apres: 'Messages d’après (facultatif)', apresAjout: 'Ajouter un message d’après', apresAide: 'Des messages après le média, chacun avec son délai et ses médias.', apresL: 'Message d’après', apresPlus: 'Message d’après ajouté', apresMoins: 'Message d’après retiré', apresOrdre: 'L’ordre des messages d’après change',
    delai: 'Délai (en secondes)', relatif: 'Après le précédent', ajoutEtape: 'Ajouter une étape', modele: 'Enregistrer comme modèle', garder: 'Enregistrer', envoyer: 'Enregistrer et envoyer sur OnlyChat',
    bleuDebut: 'Avant de commencer', bleuEntre: 'Entre l’étape {a} et l’étape {b}', bleuFin: 'Après le script', bleuPour: 'Pour les chatteurs · seulement sur YouLab', bleuMp: 'Pour les chatteurs · aussi sur MyPuls', bleuAjout: '+ Ajouter un message', bleuVide: 'Ce que le chatteur écrit à ce moment', apresMedia: 'Après le média', apresMediaIci: 'Juste après l’envoi, pour le faire réagir.', apresMediaOc: 'Les mêmes que sur OnlyChat.', nego: 'Négociation', negoVide: 'Le fan hésite ou discute le prix', prechauffe: 'Préchauffe, avant de commencer', prechauffeVide: 'Le faire parler avant la première étape', chauffe: 'Chauffe', chauffeVide: 'Le faire parler et l’exciter avant la suite', passage: 'Transition', passageVide: 'Pour amener l’étape suivante', negoIci: 'S’il hésite sur l’étape {a} ou discute son prix', chauffeIci: 'Le faire parler et l’exciter avant l’étape {b}', passageIci: 'Pour amener l’étape {b}', bleuApres: 'Après l’étape {a}',
    orphelins: 'Messages à replacer (leur étape a été effacée, ou MyPuls les a et pas ce script)', enregistre: 'Enregistré', envoye: 'Envoyé sur OnlyChat', memeChose: 'OnlyChat a déjà cette version.', nonEnregistre: 'Modifications non enregistrées', quitter: 'Quitter sans enregistrer ?', oui: 'Oui', annuler: 'Annuler', fermer: 'Fermer',
    ceQuiPart: 'Ce qui part sur OnlyChat', actifAttention: 'Ce script est actif : l’IA l’utilise avec les fans tout de suite.', nouveauInactif: 'Le script sera créé éteint. Tu l’allumes ensuite.', envoyerOui: 'Envoyer',
    ajoutee: 'étape ajoutée', retiree: 'étape retirée', vide: '(vide)', leScript: 'Script',
    manquent: '{n} médias de ce script manquent sur OnlyChat : rien n’est parti.', manquentDossier: 'OnlyChat doit d’abord prendre ce dossier du vault.', importer: 'Importer le dossier dans OnlyChat', importe: 'C’est demandé. Réessaie d’envoyer dans une minute.',
    choixTitre: 'Changé des deux côtés', choixTexte: 'Ce script a changé ici et sur OnlyChat. Laquelle garder ?', choixPourquoi: 'Ses médias n’ont pas pu être comparés à ceux d’OnlyChat :', gardeSite: 'Garder celle de YouLab', gardeOC: 'Garder celle d’OnlyChat', ici: 'YouLab', labas: 'OnlyChat', voirChoix: 'Choisir',
    allumer: 'Allumer ce script ?', allumerTexte: 'L’IA l’utilisera tout de suite avec les vrais fans.', eteindre: 'Éteindre ce script ?', eteindreTexte: 'L’IA ne le proposera plus.', effacerTitre: 'Retirer ce script du site ?', effacerTexte: 'Il part dans la corbeille du site. OnlyChat n’est pas touché.',
    effacerOC: 'Ce script vit sur OnlyChat. Efface-le là-bas : il sera marqué effacé ici.', effacerMP: 'Ce script suit sa copie de MyPuls : retiré d’ici, il reviendrait à la prochaine lecture. Pour l’enlever, retire ONLYCHAT de son titre sur MyPuls, ou efface-le là-bas.', pasRelu: 'C’est fait sur OnlyChat, mais le site n’a pas pu le relire à l’instant : clique sur ⟳ dans une minute.',
    perdu: 'OnlyChat n’a pas répondu à temps : ton clic est peut-être passé quand même. Le site vient de relire : regarde l’état avant de recommencer.', perduPasRelu: 'OnlyChat n’a pas répondu à temps : ton clic est peut-être passé quand même. Clique sur ⟳ dans une minute pour voir le vrai état.',
    descs: 'Descriptions', descsAide: 'Médias décrits chez OnlyChat : sa description est tout ce que l’IA sait d’une photo.', descsTout: 'Tous les médias sont décrits', descsN: '{n} médias décrits sur {t}', descs1: '1 média décrit sur {t}', descs0: 'Aucun média décrit sur {t}', descsLit: 'Pas encore lu chez OnlyChat', descsPas: 'Pas encore sur OnlyChat', descsVide: 'Aucun média dans ce script',
    dejaEtape: 'Étape {n}', dejaScript: 'Script {n}', dejaLa: 'Déjà dans : {l}', dejaIci: 'Déjà dans cette étape',
    dosPlus: '+ {n} sans ONLYCHAT', dosCache1: 'Il contient aussi 1 script sans ONLYCHAT dans le titre, que cette liste ne montre pas : il suivra.', dosCaches: 'Il contient aussi {n} scripts sans ONLYCHAT dans le titre, que cette liste ne montre pas : ils suivront.', gardeIci: 'Garder seulement sur YouLab', gardePlus: 'Autoriser sur OnlyChat', nomDossier: 'Nom du dossier', renommer: 'Renommer', nomScript: 'Nom du script', creer: 'Créer', dossierToggle: 'Tout le dossier',
    choisirMedias: 'Choisir les médias', sourceVault: 'Vault MYM', sourceOC: 'Vault OnlyChat', pasDansOC: 'Je ne trouve pas ce dossier dans le vault OnlyChat : voici celui du vault MYM.', pasAutant: 'Ce dossier a {a} médias ici, et {b} dans le vault MYM.', change: 'Ce dossier a changé sur MYM depuis son import : ses nouveaux médias ne sont pas ici.', pasDeDossier: 'Ce script n’a pas de dossier à son nom dans le vault OnlyChat : choisis-en un.', choisirDossier: 'Choisir un dossier', verifie: 'MyPuls ne répond pas : vérifie que c’est bien le dossier de ce script.', dossier: 'Dossier', toutVault: 'Tout le vault', plus: 'Voir plus', ajouterN: 'Ajouter', aucunMedia: 'Rien dans ce dossier.', charge: 'Un instant…',
    descMedia: 'Description du média', descMediaAide: 'Ce qu’on voit : la tenue, la pose, le lieu.', descGardee: 'Description enregistrée', descAutre: 'Gardée ici seulement : OnlyChat a déjà un autre texte pour ce média. Il se change dans l’onglet Vault OnlyChat.', descOC: 'Description enregistrée, sur OnlyChat aussi', sansDesc: 'Sans description', tout: 'Tout importer', toutOui: 'Importer', toutTexte: 'Tous les scripts de MyPuls, avec leurs étapes, prix et messages, puis les dossiers de scripts du vault : {n}. Tout reste sur YouLab, rien ne part sur OnlyChat.', toutCours: '{m} ({i} sur {n})…', toutFini: 'C’est rangé', toutScripts: 'scripts MyPuls avec leurs étapes', toutDossiers: 'dossiers du vault, à répartir en étapes', toutMessages: 'listes de messages pour les chatteurs', toutDeja: 'déjà importés avant', toutDoubles: 'copies identiques laissées de côté', toutVides: 'vides, laissés de côté', msgPrets: 'Messages prêts pour les chatteurs', aFaire: 'À finir : textes, prix, étapes', montrer: 'Voir les images', cacher: 'Flouter', toucheVoir: 'Touche l’image pour la voir nette', lireVideo: 'Lire', vidArrive: 'Ça arrive…', vidPanne: 'La vidéo ne répond pas. Ferme et rouvre-la.', vidNav: 'Ce navigateur ne lit pas cette vidéo : ouvre le site dans Chrome à jour ou dans Safari.', vidMyPuls: 'Ici, le site n’a que l’image de cette vidéo. Elle se lit sur MyPuls.', lireMyPuls: 'La lire sur MyPuls', vidSans: 'Le site n’en a que l’image.', vidBloquee: 'Le navigateur a bloqué la fenêtre de la vidéo : autorise les fenêtres pour ce site.', decritMyPuls: 'MyPuls regarde les médias du script…', decritReste: 'Encore {n} médias à décrire…', decritOC: 'Description écrite. Relis-la avant d’enregistrer.', decritMP: 'Description faite avec celles de MyPuls. Relis-la avant d’enregistrer.', decritSans: '{n} médias n’ont pas de description.', lecture: 'Voir comme un chatteur', copie: 'Copié', apresS: 'après {n} s', horsLigne: 'Le site ne répond pas.', monter: 'Monter', descendre: 'Descendre', enlever: 'Enlever', secondes: 's', photo: 'photo', video: 'vidéo', audio: 'audio',
    drive: 'Drive', drUn: 'média', drTitre: 'Scripts du Drive', drVides: '{n} dossiers de script sans média', drCopies: '{n} copies cachées', drAutres: '{n} fichiers ni photo ni vidéo', drRien: 'Aucun média dans ses dossiers de script.', drAbsent: 'Aucun dossier à son nom dans le Drive.', drRelire: 'Relire le Drive', drOuvrir: 'Ouvrir',
    drTout: '☑ Tout', drVers: 'Dossier du vault', drNeuf: '+ Nouveau dossier', drEnvoyer: 'Envoyer dans le vault', drDeja: 'Déjà dedans', drChoisis: 'Touche les médias dans l’ordre voulu, même dans plusieurs dossiers. Glisse-les en bas pour les déplacer.', drVider: 'Vider', drRemplir: 'Remplir le script', drOuvrirScript: 'Ouvrir le script', drRefus: 'Pas encore rangé dans un script : {r} Le site réessaiera ; tu peux aussi créer le script à la main.', drManquent: '{n} médias arrivés dans le vault, à mettre dans le script à la main', drDoubles: '{n} fichier(s) ont reçu le numéro d’un autre : pas mis dans le script, à ajouter à la main', drPartis: '{n} médias choisis ne sont plus dans le Drive', drLance: 'Envoi lancé. Tu peux fermer la page.', drVoir: 'Voir ses médias',
    drEnCours: 'Envoi vers {d}', drFini: 'Envoi fini vers {d}', drArretE: 'Envoi arrêté', drSur: '{a} sur {b}', drLaisse: '{n} pas envoyés', drRange: '{p} le range…', drStop: 'Arrêter', drStopE: 'Arrêt après ce fichier', drReprendre: 'Réessayer', drSauter: 'Passer celui-ci', drScript: 'Créer le script'
  };
  var EN_T = {
    po_coupee: 'Copying to MyPuls is off',
    taux: 'Purchase rate', tauxIA: 'AI purchase rate', tauxSource: 'Only AI sales are counted. Sales by chatters are excluded.',
    semaine: 'This week', derniere: 'Last week', mois: 'This month', dates: 'Choose dates', moisAvant: 'Last month', tauxAvant: 'Previous period', periode: 'Selected period',
    tauxDebut: 'Start', tauxFin: 'End', tauxDates: 'Monday to Sunday, Paris time', tauxLimite: 'Choose 1 to 366 days inclusive, Paris time.', tauxVoir: 'Apply',
    objectif: 'Target', evolution: 'Change', point: 'percentage point', points: 'percentage points', tauxCourbe: 'Last 8 weeks', tauxVide: 'No offers', tauxPanne: 'No data',
    achat: 'purchase', achats: 'purchases', offre: 'offer', offres: 'offers', tauxCompte: '{n} {achat} out of {m} {offre}', tauxPetit: 'Fewer than 10 offers', tauxBas: 'Below target', tauxHaut: 'Target met',
    blocages: 'Where fans drop off', blocLecture: 'Loading…', blocRien: 'No issues detected during this period.',
    blocPriorites: 'What to fix first', blocPeu: 'Too few messages sent to judge', blocMarche: 'What’s working',
    blocPremier: 'First paid message', blocNumero: 'Step {n} on OnlyChat', blocJamais: '0 messages sent', blocSansOffre: '0 paid messages sent',
    blocChute: '{n} out of {m} drop off', blocSuite: 'Messages sent at each step up to the first paid message', envoi: 'message sent', envois: 'messages sent',
    voirScript: 'View script', blocConseil: 'Tip', blocFin: 'Make one change at a time, then compare results after 2 weeks.',
    conseil_prix: 'Lower the price or rewrite the message. Test one change at a time.', conseil_message: 'Rewrite the message.',
    conseil_chute: 'Send fewer free messages or write messages that invite a reply.',
    conseil_hausse: 'Try a slightly higher price.', conseil_attendre: 'Wait and leave the script as it is.',
    scripts: 'Scripts', medias: 'Medias', filtre: 'Filter by name…', nouveauDossier: 'New OnlyChat folder', nouveau: 'New script',
    actif: 'Active', allumeSur: 'On or off', actifOC: 'Turned on at OnlyChat', nom: 'Name', etapes: 'Steps', sansDossier: 'No folder', lesOC: 'ONLYCHAT scripts', horsDossier: 'Not in an OnlyChat folder',
    script: 'script', script_s: 'scripts', gratuit: 'Free', modifier: 'Edit', copier: 'Copy', ranger: 'Move to a folder',
    effacer: 'Delete', premier: 'First script for new fans', rien: 'No script yet.', trouves: '{n} with this name', rienTrouve: 'No script with “{t}” in its name.', toutRevoir: 'Clear the search', litCourt: 'Reading…',
    pareil: 'Same as OnlyChat', a_envoyer: 'Changed here, send it to OnlyChat', conflit: 'Different on OnlyChat: choose one', site: 'Not on OnlyChat yet', prive: 'YouLab only', absent: 'Deleted on OnlyChat',
    mp_pareil: 'Same as MyPuls', mp_different: 'Not the same as MyPuls', mp_conflit: 'Different on MyPuls: choose one', mp_absent: 'Deleted on MyPuls',
    mpAllume: 'MyPuls: on', mpEteint: 'MyPuls: off', mpLecture: 'The MyPuls switch is set on MyPuls. Here it is read only.',
    po_pareil: 'Same as MyPuls', po_a_porter: 'Changed here, to send to MyPuls', po_en_cours: 'Going to MyPuls…', po_refus: 'Not sent to MyPuls', po_conflit: 'Different on MyPuls: choose one', po_absent: 'Deleted on MyPuls', po_sans_copie: 'Not on MyPuls yet', po_allume: 'On at MyPuls: to confirm', po_brouillon: 'Changed here, not sent yet',
    mpCreer: 'Copy to MyPuls too', mpCreerAide: 'A script sent to OnlyChat is created and kept up to date on MyPuls on its own. No script is deleted there; a message removed here is removed there too.', mpCreerOui: 'Copy to MyPuls too?', mpCrees: 'Created right away, turned off ({n}): {l}.', mpMaj: 'Updated right away ({n}): {l}.', mpIncomplet: 'If one of them misses something, it stays here and the site says why.', mpVa: 'Nothing to send for now. The next scripts will go on their own once sent to OnlyChat.', mpCreerNon: 'Stop copying to MyPuls?', mpCreerNonTexte: 'Creation and updates stop for this model. Pending requests resume when you turn copying back on.', activer: 'Turn on', couper: 'Turn off',
    envoyerPartout: 'Save and send everywhere', envoyerPartoutAide: 'To OnlyChat and MyPuls', garderIci: 'Save here only', envoyePartout: 'Sent to OnlyChat. The MyPuls copy is on its way.', memeChoseMp: 'OnlyChat already has this version. MyPuls is being updated.', mpDeja: 'MyPuls already has this version.', mpParti: 'On its way to MyPuls.', mpCeQuiPart: 'What changes on MyPuls', mpActif: 'This script is on at MyPuls: it is already used with fans, and it changes while it is sent.', mpJamais: 'MyPuls has a step this site never had: it will be removed there.', mpEnvoyer: 'Send to MyPuls', mpReessayer: 'Try again', mpVoir: 'See and send', ordre: 'The order of the messages changes', bleueAjout: 'message added', bleueRetrait: 'message removed', bleueChange: 'message changed', bleuePlace: 'message moved', memesMedias: 'the same ones, in another order', autreMedia: '1 replaced by another', autresMedias: '{n} replaced by others', mediasFlous: 'maybe not the same ones: to check', dontNeufs: 'including {n} added or swapped',
    regle: 'Only the scripts with ONLYCHAT in their MyPuls title. They arrive here on their own.', duAu: '{a} to {b}', duAuAide: 'Change the order of the list',
    rienMarque: 'No script with ONLYCHAT in its title. Add ONLYCHAT to the title of a script on MyPuls: it shows up here on its own.',
    sansMarque: '{n} scripts without ONLYCHAT in their title', sansMarque1: '1 script without ONLYCHAT in its title', sansMarque0: 'No script without ONLYCHAT in its title', dontAllumes: '{n} of them turned on at OnlyChat', dontAllume1: '1 of them turned on at OnlyChat', lesVoir: 'Show them', lesCacher: 'Hide them', voirVault: 'Show the vault',
    nouveauAide: 'ONLYCHAT is added at the end of the title on its own: this list only shows the scripts that carry it.', gardeMarque: 'Keep ONLYCHAT in the title: without it, the script leaves this list.', ajouteMarque: 'This script does not show in the list: add ONLYCHAT to its title to put it there.',
    choixMpTitre: 'Changed here and on MyPuls', choixMpTexte: 'This script changed here and on MyPuls. Which one to keep?', gardeMP: 'Take the MyPuls one', mypuls: 'MyPuls', nMedias: '{n} medias',
    vault: 'In the vault, not a script yet', ajouter: '+ Add', photos: 'photos', videos: 'videos', autres: 'Show the other folders', moins: 'Scripts only',
    cleTitre: 'Connect OnlyChat', cleTexte: 'Create the key in OnlyChat with the owner’s account: Account › API Keys. It starts with oc_live_.', cleBouton: 'Connect',
    cles: 'OnlyChat keys', lu: 'Updated', jamais: 'never', relire: 'Read MyPuls and OnlyChat again', relit: 'Reading MyPuls and OnlyChat…',
    pasRelie: 'This model is not in the OnlyChat organization of the key.', horsOC: 'US market: not connected to OnlyChat. Folders, media and scripts come from MyPuls.', retour: 'Back', editer: 'Edit Script', guide: 'Field guide', guideSous: 'Every field on this page, explained: what it does, and what to put in it.', lire: 'Read the guide',
    description: 'Description', generer: 'Generate with AI', descAide: 'When to send it, the mood, what the script tells, for which fan. This is what the OnlyChat AI reads to pick this script.',
    qui: 'Who can get this script', tous: 'Everyone', depensiers: 'Spenders only', quiAide: 'Create a spender tier first in OnlyChat, otherwise no one gets it.',
    strict: 'Apply strict cooldown even after full script purchase', strictAide: 'If enabled, the script will enter strict cooldown even when fully purchased.',
    heures: 'Script inactivity timeout (hours)', heuresAide: 'After this delay without interaction, the bot exits the script.', etapesTitre: 'Script Steps', etape: 'Step',
    message: 'Message', mediasL: 'Medias', glisser: 'Drag to reorder. Medias are sent in this order.',
    attendre: 'Wait before sending video/audio', attendreAide: 'If enabled, the video/audio will be delayed by its duration. Disable to send it immediately without delay or pre-media teaser.',
    prix: 'Price', promo: 'Enable discount', prixPromo: 'Discounted Price', rythme: 'Approx. Messages Between This Step And The Next One',
    instant: 'Instant (~0–1)', few: 'Few (~2–3)', normal: 'Normal (~4–5)', many: 'Many (~6–9)',
    suite: 'Skip media followup if paid (send next step)', suiteAide: 'If enabled and the fan pays this step’s media but doesn’t reply, the bot will skip the usual media-paid followup and directly send the next step.',
    avant: 'Pre-Media Teaser (Optional)', avantAide: 'Sent immediately when step contains video/audio. The main media message will be delayed at least by the media duration.',
    apres: 'Post-Media Messages (Optional)', apresAjout: 'Add Post-Media Message', apresAide: 'Add multiple follow-up messages after the main media, each with its own delay and optional media.', apresL: 'Message Post Media', apresPlus: 'Post-media message added', apresMoins: 'Post-media message removed', apresOrdre: 'The order of the post-media messages changes',
    delai: 'Delay (in seconds)', relatif: 'Relative to previous', ajoutEtape: 'Add Step', modele: 'Save as template', garder: 'Save', envoyer: 'Save and update OnlyChat',
    bleuDebut: 'Before starting', bleuEntre: 'Between step {a} and step {b}', bleuFin: 'After the script', bleuPour: 'For the chatters · on YouLab only', bleuMp: 'For the chatters · on MyPuls too', bleuAjout: '+ Add a message', bleuVide: 'What the chatter writes at this moment', apresMedia: 'After the media', apresMediaIci: 'Right after it is sent, to get him to react.', apresMediaOc: 'The same ones as on OnlyChat.', nego: 'Negotiation', negoVide: 'The fan hesitates or haggles over the price', prechauffe: 'First warm-up, before starting', prechauffeVide: 'Get him talking before the first step', chauffe: 'Warm-up', chauffeVide: 'Get him talking and turned on before moving on', passage: 'Transition', passageVide: 'To lead into the next step', negoIci: 'If he hesitates on step {a} or haggles over its price', chauffeIci: 'Get him talking and turned on before step {b}', passageIci: 'To lead into step {b}', bleuApres: 'After step {a}',
    orphelins: 'Messages to place again (their step was deleted, or MyPuls has them and this script does not)', enregistre: 'Saved', envoye: 'Sent to OnlyChat', memeChose: 'OnlyChat already has this version.', nonEnregistre: 'Unsaved changes', quitter: 'Leave without saving?', oui: 'Yes', annuler: 'Cancel', fermer: 'Close',
    ceQuiPart: 'What goes to OnlyChat', actifAttention: 'This script is active: the AI uses it with fans right away.', nouveauInactif: 'The script is created turned off. You turn it on afterwards.', envoyerOui: 'Send',
    ajoutee: 'step added', retiree: 'step removed', vide: '(empty)', leScript: 'Script',
    manquent: '{n} medias of this script are missing on OnlyChat: nothing was sent.', manquentDossier: 'OnlyChat must take this vault folder first.', importer: 'Import the folder into OnlyChat', importe: 'Requested. Try sending again in a minute.',
    choixTitre: 'Changed on both sides', choixTexte: 'This script changed here and on OnlyChat. Which one to keep?', choixPourquoi: 'Its medias could not be compared with the OnlyChat ones:', gardeSite: 'Keep the YouLab one', gardeOC: 'Keep the OnlyChat one', ici: 'YouLab', labas: 'OnlyChat', voirChoix: 'Choose',
    allumer: 'Turn this script on?', allumerTexte: 'The AI will use it right away with real fans.', eteindre: 'Turn this script off?', eteindreTexte: 'The AI will stop offering it.', effacerTitre: 'Remove this script from the site?', effacerTexte: 'It goes to the site trash. OnlyChat is not touched.',
    effacerOC: 'This script lives on OnlyChat. Delete it there: it will be marked as deleted here.', effacerMP: 'This script follows its MyPuls copy: removed here, it would come back at the next read. To remove it, take ONLYCHAT out of its title on MyPuls, or delete it there.', pasRelu: 'Done on OnlyChat, but the site could not read it back just now: click ⟳ in a minute.',
    perdu: 'OnlyChat did not answer in time: your click may have gone through anyway. The site just read it again: check the state before trying again.', perduPasRelu: 'OnlyChat did not answer in time: your click may have gone through anyway. Click ⟳ in a minute to see the real state.',
    descs: 'Descriptions', descsAide: 'Media described at OnlyChat: its description is all the AI knows about a photo.', descsTout: 'Every media is described', descsN: '{n} media described out of {t}', descs1: '1 media described out of {t}', descs0: 'No media described out of {t}', descsLit: 'Not read from OnlyChat yet', descsPas: 'Not on OnlyChat yet', descsVide: 'No media in this script',
    dejaEtape: 'Step {n}', dejaScript: 'Script {n}', dejaLa: 'Already in: {l}', dejaIci: 'Already in this step',
    dosPlus: '+ {n} without ONLYCHAT', dosCache1: 'It also holds 1 script without ONLYCHAT in its title, not shown in this list: it will follow.', dosCaches: 'It also holds {n} scripts without ONLYCHAT in their title, not shown in this list: they will follow.', gardeIci: 'Keep on YouLab only', gardePlus: 'Allow on OnlyChat', nomDossier: 'Folder name', renommer: 'Rename', nomScript: 'Script name', creer: 'Create', dossierToggle: 'Whole folder',
    choisirMedias: 'Pick the medias', sourceVault: 'MYM vault', sourceOC: 'OnlyChat vault', pasDansOC: 'I cannot find this folder in the OnlyChat vault: here is the one from the MYM vault.', pasAutant: 'This folder has {a} medias here, and {b} in the MYM vault.', change: 'This folder changed on MYM since its import: its new medias are not here.', pasDeDossier: 'No folder in the OnlyChat vault has the name of this script: pick one.', choisirDossier: 'Pick a folder', verifie: 'MyPuls is not answering: check that this is the right folder for this script.', dossier: 'Folder', toutVault: 'Whole vault', plus: 'Show more', ajouterN: 'Add', aucunMedia: 'Nothing in this folder.', charge: 'One moment…',
    descMedia: 'Media description', descMediaAide: 'What is visible: outfit, pose, place.', descGardee: 'Description saved', descAutre: 'Saved here only: OnlyChat already has another text for this media. Change it in the OnlyChat vault tab.', descOC: 'Description saved, on OnlyChat too', sansDesc: 'No description', tout: 'Import everything', toutOui: 'Import', toutTexte: 'All the MyPuls scripts, with their steps, prices and messages, then the script folders of the vault: {n}. Everything stays on YouLab, nothing goes to OnlyChat.', toutCours: '{m} ({i} of {n})…', toutFini: 'All set', toutScripts: 'MyPuls scripts with their steps', toutDossiers: 'vault folders, to split into steps', toutMessages: 'lists of messages for the chatters', toutDeja: 'already imported before', toutDoubles: 'identical copies left out', toutVides: 'empty, left out', msgPrets: 'Ready messages for the chatters', aFaire: 'To finish: texts, prices, steps', montrer: 'Show images', cacher: 'Blur', toucheVoir: 'Tap the image to see it clearly', lireVideo: 'Play', vidArrive: 'Coming…', vidPanne: 'The video is not answering. Close it and open it again.', vidNav: 'This browser cannot play this video: open the site in an up-to-date Chrome or in Safari.', vidMyPuls: 'The site only has the picture of this video here. It plays on MyPuls.', lireMyPuls: 'Play it on MyPuls', vidSans: 'The site only has its picture.', vidBloquee: 'The browser blocked the video window: allow pop-ups for this site.', decritMyPuls: 'MyPuls is looking at the medias…', decritReste: '{n} medias left to describe…', decritOC: 'Description written. Read it before saving.', decritMP: 'Description made from the MyPuls ones. Read it before saving.', decritSans: '{n} medias have no description.', lecture: 'View as a chatter', copie: 'Copied', apresS: 'after {n} s', horsLigne: 'The site is not answering.', monter: 'Move up', descendre: 'Move down', enlever: 'Remove', secondes: 's', photo: 'photo', video: 'video', audio: 'audio',
    drive: 'Drive', drUn: 'media', drTitre: 'Drive scripts', drVides: '{n} script folders without media', drCopies: '{n} copies hidden', drAutres: '{n} files that are not photo or video', drRien: 'No media in her script folders.', drAbsent: 'No folder with her name on the Drive.', drRelire: 'Read the Drive again', drOuvrir: 'Open',
    drTout: '☑ All', drVers: 'Vault folder', drNeuf: '+ New folder', drEnvoyer: 'Send to the vault', drDeja: 'Already in it', drChoisis: 'Tap the medias in the order you want, even from several folders. Drag them at the bottom to move them.', drVider: 'Clear', drRemplir: 'Fill the script', drOuvrirScript: 'Open the script', drRefus: 'Not stored in a script yet: {r} The site will try again; you can also create the script by hand.', drManquent: '{n} medias arrived in the vault, to add to the script by hand', drDoubles: '{n} file(s) got another file’s number: not put in the script, add them by hand', drPartis: '{n} picked medias are no longer on the Drive', drLance: 'Sending started. You can close the page.', drVoir: 'See its medias',
    drEnCours: 'Sending to {d}', drFini: 'Done sending to {d}', drArretE: 'Sending stopped', drSur: '{a} of {b}', drLaisse: '{n} not sent', drRange: '{p} is storing it…', drStop: 'Stop', drStopE: 'Stopping after this file', drReprendre: 'Try again', drSauter: 'Skip this one', drScript: 'Create the script'
  };
  var T = EN ? EN_T : FR_T;

  var D = null, E = null, vue = 'liste', filtre = '', V = null, Vp = Promise.resolve(), tousDossiers = false, touche = false, occupe = false, minuteur = null, ouverts = {};
  // marché d'OnlyChat : la liste ne montre que les titres qui portent ONLYCHAT ;
  // `caches` : les autres sont dépliés. `vues` : les models déjà ouvertes dans cet onglet.
  var caches = false, vues = {};
  // « Faut vraiment qu'il y ait que des trucs où il y a écrit only chat » (31/12) :
  // la rangée « 32 scripts sans ONLYCHAT · Les voir » ouvrait une deuxième liste
  // « No folder 15 » sous la première « No folder 11 », avec les dossiers du vault
  // pas encore en script. Elle ne s'affiche plus, et l'onglet Médias ne propose
  // plus que les dossiers des scripts montrés. Rien n'est effacé : ils restent
  // dans data/, sur MyPuls et sur OnlyChat. `false` remet tout comme avant.
  var SEULS = true;
  // l'ordre de la liste : par numéro, dans un sens ou dans l'autre (le bouton « Du 19 au 29 »)
  var sens = 1;
  try { sens = localStorage.getItem('sco-sens') === '-1' ? -1 : 1; } catch (e) {}
  var B = { src: 'mym', dossier: '', l: [], suite: '', dossiers: null, charge: false, sans: false };   // la bibliothèque de médias
  var clair = false;
  try { clair = localStorage.getItem('sco-nsfw') === '1'; } catch (e) {}

  var IC = {
    crayon: '<path d="M12 20h9"/><path d="M16.4 3.6a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>', copie: '<rect width="13" height="13" x="9" y="9" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    dossier: '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.7-.9L9.6 3.9A2 2 0 0 0 7.9 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/>', corbeille: '<path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6M10 11v6M14 11v6"/>',
    oeil: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12"/><circle cx="12" cy="12" r="3"/>', cle: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="m10.7 12.3 8.8-8.8M16 7l3 3"/>', tour: '<path d="M21 12a9 9 0 1 1-2.6-6.4L21 8"/><path d="M21 3v5h-5"/>',
    etoile: '<path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3l-5.6 2.9 1.1-6.2L3 9.6l6.2-.9z"/>', fleche: '<path d="m6 9 6 6 6-6"/>', retour: '<path d="M19 12H5M12 19l-7-7 7-7"/>', plus: '<path d="M12 5v14M5 12h14"/>', cam: '<path d="m16 13 5.2 3.5a.5.5 0 0 0 .8-.4V7.9a.5.5 0 0 0-.8-.4L16 10.5"/><rect x="2" y="6" width="14" height="12" rx="2"/>',
    livre: '<path d="M12 7v14M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>', brille: '<path d="M12 3l1.9 5.8a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3z"/>',
    poignee: '<circle cx="9" cy="6" r="1"/><circle cx="15" cy="6" r="1"/><circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="18" r="1"/><circle cx="15" cy="18" r="1"/>', bulle: '<path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 9 9 0 0 1-3.8-.9L3 21l1.9-5.1A8.4 8.4 0 1 1 21 11.5"/>'
  };
  function ic(n) { return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + IC[n] + '</svg>'; }
  function h(s) { return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function dit(s, o) { return s.replace(/\{(\w+)\}/g, function (_, k) { return o[k]; }); }
  function plat() { return (D.models.filter(function (m) { return m.cle === D.model; })[0] || {}); }
  /* le marché US n'est pas branché sur OnlyChat (scripts_site.MARCHE_ONLYCHAT) :
     ses dossiers et ses médias viennent du vault MyPuls, comme ceux de MYM */
  function horsOC() { return plat().onlychat === false; }
  // l'envoi va sur le compte choisi : sans ça, un envoi vers OnlyFans disait « MYM le range… » (30/12/2026)
  function range() { return dit(T.drRange, { p: plat().plateforme === 'mym' ? 'MYM' : 'OnlyFans' }); }
  function surMp() { return plat().plateforme === 'mym' || horsOC(); }
  function sous(n) {
    var euro = plat().plateforme === 'mym', t = (Math.round(n * 100) / 100).toLocaleString(EN ? 'en-US' : 'fr-FR', { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 });
    return euro ? (EN ? '€' + t : t + ' €') : '$' + t;
  }
  function norme(t) { return String(t || '').normalize('NFKD').replace(/[^A-Za-z0-9]/g, '').toLowerCase(); }
  // « 19. LIT · ONLYCHAT » et le dossier « 19. LIT » du vault : le même nom
  function nu(t) { return norme(String(t || '').replace(/only\s*chat(?![a-zà-öø-ÿ])/ig, ' ')); }
  function marque(t) { return /only\s*chat(?![a-zà-öø-ÿ])/i.test(String(t || '')); }
  // le même, emojis compris : « 3. BAIN 🛁 » et « 3. BAIN 🖤 » sont deux dossiers, `nu` n'en fait qu'un
  function entierN(t) { return String(t || '').replace(/only\s*chat(?![a-zà-öø-ÿ])/ig, ' ').normalize('NFKD').replace(/[\s\p{P}\p{M}\p{Cf}]/gu, '').toLowerCase(); }
  // parmi ces dossiers, celui qui porte ce nom : à l'emoji près, seulement s'il est seul (sinon, lequel ?)
  function parmi(l, nom) {
    var m = nu(nom) ? l.filter(function (d) { return nu(d.nom) === nu(nom); }) : [];
    return m.filter(function (d) { return entierN(d.nom) === entierN(nom); })[0] || (m.length === 1 ? m[0] : undefined);
  }
  // Le dossier d'un script dans le vault MYM (`l`, la liste qui vient d'arriver) : le sien, sinon celui qui porte son nom.
  function sien(s, l) { l = l || V && V.dossiers || []; return l.filter(function (d) { return s.vault && d.id === s.vault; })[0] || parmi(l, s.nom); }
  // … MyPuls muet : son numéro, sans pouvoir vérifier.
  function dansVault(s, l) { var c = sien(s, l); return c ? c.id : (l || V && V.dossiers || []).length ? '' : s.vault || ''; }
  // Ce dossier d'OnlyChat (`d`) est-il celui d'un AUTRE dossier du vault MYM que `c` ? Celui où l'autre a ses photos
  // (`oc`, que le serveur ne donne que si elles y sont reliées), ou qui porte son nom : « 2. LIT BLEU » renommé ANCIEN sur
  // MYM garde son nom là-bas, et le nouveau « 2. LIT BLEU » s'ouvrait dessus. Les photos d'un autre script partaient, sans un mot.
  function dunAutre(d, c) {
    return (V && V.dossiers || []).some(function (x) {
      if (c && x.id === c.id) { return false; }
      if (x.oc === d.id) { return true; }
      if (!c || c.oc === d.id || nu(x.nom) !== nu(d.nom)) { return false; }
      return entierN(c.nom) !== entierN(d.nom) || entierN(x.nom) === entierN(d.nom);
    });
  }
  // Le dossier d'un script dans le vault OnlyChat : celui qui porte le nom de son dossier MYM (« 2. LIT BLEU NOUVEAU » pour
  // le script « 2. LIT BLEU · ONLYCHAT »), qu'OnlyChat garde en l'important ; sinon celui où ses photos ont leurs jumelles,
  // même renommé depuis d'un seul côté. Le nom du script ne sert que si aucun dossier du vault MYM n'est le sien ni ne porte
  // ce nom : son dossier, « 2. LIT BLEU NOUVEAU », pas encore importé, l'ancien « 2. LIT BLEU » s'ouvrait à sa place, et ses
  // photos partaient, sans un mot. Aucun numéro n'est commun aux deux vaults.
  // (un dossier encore vide ne compte pas : son import n'a pas fini, ou un autre du même nom est le bon)
  function chezOC(s, l) {
    var c = sien(s), a = l.filter(function (d) { return d.n && !dunAutre(d, c); }), lie = a.filter(function (d) { return c && c.oc === d.id; })[0], n = c && parmi(a, c.nom);
    // (deux fois le même nom là-bas : celui où ses photos sont reliées)
    var connu = c || (V && V.dossiers || []).some(function (d) { return nu(s.nom) && nu(d.nom) === nu(s.nom); });
    return n && lie && entierN(n.nom) === entierN(lie.nom) ? lie : n || lie || (connu ? undefined : parmi(a, s.nom));
  }
  // sur le marché d'OnlyChat, un dossier du vault se montre quand un script de la
  // liste porte son nom (le dossier « 19. LIT » du script « 19. LIT · ONLYCHAT »),
  // jamais quand il est à un autre script. `oc` : la liste est celle d'OnlyChat
  function duScript(c, oc) {
    return marque(c.nom) || D.scripts.some(function (s) {
      var m = s.marque && sien(s), n = nu(c.nom);
      if (!s.marque) { return false; }
      if (!oc) { return s.vault === c.id || (!!n && nu(s.nom) === n && !D.scripts.some(function (x) { return x !== s && x.vault === c.id; })); }
      return !dunAutre(c, m) && ((!!m && m.oc === c.id) || (!!n && (nu(s.nom) === n || (!!m && nu(m.nom) === n))));
    });
  }
  // Où s'ouvre le choix des médias : dans le vault OnlyChat, c'est de là qu'ils
  // partent (31/12/2026, « la présélection, elle va au début vers OnlyChat vault »).
  // Celui de MYM reste pour une model pas reliée à OnlyChat, et sur le marché US,
  // qui n'est pas branché dessus.
  function dabord() { return horsOC() || (surMp() && !(D.cle && plat().relie)) ? 'mym' : 'oc'; }
  // la même photo dans les deux vaults porte deux numéros sans rapport : le serveur
  // donne son `jumeau` quand il le connaît, sinon elle s'ajoutait une deuxième fois
  function meme(a, b) { return a.src === b.src ? a.id === b.id : (!!a.jumeau && a.jumeau === b.id) || (!!b.jumeau && b.jumeau === a.id); }
  function trie(o) { return SEULS && !horsOC() && o === B; }
  // (aucun dossier au nom d'un script de la liste, renommé d'un seul côté : tous,
  // plutôt que « aucun script avec ONLYCHAT » sous une liste qui en a treize)
  function aProposer(o) {
    var l = o.dossiers || [], x = trie(o) ? l.filter(function (d) { return duScript(d, o.src === 'oc'); }) : l;
    if (!x.length && D.scripts.some(function (s) { return s.marque; })) { return l; }
    // (le dossier ouvert reste dans la liste : sans lui, le menu mettait le nom d'un autre au-dessus de ses photos)
    return l.filter(function (d) { return x.indexOf(d) >= 0 || d.id === o.dossier; });
  }
  function api(chemin, corps, encore) {
    return fetch('/scripts/' + chemin, corps ? { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(corps) } : { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      .then(function (r) { return r.json(); }, function () { throw new Error(T.horsLigne); })
      .catch(function (e) { throw e instanceof SyntaxError ? new Error(T.horsLigne) : e; })
      .then(function (d) {
        // le verrou de l'empreinte s'est refermé (scripts_cle.js) : le doigt,
        // puis la même demande, une fois. Un script en cours d'écriture
        // n'est pas perdu.
        if (!d.ok && d.erreur === 'verrou' && !encore && window.__scoDeverrouiller) {
          return window.__scoDeverrouiller().then(function () { return api(chemin, corps, true); });
        }
        if (!d.ok) { throw new Error(d.erreur || d.error || T.horsLigne); } return d; });
  }
  function q(o) { return Object.keys(o).map(function (k) { return k + '=' + encodeURIComponent(o[k]); }).join('&'); }

  /* --- petit mot en bas, fenêtre au milieu */
  var motT = null;
  // une fenêtre ouverte couvre toute la page : un message posé derrière ne se voyait pas (« Gardée ici seulement… », un refus)
  function devant() { var l = root.querySelectorAll('dialog[open]'); return l.length ? l[l.length - 1] : root; }
  function mot(t, mal, lent) {
    var m = root.querySelector('.sco-mot'), la = devant();
    if (!m) { m = document.createElement('div'); m.className = 'sco-mot'; m.setAttribute('role', 'status'); }
    if (m.parentNode !== la) { la.appendChild(m); }
    m.textContent = t; m.className = 'sco-mot on' + (mal ? ' mal' : '');
    clearTimeout(motT); motT = setTimeout(function () { m.className = 'sco-mot'; }, mal || lent ? 9000 : 3500);
  }
  function faux(e) { mot(e.message, true); }
  function fenetre(html, large) {
    var f = document.createElement('dialog');
    f.className = 'sco-f' + (large ? ' large' : ''); f.innerHTML = html;
    root.appendChild(f);
    f.addEventListener('close', function () { var m = f.querySelector('.sco-mot'); f.remove(); if (m) { devant().appendChild(m); } });
    f.addEventListener('click', function (e) { if (e.target === f || e.target.closest('[data-ferme]')) { f.close(); } });
    f.showModal();
    return f;
  }
  function demander(titre, texte, bouton, champ) {
    return new Promise(function (oui) {
      var rep = null, f = fenetre('<h2>' + h(titre) + '</h2>' + (texte ? texte.split('\n').map(function (x) { return '<p>' + h(x) + '</p>'; }).join('') : '') + (champ !== undefined ? '<input class="ch" maxlength="200" value="' + h(champ) + '">' : '') +
        '<div class="fp"><button class="bt" data-ferme>' + T.annuler + '</button><button class="bt p" data-ok>' + h(bouton || T.oui) + '</button></div>');
      var i = f.querySelector('input');
      function ok() { rep = i ? i.value.trim() : true; if (rep) { f.close(); } else { i.focus(); } }
      f.querySelector('[data-ok]').onclick = ok;
      if (i) { i.focus(); i.select(); i.onkeydown = function (e) { if (e.key === 'Enter') { ok(); } }; }
      f.addEventListener('close', function () { if (rep) { oui(rep); } });
    });
  }

  /* --- morceaux */
  function adresse(m) { return '/scripts/vignette/' + encodeURIComponent(D.model) + '/' + m.src + '/' + encodeURIComponent(m.id); }
  function vign(m, extra) {
    var x = D.medias[m.src + ':' + m.id] || m;
    return '<span class="v ' + (clair ? '' : 'flou') + '"><img loading="lazy" alt="" src="' + adresse(m) + '" onerror="this.remove()">' +
      (anime(x) ? '<i class="du">' + ic('cam') + h(duree(x.duree)) + '</i>' : '') + (extra || '') + '</span>';
  }
  function duree(d) {
    if (!d) { return ''; }
    var s = Number(d);
    if (!isFinite(s)) { return String(d).replace(/^00:/, ''); }
    return Math.floor(s / 60) + ':' + ('0' + Math.round(s % 60)).slice(-2);
  }
  function inter(oui, a, extra, titre) { return '<button type="button" class="sw' + (oui ? ' on' : '') + '" role="switch" aria-checked="' + !!oui + '" aria-label="' + h(titre || '') + '" data-a="' + a + '" ' + (extra || '') + '></button>'; }
  function puces(s) {
    if (!s.etapes.length) { return '<span class="rien">—</span>'; }
    return s.etapes.map(function (e) {
      return e.prix ? '<span class="pc">' + sous(e.prix) + '</span>' + (e.promo ? '<span class="pc promo">↘ ' + (e.prix_promo ? sous(e.prix_promo) : T.gratuit) + '</span>' : '') : '<span class="pc gra">' + T.gratuit + '</span>';
    }).join('<i>›</i>');
  }
  function ilya(t) {
    if (!t) { return T.jamais; }
    var m = Math.max(0, Math.round((Date.now() / 1000 - t) / 60));
    return m < 60 ? (EN ? m + ' min ago' : 'il y a ' + m + ' min') : new Date(t * 1000).toLocaleString(EN ? 'en-GB' : 'fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  }

  /* --- la page */
  function dessiner() {
    if (!D) { return; }
    var y = window.scrollY, m = plat(), t = [];
    t.push('<div class="mods">' + montrees().map(function (x) {
      return '<button class="mb' + (x.cle === D.model ? ' on' : '') + '" data-a="model" data-k="' + h(x.cle) + '">' + (x.photo ? '<img src="/scripts/photo/' + h(x.cle) + '" alt="">' : '<b class="ini">' + h(x.nom.slice(0, 1)) + '</b>') + '<span>' + h(x.nom) + '<small>' + (x.plateforme === 'mym' ? 'MYM' : 'OnlyFans') + (x.n ? ' · ' + x.n : '') + '</small></span></button>';
    }).join('') + (D.plus || '') + '</div>');
    if (vue === 'liste' || vue === 'medias' || vue === 'drive') {
      t.push('<div class="barre">' + (D.admin ? '<div class="tabs"><button data-a="vue" data-k="liste" class="' + (vue === 'liste' ? 'on' : '') + '">' + T.scripts + '</button><button data-a="vue" data-k="medias" class="' + (vue === 'medias' ? 'on' : '') + '">' + T.medias + '</button>' + (plat().drive ? '<button data-a="vue" data-k="drive" class="' + (vue === 'drive' ? 'on' : '') + '">' + T.drive + '</button>' : '') + '</div>' : '') + '<span class="sp"></span>');
      if (D.admin && !horsOC()) {
        // MyPuls se relit même sans clé OnlyChat : ses copies arrivent quand même
        t.push('<span class="lu">' + (D.synchro.en_cours ? T.relit : D.lu ? T.lu + ' ' + ilya(D.lu) : '') + '</span><button class="cr" data-a="relire" title="' + T.relire + '" aria-label="' + T.relire + '">' + ic('tour') + '</button>' +
          (D.cle ? '<button class="cr" data-a="cle" title="' + T.cles + '" aria-label="' + T.cles + '">' + ic('cle') + '</button>' : ''));
      }
      t.push('<button class="bt' + (clair ? ' vu' : '') + '" data-a="nsfw" aria-pressed="' + clair + '">' + ic('oeil') + (clair ? T.cacher : T.montrer) + '</button></div>');
      if (D.synchro.erreur) { t.push('<div class="info mal">' + h(D.synchro.erreur) + '</div>'); }
      if (D.admin && horsOC()) { t.push('<div class="info">' + T.horsOC + '</div>'); }
      else if (D.admin && !D.cle) { t.push('<div class="carte relier"><div><b>' + T.cleTitre + '</b><p>' + T.cleTexte + '</p></div><button class="bt p" data-a="cle">' + ic('cle') + T.cleBouton + '</button></div>'); }
      // (en panne, on ne sait pas si elle y est : le bandeau rouge suffit)
      else if (D.admin && !m.relie && !D.synchro.erreur) { t.push('<div class="info">' + T.pasRelie + '</div>'); }
      t.push(vue === 'liste' ? liste() : vue === 'drive' ? drive() : biblio());
    } else { t.push(vue === 'edition' ? edition() : lecture()); }
    var garde = [].slice.call(root.querySelectorAll('dialog,.sco-mot')), f = document.activeElement, fp = f && root.contains(f) && f.getAttribute('data-p'), fe = fp && f.closest('.ent');
    var corps = root.querySelector('.sco-c');
    if (!corps) { root.innerHTML = '<div class="sco-c"></div>'; garde.forEach(function (x) { root.appendChild(x); }); corps = root.firstChild; }
    corps.innerHTML = t.join('');
    // (un après-média a deux champs, celui de la carte et celui du cadre bleu : le curseur revient dans le sien)
    if (fp) { fp = '[data-p="' + fp + '"]'; var n = (fe && corps.querySelector('.ent ' + fp)) || corps.querySelector(fp); if (n) { n.focus({ preventScroll: true }); } }
    window.scrollTo(0, y);
  }

  // où en est le script : sur OnlyChat, puis par rapport à sa copie de MyPuls
  function pastilles(s) {
    if (!D.admin) { return ''; }
    return (s.etat !== 'pareil' || !horsOC() ? '<span class="es ' + s.etat + '">' + (s.etat === 'site' && D.synchro.premiere ? T.litCourt : T[s.etat]) + '</span>' : '') + pastilleMp(s);
  }
  // sa copie MyPuls (scripts_mypuls.etat) : une copie qui n'existe pas n'est dite que si le site les crée pour cette model
  function pastilleMp(s) {
    var p = s.porte;
    if (!p || horsOC()) { return s.mp && s.mp.etat ? '<span class="es ' + s.mp.etat + '">' + T['mp_' + s.mp.etat] + '</span>' : ''; }
    var e = p.attend ? 'en_cours' : p.etat;             // (dans la file : rien à cliquer)
    if (p.coupee && e === 'a_porter') { return '<span class="es">' + T.po_coupee + '</span>'; }
    return e === 'sans_copie' && !versMp(s) ? '' : '<span class="es ' + e + '"' + (p.raison ? ' title="' + h(p.raison) + '"' : '') + '>' + T['po_' + e] + '</span>';
  }
  // ce script part-il aussi sur MyPuls ? (`ici` : seul le site en ligne y écrit)
  function versMp(s) { return !!(D.mypuls && D.mypuls.ici && !horsOC() && s.marque && !s.prive && !(s.porte && s.porte.coupee) && (s.mp || D.mypuls.creer)); }
  function allumeMp(s) { return !!(s.mp && s.mp.actif) || !!(s.porte && s.porte.etat === 'allume'); }
  // la copie est faite, en route ou dans la file. Sinon (refusée, à choisir, effacée) l'écran dit pourquoi : pas de « c'est parti »
  function mpPart(p) { return !!p && (p.attend || p.etat === 'en_cours' || p.etat === 'pareil'); }
  function mpEnRoute() { return D.scripts.some(function (s) { return s.porte && (s.porte.etat === 'en_cours' || s.porte.attend); }); }
  function interMp(s) { return s.mp ? '<small class="mpa' + (s.mp.actif ? ' on' : '') + '" title="' + T.mpLecture + '">' + (s.mp.actif ? T.mpAllume : T.mpEteint) + '</small>' : ''; }
  // la copie MyPuls attend quelque chose de la personne : quoi, et le bouton
  function attenteMp(s) {
    var p = s.porte, ici = p && ['a_porter', 'brouillon'].indexOf(p.etat) >= 0;
    // le choix entre les deux versions est ici aussi : il peut apparaître pendant la copie, l'éditeur ouvert (suivreMp),
    // et seul un rechargement de la page donnait alors le bouton pour trancher
    if (s.choix_mp) { return '<div class="info choix"><b>' + T.choixMpTitre + '</b> ' + T.choixMpTexte + ' <button class="bt" data-a="choix-mp">' + T.voirChoix + '</button></div>'; }
    if (p && p.raison && ((p.panne || p.etat === 'pareil') && versMp(s) || p.coupee && p.etat === 'refus')) { return '<div class="info choix"><b>MyPuls</b> ' + h(p.raison) + '</div>'; }
    if (!p || p.attend || !versMp(s) || !s.oc_id || !(ici || p.etat === 'refus' || p.etat === 'allume')) { return ''; }
    // (OnlyChat n'a pas encore cette version : le bouton du bas envoie aux deux)
    if (ici && s.etat !== 'pareil') { return ''; }
    return '<div class="info choix"><b>' + (p.etat === 'a_porter' ? T.mypuls : T['po_' + p.etat]) + '</b> ' + h(p.etat === 'allume' || p.etat === 'brouillon' ? '' : p.raison) + ' <button class="bt" data-a="porter">' + (p.etat === 'allume' || p.confirmer ? T.mpVoir : p.etat === 'refus' ? T.mpReessayer : T.mpEnvoyer) + '</button></div>';
  }
  // l'interrupteur est celui d'OnlyChat ; celui de MyPuls se lit seulement
  function allume(s) {
    var la = s.oc_id && s.etat !== 'absent';
    return '<div class="al">' + (!la ? '<span class="rien" title="' + T.site + '">—</span>' : (D.admin ? inter(s.actif, 'actif', 'data-k="' + s.cle + '"', T.actifOC) : '<span class="pt' + (s.actif ? ' on' : '') + '"></span>') + '<span>OnlyChat</span>') +
      interMp(s) + '</div>';
  }
  // Les réponses de /etat redessinent la liste pendant la lecture. On garde
  // le choix des dates, jamais les chiffres d'une autre model ou période.
  var choixTaux = { periode: 'semaine' }, lectureTaux = null;
  var langueTaux = EN ? 'en-GB' : 'fr-FR';
  var formatTaux = new Intl.NumberFormat(langueTaux, { maximumFractionDigits: 1 });
  var jourTaux = new Intl.DateTimeFormat(langueTaux, { timeZone: 'UTC', day: 'numeric', month: 'short' });
  var completTaux = new Intl.DateTimeFormat(langueTaux, { timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric' });
  function nombreTaux(n) { return formatTaux.format(n); }
  function pourcent(n) { return nombreTaux(n) + (EN ? '%' : ' %'); }
  function dateTaux(j, annee) {
    // Ces dates sont déjà des jours de Paris, même si le téléphone est ailleurs.
    return (annee ? completTaux : jourTaux).format(new Date(j + 'T00:00:00Z'));
  }
  function compteTaux(b, unite) {
    return dit(T.tauxCompte, { n: b.achats, m: b.offres, achat: (EN ? b.achats !== 1 : b.achats > 1) ? T.achats : T.achat, offre: unite || (b.offres === 1 ? T.offre : T.offres) });
  }
  function valeurTaux(b, attente, objectif) {
    if (!b || b.taux == null) {
      return '<b>—</b><span>' + (attente ? T.litCourt : b ? T.tauxVide : T.tauxPanne) + '</span>';
    }
    var juge = objectif != null && b.offres >= 10, atteint = b.taux >= objectif;
    var aide = juge ? (atteint ? T.tauxHaut : T.tauxBas) : b.offres < 10 ? T.tauxPetit : '';
    return '<b class="' + (juge ? atteint ? 'tx-haut' : 'tx-bas' : '') + '" title="' + aide + '">' + pourcent(b.taux) + '</b><span>' + compteTaux(b) + '</span>';
  }
  function tauxScript(cle) {
    var d = lectureTaux && lectureTaux.d;
    return valeurTaux(d && d.scripts && d.scripts[cle], !d || d.attente_scripts, d && d.objectif);
  }
  function celluleTaux(s) {
    var lie = plat().relie && D.cle && s.oc_id && !s.prive && s.etat !== 'absent';
    return '<div class="dc tx-col"><small>' + T.taux + '</small>' + (lie ? '<div data-taux="' + h(s.cle) + '">' + tauxScript(s.cle) + '</div>' : '—') + '</div>';
  }
  function courbeTaux(d) {
    var l = d.semaines || [], cible = d.objectif, haut = Math.max(10, cible || 0);
    l.forEach(function (c) { if (c.bilan) { haut = Math.max(haut, c.bilan.taux); } });
    function y(n) { return 100 - 86 * n / haut; }
    var traits = '', points = '', dernier = null;
    l.forEach(function (c, i) {
      var x = (i + 0.5) * 100 / l.length, b = c.bilan, t = b && b.taux;
      var aide = dateTaux(c.debut, true) + ' – ' + dateTaux(c.fin, true) + ' · ' + (c.attente ? T.litCourt : !b ? T.tauxPanne : !b.offres ? T.tauxVide : compteTaux(b));
      points += '<span class="tx-jour" style="left:' + x + '%" title="' + h(aide) + '">' + dateTaux(c.debut) + '</span>';
      // Un trait traversant une semaine vide suggérerait une mesure ce jour-là.
      if (t == null) {
        dernier = null;
        points += '<span class="tx-manque" style="left:' + x + '%" title="' + h(aide) + '">' + (c.attente ? '…' : b ? '—' : '?') + '</span>';
        return;
      }
      if (dernier) { traits += '<line x1="' + dernier.x + '%" y1="' + dernier.y + '%" x2="' + x + '%" y2="' + y(t) + '%"/>'; }
      dernier = { x: x, y: y(t) };
      points += '<span class="tx-point" style="left:' + x + '%;top:' + y(t) + '%" title="' + h(aide) + '"><b>' + pourcent(t) + '</b></span>';
    });
    return '<div class="carte tx-graphe"><div class="tx-titre"><strong>' + T.tauxCourbe + '</strong>' +
      (cible == null ? '' : '<span class="tx-haut">' + T.objectif + ' ' + pourcent(cible) + ' · MYM</span>') + '</div>' +
      '<div class="tx-axe">' + (cible == null ? '' : '<div class="tx-cible" style="top:' + y(cible) + '%"></div>') +
      '<svg aria-hidden="true">' + traits + '</svg>' + points + '</div>' +
      (l.some(function (c) { return !c.attente && !c.bilan; }) ? '<small>? ' + T.tauxPanne + '</small> ' : '') +
      (l.some(function (c) { return c.bilan && !c.bilan.offres; }) ? '<small>— ' + T.tauxVide + '</small>' : '') + '</div>';
  }
  function blocages(d) {
    var fer = ouverts.blocages === false, b = d.blocages, p = d.periode;
    var titre = '<button class="pli tx-pli' + (fer ? ' fer' : '') + '" data-a="pli" data-k="blocages" aria-expanded="' + !fer + '">' +
      ic('fleche') + '<b>' + T.blocages + '</b>' + (p ? '<small>' + dateTaux(p.debut, true) + ' – ' + dateTaux(p.fin, true) + '</small>' : '') + '</button>';
    if (fer) { return titre; }
    if (!b) { return titre + '<small role="status">' + (!lectureTaux.d || d.attente_scripts ? T.blocLecture : T.tauxPanne) + '</small>'; }
    function groupe(lignes, nom, classe) {
      var cartes = lignes.map(function (l) {
        var s = trouver(l.cle);
        // /etat peut déjà avoir reçu une extinction ou une suppression.
        if (!s || !s.actif || !s.oc_id || s.etat === 'absent' || s.prive) { return ''; }
        var lieu = h(s.nom), chiffre = '', detail = '', conseil = '';
        if (l.numero) { lieu += ' · ' + (l.onlychat ? dit(T.blocNumero, { n: l.numero }) : T.etape + ' ' + l.numero); }
        if (l.premiere) { lieu += ' · ' + T.blocPremier; }
        if (l.suite) {
          chiffre = dit(T.blocChute, { n: l.perdus, m: l.suite[0] });
          detail = '<div>' + T.blocSuite + ' · <b>' + l.suite.join(' → ') + '</b></div>';
        } else if (l.code === 'jamais') { chiffre = T.blocJamais; }
        else if (l.code === 'sans_offre' || l.offres === 0) { chiffre = T.blocSansOffre; }
        else if (l.code) { chiffre = compteTaux(l, l.offres === 1 ? T.envoi : T.envois); }
        if (l.code) {
          conseil = '<div class="tx-conseil"><b>' + T.blocConseil + '</b> · ' + (classe === 'peu' ? T.conseil_attendre : T['conseil_' + l.code]) + '</div>';
        }
        return '<div class="carte tx-ligne ' + classe + '"><div><strong>' + chiffre + '</strong><small>' + lieu + '</small></div>' +
          '<div>' + detail + conseil + '</div><button class="bt' + (classe === 'priorite' ? ' p' : '') + '" data-a="' + (D.admin ? 'ouvrir' : 'lire') +
          '" data-k="' + h(s.cle) + '">' + T.voirScript + '</button></div>';
      }).join('');
      return cartes ? '<div class="tx-groupe"><b>' + nom + '</b>' + cartes + '</div>' : '';
    }
    var alertes = groupe(b.priorites, T.blocPriorites, 'priorite') + groupe(b.inconnus, T.tauxPanne, 'inconnu');
    return titre + (alertes || '<div>' + (b.inconnus.length || b.priorites.length ? T.tauxPanne : T.blocRien) + '</div>') +
      groupe(b.attendre, T.blocPeu, 'peu') + groupe(b.marche, T.blocMarche, 'succes') + '<small class="tx-fin">' + T.blocFin + '</small>';
  }
  function bilansTaux() {
    var d = lectureTaux.d || {}, p = choixTaux.periode, x = d.evolution, a = d.periode, b = d.precedente;
    function carte(titre, c) {
      return '<div class="carte tx-val">' + titre + valeurTaux(c && c.bilan, !lectureTaux.d || (c && c.attente), d.objectif) +
        (c ? '<small>' + dateTaux(c.debut, true) + ' – ' + dateTaux(c.fin, true) + '</small>' : '') + '</div>';
    }
    var manque = !lectureTaux.d || (a && a.attente) || (b && b.attente) ? T.litCourt : !a || !b || !a.bilan || !b.bilan ? T.tauxPanne : T.tauxVide;
    var delta = x == null ? '<b>—</b><span>' + manque + '</span>' : '<b>' + (x > 0 ? '+' : '') + nombreTaux(x) + '</b><span>' + (nombreTaux(Math.abs(x)) === '1' ? T.point : T.points) + '</span>';
    return '<div class="tx-cartes">' + carte(p === 'dates' ? T.periode : T[p], a) + carte(p === 'semaine' ? T.derniere : p === 'mois' ? T.moisAvant : T.tauxAvant, b) +
      '<div class="carte tx-val">' + T.evolution + delta + '</div></div>' + courbeTaux(d) + blocages(d);
  }
  function suivreTaux(l) {
    if (lectureTaux !== l || !document.contains(root) || vue !== 'liste') { return; }
    api('taux?' + q(Object.assign({ m: l.model }, choixTaux))).then(function (d) { l.d = d; }, function () { l.d = {}; }).then(function () {
      if (lectureTaux !== l || !document.contains(root)) { return; }
      l.lu = Date.now();
      if (vue !== 'liste') { return; }
      // Le filtre, son curseur et les dossiers ouverts restent en place.
      var zone = root.querySelector('[data-bilans]');
      if (zone) { zone.innerHTML = bilansTaux(); }
      root.querySelectorAll('[data-taux]').forEach(function (el) { el.innerHTML = tauxScript(el.dataset.taux); });
      if (l.d.en_cours) { l.timer = setTimeout(function () { suivreTaux(l); }, 1500); }
    });
  }
  function tableauTaux() {
    if (!plat().relie || !D.cle) { lectureTaux = null; return ''; }
    var l = lectureTaux;
    if (!l || l.model !== D.model || (l.lu && Date.now() - l.lu >= 60000)) {
      if (l) { clearTimeout(l.timer); }
      lectureTaux = { model: D.model, d: l && l.model === D.model ? l.d : null };
      suivreTaux(lectureTaux);
    }
    return '<section class="tx"><div class="tx-titre"><strong>' + h(plat().nom) + ' · ' + T.tauxIA + '</strong><small>' + T.tauxSource + '</small></div>' +
      '<div class="tabs">' + ['semaine', 'derniere', 'mois', 'dates'].map(function (p) {
        var actif = choixTaux.periode === p;
        return '<button data-a="periode" data-k="' + p + '" aria-pressed="' + actif + '" class="' + (actif ? 'on' : '') + '">' + T[p] + '</button>';
      }).join('') + '</div><small>' + T.tauxDates + '</small><div data-bilans>' + bilansTaux() + '</div></section>';
  }
  function choisirTaux(p) {
    function appliquer(o) {
      if (lectureTaux) { clearTimeout(lectureTaux.timer); }
      lectureTaux = null; choixTaux = o; dessiner();
    }
    if (p !== 'dates') { appliquer({ periode: p }); return; }
    var c = (lectureTaux.d && lectureTaux.d.periode) || choixTaux;
    var f = fenetre('<h2>' + T.dates + '</h2><p>' + T.tauxLimite + '</p><label>' + T.tauxDebut + '<input type="date" required class="ch" value="' + h(c.debut) + '"></label>' +
      '<label>' + T.tauxFin + '<input type="date" required class="ch" value="' + h(c.fin) + '"></label><div class="fp"><button class="bt" data-ferme>' + T.annuler + '</button><button class="bt p" data-ok>' + T.tauxVoir + '</button></div>');
    var dates = f.querySelectorAll('input');
    f.querySelector('[data-ok]').onclick = function () {
      var jours = (dates[1].valueAsNumber - dates[0].valueAsNumber) / 86400000;
      if (!(jours >= 0 && jours < 366)) { mot(T.tauxLimite, true); return; }
      f.close(); appliquer({ periode: 'dates', debut: dates[0].value, fin: dates[1].value });
    };
  }

  function ligne(s) {
    var la = s.oc_id && s.etat !== 'absent', ad = D.admin, p = pastilles(s);
    return '<div class="l' + (horsOC() ? ' us' : '') + '" data-n="' + h(norme(s.nom)) + '"' + (la && ad && D.dossiers.length ? ' draggable="true" data-range="' + s.cle + '"' : '') + '>' + (horsOC() ? '' : allume(s)) +
      '<button class="n" data-a="' + (ad ? 'ouvrir' : 'lire') + '" data-k="' + s.cle + '" title="' + h(s.nom) + '">' + h(s.nom) + (p ? '<span class="pas">' + p + '</span>' : '') + (ad && s.porte && s.porte.etat === 'refus' && versMp(s) ? '<small class="de mal">MyPuls : ' + h(s.porte.raison) + '</small>' : '') + (s.description ? '<small class="de">' + h(s.description.slice(0, 160)) + '</small>' : '') + '</button>' +
      (horsOC() ? '' : decrits(s) + celluleTaux(s)) + '<div class="ps">' + puces(s) + '</div>' +
      '<div class="ac"><button class="cr" data-a="lire" data-k="' + s.cle + '" title="' + T.lecture + '" aria-label="' + T.lecture + '">' + ic('oeil') + '</button>' + (ad ?
        '<button class="cr" data-a="ouvrir" data-k="' + s.cle + '" title="' + T.modifier + '" aria-label="' + T.modifier + '">' + ic('crayon') + '</button><button class="cr" data-a="copier" data-k="' + s.cle + '" title="' + T.copier + '" aria-label="' + T.copier + '">' + ic('copie') + '</button>' +
        (la ? '<button class="cr" data-a="ranger" data-k="' + s.cle + '" title="' + T.ranger + '" aria-label="' + T.ranger + '">' + ic('dossier') + '</button><button class="cr et' + (s.premier ? ' on' : '') + '" data-a="premier" data-k="' + s.cle + '" title="' + T.premier + '" aria-label="' + T.premier + '" aria-pressed="' + !!s.premier + '">' + ic('etoile') + '</button>' : '') +
        '<button class="cr r" data-a="effacer" data-k="' + s.cle + '" title="' + T.effacer + '" aria-label="' + T.effacer + '">' + ic('corbeille') + '</button>' : '') + '</div></div>';
  }
  // combien de ses médias sont décrits chez OnlyChat : ✓, 5/46, 0/18 (compté par le serveur, scripts_site.decrits)
  function decrits(s) {
    var l = s.decrits, n = l && l[0], t = l && l[1], c = '', x = '—', d;
    if (!l) { d = T.descsPas; } else if (!t) { d = T.descsVide; } else if (!(D.descs || {}).lu) { x = '…'; d = T.descsLit; }
    else if (n === t) { c = ' ok'; x = '✓'; d = T.descsTout; } else { c = n ? ' en' : ' nul'; x = n + '/' + t; d = dit(n > 1 ? T.descsN : n ? T.descs1 : T.descs0, { n: n, t: t }); }
    return '<div class="dc"><small>' + T.descs + '</small><span class="dsc' + c + '" title="' + h(d) + '" aria-label="' + h(d) + '" role="img">' + x + '</span></div>';
  }
  // venu d'un dossier du vault : des médias, encore aucun texte ni prix
  function aFaire(s) { return !s.oc_id && s.vault && s.etapes.length && s.etapes.every(function (e) { return !e.message.trim() && !e.prix; }); }
  // « 19. LIT » avant « 20. LIT ». OnlyChat ne donne pas d'ordre : la liste
  // suivait la date de création, le 19 et le 22 de Lola finissaient en bas. Un
  // script sans numéro reste à la fin, dans les deux sens.
  // (« 🔥 21. » compte pour 21 : seulement ce qui précède, sans une lettre)
  function numero(s) { var m = /^[^\p{L}\d]*(\d+)/u.exec(String(s.nom || '')); return m ? Number(m[1]) : null; }
  function enOrdre(l) {
    return l.map(function (s, i) { return { s: s, i: i, n: numero(s) }; }).sort(function (a, b) {
      if ((a.n === null) !== (b.n === null)) { return a.n === null ? 1 : -1; }
      return a.n === b.n ? a.i - b.i : (a.n - b.n) * sens;
    }).map(function (x) { return x.s; });
  }
  function boutonOrdre(l) {
    var n = l.map(numero).filter(function (x) { return x !== null; }), a = Math.min.apply(null, n), b = Math.max.apply(null, n);
    return n.length < 2 || a === b ? '' : '<button class="bt" data-a="sens" title="' + T.duAuAide + '" aria-label="' + T.duAuAide + '">⇅ ' + dit(T.duAu, sens > 0 ? { a: a, b: b } : { a: b, b: a }) + '</button>';
  }
  // les scripts, rangés par dossier d'OnlyChat. `cache` : ceux sans ONLYCHAT
  // dans le titre, dépliés à la demande (leurs dossiers vides ne se répètent pas).
  // L'interrupteur d'un dossier agit, chez OnlyChat, sur TOUS ses scripts : aussi
  // ceux sans ONLYCHAT dans le titre, que la carte du dossier ne montre pas.
  function dosCaches(id) { return horsOC() ? 0 : D.scripts.filter(function (s) { return s.dossier === id && !s.marque && s.oc_id && s.etat !== 'absent'; }).length; }
  // « Ajoute ONLYCHAT au titre » seulement quand MyPuls vient d'être lu jusqu'au
  // bout : pendant la lecture, ou en panne, le titre le porte peut-être déjà.
  function rienVu() { return !D.admin ? T.rien : D.synchro.en_cours ? T.relit : D.synchro.erreur || !D.lu ? T.rien : T.rienMarque; }
  function cartes(scripts, cache) {
    var t = [], par = {}, us = horsOC();
    scripts.forEach(function (s) { var k = D.dossiers.some(function (d) { return d.id === s.dossier; }) ? s.dossier : !s.etapes.length && s.prive ? '~' : aFaire(s) ? '~f' : ''; (par[k] = par[k] || []).push(s); });
    [{ id: '', nom: D.dossiers.length ? T.horsDossier : us ? T.scripts : cache ? T.sansDossier : T.lesOC }].concat(D.dossiers, par['~f'] ? [{ id: '~f', nom: T.aFaire }] : [], par['~'] ? [{ id: '~', nom: T.msgPrets }] : []).forEach(function (d) {
      // sans dossier OnlyChat, la liste est seule à l'écran : son titre ne la replie pas
      // (31/12/2026 : un clic sur « No folder » cachait les 11 scripts, « ça me donne aucun script maintenant »)
      var fixe = !d.id && !cache && !us && !D.dossiers.length;
      var l = enOrdre(par[d.id] || []), k = (cache ? 'h' : 'd') + d.id, fer = !fixe && ouverts[k] === false, depot = d.id[0] !== '~' && !cache, vrai = d.id && depot;
      // (un dossier d'OnlyChat qui ne tient que des scripts sans ONLYCHAT : rien à y montrer. Vide pour de bon, il reste : on y glisse un script)
      if (!l.length && (cache || (!d.id && D.dossiers.length) || (SEULS && vrai && dosCaches(d.id)))) { return; }
      // « Sans dossier » reçoit aussi un script qu'on y glisse (data-dos vide) ; le crayon et l'interrupteur, eux, demandent un vrai dossier
      t.push('<div class="carte tab"' + (depot ? ' data-dos="' + h(d.id) + '"' : '') + '><div class="dos">' + (fixe ? '<div class="pli">' : '<button class="pli' + (fer ? ' fer' : '') + '" data-a="pli" data-k="' + h(k) + '" aria-expanded="' + !fer + '">' + ic('fleche')) + (d.id ? ic('dossier') : '') + '<b>' + h(d.nom) + '</b><small>' + l.length + ' ' + (l.length > 1 ? T.script_s : T.script) + (vrai && dosCaches(d.id) ? ' ' + dit(T.dosPlus, { n: dosCaches(d.id) }) : '') + '</small></' + (fixe ? 'div' : 'button') + '><span class="sp"></span>' +
        (vrai && D.admin ? '<button class="cr" data-a="dossier-nom" data-k="' + h(d.id) + '" title="' + T.renommer + '" aria-label="' + T.renommer + '">' + ic('crayon') + '</button>' + inter(d.actif, 'dossier-actif', 'data-k="' + h(d.id) + '"', T.dossierToggle) : '') + '</div>');
      if (!fer) {
        t.push(l.length ? '<div class="l h' + (us ? ' us' : '') + '">' + (us ? '' : '<div>' + T.allumeSur + '</div>') + '<div>' + T.nom + '</div>' + (us ? '' : '<div class="dc" title="' + h(T.descsAide) + '">' + T.descs + '</div><div class="dc tx-col">' + T.taux + '</div>') + '<div class="ps">' + T.etapes + '</div><div></div></div>' + l.map(ligne).join('') : '<div class="videl">' + (us ? T.rien : rienVu()) + '</div>');
      }
      t.push('</div>');
    });
    return t.join('');
  }
  function liste() {
    var t = [], relie = plat().relie && D.cle, tri = !horsOC(), ad = D.admin;
    if (tri) { t.push(tableauTaux()); }
    var vus = D.scripts.filter(function (s) { return !tri || s.marque; }), reste = tri ? D.scripts.filter(function (s) { return !s.marque; }) : [];
    var tout = ad ? '<button class="bt" data-a="tout">' + ic('plus') + T.tout + '</button>' : '';
    t.push('<div class="barre"><input class="ch filtre" data-filtre placeholder="' + T.filtre + '" value="' + h(filtre) + '">' + boutonOrdre(vus) + '<span class="sp"></span>' + (ad ? (tri ? '' : tout) + (relie ? '<button class="bt" data-a="dossier-creer">' + ic('dossier') + T.nouveauDossier + '</button>' : '') + '<button class="bt p" data-a="nouveau">' + ic('plus') + T.nouveau + '</button>' : '') + '</div>');
    t.push('<div class="caches" data-rien hidden><span></span><button class="lien" data-a="tout-revoir">' + T.toutRevoir + '</button></div>');
    if (tri) { t.push('<div class="regle"><p class="ai">' + T.regle + '</p>' + (ad && D.mypuls && D.mypuls.ici ? '<span class="mpr" title="' + T.mpCreerAide + '">' + T.mpCreer + inter(D.mypuls.creer, 'mp-creer', '', T.mpCreer) + '</span>' : '') + '</div>'); }
    // (jamais un écran blanc : une model sans aucun script marqué, dont les dossiers OnlyChat ne tiennent que des cachés)
    t.push(cartes(vus, false) || '<div class="carte tab"><div class="videl">' + rienVu() + '</div></div>');
    if (!tri) { if (ad && surMp()) { t.push(vault()); } return t.join(''); }
    // jamais écartés en silence : comptés, et à un clic (sauf `SEULS` : il ne veut plus les voir du tout)
    // un script caché peut être allumé sur OnlyChat (ceux d'avant la règle du titre) : dit sur la ligne, pas seulement derrière le clic
    var n = reste.length, on = reste.filter(function (s) { return s.oc_id && s.etat !== 'absent' && s.actif; }).length;
    if (!SEULS && (n || ad)) {
      t.push('<div class="caches"><span>' + (n > 1 ? dit(T.sansMarque, { n: n }) : n ? T.sansMarque1 : T.sansMarque0) + (on ? ' · <b class="on">' + (on > 1 ? dit(T.dontAllumes, { n: on }) : T.dontAllume1) + '</b>' : '') + '<b data-trouves></b></span><button class="lien" data-a="caches" aria-expanded="' + caches + '">' + (caches ? T.lesCacher : n ? T.lesVoir : T.voirVault) + '</button>' + (caches ? '<span class="sp"></span>' + tout : '') + '</div>');
      if (caches) { t.push(cartes(reste, true)); if (ad && surMp()) { t.push(vault()); } }
    }
    return t.join('');
  }
  function vault() {
    if (V === null) { return '<div class="carte tab"><div class="dos"><b>' + T.vault + '</b><small>' + T.charge + '</small></div></div>'; }
    if (V.erreur) { return '<div class="info mal">' + h(V.erreur) + '</div>'; }
    var la = {}, reste = V.dossiers.filter(function (c) {
      return (c.script || tousDossiers) && !D.scripts.some(function (s) { return s.vault === c.id || nu(s.nom) === nu(c.nom); });
    });
    la = V.dossiers.some(function (c) { return !c.script; });
    return '<div class="carte tab"><div class="dos"><b>' + T.vault + '</b><small>' + reste.length + '</small><span class="sp"></span>' + (la ? '<button class="lien" data-a="autres">' + (tousDossiers ? T.moins : T.autres) + '</button>' : '') + '</div><div class="vg">' + reste.map(function (c) {
      return '<div class="vd" data-n="' + h(norme(c.nom)) + '"><div><b title="' + h(c.nom) + '">' + h(c.nom) + '</b><small>' + c.photos + ' ' + T.photos + ' · ' + c.videos + ' ' + T.videos + '</small></div><button class="bt" data-a="du-vault" data-k="' + h(c.id) + '">' + T.ajouter + '</button></div>';
    }).join('') + '</div></div>';
  }

  /* --- l'éditeur, champ par champ comme « Edit Script » */
  function bleu(titre, chemin, l, quand) { return cadre(titre, (quand ? '<p class="ai">' + quand + '</p>' : '') + lignes(chemin, l, quand || T.bleuVide), chemin === 'orphelins' ? T.bleuPour : T.bleuMp); }
  // (`mp` : ce qu'on dit quand ce script est copié sur MyPuls, où ces messages partent aussi ; effacé là-bas, il n'y est plus)
  function cadre(titre, dedans, mp) { return '<div class="ent"><div class="eh">' + ic('bulle') + '<b>' + h(titre) + '</b><em>' + (versMp(E) && !(E.porte && E.porte.etat === 'absent') ? mp : T.bleuPour) + '</em></div>' + dedans + '</div>'; }
  // dans l'ordre où le chatteur s'en sert : l'après-média, la négociation (rien à négocier sur une étape gratuite), la chauffe, puis le passage à la suivante. Après la
  // dernière étape, les deux premières seules, sauf s'il y reste des lignes (l'étape d'après a été retirée) : cachées ici, le chatteur les lisait quand même
  function entre(e, i, n) {
    var p = 'etapes.' + i, fin = i === n - 1, suite = !fin || e.chauffe.length || e.entre.length, nego = e.nego.length || Number(String(e.prix).replace(',', '.')) > 0;
    if (!suite && !nego && !e.apres.length) { return ''; }
    // les deux premières sont celles de l'étape d'avant (ses médias, ses remises), les deux autres vont vers la suivante : dit à chaque case
    function g(nom, quoi, quand, plus) { quand = dit(quand, { a: i + 1, b: i + 2 }); return '<div class="eg"><b>' + nom + '</b><p class="ai">' + quand + (plus || '') + '</p>' + lignes(p + '.' + quoi, e[quoi], quand) + '</div>'; }
    return cadre(dit(fin ? T.bleuApres : T.bleuEntre, { a: i + 1, b: i + 2 }), '<div class="egs">' + g(T.apresMedia, 'apres', T.apresMediaIci, horsOC() ? '' : ' ' + T.apresMediaOc) + (nego ? g(T.nego, 'nego', T.negoIci) : '') + (suite ? g(T.chauffe, 'chauffe', fin ? T.chauffeVide : T.chauffeIci) + g(T.passage, 'entre', fin ? T.passageVide : T.passageIci) : '') + '</div>', T.bleuMp);
  }
  // un après-média n'est pas un texte seul : c'est le message de la carte de l'étape (même `data-p`), sans son délai ni ses médias
  function lignes(chemin, l, vide) {
    return l.map(function (x, i) {
      var seul = typeof x === 'string';
      return '<div class="el"><textarea rows="1" class="ch"' + (seul ? '' : ' maxlength="1000"') + ' data-p="' + chemin + '.' + i + (seul ? '' : '.texte') + '" placeholder="' + h(vide) + '">' + h(seul ? x : x.texte) + '</textarea><button class="cr" data-a="ote" data-c="' + chemin + '" data-i="' + i + '" aria-label="' + T.enlever + '">×</button></div>';
    }).join('') + '<button class="lien" data-a="bleu" data-c="' + chemin + '">' + T.bleuAjout + '</button>';
  }
  function meds(l, chemin) {
    return '<div class="meds" data-meds="' + chemin + '"><button class="mp" data-a="choisir" data-c="' + chemin + '" aria-label="' + T.choisirMedias + '">+</button>' + l.map(function (m, i) {
      return '<span class="md" draggable="true" data-z="' + chemin + '" data-i="' + i + '"><button data-a="grand" data-s="' + m.src + '" data-k="' + h(m.id) + '" aria-label="' + T.descMedia + '">' + vign(m, '<em>' + (i + 1) + '</em>') + '</button><button class="ox" data-a="ote" data-c="' + chemin + '" data-i="' + i + '" aria-label="' + T.enlever + '">×</button></span>';
    }).join('') + '</div>' + (l.length > 1 ? '<p class="ai">' + T.glisser + '</p>' : '');
  }
  function film(e) { return e.medias.some(function (m) { var t = (D.medias[m.src + ':' + m.id] || m).type; return t === 'video' || t === 'audio'; }); }
  function etape(e, i) {
    var p = 'etapes.' + i, f = film(e);
    return '<div class="st" data-z="etapes" data-i="' + i + '"><div class="sg"><span class="nu">' + (i + 1) + '</span><span class="gr" data-prise title="' + T.glisser + '">' + ic('poignee') + '</span><button class="mi" data-a="bouge" data-i="' + i + '" data-k="-1" aria-label="' + T.monter + '"' + (i ? '' : ' disabled') + '>▲</button><button class="mi" data-a="bouge" data-i="' + i + '" data-k="1" aria-label="' + T.descendre + '"' + (i < E.etapes.length - 1 ? '' : ' disabled') + '>▼</button></div><div class="sb">' +
      '<div class="sh"><b>' + T.etape + ' ' + (i + 1) + '</b><button class="cr r nu0" data-a="ote-etape" data-i="' + i + '" aria-label="' + T.enlever + '">' + ic('corbeille') + '</button></div>' +
      '<div class="g2"><label><span>' + T.message + '</span><textarea class="ch" rows="3" maxlength="3000" data-p="' + p + '.message">' + h(e.message) + '</textarea></label><div><span class="lab">' + T.mediasL + '</span>' + meds(e.medias, p + '.medias') + '</div></div>' +
      (f ? '<div class="rg"><div><b>' + T.attendre + '</b><p class="ai">' + T.attendreAide + '</p></div>' + inter(e.attendre, 'bascule', 'data-c="' + p + '.attendre"', T.attendre) + '</div>' : '') +
      '<div class="g2"><label><span>' + T.prix + ' (' + (plat().plateforme === 'mym' ? '€' : '$') + ')</span><input class="ch" inputmode="decimal" data-num data-p="' + p + '.prix" value="' + h(e.prix) + '"></label><div class="pr"><div class="rg nue"><b>' + T.promo + '</b>' + inter(e.promo, 'bascule', 'data-c="' + p + '.promo"', T.promo) + '</div>' + (e.promo ? '<label><span>' + T.prixPromo + '</span><input class="ch" inputmode="decimal" data-num data-p="' + p + '.prix_promo" value="' + h(e.prix_promo) + '"></label>' : '') + '</div></div>' +
      '<div class="g2"><label><span>' + T.rythme + '</span><select class="ch" data-p="' + p + '.rythme">' + ['instant', 'few', 'normal', 'many'].map(function (r) { return '<option value="' + r + '"' + (r === e.rythme ? ' selected' : '') + '>' + T[r] + '</option>'; }).join('') + '</select></label>' +
      '<div><span class="lab">' + T.suite + '</span>' + inter(e.suite, 'bascule', 'data-c="' + p + '.suite"', T.suite) + '<p class="ai">' + T.suiteAide + '</p></div></div>' +
      (f || e.avant ? '<label><span>' + T.avant + '</span><textarea class="ch" rows="2" maxlength="1000" data-p="' + p + '.avant">' + h(e.avant) + '</textarea></label><p class="ai">' + T.avantAide + '</p>' : '') +
      '<div class="ah"><b>' + T.apres + '</b><button class="bt" data-a="apres" data-i="' + i + '">' + ic('plus') + T.apresAjout + '</button></div><p class="ai">' + T.apresAide + '</p>' +
      e.apres.map(function (a, j) {
        var c = p + '.apres.' + j;
        return '<div class="pm" data-z="' + p + '.apres" data-i="' + j + '"><span class="gr" data-prise>' + ic('poignee') + '</span><label><span>' + T.apresL + '</span><textarea class="ch" rows="2" maxlength="1000" data-p="' + c + '.texte">' + h(a.texte) + '</textarea></label><label><span>' + T.delai + '</span><input class="ch" inputmode="numeric" data-num data-p="' + c + '.delai" value="' + h(a.delai) + '"><small class="ai">' + T.relatif + '</small></label><div><span class="lab">' + T.mediasL + '</span>' + meds(a.medias, c + '.medias') + '</div><button class="cr r nu0" data-a="ote" data-c="' + p + '.apres" data-i="' + j + '" aria-label="' + T.enlever + '">' + ic('corbeille') + '</button></div>';
      }).join('') + '</div></div>';
  }
  function edition() {
    var n = E.etapes.length, neuf = !E.oc_id;
    return '<div class="tete"><button class="lien nav" data-a="retour">' + ic('retour') + T.retour + '</button><span class="lo">' + ic('crayon') + '</span><div><h1>' + T.editer + '</h1><small>' + h(E.nom) + '</small></div><span class="es ' + E.etat + '">' + T[E.etat] + '</span>' + '<span class="pas" data-mp>' + pastilleMp(E) + interMp(E) + '</span><span class="sp"></span><button class="bt' + (clair ? ' vu' : '') + '" data-a="nsfw">' + ic('oeil') + (clair ? T.cacher : T.montrer) + '</button></div>' +
      (E.choix ? '<div class="info choix"><b>' + T.choixTitre + '</b> ' + T.choixTexte + ' <button class="bt" data-a="choix">' + T.voirChoix + '</button></div>' : '') +
      '<div data-mpa>' + attenteMp(E) + '</div>' +
      '<div class="carte form"><details class="gd"><summary><span class="lo">' + ic('livre') + '</span><span><b>' + T.guide + '</b><small>' + T.guideSous + '</small></span><i>' + T.lire + ic('fleche') + '</i></summary><dl>' +
      [[T.description, T.descAide], [T.qui, T.quiAide], [T.strict, T.strictAide], [T.heures, T.heuresAide], [T.attendre, T.attendreAide], [T.suite, T.suiteAide], [T.avant, T.avantAide], [T.apres, T.apresAide], [T.prechauffe, T.prechauffeVide], [T.apresMedia, T.apresMediaIci + (horsOC() ? '' : ' ' + T.apresMediaOc)], [T.nego, T.negoVide], [T.chauffe, T.chauffeVide], [T.passage, T.passageVide]].map(function (x) { return '<dt>' + h(x[0]) + '</dt><dd>' + h(x[1]) + '</dd>'; }).join('') + '</dl></details>' +
      '<label><span>' + T.nom + '</span><input class="ch" maxlength="200" data-p="nom" value="' + h(E.nom) + '"></label>' + (horsOC() ? '' : E.marque ? '<p class="ai">' + T.gardeMarque + '</p>' : SEULS ? '<p class="ai">' + T.ajouteMarque + '</p>' : '') +
      '<div class="ah"><span class="lab">' + T.description + '</span>' + (E.etapes.length ? '<button class="bt" data-a="decrire">' + ic('brille') + T.generer + '</button>' : '') + '</div><textarea class="ch desc" rows="4" maxlength="10000" data-p="description" placeholder="' + h(T.descAide) + '">' + h(E.description) + '</textarea>' +
      '<label><span>' + T.qui + '</span><select class="ch" data-p="depensiers" data-bool><option value="">' + T.tous + '</option><option value="1"' + (E.depensiers ? ' selected' : '') + '>' + T.depensiers + '</option></select></label><p class="ai">' + T.quiAide + '</p>' +
      '<div class="rg cadre"><div><b>' + T.strict + '</b><p class="ai">' + T.strictAide + '</p></div>' + inter(E.strict, 'bascule', 'data-c="strict"', T.strict) + '</div>' +
      '<label><span>' + T.heures + ' : <b data-h>' + heures(E.heures) + '</b></span><input type="range" min="0.5" max="48" step="0.5" data-num data-p="heures" value="' + E.heures + '"></label><p class="ai">' + T.heuresAide + '</p></div>' +
      '<h2 class="ti">' + T.etapesTitre + '</h2>' + (n || !E.prive ? bleu(T.prechauffe, 'debut', E.debut, T.prechauffeVide) : bleu(T.msgPrets, 'debut', E.debut)) +
      E.etapes.map(function (e, i) { return etape(e, i) + '<div data-ent="' + i + '">' + entre(e, i, n) + '</div>'; }).join('') +
      '<button class="bt aj" data-a="etape">' + ic('plus') + T.ajoutEtape + '</button>' + bleu(T.bleuFin, 'fin', E.fin) + ((E.orphelins || []).length ? bleu(T.orphelins, 'orphelins', E.orphelins) : '') +
      '<div class="pied"><span class="nm" data-nm>' + (touche ? T.nonEnregistre : '') + '</span><span class="sp"></span>' + (neuf || E.etat === 'absent' ? '<button class="bt" data-a="prive">' + (E.prive ? T.gardePlus : T.gardeIci) + '</button>' : '') +
      '<button class="bt" data-a="modele">' + ic('copie') + T.modele + '</button><button class="bt" data-a="garder">' + (versMp(E) ? T.garderIci : T.garder) + '</button>' + (D.cle && plat().relie && !E.prive && E.etat !== 'absent' ? '<button class="bt p" data-a="envoyer"' + (versMp(E) ? ' title="' + T.envoyerPartoutAide + '">' + T.envoyerPartout : '>' + T.envoyer) + '</button>' : '') + '</div>';
  }
  function heures(x) { return String(x).replace('.', EN ? '.' : ',') + ' h'; }

  /* --- ce que lit un chatteur : le scénario dans l'ordre */
  function lecture() {
    function b(t, cl, pied) { return t ? '<div class="bu ' + (cl || '') + '"><button data-a="copie-texte" title="' + T.copier + '">' + h(t) + '</button>' + (pied ? '<small>' + pied + '</small>' : '') + '</div>' : ''; }
    function titre(t, nom, quand, i) { return t && nom ? '<div class="bn">' + nom + (quand ? '<small>' + dit(quand, { a: i + 1, b: i + 2 }) + '</small>' : '') + '</div>' + t : t; }
    function bl(l, nom, quand, i) { return titre((l || []).filter(function (x) { return x.trim(); }).map(function (x) { return b(x, 'ble'); }).join(''), nom, quand, i); }
    function ph(l) { return l.length ? '<div class="phs">' + l.map(function (m) { return '<button data-a="grand" data-s="' + m.src + '" data-k="' + h(m.id) + '" aria-label="' + T.medias + '">' + vign(m) + '</button>'; }).join('') + '</div>' : ''; }
    return '<div class="tete"><button class="lien nav" data-a="retour">' + ic('retour') + T.retour + '</button><div><h1>' + h(E.nom) + '</h1></div><span class="sp"></span><button class="bt' + (clair ? ' vu' : '') + '" data-a="nsfw">' + ic('oeil') + (clair ? T.cacher : T.montrer) + '</button>' + (D.admin ? '<button class="bt" data-a="ouvrir" data-k="' + E.cle + '">' + ic('crayon') + T.modifier + '</button>' : '') + '</div>' +
      (E.description ? '<details class="carte gd" open><summary><b>' + T.description + '</b><i>' + ic('fleche') + '</i></summary><p class="long">' + h(E.description) + '</p></details>' : '') + '<div class="fil">' + bl(E.debut, E.etapes.length ? T.prechauffe : '', T.prechauffeVide) + E.etapes.map(function (e, i) {
        return '<div class="se"><b>' + T.etape + ' ' + (i + 1) + '</b><span class="pc' + (e.prix ? '' : ' gra') + '">' + (e.prix ? sous(e.prix) : T.gratuit) + '</span>' + (e.promo ? '<span class="pc promo">↘ ' + (e.prix_promo ? sous(e.prix_promo) : T.gratuit) + '</span>' : '') + '</div>' + b(e.avant) + ph(e.medias) + b(e.message) +
          titre(e.apres.map(function (a) { return ph(a.medias) + b(a.texte, '', dit(T.apresS, { n: a.delai })); }).join(''), T.apresMedia, T.apresMediaIci, i) + bl(e.nego, T.nego, T.negoIci, i) + bl(e.chauffe, T.chauffe, i < E.etapes.length - 1 ? T.chauffeIci : '', i) + bl(e.entre, T.passage, i < E.etapes.length - 1 ? T.passageIci : '', i);
      }).join('') + bl(E.fin, E.etapes.length ? T.bleuFin : '') + '</div>';
  }

  /* --- le Drive de la model, et l'envoi un par un dans son vault */
  var G = { model: '', script: true, ix: null, erreur: '', ouvert: '', tous: false, liste: [], vault: null, vaultErr: '', vers: '', neuf: '', env: null, stop: '', t: null };
  function taille(o) { return o > 1e9 ? (o / 1e9).toFixed(1).replace('.', EN ? '.' : ',') + (EN ? ' GB' : ' Go') : Math.max(1, Math.round(o / 1e6)) + (EN ? ' MB' : ' Mo'); }
  function groupeDr() { return G.ix && G.ix.groupes.filter(function (g) { return g.id === G.ouvert; })[0]; }
  function mediasDr(g) { return g.parts.reduce(function (l, p) { return l.concat(p.medias); }, []); }
  // ce qu'il a pris, dans SON ordre et de n'importe quel dossier : un script se
  // compose avec des photos de plusieurs semaines. Gardé si la page se recharge.
  function pris() {
    var par = {};
    (G.ix ? G.ix.groupes : []).forEach(function (g) { mediasDr(g).forEach(function (m) { par[m.id] = m; }); });
    return G.liste.map(function (i) { return par[i]; }).filter(Boolean);
  }
  function retenirDr() { try { localStorage.setItem('sco-dr-' + G.model, JSON.stringify({ l: G.liste, v: G.vers, n: G.neuf })); } catch (e) {} }
  function vignDr(m) { return '<span class="v ' + (clair ? '' : 'flou') + '"><img loading="lazy" draggable="false" alt="" src="/scripts/drive/vignette/' + encodeURIComponent(G.model) + '/' + encodeURIComponent(m.id) + '" onerror="this.remove()">' + (m.type === 'video' ? '<i class="du">' + ic('cam') + (m.duree ? h(duree(m.duree)) : '') + '</i>' : ''); }
  function barreDr() {
    var l = pris(), n = l.length, actif = G.env && G.env.envoi && G.env.envoi.etat !== 'fini';
    if (!n && !G.ouvert) { return ''; }
    return '<div class="pied">' + (n ? '<div class="drl">' + l.map(function (m, i) {
      return '<span class="md" draggable="true" data-z="dr" data-i="' + i + '" title="' + h(m.nom) + '">' + vignDr(m) + '<em>' + (i + 1) + '</em></span><button class="ox" data-a="dr-coche" data-k="' + h(m.id) + '" aria-label="' + T.enlever + '">×</button></span>';
    }).join('') + '</div>' : '') + '<b class="dn">' + n + ' ' + (n > 1 ? T.medias.toLowerCase() : T.drUn) + '</b>' + (n ? '<button class="lien" data-a="dr-vider">' + T.drVider + '</button>' : '') + '<span class="sp"></span><label class="drs"><input type="checkbox" data-dr-script' + (G.script ? ' checked' : '') + '>' + T.drRemplir + '</label>' + (G.vaultErr ? '<span class="mal">' + h(G.vaultErr) + '</span>' : !G.vault ? '<small>' + T.charge + '</small>' :
      '<select class="ch dossier" data-dr-vers aria-label="' + T.drVers + '"><option value="">' + T.drNeuf + '</option>' + G.vault.map(function (d) { return '<option value="' + h(d.id) + '"' + (d.id === G.vers ? ' selected' : '') + '>' + h(d.nom) + '</option>'; }).join('') + '</select>' + (G.vers ? '' : '<input class="ch dossier" maxlength="60" data-dr-neuf aria-label="' + T.nomDossier + '" placeholder="' + T.nomDossier + '" value="' + h(G.neuf) + '">') +
      '<button class="bt p" data-a="dr-envoyer"' + (n && !actif ? '' : ' disabled') + '>' + T.drEnvoyer + '</button>') + '</div>';
  }
  function deja(id) { return !!(G.vers && G.env && (G.env.envoyes[G.vers] || []).indexOf(id) >= 0); }
  function drive() {
    var g = groupeDr();
    if (G.erreur) { return '<div class="info mal">' + h(G.erreur) + ' <button class="bt" data-a="dr-relire">' + T.drRelire + '</button></div>'; }
    if (!G.ix) { return '<p class="videl">' + T.charge + '</p>'; }
    return '<div data-env>' + envoiDr() + '</div>' + (g ? groupe(g) : listeDr()) + barreDr();
  }
  function listeDr() {
    var x = G.ix, l = x.groupes.filter(function (g) { return g.script || G.tous; }), notes = [[x.vides, T.drVides], [x.copies, T.drCopies], [x.autres, T.drAutres]].filter(function (n) { return n[0]; }).map(function (n) { return dit(n[1], { n: n[0] }); });
    return '<div class="carte tab"><div class="dos"><b>' + T.drTitre + '</b><small>' + l.length + '</small><span class="sp"></span>' + (x.groupes.some(function (g) { return !g.script; }) ? '<button class="lien" data-a="dr-tous">' + (G.tous ? T.moins : T.autres) + '</button>' : '') +
      '<button class="cr" data-a="dr-relire" title="' + T.drRelire + '" aria-label="' + T.drRelire + '">' + ic('tour') + '</button></div>' + (l.length ? '<div class="vg">' + l.map(function (g) {
        return '<div class="vd"><div><b title="' + h(g.nom) + '">' + h(g.nom) + '</b><small title="' + h(g.ou) + '">' + h(g.ou || T.drive) + '</small><small>' + g.photos + ' ' + T.photos + ' · ' + g.videos + ' ' + T.videos + '</small></div><button class="bt" data-a="dr-ouvrir" data-k="' + h(g.id) + '">' + T.drOuvrir + '</button></div>';
      }).join('') + '</div>' : '<p class="videl">' + (x.trouve ? T.drRien : T.drAbsent) + '</p>') + (notes.length ? '<p class="ai notes">' + notes.join(' · ') + '</p>' : '') + '</div>';
  }
  function groupe(g) {
    var ordre = {};
    pris().forEach(function (m, i) { ordre[m.id] = i + 1; });
    return '<div class="tete"><button class="lien nav" data-a="dr-ferme">' + ic('retour') + T.retour + '</button><div><h1>' + h(g.nom) + '</h1><small>' + h(g.ou) + '</small></div><span class="sp"></span><button class="bt" data-a="dr-tout" data-k="">' + T.drTout + '</button></div><p class="ai dr-dit">' + T.drChoisis + '</p>' +
      g.parts.map(function (p, i) {
        return '<div class="carte tab"><div class="dos"><b>' + h(p.nom || g.nom) + '</b><small>' + p.medias.length + '</small><span class="sp"></span>' + (g.parts.length > 1 ? '<button class="lien" data-a="dr-tout" data-k="' + i + '">' + T.drTout + '</button>' : '') + '</div><div class="gri dr">' + p.medias.map(function (m) {
          var la = deja(m.id);
          return '<button class="ck' + (ordre[m.id] ? ' on' : '') + (la ? ' la' : '') + '" data-a="dr-coche" data-k="' + h(m.id) + '" aria-pressed="' + !!ordre[m.id] + '" title="' + h(m.nom + ' · ' + taille(m.taille) + (la ? ' · ' + T.drDeja : '')) + '">' + vignDr(m) +
            (la ? '<i class="ok">✓</i>' : '') + (ordre[m.id] ? '<em>' + ordre[m.id] + '</em>' : '') + '</span></button>';
        }).join('') + '</div></div>';
      }).join('');
  }
  function envoiDr() {
    var e = G.env && G.env.envoi, c = {}, va = null;
    if (!e || G.vu === e.id) { return ''; }
    e.photos.forEach(function (p) { c[p.etat] = (c[p.etat] || 0) + 1; if (p.etat === 'envoi' || p.etat === 'rate') { va = p; } });
    var fait = c.fait || 0, total = e.photos.length - (c.deja || 0) - (c.laisse || 0), fini = e.etat === 'fini', arr = e.etat === 'arrete', stop = G.stop === e.id && !fini;
    var pct = va && va.etat === 'envoi' ? va.pct || 0 : 0;
    var r = G.env.rempli || {};
    function b(a, t, fort) { return '<button class="bt' + (fort ? ' p' : '') + '" data-a="dr-agir" data-k="' + a + '">' + t + '</button>'; }
    return '<div class="carte env" role="status"><div class="eh2"><b>' + h(fini ? dit(T.drFini, { d: e.dossier.nom }) : arr ? T.drArretE : dit(T.drEnCours, { d: e.dossier.nom })) + '</b><small>' + dit(T.drSur, { a: fait, b: total }) + (c.deja ? ' · ' + c.deja + ' ' + T.drDeja.toLowerCase() : '') + (c.laisse ? ' · ' + dit(T.drLaisse, { n: c.laisse }) : '') + '</small><span class="sp"></span>' +
      (fini ? (fait || c.deja ? '<button class="bt p" data-a="dr-script"' + (r.attend ? ' disabled' : '') + '>' + (r.attend ? range() : r.cle ? T.drOuvrirScript : T.drScript) + '</button>' : '') + '<button class="bt" data-a="dr-vu">' + T.fermer + '</button>' : (arr ? b('reprendre', T.drReprendre, true) + b('sauter', T.drSauter) : '') + (stop ? '<small>' + T.drStopE + '</small>' : b('arreter', T.drStop))) + '</div>' +
      '<div class="jauge"><i style="width:' + (fini || !total ? 100 : 100 * (fait + pct * 0.009) / total) + '%"></i></div>' + (fini && (r.manquent || r.doubles) ? '<p class="mal">' + (r.manquent ? dit(T.drManquent, { n: r.manquent }) : '') + (r.manquent && r.doubles ? ' · ' : '') + (r.doubles ? dit(T.drDoubles, { n: r.doubles }) : '') + '</p>' : fini && r.refus ? '<p class="mal">' + h(dit(T.drRefus, { r: r.refus })) + '</p>' : arr ? '<p class="mal">' + h(e.raison) + '</p>' : va ? '<p class="ai">' + h(va.nom) + ' · ' + (pct >= 100 ? range() : pct + ' %') + '</p>' : '') + (SEULS && fini && r.hors_liste ? '<p class="ai">' + T.ajouteMarque + '</p>' : '') + '</div>';
  }
  function chargerDr(force) {
    var m = D.model;
    if (G.model !== m) { clearTimeout(G.t); G = { model: m, script: true, ix: null, erreur: '', ouvert: '', tous: false, liste: [], vault: null, vaultErr: '', vers: '', neuf: '', env: null, stop: '', t: null };
      try { var s = JSON.parse(localStorage.getItem('sco-dr-' + m)) || {}; G.liste = s.l || []; if (G.liste.length) { G.vers = s.v || ''; G.neuf = s.n || ''; } } catch (e) {} }
    var g = G;
    if (force) { g.ix = null; } g.erreur = '';
    if (!g.ix) { api('drive?' + q({ m: m, force: force ? 1 : 0 })).then(function (d) { g.ix = d; var n = g.liste.length; if (g === G) { g.liste = pris().map(function (x) { return x.id; }); if (n > g.liste.length) { mot(dit(T.drPartis, { n: n - g.liste.length }), true); retenirDr(); } } }, function (e) { g.erreur = e.message; }).then(function () { redisDr(g); }); }
    if (!g.vault) { api('drive/dossiers?' + q({ m: m })).then(function (d) { g.vault = d.dossiers; g.vaultErr = ''; if (g.vers && !g.vault.some(function (x) { return x.id === g.vers; })) { g.vers = ''; } viser(g); }, function (e) { g.vaultErr = e.message; }).then(function () { redisDr(g); }); }
    suivreDr(g, true);
  }
  function redisDr(g) { if (g === G && vue === 'drive') { dessiner(); } }
  // le dossier du même nom, sinon un nouveau qui le porte : le nom du vault est celui du script
  function viser(g) {
    var x = groupeDr();
    if (!x || g !== G) { return; }
    var m = (g.vault || []).filter(function (d) { return norme(d.nom) === norme(x.nom); })[0];
    if (g.liste.length) { return; }              // il compose déjà : son dossier reste
    g.vers = m ? m.id : ''; g.neuf = x.nom.replace(/[^\wÀ-ÿ&'’.()\/ -]+/g, ' ').replace(/ +/g, ' ').trim();
  }
  function suivreDr(g, entree) {
    clearTimeout(g.t);
    return api('drive/envoi?' + q({ m: g.model })).then(function (d) {
      if (g !== G) { return; }
      var avant = g.env && g.env.envoi && g.env.envoi.etat;
      g.env = { envoi: d.envoi, envoyes: d.envoyes, rempli: d.rempli || {} };
      // l'envoi fini d'une autre fois ne se remontre pas
      if (entree && !avant && d.envoi && d.envoi.etat === 'fini') { g.vu = d.envoi.id; }
      if (vue === 'drive') { if (avant !== (d.envoi && d.envoi.etat)) { dessiner(); } else { var n = root.querySelector('[data-env]'); if (n) { n.innerHTML = envoiDr(); } } }
      if (d.envoi && (d.envoi.etat === 'en_cours' || g.env.rempli.attend)) { g.t = setTimeout(function () { suivreDr(g); }, 2000); }
    }, function () { if (g === G && document.contains(root)) { g.t = setTimeout(function () { suivreDr(g); }, 6000); } });
  }

  /* --- les médias et leurs descriptions */
  function options(o) {
    return (o.src === 'mym' && !trie(o) ? '<option value="">' + T.toutVault + '</option>' : o.dossiers && o.dossiers.length && !o.dossier ? '<option value="">' + T.choisirDossier + '</option>' : '') + aProposer(o).map(function (d) { return '<option value="' + h(d.id) + '"' + (d.id === o.dossier ? ' selected' : '') + '>' + h(d.nom) + (d.photos !== undefined ? ' (' + (d.photos + d.videos) + ')' : d.n ? ' (' + d.n + ')' : '') + '</option>'; }).join('');
  }
  function sources(o) {
    var m = plat(), mym = m.plateforme === 'mym', la = D.cle && m.relie;
    return mym && la ? '<div class="tabs"><button data-src="oc" class="' + (o.src === 'oc' ? 'on' : '') + '">' + T.sourceOC + '</button><button data-src="mym" class="' + (o.src === 'mym' ? 'on' : '') + '">' + T.sourceVault + '</button></div>' : '';
  }
  // Les dossiers du vault OnlyChat, une fois ceux de MYM connus : celui d'un script
  // s'y reconnaît à leur nom, et choisi avant eux c'était celui d'un autre. La liste
  // est gardée dix minutes : le dossier de `s` absent ou vide, elle se relit avant
  // de le dire.
  // `V` date de l'ouverture de la page : MyPuls l'avait refusée, ou le dossier du
  // script est né depuis (un envoi du Drive) ? Elle se relit avant de conclure.
  function vaultPour(s) {
    return Vp.then(function () {
      var l = V && V.dossiers || [];
      var sans = (s ? [s] : D.scripts.filter(function (x) { return x.marque; })).some(function (x) { return x.vault && !l.some(function (d) { return d.id === x.vault; }); });
      if (!D.admin || !surMp() || (V && !V.erreur && !sans)) { return; }
      chercherVault(); return Vp;
    });
  }
  function dossiersOC(s) {
    var m = D.model;
    function demande(o) { return api('dossiers-onlychat?' + q(o)).then(function (d) { return d.dossiers; }); }
    return Promise.all([demande({ m: m }), vaultPour(s)]).then(function (r) { return !s || chezOC(s, r[0]) ? r[0] : demande({ m: m, frais: 1 }); });
  }
  function charger(o, encore, note) {
    // le changement de dossier pendant un chargement : la réponse en retard
    // ne doit pas se mélanger au dossier neuf
    var moi = o.tour = (o.tour || 0) + 1, model = D.model;
    o.charge = true; o.erreur = '';
    if (!encore) { o.l = []; o.suite = ''; o.note = note || ''; }
    var debut = o.dossiers ? Promise.resolve() : (o.src === 'mym' ? api('vault?' + q({ m: model })).then(function (d) { return d.dossiers; }) : dossiersOC(o.pour)).then(function (l) {
      if (moi !== o.tour) { return; }
      o.dossiers = l;
      if (o.src === 'mym' && o.pour && !l.some(function (d) { return d.id === o.dossier; })) { o.dossier = dansVault(o.pour, l); }
      if (o.dossier || (o.src === 'mym' && !trie(o))) { return; }
      // pour un script : le sien ou aucun. Le premier venu montrait les photos d'un autre.
      var d = o.pour ? chezOC(o.pour, l) : aProposer(o)[0];
      if (d) { o.dossier = d.id; } else if (o.pour) { o.note = (V && V.erreur) || T.pasDeDossier; }
      // (sans la liste de MyPuls, seul le nom du script a servi : un autre dossier peut porter le même)
      if (d && o.pour && V && V.erreur) { o.note = T.verifie; }
    });
    return debut.then(function () { return moi === o.tour && (o.dossier || (o.src === 'mym' && !trie(o))) ? api('medias?' + q({ m: model, src: o.src, dossier: o.dossier, suite: encore ? o.suite : '' })) : null; }).then(function (d) {
      if (moi !== o.tour || model !== D.model) { return false; }
      if (d) {
        d.medias.forEach(function (x) { D.medias[x.src + ':' + x.id] = x; });
        o.l = o.l.concat(d.medias); o.suite = d.suite;
        // (des photos ajoutées ou remplacées sur MYM après l'import : elles ne sont pas ici, et rien ne le disait)
        if (!encore && !o.note && d.mym) { o.note = d.mym.n !== d.mym.ici ? dit(T.pasAutant, { a: d.mym.ici, b: d.mym.n }) : d.mym.change ? T.change : ''; }
      }
      o.charge = false;
      return true;
    }).catch(function (e) { if (moi !== o.tour) { return false; } o.charge = false; o.erreur = e.message; return true; });
  }
  // À l'ouverture, `o` (le choix pour un script, ou la bibliothèque) est là où dabord()
  // l'a mis. Dans le vault OnlyChat, s'il ne répond pas, s'il est vide ou si le dossier
  // du script n'y est pas encore : celui du vault MYM, et une ligne qui le dit.
  function ouvreVault(o, dessine) {
    return charger(o).then(function (oui) {
      if (!oui || o.src === 'mym' || !surMp()) { return oui; }
      var la = o.pour ? dansVault(o.pour) : '';
      // (`o.l` : un dossier refait là-bas sous un autre numéro s'ouvrait vide, le temps que la liste gardée soit relue)
      if (!o.erreur && ((o.dossier && (o.l.length || !la)) || (!o.dossier && o.dossiers.length && (!la || (V && V.erreur))))) { return true; }
      var note = o.erreur || (la ? T.pasDansOC : '');
      o.src = 'mym'; o.dossiers = null; o.dossier = la;
      var p = charger(o, false, note); dessine();
      return p;
    });
  }
  function biblio() {
    var o = B;
    return '<div class="barre">' + sources(o) + '<select class="ch dossier" data-dossier aria-label="' + T.dossier + '">' + options(o) + '</select><label class="co"><input type="checkbox" data-sans' + (o.sans ? ' checked' : '') + '> ' + T.sansDesc + '</label><span class="sp"></span>' +
      (o.src === 'mym' && o.dossier && D.cle && plat().relie ? '<button class="bt" data-a="importer" data-k="' + h(o.dossier) + '">' + T.importer + '</button>' : '') + '</div>' + (o.erreur ? '<div class="info mal">' + h(o.erreur) + '</div>' : o.note ? '<div class="info">' + h(o.note) + '</div>' : '') +
      '<div class="bib">' + o.l.filter(function (m) { return !o.sans || !m.description; }).map(function (m) {
        return '<div class="bi"><button data-a="grand" data-s="' + m.src + '" data-k="' + h(m.id) + '" aria-label="' + T.descMedia + '">' + vign(m) + '</button><textarea class="ch" rows="3" maxlength="5000" data-desc data-s="' + m.src + '" data-k="' + h(m.id) + '" placeholder="' + h(T.descMediaAide) + '">' + h(m.description) + '</textarea></div>';
      }).join('') + '</div>' + (o.charge ? '<p class="videl">' + T.charge + '</p>' : o.suite ? '<button class="bt aj" data-a="plus">' + T.plus + '</button>' : o.l.length || o.erreur ? '' : '<p class="videl">' + (trie(o) && !aProposer(o).length ? rienVu() : T.aucunMedia) + '</p>');
  }
  function ouvrirBiblio() {
    B.dossiers = null; B.dossier = ''; B.src = dabord();
    // (`V.erreur` : MyPuls n'a pas donné ses dossiers à l'ouverture de la page ; ils se redemandent ici)
    if (B.src === 'mym' && V && !V.erreur && V.dossiers) { B.dossiers = V.dossiers; var l = aProposer(B), s = l.filter(function (d) { return d.script; })[0] || (trie(B) ? l[0] : null); if (s) { B.dossier = s.id; } }
    if (B.src === 'oc' && !(D.cle && plat().relie)) { B.l = []; B.note = ''; B.erreur = T.pasRelie; return; }
    ouvreVault(B, function () { redis(true); }).then(redis);
  }
  function redis(oui) { if (oui && vue === 'medias') { dessiner(); } }
  function garderDesc(src, id, texte) {
    var k = src + ':' + id, x = D.medias[k] || (D.medias[k] = { type: 'photo' });
    if ((x.description || '') === texte.trim()) { return Promise.resolve(); }
    return api('decrire', { m: D.model, src: src, id: id, texte: texte }).then(function (r) {
      x.description = texte.trim();
      D.scripts.forEach(function (s) { if (r.decrits && r.decrits[s.cle]) { s.decrits = r.decrits[s.cle]; } });
      B.l.forEach(function (m) { if (m.src === src && m.id === id) { m.description = texte.trim(); } });
      mot(r.autre ? T.descAutre : r.onlychat ? T.descOC : T.descGardee, false, r.autre);
    }).catch(faux);
  }
  function anime(x) { return x.type === 'video' || x.type === 'audio'; }
  function grand(src, id, vu) {
    // `vu` : le média du choix, pas encore dans un script. Retenu : sans ça sa description enregistrée faisait d'une vidéo une photo.
    var x = D.medias[src + ':' + id] || (vu ? D.medias[src + ':' + id] = vu : {}), f = fenetre('<div class="gm">' + vign({ src: src, id: id }) + '</div>' + (D.admin ? '<label><span>' + T.descMedia + '</span><textarea class="ch" rows="4" maxlength="5000" placeholder="' + h(T.descMediaAide) + '">' + h(x.description || '') + '</textarea></label><div class="fp"><button class="bt" data-ferme>' + T.fermer + '</button><button class="bt p" data-ok>' + T.garder + '</button></div>' : x.description ? '<p>' + h(x.description) + '</p>' : ''), true);
    function net() {
      var g = f.querySelector('.gm'), v = g.querySelector('.v'), s = g.querySelector('small'); g.onclick = null; if (v) { v.classList.remove('flou'); v.style.cursor = ''; } if (s) { s.remove(); }
      // sous l'image : où en est la vidéo, ou pourquoi elle ne se lit pas ici
      function dire(t) { var p = g.querySelector('p') || g.appendChild(document.createElement('p')); p.textContent = t; }
      if (!D.admin) { return; }                   // le serveur ne donne le média entier qu'à un admin
      if (anime(x)) { dire(T.vidArrive); }
      api('grand?' + q({ m: D.model, src: src, id: id })).then(function (r) {
        if (!f.open) { return; }
        var n;
        if (r.video) {
          n = document.createElement(r.genre === 'audio' ? 'audio' : 'video'); n.controls = true; n.playsInline = true; n.preload = 'metadata';
          if (r.genre !== 'audio') { n.poster = adresse({ src: src, id: id }); }
          n.onerror = function () { dire(r.video.indexOf('.m3u8') > 0 && !n.canPlayType('application/vnd.apple.mpegurl') ? T.vidNav : T.vidPanne); };
          f.addEventListener('close', function () { n.pause(); });
          n.src = r.video; g.replaceChildren(n); return;
        }
        if (r.url) { n = document.createElement('img'); n.referrerPolicy = 'no-referrer'; n.src = r.url; g.replaceChildren(n); }
        if (r.genre !== 'video' && r.genre !== 'audio') { return; }
        dire((r.souci ? r.souci + ' ' : '') + (r.page ? T.vidMyPuls : T.vidSans));
        if (r.page) {
          n = document.createElement('button'); n.className = 'bt'; n.textContent = T.lireMyPuls; g.appendChild(n);
          n.onclick = function () { var w = window.open(r.page, 'video_mypuls', 'popup,width=440,height=' + Math.min(780, screen.availHeight - 80)); if (w) { w.focus(); } else { mot(T.vidBloquee, true); } };
        }
      }).catch(function (e) { if (f.open) { dire(e.message); } });
    }
    if (clair) { net(); } else { f.querySelector('.gm').insertAdjacentHTML('beforeend', '<small>' + T.toucheVoir + '</small>'); f.querySelector('.gm .v').style.cursor = 'pointer'; f.querySelector('.gm').onclick = net; }
    if (!D.admin) { return; }
    f.querySelector('[data-ok]').onclick = function () { garderDesc(src, id, f.querySelector('textarea').value).then(function () { f.close(); if (vue === 'medias') { dessiner(); } }); };
  }
  // Où chaque média est déjà posé, dans ce script et dans les autres de la model. Propriétaire, 01/01/2027 : « les photos
  // qui sont déjà en place, comme sur OnlyChat, faut les griser, comme ça je ne mets pas les doublons ».
  // (un script sans ONLYCHAT dans le titre n'est pas compté : l'ancien « 3 » a les photos du nouveau, tout serait gris)
  function dejaPlaces() {
    var p = {};
    function noter(s, ou, k) {
      s.etapes.forEach(function (e, i) {
        [e].concat(e.apres || []).forEach(function (a) { a.medias.forEach(function (x) { var c = x.src + ':' + x.id, y = p[c] = p[c] || { e: [], s: [] }, n = k || i + 1; if (y[ou].indexOf(n) < 0) { y[ou].push(n); } }); });
      });
    }
    noter(E, 'e');
    enOrdre(D.scripts).forEach(function (s) { if (s.cle !== E.cle && (horsOC() || s.marque)) { noter(s, 's', numero(s) === null ? '« ' + s.nom.slice(0, 14) + ' »' : numero(s)); } });
    return p;
  }
  // … pour ce média, reconnu aussi par son jumeau (la même photo dans l'autre vault) : { e: étapes, s: scripts } ou null
  function dejaOu(p, x) {
    var a = p[x.src + ':' + x.id], b = x.jumeau && p[(x.src === 'oc' ? 'mym:' : 'oc:') + x.jumeau];
    function tous(k) { return (a ? a[k] : []).concat((b ? b[k] : []).filter(function (n) { return !a || a[k].indexOf(n) < 0; })); }
    return a || b ? { e: tous('e'), s: tous('s') } : null;
  }
  function choisir(chemin) {
    // `pour` : le script en cours, dont le dossier s'ouvre le premier
    var o = { src: dabord(), l: [], suite: '', dossiers: null, pour: E, note: '' }, pris = [], places = dejaPlaces(), ici = lire(chemin);
    o.dossier = o.src === 'mym' ? dansVault(E) : '';
    var f = fenetre('<h2>' + T.choisirMedias + '</h2><div class="barre"></div><div class="gri"></div><div class="fp"><span class="nm"></span><button class="bt" data-ferme>' + T.annuler + '</button><button class="bt p" data-ok></button></div>', true);
    function refais() {
      f.querySelector('.barre').innerHTML = sources(o) + '<select class="ch dossier" aria-label="' + T.dossier + '">' + options(o) + '</select>';
      f.querySelector('.gri').innerHTML = (o.erreur ? '<div class="info mal">' + h(o.erreur) + '</div>' : o.note ? '<div class="info">' + h(o.note) + '</div>' : '') + o.l.map(function (x) {
        var n = pris.findIndex(function (y) { return meme(x, y); }), y = dejaOu(places, x), la = ici.some(function (z) { return meme(x, z); });
        var e = y && y.e.length ? dit(T.dejaEtape, { n: y.e.join(', ') }) : '', s = y && y.s.length ? dit(T.dejaScript, { n: y.s.join(', ') }) : '';
        // déjà dans cette étape : le reprendre n'ajouterait rien. Ailleurs : grisé, et il peut quand même le prendre.
        var ou = la ? T.dejaIci : y ? dit(T.dejaLa, { l: [e, s].filter(Boolean).join(' · ') }) : '';
        return '<div class="ckv' + (e ? ' pl' : s ? ' pl pl2' : '') + '"><button class="ck' + (n >= 0 ? ' on' : '') + '"' + (la ? ' disabled' : '') + ' data-s="' + x.src + '" data-k="' + h(x.id) + '" title="' + h([ou, x.description].filter(Boolean).join('\n')) + '" aria-pressed="' + (n >= 0) + '">' + vign(x, n >= 0 ? '<em>' + (n + 1) + '</em>' : '') + '</button>' + (y ? '<span class="pla">' + (la ? '✓ ' : '') + h(e || s) + '</span>' : '') +
          (anime(x) ? '<button class="vl" data-vl="' + h(x.id) + '" data-s="' + x.src + '" aria-label="' + T.lireVideo + '" title="' + T.lireVideo + '">▶</button>' : '') + '</div>';
      }).join('') + (o.charge ? '<p class="videl">' + T.charge + '</p>' : o.suite ? '<button class="bt aj" data-encore>' + T.plus + '</button>' : o.l.length || o.erreur || (o.src === 'oc' && !o.dossier) ? '' : '<p class="videl">' + T.aucunMedia + '</p>');
      f.querySelector('[data-ok]').textContent = T.ajouterN + (pris.length ? ' (' + pris.length + ')' : '');
    }
    function suit(p) { refais(); p.then(function (oui) { if (oui && f.open) { refais(); } }); }
    f.addEventListener('change', function (e) { if (e.target.matches('select')) { o.dossier = e.target.value; suit(charger(o)); } });
    f.addEventListener('click', function (e) {
      var s = e.target.closest('[data-src]'), k = e.target.closest('.ck');
      if (s) { if (o.src !== s.dataset.src) { o.src = s.dataset.src; o.dossiers = null; o.dossier = o.src === 'mym' ? dansVault(E) : ''; suit(charger(o)); } }
      else if (e.target.closest('[data-encore]')) { suit(charger(o, true)); }
      else if (e.target.closest('.vl')) { var b = e.target.closest('.vl'); grand(b.dataset.s, b.dataset.vl, o.l.filter(function (y) { return y.src === b.dataset.s && y.id === b.dataset.vl; })[0]); }
      else if (k) {
        var c = { src: k.dataset.s, id: k.dataset.k }, x = o.l.filter(function (y) { return meme(c, y); })[0] || c, n = pris.findIndex(function (y) { return meme(x, y); });
        if (n >= 0) { pris.splice(n, 1); } else { pris.push(x); }
        var g = f.querySelector('.gri').scrollTop; refais(); f.querySelector('.gri').scrollTop = g;
      } else if (e.target.closest('[data-ok]')) {
        var l = lire(chemin);
        pris.forEach(function (x) { if (!l.some(function (y) { return meme(x, y); })) { l.push({ src: x.src, id: x.id }); } });
        if (pris.length) { change(); }
        f.close(); dessiner();
      }
    });
    suit(ouvreVault(o, refais));
  }

  /* --- le script en cours */
  function lire(p) { return p.split('.').reduce(function (o, k) { return o[k]; }, E); }
  function poser(p, v) { var l = p.split('.'), k = l.pop(); (l.length ? lire(l.join('.')) : E)[k] = v; }
  function change() { touche = true; var n = root.querySelector('[data-nm]'); if (n) { n.textContent = T.nonEnregistre; } }
  function trouver(k) { return D.scripts.filter(function (s) { return s.cle === k; })[0]; }
  function ouvrir(k, v, surPlace) {
    var s = trouver(k);
    if (!s) { return; }
    E = JSON.parse(JSON.stringify(s)); touche = false; vue = v || 'edition';
    ['debut', 'fin', 'orphelins'].forEach(function (x) { E[x] = E[x] || []; });
    E.etapes.forEach(function (e) { e.nego = e.nego || []; e.entre = e.entre || []; cases(e); });
    dessiner(); if (!surPlace) { root.scrollIntoView({ block: 'start' }); }
  }
  // `entre` porte toutes les lignes entre deux étapes, `chauffe` en redit le début (scripts_site._chauffe) : deux cases
  // à l'écran, une seule liste partout ailleurs (voir propre). Coupée, jamais triée : son ordre est celui de MyPuls
  function cases(e) { var n = (e.chauffe || []).length; e.chauffe = e.entre.slice(0, n); e.entre = e.entre.slice(n); }
  function nouvelApres() { return { id: '', texte: '', delai: 30, medias: [] }; }
  function propre() {
    var x = JSON.parse(JSON.stringify(E));
    function n(v) { return Number(String(v).replace(',', '.')) || 0; }
    x.etapes.forEach(function (e) { e.entre = e.chauffe.concat(e.entre); e.prix = n(e.prix); e.prix_promo = n(e.prix_promo); e.apres.forEach(function (a) { a.delai = Math.round(n(a.delai)); }); });
    return x;
  }
  function garder() {
    if (!touche) { return Promise.resolve(); }
    var pendant = JSON.stringify(E);
    return api('enregistrer', { m: D.model, cle: E.cle, script: propre() }).then(function (r) {
      E.v = r.v;
      // tapé pendant l'enregistrement : ça reste à enregistrer
      touche = JSON.stringify(Object.assign(JSON.parse(pendant), { v: r.v })) !== JSON.stringify(Object.assign({}, E));
      var n = root.querySelector('[data-nm]'); if (n && !touche) { n.textContent = ''; }
    });
  }
  function seul(faire) {
    if (occupe) { return; }
    occupe = true; root.classList.add('occ');
    Promise.resolve().then(faire).catch(faux).then(function () { occupe = false; root.classList.remove('occ'); });
  }
  function etat(model, garde) {
    var voulu = model || (D && D.model) || memoire(), o = { m: voulu };
    // première vue d'une model dans cet onglet : MyPuls relu en entier (une
    // étape retouchée là-bas ne change pas la date de son script)
    if (!vues[voulu]) { o.ouvre = 1; }
    return api('etat?' + q(o)).then(function (d) {
      vues[d.model] = vues[voulu] = 1;
      if (D && !model && D.model !== voulu) { return; }              // parti sur une autre model entre-temps
      if (D && D.model === d.model) { Object.keys(D.medias).forEach(function (k) { if (!d.medias[k]) { d.medias[k] = D.medias[k]; } }); }
      D = d;
      if (E && !garde) { var s = trouver(E.cle); if (s && !touche && s.v !== undefined) { ouvrir(E.cle, vue, true); return; } }
      if (!E || vue === 'liste') { if (vue !== 'medias' || model) { dessiner(); } }
    }).then(veiller);
  }
  /* pendant une lecture d'OnlyChat, la page se remet à jour toute seule ;
     sinon une fois par minute, jamais par-dessus ce qu'on écrit */
  function veiller() {
    clearTimeout(minuteur);
    minuteur = setTimeout(function () {
      if (!document.contains(root)) { return; }
      var cache = root.offsetParent === null || document.hidden || occupe || root.querySelector('dialog[open]');
      if (!cache && vue === 'edition' && E && mpEnRoute()) { suivreMp().then(veiller, veiller); return; }
      if (cache || touche || vue !== 'liste') { veiller(); return; }
      etat().catch(veiller);
    }, !D ? 60000 : D.synchro.en_cours ? 3000 : mpEnRoute() || (D.descs || {}).en_cours ? 5000 : 60000);
  }
  // l'éditeur ouvert pendant que la copie MyPuls part : seules sa pastille et sa raison changent, jamais ce qu'on écrit
  function suivreMp() {
    var k = E.cle;
    return api('etat?' + q({ m: D.model })).then(function (d) {
      if (!E || E.cle !== k || d.model !== D.model || vue !== 'edition') { return; }
      D.scripts = d.scripts; D.mypuls = d.mypuls; D.descs = d.descs;
      var s = trouver(k);
      if (!s) { return; }
      E.porte = s.porte; E.mp = s.mp; E.choix_mp = s.choix_mp;
      root.querySelector('[data-mp]').innerHTML = pastilleMp(E) + interMp(E); root.querySelector('[data-mpa]').innerHTML = attenteMp(E);
    });
  }
  function memoire() { try { return localStorage.getItem('sco-model') || ''; } catch (e) { return ''; } }
  /* le drapeau du haut du site (marketSet : localStorage vault_market, le même
     choix que le cookie lu par le serveur). Propriétaire, 30/12/2026 : « si je
     clique sur le drapeau US […] je vois que le US ». Aucun marché choisi, ou
     aucune model dans celui-ci : toutes. */
  function marche() { try { return localStorage.getItem('vault_market') || ''; } catch (e) { return ''; } }
  function montrees() {
    var v = marche(), l = D.models.filter(function (m) { return !v || m.marche === v; });
    return l.length ? l : D.models;
  }
  // la model ouverte n'est pas du marché choisi : la première qui en est
  function suivreMarche() {
    if (!D || occupe || montrees().some(function (m) { return m.cle === D.model; })) { return; }
    A.model({ dataset: { k: montrees()[0].cle } });
  }
  function chercherVault() {
    var m = D.model;
    // (`Vp` : réglée quand ces dossiers sont là, ou que MyPuls a refusé)
    V = null; Vp = Promise.resolve();
    if (!D.admin || !surMp()) { return; }
    Vp = api('vault?' + q({ m: m })).then(function (d) { if (D.model === m) { V = d; if (vue === 'liste') { dessiner(); } } }).catch(function (e) { if (D.model === m) { V = { erreur: e.message, dossiers: [] }; if (vue === 'liste') { dessiner(); } } });
  }
  // (le clic est parti mais le site n'a pas pu relire OnlyChat : le dire, au lieu de montrer l'ancien état comme si rien ne s'était passé)
  function agir(action, k, val) { return api('agir', { m: D.model, action: action, cle: k, val: val }).then(function (r) { if (r.perdu || r.pas_relu) { mot(r.perdu ? (r.pas_relu ? T.perduPasRelu : T.perdu) : T.pasRelu, true); } return r; }); }
  function sortir(suite) { if (touche) { demander(T.quitter, '', T.oui).then(function () { touche = false; suite(); }); } else { suite(); } }

  // un long texte, coupé autour de ce qui change (`autre` : l'autre version) : un mot changé à la fin d'un message de 400 signes ne se voyait pas
  function court(x, autre) {
    var i = 0;
    x = String(x); autre = String(autre || '');
    if (x.length <= 160) { return x; }
    while (i < x.length && x[i] === autre[i]) { i++; }
    i = !autre || i < 100 ? 0 : Math.min(i - 40, x.length - 150);
    return (i ? '…' : '') + x.slice(i, i + 150) + (i + 150 < x.length ? '…' : '');
  }
  function lignesDiff(l) {
    var nomme = { nom: T.nom, description: T.description, strict: T.strict, heures: T.heures, depensiers: T.qui, message: T.message, avant: T.avant, prix: T.prix, promo: T.promo, prix_promo: T.prixPromo, medias: T.mediasL, rythme: T.rythme, suite: T.suite, attendre: T.attendre, apres: T.apres };
    function val(k, v, autre) { return v === '' || v === null ? T.vide : v === true ? '✓' : v === false ? '✗' : k === 'prix' || k === 'prix_promo' ? sous(v) : k === 'rythme' ? T[v] : k === 'medias' && typeof v === 'number' ? (v === 1 ? '1 ' + T.drUn : dit(T.nMedias, { n: v })) : court(v, autre); }
    // autant de médias des deux côtés ne veut pas dire les mêmes : « 1 média → 1 média » cachait une photo remplacée
    function med(x) {
      var n = val('medias', x.apres);
      if (x.avant === x.apres) { return n + ' : ' + (x.neufs < 0 ? T.mediasFlous : !x.neufs ? T.memesMedias : x.neufs === 1 ? T.autreMedia : dit(T.autresMedias, { n: x.neufs })); }
      return n + (x.avant && x.neufs > 0 && x.neufs !== x.apres - x.avant ? ', ' + dit(T.dontNeufs, { n: x.neufs }) : '');
    }
    // un message d'après, tel que l'IA l'enverra : son texte, son délai, ses médias
    function message(a, autre) { return !a ? '' : (a.texte ? court(a.texte, autre && autre.texte) : T.vide) + ' · ' + dit(T.apresS, { n: a.delai }) + (a.medias ? ' · ' + val('medias', a.medias) : ''); }
    function apres(n) { return n ? dit(T.bleuApres, { a: n }) : T.bleuDebut; }
    function bloc(titre, moins, plus) { return '<div class="df"><b>' + titre + '</b>' + (moins === '' ? '' : '<del>' + h(moins) + '</del>') + (plus === '' ? '' : '<ins>' + h(plus) + '</ins>') + '</div>'; }
    return '<div class="dfs">' + l.map(function (x) {
      var ou = x.ou ? T.etape + ' ' + x.ou : T.leScript;
      if (x.quoi === 'ajoutee' || x.quoi === 'retiree') { return '<div class="df"><b>' + ou + ' · ' + T[x.quoi] + '</b><' + (x.quoi === 'ajoutee' ? 'ins' : 'del') + '>' + h(court(x.avant || x.apres)) + '</' + (x.quoi === 'ajoutee' ? 'ins' : 'del') + '></div>'; }
      if (x.quoi === 'ordre') { return '<div class="df"><b>' + T.ordre + '</b></div>'; }
      if (x.quoi === 'bleue') { return bloc(apres(x.ou) + ' · ' + (!x.avant ? T.bleueAjout : !x.apres ? T.bleueRetrait : T.bleueChange), court(x.avant, x.apres), court(x.apres, x.avant)); }
      if (x.quoi === 'apres') { return bloc(ou + ' · ' + (!x.avant ? T.apresPlus : !x.apres ? T.apresMoins : T.apresL), message(x.avant, x.apres), message(x.apres, x.avant) + (x.medias && x.medias.avant === x.medias.apres ? ' (' + med(x.medias) + ')' : '')); }
      if (x.quoi === 'apres_ordre') { return '<div class="df"><b>' + ou + ' · ' + T.apresOrdre + '</b></div>'; }
      if (x.quoi === 'bleue_place') { return '<div class="df"><b>' + T.bleuePlace + '</b><p>' + h(court(x.texte)) + '</p><del>' + apres(x.avant) + '</del><ins>' + apres(x.apres) + '</ins></div>'; }
      return bloc(ou + ' · ' + nomme[x.quoi], val(x.quoi, x.avant, x.apres), x.quoi === 'medias' && x.neufs !== undefined ? med(x) : val(x.quoi, x.apres, x.avant));
    }).join('') + '</div>';
  }
  // des médias manquent sur OnlyChat, rien n'est parti : la raison, à l'essai comme à l'envoi (qui revenait sans un mot)
  function manque(r) {
    // le pourquoi de chaque dossier : pas le même nombre des deux côtés, déposés à la même seconde…
    // importer le dossier n'aide que s'il n'est pas encore sur OnlyChat : le serveur le dit
    var imp = r.dossier && r.importer !== false;
    demander(T.ceQuiPart, dit(T.manquent, { n: r.manquent }) + ' ' + ((r.pourquoi || []).length ? r.pourquoi.join(' · ') : r.dossier ? T.manquentDossier : ''), imp ? T.importer : T.fermer).then(function () { if (imp) { api('importer', { m: D.model, dossier: r.dossier }).then(function () { mot(T.importe); }).catch(faux); } });
  }
  function envoyer() {
    return garder().then(function () { return api('envoyer', { m: D.model, cle: E.cle, v: E.v, essai: true }); }).then(function (r) {
      if (r.souci) { fenetre('<h2>' + T.ceQuiPart + '</h2><ul>' + r.souci.map(function (x) { return '<li>' + h(x) + '</li>'; }).join('') + '</ul><div class="fp"><button class="bt" data-ferme>' + T.fermer + '</button></div>'); return; }
      if (r.conflit) { return etat().then(function () { ouvrir(E.cle); choix(); }); }
      if (r.manquent) { manque(r); return; }
      // rien de neuf pour OnlyChat : les messages des chatteurs, eux, vont sur MyPuls
      if (!r.changes.length) { return versMp(E) ? porter(T.memeChoseMp, T.memeChose) : (mot(T.memeChose), etat()); }
      var f = fenetre('<h2>' + T.ceQuiPart + '</h2>' + (r.nouveau ? '<p>' + T.nouveauInactif + '</p>' : r.actif ? '<p class="att">' + T.actifAttention + '</p>' : '') + lignesDiff(r.changes) + '<div class="fp"><button class="bt" data-ferme>' + T.annuler + '</button><button class="bt p" data-ok>' + T.envoyerOui + '</button></div>', true);
      f.querySelector('[data-ok]').onclick = function () {
        f.close();
        seul(function () {
          return api('envoyer', { m: D.model, cle: E.cle, v: E.v, essai: false }).then(function (x) {
            if (x.manquent) { manque(x); }
            if (x.conflit || x.souci || x.manquent) { return etat(); }
            mot(T.envoye);
            return etat().then(function () {
              if (!E || !versMp(E)) { return; }
              // allumé sur MyPuls : rien n'y part sans avoir montré ce qui change
              if (allumeMp(E) || (E.porte && E.porte.confirmer)) { return porter(); }
              if (mpPart(E.porte)) { mot(T.envoyePartout); }
            });
          }, function (e) { faux(e); return etat(); });
        });
      };
    });
  }
  /* La copie MyPuls, demandée à la main. Éteinte là-bas, elle part sans autre
     question ; allumée, ou si l'envoi en retirait une étape que le site n'a
     jamais eue (`confirmer` : « Réessayer » recevait le même refus sans fin), la
     fenêtre montre d'abord ce qui change, et ne vaut que pour cette version
     (`v`). Fermée sans envoyer, la version montrée n'est plus demandée.
     `dit1`, `dit0` : quoi dire si elle part, ou s'il n'y a rien à envoyer. */
  function porter(dit1, dit0) {
    return garder().then(function () { return agir('porter', E.cle, { essai: true }); }).then(function (r) {
      if (r.porte.etat === 'pareil') { mot(dit0 || T.mpDeja); return etat(); }
      if (r.porte.etat === 'conflit' || r.porte.etat === 'absent') { return etat().then(function () { mot(T['po_' + r.porte.etat], true); if (E && E.choix_mp) { choixMp(); } }); }
      var k = E.cle;
      function parti(x) { if (mpPart(x.porte)) { mot(dit1 || T.mpParti); } else { mot(T['po_' + x.porte.etat], true); } return etat(); }
      function montrer(r) {
        var oui = false, on = allumeMp({ mp: E.mp, porte: r.porte });
        var f = fenetre('<h2>' + T.mpCeQuiPart + '</h2>' + (on ? '<p class="att">' + T.mpActif + '</p>' : '') + (r.confirmer ? '<p class="att">' + T.mpJamais + '</p>' : '') + lignesDiff(r.changes) + '<div class="fp"><button class="bt" data-ferme>' + T.annuler + '</button><button class="bt p" data-ok>' + T.mpEnvoyer + '</button></div>', true);
        // Annuler, Échap ou un clic à côté : la demande restait en attente, et partait toute seule quand le script s'éteignait là-bas
        f.onclose = function () { if (!oui) { seul(function () { return agir('porter', k, { annule: true, v: r.v }).then(function () { return etat(); }); }); } };
        f.querySelector('[data-ok]').onclick = function () {
          oui = true; f.close();
          seul(function () { return agir('porter', k, { confirme: true, v: r.v }).then(parti, function (e) { faux(e); return etat(); }); });
        };
      }
      if ((r.confirmer || allumeMp({ mp: E.mp, porte: r.porte })) && r.changes.length) { return montrer(r); }
      // (le site n'apprend parfois qu'en envoyant qu'il faut confirmer)
      return agir('porter', k, { v: r.v }).then(function (x) { return x.confirmer && x.porte.confirmer && x.changes.length ? montrer(x) : parti(x); });
    });
  }
  function choix() {
    var f = fenetre('<h2>' + T.choixTitre + '</h2><p>' + T.choixTexte + '</p><p class="leg"><del>' + T.ici + '</del> <ins>' + T.labas + '</ins></p>' + ((E.pourquoi || []).length ? '<p class="mal">' + T.choixPourquoi + ' ' + E.pourquoi.map(h).join(' · ') + '</p>' : '') + lignesDiff(E.choix || []) + '<div class="fp"><button class="bt" data-ferme>' + T.annuler + '</button><button class="bt" data-g="site">' + T.gardeSite + '</button><button class="bt p" data-g="onlychat">' + T.gardeOC + '</button></div>', true);
    f.addEventListener('click', function (e) {
      var b = e.target.closest('[data-g]');
      if (b) { f.close(); seul(function () { return agir('garder', E.cle, b.dataset.g).then(function () { touche = false; return etat(); }); }); }
    });
  }

  function choixMp() {
    var f = fenetre('<h2>' + T.choixMpTitre + '</h2><p>' + T.choixMpTexte + '</p><p class="leg"><del>' + T.ici + '</del> <ins>' + T.mypuls + '</ins></p>' + lignesDiff(E.choix_mp || []) + '<div class="fp"><button class="bt" data-ferme>' + T.annuler + '</button><button class="bt" data-g="site">' + T.gardeSite + '</button><button class="bt p" data-g="mypuls">' + T.gardeMP + '</button></div>', true);
    f.addEventListener('click', function (e) {
      var b = e.target.closest('[data-g]');
      // (il s'ouvre maintenant pendant qu'on écrit : ce qui est tapé s'enregistre d'abord, sinon il partait sans un mot)
      if (b) { f.close(); seul(function () { return garder().then(function () { return agir('garder_mp', E.cle, b.dataset.g); }).then(function () { touche = false; return etat(); }); }); }
    });
  }

  var A = {
    periode: function (b) { choisirTaux(b.dataset.k); },
    model: function (b) { sortir(function () { try { localStorage.setItem('sco-model', b.dataset.k); } catch (e) {} E = null; V = null; var med = vue === 'medias', dr = vue === 'drive'; vue = med || dr ? vue : 'liste'; seul(function () { return etat(b.dataset.k).then(function () { chercherVault(); if (dr && !plat().drive) { vue = 'liste'; dr = false; dessiner(); } if (med) { ouvrirBiblio(); dessiner(); } if (dr) { chargerDr(); dessiner(); } }); }); }); },
    vue: function (b) { vue = b.dataset.k; if (vue === 'medias') { ouvrirBiblio(); } if (vue === 'drive') { chargerDr(); } dessiner(); },
    nsfw: function () { clair = !clair; try { localStorage.setItem('sco-nsfw', clair ? '1' : ''); } catch (e) {} dessiner(); },
    relire: function () { seul(function () { return agir('synchroniser').then(function () { return etat(); }); }); },
    // une seule page pour les clés : Settings › Intégrations
    cle: function () { sortir(function () { showTab('settings', 'sonlychat', T.cles, ''); }); },
    pli: function (b) { ouverts[b.dataset.k] = ouverts[b.dataset.k] === false; dessiner(); },
    autres: function () { tousDossiers = !tousDossiers; dessiner(); },
    caches: function () { caches = !caches; dessiner(); },
    sens: function () { sens = -sens; try { localStorage.setItem('sco-sens', String(sens)); } catch (e) {} dessiner(); },
    ouvrir: function (b) { ouvrir(b.dataset.k); },
    lire: function (b) { ouvrir(b.dataset.k, 'lecture'); },
    // un script sans ONLYCHAT qu'on vient de quitter : sa rangée est dépliée, sinon il semble perdu
    retour: function () { sortir(function () { if (E && !horsOC() && !/only\s*chat(?![a-zà-öø-ÿ])/i.test(E.nom)) { caches = true; } E = null; vue = 'liste'; dessiner(); etat().catch(faux); }); },
    tout: function () {
      // ceux que MyPuls sert, du drapeau choisi : sous 🇺🇸, les créatrices US
      var l = montrees().filter(function (m) { return m.plateforme === 'mym' || m.onlychat === false; });
      demander(T.tout, dit(T.toutTexte, { n: l.map(function (m) { return m.nom; }).join(', ') }), T.toutOui).then(function () { seul(function () {
        var t = { scripts: 0, messages: 0, dossiers: 0, vides: 0, doubles: 0, deja: 0 }, rates = [], suite = Promise.resolve();
        l.forEach(function (m, i) { suite = suite.then(function () {
          var tic = setInterval(function () { mot(dit(T.toutCours, { m: m.nom, i: i + 1, n: l.length })); }, 2500);
          mot(dit(T.toutCours, { m: m.nom, i: i + 1, n: l.length }));
          return api('importer-tout', { m: m.cle }).then(function (r) { Object.keys(t).forEach(function (k) { t[k] += r[k] || 0; }); }, function (e) { rates.push(m.nom + ' : ' + e.message); }).then(function () { clearInterval(tic); });
        }); });
        return suite.then(function () { V = null; return etat(); }).then(function () {
          chercherVault(); root.querySelector('.sco-mot').className = 'sco-mot';
          fenetre('<h2>' + T.toutFini + '</h2><ul class="bil">' + [[t.scripts, T.toutScripts], [t.dossiers, T.toutDossiers], [t.messages, T.toutMessages], [t.deja, T.toutDeja], [t.doubles, T.toutDoubles], [t.vides, T.toutVides]].filter(function (x) { return x[0]; }).map(function (x) { return '<li><b>' + x[0] + '</b> ' + x[1] + '</li>'; }).join('') + rates.map(function (x) { return '<li class="mal">' + h(x) + '</li>'; }).join('') + '</ul><div class="fp"><button class="bt p" data-ferme>' + T.fermer + '</button></div>');
        });
      }); });
    },
    nouveau: function () { demander(T.nouveau, horsOC() ? '' : T.nouveauAide, T.creer, '').then(function (n) { if (SEULS && !horsOC() && !marque(n)) { n = n.trim().slice(0, 185) + ' · ONLYCHAT'; } seul(function () { return api('ajouter', { m: D.model, nom: n }).then(function (r) { return etat().then(function () { ouvrir(r.cle); }); }); }); }); },
    'du-vault': function (b) { seul(function () { return api('ajouter', { m: D.model, vault: b.dataset.k }).then(function (r) { return etat().then(function () { ouvrir(r.cle); }); }); }); },
    actif: function (b) { var s = trouver(b.dataset.k), v = !s.actif; demander(v ? T.allumer : T.eteindre, (v ? T.allumerTexte : T.eteindreTexte) + ' « ' + s.nom + ' »').then(function () { seul(function () { return agir('actif', s.cle, v).then(function () { return etat(); }); }); }); },
    premier: function (b) { var s = trouver(b.dataset.k); demander(T.premier, s.nom).then(function () { seul(function () { return agir('premier', s.cle, !s.premier).then(function () { return etat(); }); }); }); },
    // la copie d'un script au titre ONLYCHAT se fait ici : dupliquée sur OnlyChat, elle
    // reviendrait sans la marque et sortirait de la liste
    copier: function (b) { var s = trouver(b.dataset.k); seul(function () { return agir(s.oc_id && s.etat === 'pareil' && D.cle && plat().relie && !s.marque ? 'dupliquer' : 'copier', s.cle).then(function () { return etat(); }); }); },
    effacer: function (b) { var s = trouver(b.dataset.k); if (s.oc_id && s.etat !== 'absent') { mot(T.effacerOC, true); return; } if (s.mp && s.mp.suivi) { mot(T.effacerMP, true); return; } demander(T.effacerTitre, s.nom + '. ' + T.effacerTexte, T.effacer).then(function () { seul(function () { return agir('corbeille', s.cle).then(function () { return etat(); }); }); }); },
    ranger: function (b) {
      var s = trouver(b.dataset.k), f = fenetre('<h2>' + T.ranger + '</h2><p>' + h(s.nom) + '</p><select class="ch"><option value="">' + T.sansDossier + '</option>' + D.dossiers.map(function (d) { return '<option value="' + h(d.id) + '"' + (d.id === s.dossier ? ' selected' : '') + '>' + h(d.nom) + '</option>'; }).join('') + '</select><div class="fp"><button class="bt" data-ferme>' + T.annuler + '</button><button class="bt p" data-ok>' + T.garder + '</button></div>');
      f.querySelector('[data-ok]').onclick = function () { var v = f.querySelector('select').value; f.close(); seul(function () { return agir('dossier', s.cle, v).then(function () { return etat(); }); }); };
    },
    'dossier-creer': function () { demander(T.nouveauDossier, '', T.creer, '').then(function (n) { seul(function () { return agir('dossier_creer', '', n).then(function () { return etat(); }); }); }); },
    'dossier-nom': function (b) { var d = D.dossiers.filter(function (x) { return x.id === b.dataset.k; })[0]; demander(T.renommer, '', T.garder, d.nom).then(function (n) { seul(function () { return agir('dossier_renommer', d.id, n).then(function () { return etat(); }); }); }); },
    'dossier-actif': function (b) { var d = D.dossiers.filter(function (x) { return x.id === b.dataset.k; })[0]; var n = dosCaches(d.id); demander(d.actif ? T.eteindre : T.allumer, T.dossierToggle + ' « ' + d.nom + ' ». ' + (n ? dit(n > 1 ? T.dosCaches : T.dosCache1, { n: n }) + ' ' : '') + (d.actif ? T.eteindreTexte : T.allumerTexte)).then(function () { seul(function () { return agir('dossier_actif', d.id, !d.actif).then(function () { return etat(); }); }); }); },
    bascule: function (b) { poser(b.dataset.c, !lire(b.dataset.c)); change(); dessiner(); },
    etape: function () { E.etapes.push({ cle: '', id: '', message: '', avant: '', prix: 0, promo: false, prix_promo: 0, medias: [], rythme: 'normal', suite: false, attendre: true, nego: [], chauffe: [], entre: [], apres: [] }); change(); dessiner(); var l = root.querySelectorAll('.st'); l[l.length - 1].querySelector('textarea').focus(); },
    'ote-etape': function (b) { var e = E.etapes[b.dataset.i], faire = function () { E.etapes.splice(b.dataset.i, 1); change(); dessiner(); }; if (e.message || e.medias.length || e.apres.length || e.nego.length || e.chauffe.length || e.entre.length) { demander(T.enlever, T.etape + ' ' + (Number(b.dataset.i) + 1), T.enlever).then(faire); } else { faire(); } },
    bouge: function (b) { deplacer('etapes', Number(b.dataset.i), Number(b.dataset.i) + Number(b.dataset.k)); },
    apres: function (b) { E.etapes[b.dataset.i].apres.push(nouvelApres()); change(); dessiner(); },
    bleu: function (b) {
      var c = b.dataset.c, l = lire(c), am = /\.apres$/.test(c);
      l.push(am ? nouvelApres() : ''); change(); dessiner();
      var n = root.querySelector('.ent [data-p="' + c + '.' + (l.length - 1) + (am ? '.texte' : '') + '"]'); if (n) { n.focus(); }     // (dans le cadre bleu : la carte a le même champ)
    },
    ote: function (b) { lire(b.dataset.c).splice(b.dataset.i, 1); change(); dessiner(); },
    choisir: function (b) { choisir(b.dataset.c); },
    grand: function (b) { grand(b.dataset.s, b.dataset.k); },
    garder: function () { seul(function () { return garder().then(function () { mot(T.enregistre); return etat(); }); }); },
    envoyer: function () { seul(envoyer); },
    choix: choix,
    'choix-mp': choixMp,
    porter: function () { seul(function () { return porter(); }); },
    // la copie automatique sur MyPuls, model par model : d'abord ce qui partira
    'mp-creer': function () {
      var oui = !D.mypuls.creer, l = D.scripts.filter(function (s) { return s.marque && s.oc_id && s.etat === 'pareil' && s.porte && !s.porte.brouillon && ['sans_copie', 'a_porter'].indexOf(s.porte.etat) >= 0; });
      // créer un script et changer celui qui est déjà là-bas, ce n'est pas la même chose : deux lignes
      function noms(l, phrase) { return l.length ? '\n' + dit(phrase, { n: l.length, l: enOrdre(l).map(function (s) { return s.nom; }).join(', ') }) : ''; }
      demander(oui ? T.mpCreerOui : T.mpCreerNon, !oui ? T.mpCreerNonTexte : T.mpCreerAide + (l.length ? noms(l.filter(function (s) { return !s.mp; }), T.mpCrees) + noms(l.filter(function (s) { return s.mp; }), T.mpMaj) + '\n' + T.mpIncomplet : '\n' + T.mpVa), oui ? T.activer : T.couper).then(function () {
        seul(function () { return agir('reglage_mypuls', '', oui).then(function () { return etat(); }); });
      });
    },
    prive: function () { seul(function () { return garder().then(function () { return agir('prive', E.cle, !E.prive); }).then(function () { return etat(); }); }); },
    modele: function () { seul(function () { return garder().then(function () { return agir('copier', E.cle); }).then(function (r) { return agir('prive', r.cle, true); }).then(function () { mot(T.enregistre); return etat(); }); }); },
    decrire: function () { seul(function () {
      var cle = E.cle, avant = Infinity;
      mot(T.decritMyPuls);
      function encore() {
        return agir('decrire', cle, avant === 0).then(function (r) {
          if (!E || E.cle !== cle) { return; }
          if (r.reste) { mot(dit(T.decritReste, { n: r.reste })); avant = r.reste < avant ? r.reste : 0; return encore(); }
          E.description = r.description; change(); dessiner();
          mot((r.par === 'onlychat' ? T.decritOC : T.decritMP) + (r.sans ? ' ' + dit(T.decritSans, { n: r.sans }) : '') + (r.raison ? ' ' + r.raison : ''), r.sans || r.raison);
        });
      }
      return garder().then(encore);
    }); },
    plus: function () { charger(B, true).then(redis); dessiner(); },
    importer: function (b) { demander(T.importer, '', T.importer).then(function () { seul(function () { return api('importer', { m: D.model, dossier: b.dataset.k }).then(function () { mot(T.importe); }); }); }); },
    'tout-revoir': function () { filtre = ''; dessiner(); },
    'dr-relire': function () { chargerDr(true); dessiner(); },
    'dr-tous': function () { G.tous = !G.tous; dessiner(); },
    'dr-ouvrir': function (b) { G.ouvert = b.dataset.k; viser(G); dessiner(); root.scrollIntoView({ block: 'start' }); },
    'dr-ferme': function () { G.ouvert = ''; dessiner(); },
    'dr-coche': function (b) { var i = G.liste.indexOf(b.dataset.k); if (i < 0) { G.liste.push(b.dataset.k); } else { G.liste.splice(i, 1); } retenirDr(); dessiner(); if (i < 0) { auBout(); } },
    'dr-vider': function () { G.liste = []; retenirDr(); viser(G); dessiner(); },
    'dr-tout': function (b) {
      var g = groupeDr(), l = b.dataset.k === '' ? mediasDr(g) : g.parts[b.dataset.k].medias, ids = l.map(function (m) { return m.id; }), plein = ids.every(function (i) { return G.liste.indexOf(i) >= 0; });
      G.liste = plein ? G.liste.filter(function (i) { return ids.indexOf(i) < 0; }) : G.liste.concat(ids.filter(function (i) { return G.liste.indexOf(i) < 0; }));
      retenirDr(); dessiner(); if (!plein) { auBout(); }
    },
    'dr-envoyer': function () {
      var g = G, l = pris().map(function (m) { return m.id; });
      seul(function () {
        return api('drive/envoyer', { m: g.model, medias: l, dossier: g.vers, nouveau: g.vers ? '' : g.neuf, script: g.script }).then(function (d) {
          if (!g.vault.some(function (x) { return x.id === d.dossier.id; })) { g.vault.unshift(d.dossier); }
          g.vers = d.dossier.id; g.liste = []; retenirDr(); g.stop = ''; g.vu = '';
          mot(T.drLance);
          return suivreDr(g).then(function () { redisDr(g); window.scrollTo(0, 0); });
        });
      });
    },
    'dr-agir': function (b) {
      var g = G, a = b.dataset.k, id = g.env.envoi.id;
      if (a === 'arreter') { g.stop = id; }
      api('drive/agir', { m: g.model, envoi: id, action: a }).then(function () { return suivreDr(g); }, function (e) { g.stop = ''; faux(e); });
      root.querySelector('[data-env]').innerHTML = envoiDr();
    },
    'dr-vu': function () { G.vu = G.env.envoi.id; dessiner(); },
    'dr-script': function () {
      var k = G.env.rempli.cle;
      if (k) { V = null; seul(function () { return etat().then(function () { ouvrir(k); chercherVault(); }); }); return; }
      var d = G.env.envoi.dossier, s = D.scripts.filter(function (x) { return x.vault === d.id || norme(x.nom) === norme(d.nom); })[0];
      if (s) { ouvrir(s.cle); return; }
      seul(function () { return api('ajouter', { m: D.model, vault: d.id, nom: d.nom }).then(function (r) { V = null; return etat().then(function () { ouvrir(r.cle); chercherVault(); }); }); });
    },
    'copie-texte': function (b) { navigator.clipboard.writeText(b.textContent).then(function () { mot(T.copie); }, function () {}); }
  };
  function rangerDans(k, id) {
    var s = trouver(k), d = D.dossiers.filter(function (x) { return x.id === id; })[0];
    demander(T.ranger, s.nom + ' → ' + (d ? d.nom : T.sansDossier)).then(function () { seul(function () { return agir('dossier', s.cle, id).then(function () { return etat(); }); }); });
  }
  function passer(z, de, z2, vers) {
    var a = lire(z), b = lire(z2), m = a[de];
    if (!b.some(function (x) { return x.src === m.src && x.id === m.id; })) { b.splice(vers === undefined ? b.length : Number(vers), 0, m); }
    a.splice(de, 1); change(); dessiner();
  }
  function auBout() { var x = root.querySelector('.drl'); if (x) { x.scrollLeft = x.scrollWidth; } }
  function deplacer(z, de, vers) {
    var l = z === 'dr' ? G.liste : lire(z);
    if (de === vers || vers < 0 || vers >= l.length) { return; }
    l.splice(vers, 0, l.splice(de, 1)[0]); if (z === 'dr') { retenirDr(); } else { change(); } dessiner();
  }

  root.addEventListener('click', function (e) {
    var b = e.target.closest('[data-a]'), s = e.target.closest('.sco-c [data-src]');
    if (b && A[b.dataset.a] && !b.disabled) { A[b.dataset.a](b); }
    else if (s && s.dataset.src !== B.src) { B.src = s.dataset.src; B.dossiers = null; B.dossier = ''; charger(B).then(redis); dessiner(); }
  });
  root.addEventListener('input', function (e) {
    var t = e.target;
    if (t.matches('[data-filtre]')) { filtre = t.value; filtrer(); }
    if (t.matches('[data-dr-neuf]')) { G.neuf = t.value; retenirDr(); }
    if (!t.dataset.p || !E) { return; }
    // un nombre reste tel que tapé (« 9, » en train de devenir « 9,5 ») :
    // propre() le convertit à l'enregistrement
    poser(t.dataset.p, 'bool' in t.dataset ? !!t.value : t.type === 'range' ? Number(t.value) : t.value);
    // un après-média se tape dans la carte de l'étape ou dans sa case : l'autre champ suit, sans redessiner la page (le curseur reste)
    if (/\.apres\.\d+\.texte$/.test(t.dataset.p)) { root.querySelectorAll('[data-p="' + t.dataset.p + '"]').forEach(function (x) { if (x !== t) { x.value = t.value; } }); }
    if (t.dataset.p === 'heures') { root.querySelector('[data-h]').textContent = heures(t.value); }
    // gratuite ou payante : sa case « Négociation » suit, sans redessiner la page (le curseur est dans le prix)
    var k = /^etapes\.(\d+)\.prix$/.exec(t.dataset.p), c = k && root.querySelector('[data-ent="' + k[1] + '"]');
    if (c) { c.innerHTML = entre(E.etapes[k[1]], Number(k[1]), E.etapes.length); }
    change();
  });
  root.addEventListener('change', function (e) {
    var t = e.target;
    if (t.closest('dialog')) { return; }
    if (t.matches('[data-dossier]')) { B.dossier = t.value; charger(B).then(redis); dessiner(); }
    else if (t.matches('[data-dr-vers]')) { G.vers = t.value; retenirDr(); dessiner(); }
    else if (t.matches('[data-dr-script]')) { G.script = t.checked; }
    else if (t.matches('[data-sans]')) { B.sans = t.checked; dessiner(); }
    else if (t.matches('[data-desc]')) { garderDesc(t.dataset.s, t.dataset.k, t.value); }
  });
  function filtrer() { var f = norme(filtre), l = root.querySelectorAll('[data-n]'), vus = 0, r = root.querySelector('[data-rien]');
    l.forEach(function (x) { x.hidden = !!f && x.dataset.n.indexOf(f) < 0; vus += x.hidden ? 0 : 1; });
    // tout caché par la recherche : dit, avec de quoi l'effacer (31/12/2026 : Chrome y avait écrit son identifiant, la liste paraissait vide)
    if (r) { r.hidden = !f || !l.length || vus > 0; r.firstChild.textContent = dit(T.rienTrouve, { t: filtre.trim() }); }
    // un script rangé derrière « Les voir » ne disparaît pas de la recherche en silence
    var c = root.querySelector('[data-trouves]'), n = f && !caches ? D.scripts.filter(function (s) { return !s.marque && norme(s.nom).indexOf(f) >= 0; }).length : 0;
    if (c) { c.textContent = n ? ' · ' + dit(T.trouves, { n: n }) : ''; } }

  /* glisser : étapes, médias, messages d'après, chacun dans sa rangée */
  var gl = null;
  root.addEventListener('mousedown', function (e) { var p = e.target.closest('[data-prise]'); if (p) { p.closest('[data-z]').draggable = true; } });
  root.addEventListener('mouseup', function () { root.querySelectorAll('.st[draggable],.pm[draggable]').forEach(function (x) { x.removeAttribute('draggable'); }); });
  root.addEventListener('dragstart', function (e) { var x = e.target.closest && e.target.closest('[draggable=true][data-z],[data-range]'); if (!x) { return; } gl = { r: x.dataset.range, z: x.dataset.z, i: Number(x.dataset.i), x: x }; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', ''); x.classList.add('gl'); });
  // un script se pose sur un dossier ; le reste, à une place de sa rangée
  function cible(e) { if (gl && gl.r) { var c = e.target.closest && e.target.closest('[data-dos]'); return c && !c.contains(gl.x) ? c : null; }
    // un média passe aussi dans une autre étape, sur une photo ou dans le vide
    if (gl && /medias$/.test(gl.z)) { var y = e.target.closest && (e.target.closest('.md[data-z$="medias"]') || e.target.closest('[data-meds]')); return y && y !== gl.x && y.dataset.meds !== gl.z ? y : null; }
    var x = gl && e.target.closest && e.target.closest('[data-z="' + gl.z + '"]'); return x && x !== gl.x ? x : null; }
  root.addEventListener('dragover', function (e) { var x = cible(e); root.querySelectorAll('.ici').forEach(function (y) { if (y !== x) { y.classList.remove('ici'); } }); if (x) { e.preventDefault(); x.classList.add('ici'); } });
  root.addEventListener('drop', function (e) { var x = cible(e); if (x) { e.preventDefault(); var g = gl; gl = null; if (g.r) { rangerDans(g.r, x.dataset.dos); } else if ((x.dataset.z || x.dataset.meds) !== g.z) { passer(g.z, g.i, x.dataset.z || x.dataset.meds, x.dataset.i); } else { deplacer(g.z, g.i, Number(x.dataset.i)); } } });
  root.addEventListener('dragend', function () { gl = null; root.querySelectorAll('.gl,.ici').forEach(function (x) { x.classList.remove('gl', 'ici'); }); root.querySelectorAll('.st[draggable],.pm[draggable]').forEach(function (x) { x.removeAttribute('draggable'); }); });
  window.addEventListener('beforeunload', function (e) { if (touche && document.contains(root)) { e.preventDefault(); e.returnValue = ''; } });

  var dessin = dessiner;
  dessiner = function () {
    // Au retour de l'éditeur, reprendre même si la dernière réponse disait
    // « en cours » et que son minuteur s'est arrêté entre-temps.
    if (lectureTaux && (vue !== 'liste' || lectureTaux.model !== D.model || !plat().relie || !D.cle)) {
      clearTimeout(lectureTaux.timer); lectureTaux = null;
    }
    var b = root.querySelector('.drl'), x = b ? b.scrollLeft : 0;
    dessin();
    b = root.querySelector('.drl'); if (b) { b.scrollLeft = x; }
    if (filtre && vue === 'liste') { filtrer(); }
  };
  etat().then(chercherVault).then(suivreMarche).catch(function (e) { root.innerHTML = '<div class="info mal">' + h(e.message) + '</div>'; });
  window.__scoMarche = function () { if (D && document.contains(root)) { dessiner(); suivreMarche(); } };
  if (!window.__scoMarcheEcoute) {
    window.__scoMarcheEcoute = 1;
    // marketSet() a déjà écrit le choix quand le clic arrive au document
    document.addEventListener('click', function (e) {
      if (e.target.closest && e.target.closest('#market-floating [data-mkopt]') && window.__scoMarche) { window.__scoMarche(); }
    });
  }
})();
