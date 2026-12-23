# Posts MYM → youl4b

Un bouton sur mym.fans prend les textes des posts à plus de 30 likes du fil et
les met à valider sur youl4b.com/posts-feed.

Installer : `chrome://extensions` → Mode développeur → « Charger l'extension
non empaquetée » → ce dossier. Être connecté à youl4b.com dans le même Chrome.

- `lecture.js` lit un post (compte, likes, texte sans hashtags).
- `bouton.js` descend dans le fil (60 posts gardés ou 90 s au plus).
- `fond.js` envoie à `/posts-feed/api/mym`. Le tri se fait sur le site
  (`relances_site.recevoir_mym`), qui écarte aussi les comptes de l'agence.
