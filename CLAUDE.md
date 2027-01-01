# VA AUTO — dashboard OFM + bot Discord

Agence OFM (YouL4b / Youl4b US). Un dépôt, deux programmes qui partagent le
même dossier `data/` :

- **le bot Discord** (`main.py` + `cogs/`) — menus VA, onboarding, jailbreak ;
- **le dashboard web** (`web_upload.py`) — Flask, lancé *dans le même
  processus* que le bot. C'est le gros morceau : ~49 000 lignes.

## Déployer

```bash
git push origin main
```

Chaque minute, le cron du VPS (`/usr/local/sbin/vabot-guarded-deploy`, hors
dépôt) tire `main` : `git reset --hard`, puis les patchs locaux
`/root/vabot-patches/*.patch` (chacun noté « applique », « deja integre » ou
« CONFLIT » au journal), puis `/usr/local/lib/vabot/check_transfer_deploy.py
check`, les tests des transferts Telegram. **Si ce contrôle échoue, le bot n'est
pas redémarré** : la « version sûre » est remise, et le journal dit
`PIPELINE REGRESSION … bot restart cancelled`. Du 13 au 21/10, puis du 25 au
26/10, c'était le cas à chaque push.

Cette « version sûre » comprend `tg_router.py`, `gdrive_sync.py` et
**`web_upload.py`**. Après un échec, le disque garde donc l'ancien dashboard :
le redémarrer à la main ne met pas un commit du dashboard en ligne (le 26/10,
le dashboard Infloww est resté absent ainsi). Avant un tel redémarrage,
chercher une ligne du commit dans `/opt/va-bot/web_upload.py`.

Le journal `/var/log/va-bot-deploy.log` dit `Bot restarte` quand ça a marché.
`youl4b.com/version` lit le commit *sur le disque* mais l'heure de démarrage *du
processus* : c'est « Serveur démarré » qui prouve que le correctif tourne.

## Tester

```bash
python tests_site.py
```

Environ 350 vérifications, quelques secondes. **Relever le total AVANT de
modifier** : un échec préexistant (`plus aucune écriture non atomique`) traîne
depuis longtemps. Un correctif est bon quand le nombre d'échecs n'a pas bougé.

Rien ne remplace un rendu réel. Beaucoup d'erreurs de cette base ne se voient
ni à la lecture ni dans les tests : rendre la page avec le client de test
Flask, extraire le HTML produit et le regarder.

## Ce qui n'est pas dans git

`.env` (clés API), `data/` (identités, médias, ventes, cookies MyPuls, état
Drive), `assets/`. À copier à la main pour monter un poste. **Ne jamais les
committer** — `.env` porte les clés Anthropic, Discord, MyPuls et Kie.ai
(`KIE_API_KEY`, relue sans redémarrage). La clé Kie.ai se colle aussi dans
l'onglet Studio IA (bouton 🔑, admin) : elle va dans `data/studio_ia/cle.json`
et passe avant celle du `.env`.

## Pièges — chacun a déjà coûté une régression

**Le JavaScript vit dans des chaînes Python.** `UPLOAD_HTML` est assemblé par
concaténation ; une apostrophe mal échappée ne casse pas Python, elle casse le
script de la page *entière*, en silence. Une insertion dans
`go.textContent='⬇️ Importer '` a tué le bouton d'import du Drive sans une
erreur. Après toute modification du JS embarqué : extraire le `<script>` rendu
et le passer à `node --check`.

**Écritures atomiques obligatoires.** Jamais `write_text(json.dumps(...))` :
`safe_json.write()`. Une coupure au mauvais moment laissait un JSON tronqué et
perdait des identités.

**Toute route d'écriture est refusée par défaut.** Un `before_request` bloque
les POST pour les rôles restreints, sauf allow-list (`_RESTRICTED_WRITE_ALLOW`)
— sinon un chatteur pouvait appeler `/settings/role/add` depuis la console.
Une nouvelle route POST renvoie 403 tant qu'elle n'est pas déclarée.
`is_auth()` rejette aussi un `username` de session absent du fichier des
comptes : pour un test, `admin`.

**Thème clair : la spécificité prime sur `!important`.** Une règle générale
assombrit tout texte blanc en style inline. Les règles qui protègent les textes
posés sur une vignette doivent être **plus spécifiques**, pas seulement
`!important` — sinon c'est du sombre sur du noir. Calculer la spécificité,
ne pas l'estimer. Attention aussi aux fonds *translucides* (`rgba(...)`) : un
bouton translucide est posé sur une image, il doit rester clair.

**Rendu serveur ET rendu client.** Beaucoup d'écrans sont produits par Flask
*puis* reconstruits en JS. Un correctif appliqué d'un seul côté réapparaît au
premier rafraîchissement.

**Deux mappings valent deux comportements.** Le Drive avait deux tables de
correspondance de noms de dossiers : un dossier accepté d'un côté était ignoré
de l'autre, et 598 fichiers restaient invisibles sans message. Quand deux
endroits décident la même chose, les fusionner.

**Ne jamais écarter en silence.** `if len(row) < 7: continue`, un dossier au
nom inconnu, un fichier sans miniature : compter et remonter. La plupart des
« ça ne marche pas » de ce projet venaient de quelque chose d'ignoré sans trace.

