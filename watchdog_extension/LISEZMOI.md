# YouL4b Assistant — l'extension du chatteur et du manager

L'assistant que le chatteur active pendant qu'il chatte. Il lui montre les conversations qui
attendent, depuis combien de temps, son temps de réponse sur la dernière demi-heure, et le
prévient quand une attente dépasse la limite de l'agence. Le manager y trouve un tableau en
direct : qui chatte, qui a reçu quelle alerte, puis le bilan de chaque shift.

**Elle ne lit rien dans MyPuls et n'y fait rien.** Pas de page lue, pas de cookie, pas de
clic : tout ce qu'elle affiche vient du serveur de l'agence, qui l'obtient par l'API de MyPuls.
Sur MyPuls, elle se contente de dessiner une bulle par-dessus la page.

## Installer (Chrome, Edge, Brave ; pas sur téléphone)

1. Télécharger `youl4b-assistant.zip` depuis la page Watchdog du site, puis le décompresser.
2. Ouvrir `chrome://extensions`, activer « Mode développeur » en haut à droite.
3. « Charger l'extension non empaquetée » → choisir le dossier `youl4b-assistant`.
4. Cliquer sur l'icône de l'assistant et saisir le code remis par le manager.

Le code sert une seule fois et expire au bout de 48 heures. Pour changer d'ordinateur,
demander un nouveau code.

## Utiliser

- **Chatteur** : « Commencer mon shift » en arrivant, « Terminer mon shift » en partant.
  La bulle sur le bord droit de MyPuls montre le chrono de la plus ancienne attente ; elle
  se déplace en la faisant glisser, et s'ouvre d'un clic.
- **Manager** : icône de l'assistant → « Ouvrir le tableau ». « Inviter un chatteur » crée
  le code d'un chatteur de sa section ; « Effacer les données » remet les compteurs à zéro
  une fois le rapport relevé.

Si l'agence a donné ton créneau, l'assistant te rappelle de l'activer à l'heure où il commence,
et ton manager voit que tu es attendu.

## Les trois alertes

| Alerte | Quand |
|---|---|
| Attente | une conversation a dépassé la limite (7 minutes) |
| Tendance | trois dépassements sur les trente dernières minutes |
| Inactivité | plus aucun message envoyé depuis dix minutes alors que des conversations attendent |

## Fichiers

| Fichier | Rôle |
|---|---|
| `fond.js` | interroge le serveur, tient le compteur de l'icône, pousse les notifications |
| `rendu.js` | le panneau du chatteur, partagé par la bulle et la fenêtre de l'icône |
| `widget.js` | la bulle posée sur MyPuls |
| `popup.html`, `popup.js` | la fenêtre de l'icône |
| `tableau.*` | le tableau du manager |

La source vit dans le projet Watchdog (`extension/`) ; `bot/watchdog_extension/` en est la
copie servie par le site. Après une modification : relever le numéro de `version` dans
`manifest.json`, recopier, pousser.
