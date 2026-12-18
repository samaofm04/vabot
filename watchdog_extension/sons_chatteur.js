// YouL4b Assistant — les sons de l'extension du chatteur : UN PAR FAMILLE D'ALERTE.
//
// Demande du proprietaire (18/12) : le chatteur doit reconnaitre l'alerte a l'oreille. Trois familles :
//   limite   une de SES conversations a passe la limite, ou il ne repond plus ;
//   rythme   son temps de reponse se degrade ;
//   relais   un collegue a repondu a sa place, ou a repris son assignation.
// Les autres notifications (nouveau fan a prendre, rappel de shift...) gardent le son de l'ordinateur.
//
// Rien ne se regle dans l'extension : c'est le proprietaire qui choisit, ici. Pour changer un son, deposer le
// fichier (.wav, .ogg ou .mp3) dans sons/ et changer « fichier ». volume : 1 = tel quel, 2 = deux fois plus fort
// (un limiteur evite la saturation). fois : combien de fois de suite.
//
// EN ATTENTE : les trois sons definitifs seront fournis par le proprietaire. Ceux-ci, pris dans la banque du
// tableau des managers, tiennent la place jusque-la.
globalThis.SONS_CHATTEUR = {
  limite: { fichier: 'sons/alarmed.ogg', volume: 1.5, fois: 1 },
  rythme: { fichier: 'sons/notification-alert-clear.wav', volume: 1.5, fois: 2 },
  relais: { fichier: 'sons/tone-ding-mid.wav', volume: 1.5, fois: 1 },
};
