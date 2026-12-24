# Relances → MyPuls

Un bouton sur la page « Mass DM » de MyPuls programme les relances validées
dans youl4b.com → Push Planning (MYM seulement).

Installer : `chrome://extensions` → Mode développeur → « Charger l'extension
non empaquetée » → ce dossier. Être connecté à youl4b.com et à MyPuls dans le
même Chrome.

- `page.js` lit dans la page les réglages « Mass DM » (groupes, adresses).
- `bouton.js` montre, demande confirmation, puis programme un par un.
- `fond.js` parle à `/push-planning/extension/<quoi>`
  (`relances_semaine.prendre` / `resultat`) : un message réservé ne peut pas
  être programmé deux fois.
