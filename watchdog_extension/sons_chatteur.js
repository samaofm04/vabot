// YouL4b Assistant — les sons de l'extension du chatteur : DEUX PAR FAMILLE D'ALERTE.
//
// Demande du proprietaire (18/12) : le chatteur doit reconnaitre l'alerte a l'oreille. Trois familles, et pour
// chacune deux sons, un moins pousse (« leger ») et un plus pousse (« pousse ») :
//   limite   leger : une de SES conversations vient de passer la limite, ou il n'ecrit plus ;
//            pousse : le rappel cinq minutes apres, ou il ne repond plus du tout ;
//   rythme   leger : la premiere alerte de rythme de son shift ; pousse : les suivantes ;
//   relais   leger : un collegue a repondu a son fan avant la limite ;
//            pousse : apres la limite, ou son assignation a ete reprise.
// Les autres notifications (nouveau fan a prendre, rappel de shift...) gardent le son de l'ordinateur.
//
// Rien ne se regle dans l'extension : c'est le proprietaire qui choisit, ici. « banque » liste les sons qu'il a
// fournis ; chaque case en designe un par son nom : pour changer, remplacer le nom. volume : 1 = tel quel,
// 2 = deux fois plus fort (un limiteur evite la saturation). fois : combien de fois de suite.
globalThis.SONS_CHATTEUR = {
  banque: {
    'continue-comme-sa': 'sons/chatteur-continue-comme-sa.ogg',   // « continue comme sa »
    'il-ne-te-reste-plus-beaucoup-de-temps': 'sons/chatteur-il-ne-te-reste-plus-beaucoup-de-temps.ogg',   // « Il ne te reste plus beaucoup de temps »
    'regarde-se-que-tu-fais': 'sons/chatteur-regarde-se-que-tu-fais.ogg',   // « Regarde se que tu fais »
    'se-nais-vraiment-pas-bon': 'sons/chatteur-se-nais-vraiment-pas-bon.ogg',   // « Se nais vraiment pas bon »
    'tu-peu-faire-mieux': 'sons/chatteur-tu-peu-faire-mieux.ogg',   // « Tu peu faire mieux »
    'va-repondre': 'sons/chatteur-va-repondre.ogg',   // « Va Repondre »
  },
  limite: { leger: { son: 'il-ne-te-reste-plus-beaucoup-de-temps', volume: 1.5, fois: 1 }, pousse: { son: 'se-nais-vraiment-pas-bon', volume: 1.5, fois: 1 } },
  rythme: { leger: { son: 'va-repondre', volume: 1.5, fois: 1 }, pousse: { son: 'regarde-se-que-tu-fais', volume: 1.5, fois: 1 } },
  relais: { leger: { son: 'continue-comme-sa', volume: 1.5, fois: 1 }, pousse: { son: 'tu-peu-faire-mieux', volume: 1.5, fois: 1 } },
};
