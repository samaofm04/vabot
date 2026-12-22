# YouL4b Assistant — l'extension du chatteur et du manager

L'assistant que le chatteur active pendant qu'il chatte. Il lui montre les conversations qui
attendent, depuis combien de temps, son temps de réponse sur la dernière demi-heure, et le
prévient quand une attente dépasse la limite de l'agence. Le manager y trouve un tableau en
direct : qui chatte, qui a reçu quelle alerte, puis le bilan de chaque shift.

**Ce qu'elle lit dans MyPuls, et rien d'autre** (depuis la 1.7.0) : le modèle affiché, et à qui
chaque conversation est assignée. Des numéros seulement : jamais un message, un nom de fan, un
cookie. Elle n'envoie aucune requête à MyPuls et n'y assigne rien ; elle n'y clique que
lorsque TU cliques une conversation dans l'assistant, pour l'ouvrir dans la liste de MyPuls.
Tout le reste vient du serveur de l'agence, qui l'obtient par l'API de MyPuls.

## Installer (Chrome, Edge, Brave ; pas sur téléphone)

1. Télécharger `youl4b-assistant.zip` depuis la page Watchdog du site, puis le décompresser.
2. Ouvrir `chrome://extensions`, activer « Mode développeur » en haut à droite.
3. « Charger l'extension non empaquetée » → choisir le dossier `youl4b-assistant`.
4. Cliquer sur l'icône de l'assistant et saisir le code remis par le manager.

Le code reste valable jusqu'à ce que le manager retire l'accès (depuis la 1.18.0) : le garder pour soi, il
sert aussi à revenir après une déconnexion, une réinstallation ou un changement d'ordinateur. Perdu :
demander un nouveau code, qui remplace l'ancien.

## Utiliser

- **Chatteur** : « Commencer mon shift » en arrivant, « Terminer mon shift » en partant.
  La bulle montre le chrono de la plus ancienne de TES conversations (et « +N » s'il y a des
  subs non pris) ; elle se pose où tu veux en la faisant glisser (panneau ouvert : le tirer par
  son en-tête), s'ouvre d'un clic, et le panneau défile quand il dépasse l'écran.
  - **Tes conversations** : celles qui te sont **assignées dans MyPuls** (marquées
    « assignée »), sur tous tes modèles, plus celles où tu es le dernier à avoir écrit quand
    MyPuls n'en dit rien. Tu t'assignes ou te désassignes dans MyPuls : la liste suit toute
    seule, sans bouton. Une conversation assignée à quelqu'un d'autre ne t'est jamais proposée,
    qu'il soit là ou non.
  - **Clique une ligne** : la conversation s'ouvre dans MyPuls, même si le fan est plus bas que
    la partie de la liste déjà affichée. Une ligne précédée de « ↗ » est sur un autre modèle
    que celui affiché : un premier clic te le dit, un second t'y emmène (quand l'assistant
    connaît l'adresse de ce modèle ; sinon passe sur le modèle toi-même, puis reclique).
  - **Subs non pris** (repliée, clique son titre) : des fans que personne ne tient, sur le
    modèle que tu regardes et ceux où tu écris. **« Je la prends »** ouvre la conversation dans
    MyPuls et la met dans tes conversations : tu as la limite (7 minutes) pour répondre à partir
    de ce moment. Assigne-la-toi ensuite dans MyPuls si tu la gardes : c'est toi qui cliques, pas
    l'assistant. Le « × » la rend.
  - La ligne « Dans MyPuls, tu es sur … · N conversations te sont assignées » dit ce que
    l'assistant lit : assigne-toi un fan, le chiffre bouge, même si ce fan n'attend rien. Quand
    MyPuls le dit, une ligne précise « vue » ou « pas ouverte ».
  - Le « × » d'une ligne la retire de ta liste : elle revient d'elle-même si le fan récrit, et
    « Remettre » les ramène toutes. Elle reste comptée dans ton rapport.
  - Une conversation sans réponse depuis plus de 24 heures passe dans **Anciennes** (repliée,
    en bas) : elle ne sonne plus et ne colore plus la bulle, mais reste consultable.
  - La pastille en haut à droite déplie **ton rapport** : trois chiffres pour les 30 dernières
    minutes, trois pour le shift.
  - **Cliquer une notification** t'amène sur ton onglet MyPuls, à la conversation concernée.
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

**Écriture, note et fans non pris** (1.11.0) :

- **« Tu n'écris plus »** : retirée en 1.13.0. L'agence ne suit pas de pauses : un chatteur qui
  s'éloigne prévient son manager, et un collègue prend le relais (voir « Les relais »).
- **Ta note** : la part de tes réponses arrivées à temps. Aucune réponse lente : « Bon rythme ».
  Dès une réponse lente : « À surveiller ». Moins de 80 % à temps avec au moins deux réponses
  lentes : « Trop lent ».
