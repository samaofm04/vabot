// YouL4b Assistant — le battement du tableau du manager.
// Un navigateur ralentit les minuteries d'un onglet laisse en arriere-plan (jusqu'a une par minute) : le tableau
// relevait alors trop rarement pour sonner a temps. Une minuterie tenue ici, hors de la page, garde son rythme.
setInterval(() => postMessage(0), 15000);
