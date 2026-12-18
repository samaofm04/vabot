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
  La bulle montre le chrono de la plus ancienne de TES conversations (et « +N » s'il y a des
  subs non pris) ; elle se pose où tu veux en la
  faisant glisser (panneau ouvert : le tirer par son en-tête), s'ouvre d'un clic, et le
  panneau défile quand il dépasse l'écran. Sa place est gardée. Le panneau sépare **Tes
  conversations** (celles où tu es le dernier chatteur à avoir écrit, sur tous tes modèles)
  et **Subs non pris** (des fans que personne ne tient, sur les modèles où tu écris) : cette
  seconde liste est repliée, clique son titre pour la voir. **« Je la prends »** sur un sub le
  fait passer dans tes conversations : les autres ne le voient plus à prendre, et tu as la
  limite (7 minutes) pour répondre à partir de ce moment. Le « × » le rend. S'assigner une
  conversation dans MyPuls ne suffit pas : l'assistant ne le voit pas, clique « Je la prends »
  ou envoie ton premier message. Quand MyPuls le dit, une
  ligne précise « vue, sans réponse » ou « pas encore ouverte ». Le « × » d'une ligne la
  retire de ta liste : elle revient
  si le fan récrit, et « Remettre » les ramène toutes. Une conversation sans réponse depuis
  plus de 24 heures passe dans **Anciennes** (repliée, en bas) : elle ne sonne plus et ne
  colore plus la bulle, mais reste consultable. La pastille en haut à droite déplie
  **ton rapport** (30 dernières minutes, puis depuis le début du shift).
- **Manager** : icône de l'assistant → « Ouvrir le tableau ». Trois vues dans le rail :
  **En direct** (chiffres, chatteurs, alertes des chatteurs, subs non pris, et le **rapport**
  dépliable en haut à droite : une ligne par chatteur, un clic ouvre à qui il n'a pas répondu
  à temps), **Accès** (créer le code d'un chatteur, voir qui est connecté, retirer un accès)
  et **Planning** (jours de repos). « Alertes sur mon écran » envoie une notification à chaque
  nouvelle alerte d'un chatteur, et une seule quand des subs non pris passent hors limite.

Si le panneau ou le tableau affiche **« Le relevé des conversations est arrêté »**, plus rien
n'est à jour : le propriétaire le relance sur la page Watchdog du site.

**Les couleurs disent le temps d'attente, pas si le fan est connecté** : vert = dans les
temps, orange = la limite approche, rouge = limite dépassée. L'assistant ne sait pas si un
fan est en ligne.

Si l'agence a donné ton créneau, l'assistant te rappelle de l'activer à l'heure où il commence,
et ton manager voit que tu es attendu.

## Les quatre alertes

| Alerte | Quand |
|---|---|
| Ta conversation attend | une conversation que tu tiens a dépassé la limite (7 minutes) |
| Subs non pris | des fans que personne ne tient ont dépassé la limite : une seule alerte, qui dit combien |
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