- **Fans non pris** : les plus récents sont en haut, en rouge avec l'étiquette « nouveau » pendant
  leurs dix premières minutes ; les plus anciens descendent. « assignation non vérifiée » veut
  dire que personne n'a lu récemment les assignations de ce modèle : regarde dans MyPuls avant
  de le prendre, il est peut-être déjà à un collègue.
- **Manager** : dans le rapport d'un chatteur, le bouton « Supprimer ce rapport » efface ses
  données une fois lues (bilans de shift, alertes réglées, discussions closes). Son shift
  en cours et ses attentes ouvertes restent suivis.

**Relance et entraide** (1.10.0) :

- **Tu es à jour et des fans attendent sans personne** : une notification te le redit toutes les
  deux minutes (« Tu es à jour : va prendre d'autres fans »). Elle s'arrête dès qu'une de tes
  conversations attend, ou qu'il n'y a plus de fan à prendre.
- **Tu réponds au fan assigné à un collègue pour l'aider** : la conversation reste chez lui. Si la
  réponse arrive en retard, ce retard n'est pas compté pour toi.

**Ce qui te prévient, même si tu regardes ailleurs** (1.9.0) :

- **Ta conversation a passé la limite** : une notification qui reste à l'écran, qui se rappelle
  toutes les cinq minutes tant que tu n'as pas répondu, et qui s'en va quand c'est fait.
- **Un fan écrit et personne ne l'a pris** : une notification tout de suite, sur n'importe
  lequel de tes modèles, que tu l'affiches ou non dans MyPuls.
- **Des fans non pris ont passé la limite** : une notification qui dit combien.

**Trois notifications au plus, et « Tout fermer »** (1.20.0). Quand MyPuls est devant toi, elles se posent en bas à
droite de la page, en petites bandes : un clic déplie le texte, « Ouvrir » amène à la conversation, la croix en ferme
une, « Tout fermer » les ferme toutes. Une bande qui ne presse pas s'efface seule après une vingtaine de secondes.
Si tu es ailleurs, c'est Windows qui les affiche, trois au plus aussi, avec un bouton « Tout fermer ». Fermer une
notification ne règle pas l'alerte : la conversation reste dans ta liste, et le rappel des cinq minutes revient.

En bas du panneau, **« Tester »** envoie une notification d'essai : si rien n'apparaît,
Windows ou Chrome les bloque sur cet ordinateur (Paramètres Windows → Notifications → Google
Chrome ; et désactive « Ne pas déranger »). Le panneau te le dit quand Chrome les a refusées.

**Une seule liste pour tous tes modèles.** Tes conversations et les fans à prendre de tous les
modèles auxquels tu as accès sont dans le même panneau ; « ↗ » marque ceux d'un autre modèle
que celui affiché.

**« vient d'écrire »** : l'assistant a vu le message passer dans ta page MyPuls à l'instant
(il ne lit pas le texte, seulement quel fan et à quelle heure). La ligne apparaît tout de
suite, et disparaît dès qu'une réponse part. Elle ne s'écarte pas encore : une minute plus
tard, c'est la conversation relevée par MyPuls qui la remplace.

**À chaque shift, tu repars de zéro (1.19.0)** : les conversations que tu tenais et qui attendaient déjà quand tu
cliques sur « Commencer mon shift » ne sont ni affichées ni comptées. Elles reviennent dès que le fan récrit, avec
un compteur neuf. Les subs non pris, eux, s'affichent toujours. Ce que tu écartes ne vaut que pour ton shift.

**Après une mise à jour de l'extension**, la bulle des onglets MyPuls déjà ouverts affiche
« Recharger la page » : clique-la (ou F5). Tant que la page n'est pas rechargée, rien n'y est lu.

## Le tableau du manager, aussi sur le site (1.12.0)

Un manager n'a plus besoin de l'extension : le même tableau s'ouvre dans n'importe quel
navigateur, à l'adresse `https://youl4b.com/watchdog-manager/`. Il y saisit son **code
manager** une fois (le code que l'agence lui crée, comme pour l'extension) ; le navigateur
reste ensuite connecté, jusqu'à « Se déconnecter » ou jusqu'à ce que l'agence retire l'accès.
Un code de chatteur y est refusé sans être consommé.

- **Rapport** — dans la section Rapport, un bouton « Rapport » à côté de chaque chatteur ouvre
  le résumé de toutes ses observations (présence, temps de réponse, hors limite, relais,
  alertes), écrit en phrases. « Copier le rapport » le met dans le presse-papiers,
  pour le rapport de fin de shift.
- **Équipes** — l'entrée « Équipes » : créer une équipe, y ajouter ou en retirer des chatteurs,
  la supprimer (deux clics). Dans « En direct », le choix « Équipe » ne montre plus que cette
  équipe : tuiles, chatteurs, rapport et alertes. Supprimer une équipe ne touche ni aux accès
  ni aux chiffres.
- **Alertes à fermer** — chaque alerte en cours pose une carte en bas à droite. Elle reste,
  même réglée, tant que le manager ne l'a pas fermée (×) ; « Voir le chatteur » amène à sa
  ligne, « Rapport » ouvre son résumé. Le nombre de cartes à lire s'affiche aussi dans le titre
  de l'onglet. La pile se replie d'un clic sur son compteur ; une nouvelle alerte la rouvre.
- **Notifications du navigateur** (site) — l'interrupteur « Alertes sur mon écran » demande la
  permission du navigateur ; l'onglet peut alors rester derrière.

## Les relais entre chatteurs et les sons (1.13.0)

Il n'y a plus de pauses : ni alerte « Tu n'écris plus », ni pauses comptées, et le panneau du
chatteur dit « Hors shift » au lieu de « Pause ». À la place, le tableau du manager suit les
**relais** :

- **Un collègue répond à un fan assigné à un autre.** Le tableau dit qui, pour qui, après
  combien d'attente, et comment le lire : *relais d'un absent* (l'assigné n'était pas en shift),
  *rattrapage hors limite* (l'assigné était en shift et la limite était passée : le retard reste
  le sien), *coup de main* (l'assigné était en shift, la réponse est arrivée à temps).
- **Une assignation change de main** (*assignation reprise*) ou est retirée (*assignation
  retirée*).

On les trouve dans « En direct » (carte « Relais entre chatteurs », filtrée par équipe), dans
le détail et dans le « Rapport » de chaque chatteur (partie « Relais »), et sur le site. Deux
limites : une assignation n'est connue que si une extension l'a lue dans MyPuls, et une réponse
n'est relevée qu'au relevé suivant, une à deux minutes après.

**Les sons, pour le manager seulement** (tableau de l'extension et du site ; rien ne change
pour le chatteur, qui garde les notifications de son système). Depuis la 1.14.0, l'entrée
« Sons » du tableau permet de tout régler :

- **Trois niveaux** — grosse alerte, petite alerte, message mineur. Pour chacun : un son ou une
  **suite** de sons (quatre au plus, joués l'un après l'autre), le volume, le tempo, le nombre
  de répétitions, et « Écouter ». D'origine : une sirène, des bips qui s'accélèrent, deux notes
  douces.
- **Une banque de 31 sons** — 25 enregistrés, libres de droits (alarmes, sonneries, sonar,
  dings, clochette…) et 6 de synthèse. Leurs licences sont dans `sons/LICENCES.md`.
- **Quelle alerte fait quel son** — conversation hors limite, chatteur inactif, rythme, subs non
  pris, relais : chacune joue le niveau choisi, ou « Aucun son ».
- **Mes sons** — le manager ajoute ses propres sons depuis son ordinateur (MP3, WAV, OGG ; 2 Mo
  et 20 secondes au plus ; douze sons). Ils restent dans son navigateur : rien n'est envoyé au
  serveur, et un autre poste ne les a pas.
- **Volume général** et interrupteur « Son des alertes ».

Un seul son par relevé, celui de la nouveauté la plus grave. Les réglages sont gardés par
navigateur. Un navigateur ne laisse une page faire du bruit qu'après un premier clic dans cette
page.

**Vitesse et fiabilité (1.14.1 et 1.14.2)** — le tableau n'envoie jamais deux relevés à la fois et abandonne
une demande restée trente secondes sans réponse. Son battement (un relevé toutes les quinze secondes) vient de
`tic.js`, une minuterie tenue hors de la page : un onglet laissé en arrière-plan garde ainsi son rythme, et
sonne à temps. Si le navigateur retient le son (aucun clic dans la page depuis son chargement), un avis
« Son en attente » le dit sous l'interrupteur ; un clic n'importe où l'active.

## Les sons du chatteur : deux par famille d'alerte (1.16.0 à 1.19.0)

Le chatteur reconnaît l'alerte à l'oreille. Trois familles, et pour chacune un son moins poussé et un son
plus poussé. Les six sons ont été **fournis et classés par le propriétaire** (18 décembre) ; les noms entre
guillemets sont ceux de ses fichiers.

| Famille | Moins poussé (`leger`) | Plus poussé (`pousse`) |
|---|---|---|
| `limite` | sa conversation vient de passer la limite, ou il n'écrit plus → « Il ne te reste plus beaucoup de temps » | le rappel cinq minutes après, ou il ne répond plus du tout → « Se nais vraiment pas bon » |
| `rythme` | la première alerte de rythme du shift → « Va Repondre » | les alertes de rythme suivantes du même shift → « Regarde se que tu fais » |
| `relais` | un collègue a répondu à son fan avant la limite → « continue comme sa » | un collègue a répondu après la limite, ou a repris son assignation → « Tu peu faire mieux » |

Pour changer : dans `sons_chatteur.js`, `banque` liste les six sons (`sons/chatteur-*.ogg`) et chaque case en
désigne un par son nom — remplacer le nom, ou régler `volume` et `fois` (répétitions). Pour un nouveau son :
déposer le fichier dans `sons/`, l'ajouter à `banque`. Puis relever la version, recopier, pousser.
Le chatteur ne choisit pas les sons ; il n'a qu'une case de volume (voir plus bas).

Comment ça marche : le service d'arrière-plan ne peut pas faire de bruit, il ouvre une page cachée
de l'extension (`son.html`, permission `offscreen`) qui joue le fichier. Ces notifications sont alors
muettes côté ordinateur (pas de double sonnerie) ; les autres (nouveau fan à prendre, subs non pris,
rappel de shift) gardent le son de l'ordinateur. Un seul son par relevé : celui de la famille la plus
grave. Si le son n'a pas pu partir, l'alerte suivante reprend le son de l'ordinateur : jamais d'alerte
muette deux fois. « Envoyer une notification de test » fait entendre le son `limite` léger.

**Quand ça sonne, précisément.** Il faut un shift commencé. *Limite, léger* : une conversation qu'il tient
attend depuis 7 minutes — et pour une conversation prise avec « Je la prends », les 7 minutes comptent **à
partir du clic**, pas depuis le message du fan (le chrono de la ligne, lui, montre l'attente du fan). *Limite,
poussé* : 5 minutes plus tard, toujours sans réponse ; ou plus aucun message envoyé depuis 10 minutes alors que
des conversations attendent. *Rythme* : 3 dépassements sur les 30 dernières minutes. L'alerte part au relevé
suivant : compter jusqu'à une demi-minute de plus.

**Le volume (1.19.0).** Dans le panneau, un curseur de 0 à 100 %, et un haut-parleur qui coupe le son d'un clic
puis le remet comme avant. Un son d'essai part à chaque changement. À zéro, plus rien ne sonne, mais les
notifications s'affichent toujours. Le curseur règle les sons de l'assistant ; les notifications « Nouveau fan »
gardent le volume de Windows, et se taisent elles aussi à zéro. Le réglage est retenu par le navigateur.

**Jamais deux sons à la fois (1.16.1).** Pendant qu'un son joue, une alerte moins importante ou égale ne
sonne pas par-dessus : le son en cours vaut pour elle (sa notification s'affiche quand même). Une alerte
plus importante coupe le son en cours et prend sa place. L'ordre : limite, puis rythme, puis relais ;
dans une famille, le poussé passe devant le léger.

## Les alertes

| Alerte | Quand |
|---|---|
| Ta conversation attend | une conversation que tu tiens a dépassé la limite (7 minutes) |
| Nouveau fan à prendre | dès qu'un fan que personne ne tient écrit (au relevé suivant, une à deux minutes) : une notification, cliquable, qui ouvre sa conversation |
| Subs non pris | des fans que personne ne tient ont dépassé la limite : une seule alerte, qui dit combien |
| Tendance | trois dépassements sur les trente dernières minutes |
| Inactivité | plus aucun message envoyé depuis dix minutes alors que des conversations attendent |
| Un collègue a répondu à ta place / Assignation reprise | un collègue a répondu à un fan qui t'est assigné, ou a repris ton assignation (depuis la 1.15.0) |

## Fichiers

| Fichier | Rôle |
|---|---|
| `capteur.js` | dans la page MyPuls : lit le modèle affiché et les assignations (numéros seulement) |
| `fond.js` | interroge le serveur, lui transmet ce que le capteur a lu, tient le compteur de l'icône, pousse les notifications |
| `rendu.js` | le panneau du chatteur, partagé par la bulle et la fenêtre de l'icône |
| `widget.js` | la bulle posée sur MyPuls ; ouvre une conversation dans la liste de MyPuls sur un clic du chatteur |
| `popup.html`, `popup.js` | la fenêtre de l'icône |
| `sons_chatteur.js` | le son de chaque famille d'alerte du chatteur — réglé par le propriétaire |
| `son.html`, `son.js` | la page cachée qui joue ces sons |
| `tableau.*` | le tableau du manager — servi aussi par le site, tel quel, à `/watchdog-manager/` |

La source vit dans le projet Watchdog (`extension/`) ; `bot/watchdog_extension/` en est la
copie servie par le site. Après une modification : relever le numéro de `version` dans
`manifest.json`, recopier, pousser.