## Fichiers principaux

| Fichier | Rôle |
|---|---|
| `web_upload.py` | tout le dashboard : routes, HTML, CSS, JS |
| `mypuls.py` | scraping MyPuls (ventes, chatteurs) + API officielle |
| `gdrive_sync.py` | synchro Google Drive, montante et descendante |
| `ventes_export.py` | registre des ventes en Excel |
| `ventes_sheet.py` | même registre, poussé dans un Google Sheet |
| `safe_json.py` | lecture/écriture atomique — à utiliser partout |
| `i18n_en.py` | traduction FR → EN de l'interface |
| `studio_ia.py` | onglet Studio IA : tâches, suivi, routes `/studio-ia/*` (JS dans `studio_ia_app.js`) |
| `tenues_drive.py` | dossier Drive « TENUES », hors de la synchro : copie les photos livrées sur Telegram en Feed / Push / Stories / Día a día, une même tenue à la suite |
| `tenues_site.py` | onglet « Tenues » (menu Vault) : montre ce que `tenues_drive.py` a rangé, lecture seule |
| `scripts_site.py`, `onlychat_mcp.py` | onglet « Scripts » (menu Vault) : la page Scripts d'OnlyChat sur le site, par son connecteur MCP ; les messages en bleu, pour les chatteurs, ne partent jamais là-bas (JS et CSS dans `scripts_app.*`) |
| `scripts_mypuls.py` | écrit chez MyPuls les scripts ONLYCHAT du site (lignes bleues comprises), une écriture à la fois, relue avant et après ; création éteinte par défaut, model par model ; jamais un script allumé sans confirmer. `python scripts_mypuls.py voir emma` : ce qui changerait, lecture seule |
| `scripts_taux.py` | taux d'achat de l'IA sur l'écran Scripts, par model, par script et par semaine, et les étapes où les fans bloquent, avec un conseil calculé (aucune IA) ; lit OnlyChat seulement, garde 10 minutes en mémoire, rien sur le disque |
| `scripts_drive.py` | vue « Drive » de l'écran Scripts : les dossiers Drive d'une model (lecture seule), envoyés un par un dans un dossier de son vault MYM par la file de `tenues_envoi.py` |
| `tenues_proches.py` | photos presque pareilles d'une model (calcul local) : l'écran Tenues les met côte à côte, rien n'est retiré |
| `tenues_envoi.py`, `tenues_mypuls.py` | file d'envoi des photos de l'écran Tenues vers un dossier MyPuls d'Emma, une par une, la suivante quand la précédente est visible |
| `kie_ai.py` | client Kie.ai + registre des modèles (Kling, Seedance, Wan, Seedream) et prix |
| `absences_chatteurs.py` | bouton Discord « Prévenir une absence ou un retard » des chatteurs (motif + preuve), validé ou refusé par les managers ; la raison va dans le suivi et le rapport |
| `rapport_shift_discord.py`, `rapport_shift_essai.py` | le rapport du shift noté depuis Discord (mêmes fichiers que `/rapport-managers`), en essai par défaut ; la page d'essai imite Discord sur ce poste |
| `cogs/` | commandes et menus Discord |
| `extension_cookies/` | extension Chrome du propriétaire : remet au site les cookies de session GetMySocial et MyPuls (voir son `LISEZMOI.md`) |

## Sources de données, et leurs travers

**MyPuls** expose deux tableaux qui ne concordent pas toujours : le log de
transactions (détail vente par vente) et la table de performance (agrégats).
Il écrit littéralement `Indéterminé (Créatrice)` dans la colonne chatteur quand
une vente n'est rattachée à personne — c'est un libellé, pas un nom : ne jamais
le traiter comme un chatteur, ni le payer.

**Google Drive** ne garantit pas l'unicité des noms dans un dossier. Comparer
sur `md5Checksum`, jamais sur la seule taille, avant tout regroupement ou
suppression. Ce module ne supprime rien : garde-fou volontaire, la corbeille
Google sert de filet.

**Le site n'efface jamais un média.** Toute suppression passe par une
corbeille locale ou celle de Drive.

## Conventions

Les commentaires expliquent **pourquoi**, pas quoi — de préférence ce qui a été
observé (« sans ça, X arrivait »). Le code et les messages de commit sont en
français, sans accents dans les messages de commit.

**Deux domaines, une application.** youl4b.com sert tout. trust-ofm.com ne
sert que les pages des VA de TRUST TWITTER, INSTAGRAM et THREADS (page perso,
espace d'affiliation) ; le reste y rend une page neutre. `domaines.py` porte
la table et la garde : un lien donné à un VA se fabrique avec
`domaines.site(gid)`, jamais avec une adresse en dur. La vérification reste
sur youl4b.com (habillée TRUST) : l'identifiant d'appareil qu'elle garde dans
le navigateur ne passe pas d'un domaine à l'autre.

Les métadonnées d'un média sont des fichiers voisins : `<stem>.txt` (caption),
`<stem>.desc.txt` (description), `<stem>.acheck.txt` (description reprise d'un
post, en attente de relecture), `<stem>.montage.json` (brouillon d'édition),
`<stem>.analyse.json` (analyse automatique). Supprimer un média doit emporter
**tous** ses voisins.
