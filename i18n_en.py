# -*- coding: utf-8 -*-
"""Traductions francais -> anglais de l'interface du dashboard.

Le site est ecrit en francais dans le code ; la traduction est appliquee au
rendu (voir _traduire_html dans web_upload.py) plutot qu'en remplacant les
800 chaines du code. Deux avantages : aucune modification risquee du code
existant, et la bascule FR/EN reste reversible a tout moment.

Pour completer : ajouter la paire ici, rien d'autre a toucher.
"""

# --- Menu lateral -----------------------------------------------------------
MENU = {
    "Réduire le menu": "Collapse menu",
    "Dashboard": "Dashboard",
    "CONTENU": "CONTENT",
    "Bibliothèque": "Library",
    "Bibliothèque 2": "Library 2",
    "Reels": "Reels",
    "Posts": "Posts",
    "Stories": "Stories",
    "Story CTA": "Story CTA",
    "Vidéo brut": "Raw video",
    "Bios": "Bios",
    "CTA": "CTA",
    "Photos profil": "Profile pictures",
    "Drive": "Drive",
    "Vault PRO": "PRO Vault",
    "CRÉATION": "CREATION",
    "Création de vidéos": "Video creation",
    "Métadonnées vidéo": "Video metadata",
    "Reel montage": "Reel editing",
    "Template montage": "Editing template",
    "Caption": "Caption",
    "MANAGEMENT": "MANAGEMENT",
    "VAs": "VAs",
    "Liste VAs": "VA list",
    "Onboarding": "Onboarding",
    "Paie VAs": "VA payroll",
    "Chatteurs": "Chatters",
    "Emploi du temps": "Schedule",
    "Revenus chatteurs": "Chatter earnings",
    "Trends": "Trends",
    "Accounts": "Accounts",
    "OUTILS": "TOOLS",
    "SFS": "SFS",
    "SFS Planning": "SFS Planning",
    "Setup SFS MYM": "MYM SFS setup",
    "Setup SFS OF": "OF SFS setup",
    "Setup SFS OF FR": "OF SFS setup FR",
    "Setup SFS OF US": "OF SFS setup US",
    "Setup SFS OF (FR + US)": "OF SFS setup (FR + US)",
    "GeeLark": "GeeLark",
    "Jailbreak": "Jailbreak",
    "Liens": "Links",
    "Finances": "Finances",
    "REMOTE": "REMOTE",
    "Remote": "Remote",
    "Le parc": "The farm",
    "SETTINGS": "SETTINGS",
    "Settings": "Settings",
    "Mon compte": "My account",
    "Préférences": "Preferences",
    "Sécurité": "Security",
    "Rôles": "Roles",
    "Manage employees": "Manage employees",
    "INTÉGRATIONS": "INTEGRATIONS",
    "Intégrations": "Integrations",
    "Générateurs SMS": "SMS generators",
    "Clé IA": "AI key",
    "Token bot admin": "Admin bot token",
    "Cookies Instagram": "Instagram cookies",
    "Cookies MyPuls": "MyPuls cookies",
    "Cookies GetMySocial": "GetMySocial cookies",
    "Veille Telegram": "Telegram watch",
    "Déconnexion": "Log out",
}

# --- Titres et sous-titres de page -----------------------------------------
PAGES = {
    "Tous tes revenus en un coup d'œil": "All your earnings at a glance",
    "Tous les reels stockés par identité": "All reels stored by identity",
    "Toutes les stories CTA stockées": "All stored CTA stories",
    "Thème, langue, affichage": "Theme, language, display",
    "Sessions actives et accès": "Active sessions and access",
    "Tes modèles CapCut — chacun apporte son son et son rythme":
        "Your CapCut templates — each brings its own sound and rhythm",
    "Modèle CapCut — apporte le son": "CapCut template — brings the sound",
    "Vidéo clean + caption + description": "Clean video + caption + description",
    "Photo simple pour le feed": "Simple photo for the feed",
    "Photo simple pour story": "Simple photo for stories",
    "Matière première des montages": "Raw material for edits",
    "PP propre à cette identité": "Profile picture for this identity",
    "Instagram Trends": "Instagram Trends",
    "Tendances Instagram": "Instagram trends",
    "Gestion manuelle des comptes Jailbreak par identité":
        "Manual Jailbreak account management by identity",
}

# --- Actions et boutons -----------------------------------------------------
ACTIONS = {
    "Annuler": "Cancel",
    "Enregistrer": "Save",
    "Sauvegarder": "Save",
    "Enregistrer les réglages": "Save settings",
    "Enregistrer les cookies": "Save cookies",
    "Sauver et redémarrer": "Save and restart",
    "Créer": "Create",
    "Ajouter": "Add",
    "Ajouter un texte": "Add text",
    "Supprimer": "Delete",
    "Modifier": "Edit",
    "Partager": "Share",
    "Fermer": "Close",
    "Rechercher…": "Search…",
    "Rechercher...": "Search...",
    "Add media": "Add media",
    "Add template": "Add template",
    "Add vidéo": "Add video",
    "Select media": "Select media",
    "+ Nouvelle identité": "+ New identity",
    "+ Ajouter un autre reel": "+ Add another reel",
    "Importer les liens": "Import links",
    "Uploader les templates": "Upload templates",
    "Uploader les rushs": "Upload raw footage",
    "Uploader tous les reels": "Upload all reels",
    "Tout afficher": "Show all",
    "Tout ajouter": "Add all",
    "Télécharger": "Download",
    "Scraper maintenant": "Scrape now",
    "Déconnecter": "Log out",
    "Recharger": "Reload",
    "Appliquer": "Apply",
    "Confirmer": "Confirm",
    "Retour": "Back",
    "Suivant": "Next",
    "Précédent": "Previous",
    "Copier": "Copy",
    "Copié": "Copied",
    "Filters": "Filters",
    "Trending": "Trending",
    "Comment récupérer mes cookies ?": "How do I get my cookies?",
}

# --- Formulaires ------------------------------------------------------------
FORMS = {
    "Identité": "Identity",
    "Réserve": "Reserve",
    "Réserves liées": "Linked reserves",
    "Identités": "Identities",
    "Nom de l'identité": "Identity name",
    "Nom affiché": "Display name",
    "Vidéo": "Video",
    "Photo": "Photo",
    "Media": "Media",
    "Action": "Action",
    "Description": "Description",
    "Texte": "Text",
    "Notes": "Notes",
    "Date": "Date",
    "Méthode": "Method",
    "Montant (€)": "Amount (€)",
    "Autre": "Other",
    "Déjà payé": "Already paid",
    "Statut actuel :": "Current status:",
    "Nouveau mot de passe": "New password",
    "Photo de profil": "Profile picture",
    "Taille de la police": "Font size",
    "Police": "Font",
    "Préréglage": "Preset",
    "Motif": "Pattern",
    "Casse": "Case",
    "Langue": "Language",
    "Langue de l'interface": "Interface language",
    # Reglage « Notifications » (Preferences)
    "Les petits messages qui s'affichent après une action (désactivé, sélection, copié…)":
        "The small messages shown after an action (disabled, selection, copied…)",
    "Messages de confirmation": "Confirmation messages",
    "Tout afficher (par défaut)": "Show everything (default)",
    "Seulement les erreurs et les avertissements": "Only errors and warnings",
    "Français (par défaut)": "French",
    "Anglais": "English",
    "(optionnel)": "(optional)",
    "(obligatoire)": "(required)",
    "(recommandé)": "(recommended)",
    "RECOMMANDÉ": "RECOMMENDED",
    "Min": "Min",
    "Max": "Max",
    "Min. Value": "Min. Value",
    "Max. Value": "Max. Value",
    "Aa": "Aa",
    "Affichage": "Display",
    "Thème": "Theme",
    "Sombre": "Dark",
    "Clair": "Light",
    "Apple": "Apple",
    "Obsidian glass": "Obsidian glass",
    "Neo luxe violet": "Neo luxe violet",
    "Midnight gold": "Midnight gold",
    "Choisis l'apparence de ton dashboard — le choix est mémorisé sur cet appareil":
        "Choose your dashboard appearance — remembered on this device",
}

# --- Periodes et etats ------------------------------------------------------
ETATS = {
    "Aujourd'hui": "Today",
    "Hier": "Yesterday",
    "Cette semaine": "This week",
    "Ce mois": "This month",
    "Mois dernier": "Last month",
    "30 jours": "30 days",
    "14 jours": "14 days",
    "7 jours": "7 days",
    "Quinzaine en cours": "Current fortnight",
    "Chargement…": "Loading…",
    "Chargement...": "Loading...",
    "Chargement&hellip;": "Loading&hellip;",
    "Aucun": "None",
    "Aucune": "None",
    "Tout": "All",
    # LE BANDEAU QUI DIT QUE LES CHIFFRES SONT FAUX restait en francais --
    # c'est justement celui qu'il ne faut pas rater. _traduire_html cherche
    # le texte ENTRE deux balises : le <b> coupe la phrase en deux, il faut
    # donc les deux morceaux.
    "⚠ MyPuls indisponible — chiffres temps réel non chargés "
    "(ce n'est PAS un vrai 0€). Vérifie/rafraîchis tes cookies dans":
        "⚠ MyPuls unavailable — live figures not loaded (this is NOT a real "
        "$0). Check/refresh your cookies in",
    "Settings → Cookies MyPuls": "Settings → MyPuls cookies",
    # Le bandeau « Total PARTIEL » nomme les créatrices absentes : chaque
    # morceau fixe est un noeud de texte à part, les noms restent tels quels.
    "⚠ Total PARTIEL": "⚠ PARTIAL total",
    "— il manque :": "— missing:",
    "(pas encore visible par la clé Infloww du site)": "(not yet visible to the site's Infloww key)",
    "(plus vue par MyPuls, ni par Infloww)": "(no longer seen by MyPuls, nor by Infloww)",
    "(plus vue par MyPuls)": "(no longer seen by MyPuls)",
    "— sans donnée pour l'instant :": "— no data for now:",
    "— recharge dans une minute pour le chiffre complet.": "— reload in a minute for the full figure.",
    "Ventes lues chez Infloww (MyPuls ne les voit pas) :": "Sales read from Infloww (MyPuls doesn't see them):",
    ": présente(s) chez MyPuls et chez Infloww, comptée(s) une seule fois (MyPuls).":
        ": present in both MyPuls and Infloww, counted once (MyPuls).",
    "MyM : net · OnlyFans : brut": "MyM: net · OnlyFans: gross",
    "Non classé": "Unclassified",
    "Top modèles": "Top models",
    "toutes créatrices": "all creators",
    "Revenus par jour": "Daily revenue",
    "Ventes par jour": "Daily sales",
    "7 derniers jours": "Last 7 days",
    "30 derniers jours": "Last 30 days",
    "Sales ranking": "Sales ranking",
    "Aucune vente sur la période": "No sales in this period",
    # Classement des clics des VA. La traduction se fait sur le NOEUD DE TEXTE
    # entier (cf. _traduire_html) : les lignes qui melangent un libelle et un
    # chiffre -- « 2 liens : ... », « relevé il y a 11 min » -- ne peuvent pas
    # etre traduites ainsi et restent en francais. Elles sont lues par le
    # proprietaire, pas par les VA.
    "🔗 Classement clics — VA de Jessye": "🔗 Clicks ranking — Jessye's VAs",
    "Aucun lien de suivi sur cette quinzaine.":
        "No tracking link in this fortnight.",
    "En attente du premier relevé GetMySocial — le calcul tourne en fond, "
    "la carte se remplira toute seule.":
        "Waiting for the first GetMySocial reading — it is running in the "
        "background, this card will fill in by itself.",
    "pseudo absent du nom du lien": "no handle in the link name",
    "Décroissant": "Descending",
    "Sessions": "Sessions",
    "Prochaine": "Next",
    "Présents": "Present",
    "Absents": "Missing",
    "Heures de référence": "Reference time zone",
    "Une présence compte à partir de": "Attendance counts from",
    "passées dans le salon.": "spent in the channel.",
    "Session en cours": "Live session",
    "Aucune session en cours": "No session running",
    "Assiduité du jour": "Attendance today",
    "Poster le résumé sur Discord": "Post the summary to Discord",
    "Poster le résumé du jour affiché": "Post the summary for the day shown",
    "Mettre à jour le résumé du jour affiché": "Update the summary for the day shown",
    "mis à jour dans {n} salon(s)": "updated in {n} channel(s)",
    "posté dans {n} salon(s)": "posted in {n} channel(s)",
    "échec dans {n} salon(s)": "failed in {n} channel(s)",
    "aucun salon ne porte « bilan » dans son nom": "no channel has « bilan » in its name",
    "Pas encore commencée.": "Not started yet.",
    "Session en cours — les absents ne seront établis qu'à la fin.": "Session running — absences will only be established once it ends.",
    "Session non surveillée — le suivi ne tournait pas encore. Aucun absent ne peut en être déduit.":
        "Session not monitored — tracking was not running yet. No absence can be inferred from it.",
    "Passés vite": "Dropped in briefly",
    "personne pour l'instant": "nobody yet",
    "bot arrêté — présence non mesurée": "bot offline — presence not measured",
    "Liste des VA attendus inconnue : impossible de dire qui manquait.": "Expected VAs unknown: cannot say who was missing.",
    "Aucun VA connu dans le registre : la page ne peut montrer que les présents, jamais les absents.": "No VA known in the registry: this page can only show who came, never who was missing.",
    "Aucune session au calendrier.": "No session scheduled.",
    "Aucun relevé pour cette journée.": "Nothing recorded for this day.",
    "aucun VA, aucun compte": "no VA, no account",
    "compte(s)": "account(s)",
    "Trier modèles et identités": "Sort models and identities",
    "Coché = une créatrice : elle reste ici, dans le scrape et dans les menus VA. Décoché = un dossier de montage : il quitte cette page et les menus, et garde toute la Bibliothèque.":
        "Ticked = a real creator: she stays here, in the scraping scope and in the VA menus. Unticked = a editing folder: it leaves this page and the menus, and keeps its whole Library.",
    "Rien n'est perdu, ça se recoche.": "Nothing is lost, you can tick it back.",
    "Tout cocher": "Tick all",
    "Tout décocher": "Untick all",
    "Total revenus": "Total earnings",
    "Aperçu des revenus créateur": "Creator earnings overview",
    "Abonnements": "Subscriptions",
    "Messages (PPV)": "Messages (PPV)",
    "Pourboires": "Tips",
    "Panier moyen PPV": "Average PPV price",
    "Parrainage": "Referrals",
    "Streams": "Streams",
    "Sales ranking": "Sales ranking",
    "Décroissant": "Descending",
    "Croissant": "Ascending",
    "Top modèles": "Top models",
    "Toutes les identités": "All identities",
    "Aucune identité créée.": "No identity created yet.",
    "(aucune identité - crée-en sur Discord)": "(no identity — create one on Discord)",
    "Aucun VA assigné pour l'instant.": "No VA assigned yet.",
    "Vidéo indisponible": "Video unavailable",
    "Sessions actives": "Active sessions",
    "Personnes actuellement connectées à ton site": "People currently signed in to your site",
    "Dernière activité": "Last activity",
    "ACTUELLE": "CURRENT",
    "fichiers": "files",
    "fichier": "file",
    "SOON": "SOON",
    "Statistiques par identité": "Stats by identity",
    "COMPTES": "ACCOUNTS",
    "IDENTITÉS": "IDENTITIES",
    "COMPTES MANUELS": "MANUAL ACCOUNTS",
}

# --- Messages et aides ------------------------------------------------------
AIDES = {
    "L'anglais sera disponible bientôt.": "French is available from the selector.",
    "Video size limit: 14GB": "Video size limit: 14GB",
    "Image size limit: 100MB": "Image size limit: 100MB",
    "Dimensions: 16px to 10000px": "Dimensions: 16px to 10000px",
    "Drag and drop the video here": "Drag and drop the video here",
    "Va sur": "Go to",
    "Va dans": "Go to",
    "Appuie sur": "Press",
    "Côté gauche :": "Left side:",
    "Copie la valeur de": "Copy the value of",
    "Copie la clé": "Copy the key",
    "et colle-la ici": "and paste it here",
    "et colle tes cookies ci-dessous.": "and paste your cookies below.",
    "Loggue-toi sur": "Sign in to",
    "si dispo": "if available",
    "compte secondaire": "secondary account",
    "Interrupteur instantané — s'applique au prochain /reel.":
        "Instant switch — applies to the next /reel.",
    "Texte du post — posé sur": "Post text — applied to",
    "template envoyé, modifiable ensuite dans l'éditeur":
        "template uploaded, editable afterwards in the editor",
}

# --- Marques de montage (Flash Trend, Trash Trend) ---------------------------
# Construites depuis marques_montage.py, ou le nom et le logo de chaque marque
# sont ecrits UNE fois : changer le logo la-bas change aussi ces cles. Les
# phrases francaises doivent rester identiques a celles que web_upload.py
# rend (_preview_card, barre d'outils des montages) : la traduction compare
# l'attribut ENTIER, une virgule d'ecart et elle ne s'applique plus.
MARQUES_MONTAGE = {}
try:
    import marques_montage as _mm
except Exception:          # pragma: no cover - la traduction doit survivre
    _mm = None
if _mm is not None:
    for _c in _mm.ORDRE:
        _m = _mm.MARQUES[_c]
        MARQUES_MONTAGE[_m["nom"] + " — ce montage sort de la vue de base ET des Bangers"] = (
            _m["nom"] + " — this edit leaves the main view AND Bangers")
        MARQUES_MONTAGE["Afficher seulement les montages %s %s (ils sont cachés ailleurs)"
                        % (_m["emoji"], _m["nom"])] = (
            "Show only %s %s edits (they are hidden everywhere else)"
            % (_m["emoji"], _m["nom"]))
    MARQUES_MONTAGE["Afficher seulement les templates de base, sans marque Trash ni Flash"] = (
        "Show only the base templates, with no Trash or Flash mark")
    _t = _mm.MARQUES["trash"]["emoji"]
    MARQUES_MONTAGE["Recopier les tags %s, ⚡ et ⭐ de ces montages sur toutes les "
                    "identites du meme marche (ajoute seulement, ne retire rien)" % _t] = (
        "Copy the %s, ⚡ and ⭐ tags of these edits to every identity of the "
        "same market (adds only, never removes)" % _t)

# --- Onglet Equipe (Social Analytics, equipe.py) ------------------------------
# Les compteurs sont ecrits dans leur propre <span> : la traduction se fait sur
# le noeud de texte ENTIER, « 3 actif(s) » d'un seul tenant ne serait jamais
# reconnu.
EQUIPE = {
    "Équipe": "Team",
    "Membres": "Members",
    "actif(s)": "active",
    "une info, pas un accès": "information, not access",
    "À confirmer": "To confirm",
    "fiche(s) VA": "VA profile(s)",
    "Liens cassés": "Broken links",
    "fiche ou identité introuvable": "profile or identity not found",
    "Fiches VA non proposées": "VA profiles not suggested",
    "— elles sont rangées sous une réserve, un dossier de montage, ou une identité "
    "absente de « Comptes par identité ».":
        "— they sit under a reserve, an editing folder, or an identity missing "
        "from « Accounts by identity ».",
    "Périmètre indisponible : toutes les identités sont proposées":
        "Scope unavailable: every identity is suggested",
    "Des fiches de réserves, ou d’identités absentes de « Comptes par identité », "
    "peuvent figurer dans « À confirmer ».":
        "Profiles from reserves, or from identities missing from « Accounts by "
        "identity », may appear in « To confirm ».",
    "sans nom": "without a name",
    "en double sous la même identité": "duplicated under the same identity",
    "Rôle proposé aux suggestions absent de la liste :":
        "Role given to suggestions is missing from the list:",
    "— les suggestions seront ajoutées sans rôle ; choisis-en un dans « Rôles ».":
        "— suggestions will be added without a role; pick one in « Roles ».",
    "Rôle proposé aux suggestions": "Role given to suggestions",
    # Raisons d'un lien casse : libelles seuls, la donnee est dans un <b>.
    "fiche absente de": "profile missing from",
    "(supprimée ou renommée ?)": "(deleted or renamed?)",
    "identité introuvable :": "identity not found:",
    "(renommée ou archivée ?)": "(renamed or archived?)",
    "aussi liée à": "also linked to",
    "fiche supprimée le": "profile deleted on",
    "fiche supprimée, nom repris le": "profile deleted, name reused on",
    "Autres @Discord": "Other @Discord",
    "séparés par des virgules": "comma-separated",
    "Fiches ignorées dans le référentiel": "Profiles skipped in the registry",
    "Lecture seule : les modifications sont réservées aux administrateurs.":
        "Read only: changes are reserved to administrators.",
    "Équipe illisible": "Team file unreadable",
    "Référentiel Jailbreak indisponible": "Jailbreak registry unavailable",
    "Les liens des membres ne peuvent pas être vérifiés : rien n'est affiché "
    "plutôt que des liens faussement cassés.":
        "Member links cannot be checked: nothing is shown rather than links "
        "wrongly marked as broken.",
    "+ Ajouter une personne": "+ Add a person",
    "Ajouter une personne": "Add a person",
    "Tous les rôles": "All roles",
    "Sans rôle": "No role",
    "Rechercher un nom…": "Search a name…",
    "Afficher les inactifs": "Show inactive",
    "Nom": "Name",
    "Rôle": "Role",
    "Comptes Insta": "Insta accounts",
    "Fiches liées": "Linked profiles",
    "Statut": "Status",
    "Actif": "Active",
    "Inactif": "Inactive",
    "(sans nom)": "(no name)",
    "+ fiche": "+ profile",
    "Délier": "Unlink",
    "Fusionner avec…": "Merge with…",
    "Retirer": "Remove",
    "Personne dans l’équipe pour l’instant : ajoute les suggestions ci-dessous, "
    "ou une personne à la main.":
        "Nobody in the team yet: add the suggestions below, or a person by hand.",
    "Aucun membre ne correspond au filtre.": "No member matches the filter.",
    "Fiches VA de « Comptes par identité » liées à personne. Regroupées par "
    "@Discord quand il est renseigné ; jamais par le nom : le même nom sous deux "
    "models, ce sont deux personnes.":
        "VA profiles from « Accounts by identity » linked to nobody. Grouped by "
        "@Discord when it is filled in; never by name: the same name under two "
        "models means two different people.",
    "Rien à confirmer : chaque fiche VA est liée à quelqu’un ou masquée.":
        "Nothing to confirm: every VA profile is linked to someone or hidden.",
    "même @Discord que": "same @Discord as",
    "Rattacher à…": "Attach to…",
    "Pas dans l’équipe": "Not in the team",
    "Masquées": "Hidden",
    "Aucune fiche masquée.": "No hidden profile.",
    "Remettre": "Restore",
    "Un rôle est une simple information : il ne donne aucun accès au site. "
    "Les accès se règlent dans Settings → Rôles.":
        "A role is only information: it grants no access to the site. Access "
        "is set in Settings → Roles.",
    "membre(s)": "member(s)",
    "Renommer": "Rename",
    "Nouveau rôle": "New role",
    "pseudo": "username",
    "Lier une fiche à": "Link a profile to",
    "Seules les fiches liées à personne sont proposées. Lier une fiche masquée "
    "la sort des masquées.":
        "Only profiles linked to nobody are offered. Linking a hidden profile "
        "takes it out of the hidden list.",
    "La personne choisie est fondue dans celle-ci : ses fiches passent ici, les "
    "champs vides sont complétés, un @Discord différent est gardé en second, un "
    "rôle différent est reporté dans la note, les notes sont mises bout à bout, "
    "puis elle disparaît de l’équipe.":
        "The chosen person is merged into this one: their profiles move here, "
        "empty fields are filled in, a different @Discord is kept as a second "
        "one, a different role is written into the note, notes are joined, then "
        "they leave the team.",
    "Les fiches de la suggestion rejoignent le membre choisi.":
        "The suggestion's profiles join the chosen member.",
    "Valider": "Confirm",
}

# --- Option « Discord » de « Comptes par identite » (web_upload, _jb_dc_*) ----
# Chaque libelle est dans son propre <span> (ou son propre attribut title) :
# les nombres sont a cote, hors du noeud traduit. Pas d'apostrophe droite
# dans les infobulles : echappee dans la page, elle ne correspondrait plus.
VA_DISCORD = {
    # 03/10 : les VA sans aucun compte ne sont pas montres, ils sont comptes
    "sans compte": "no account",
    "VA du serveur qui n’a encore mis aucun compte : pas affiché":
        "Server VA with no account entered yet: not shown",
    "VA sans compte (pas affichés)": "VAs with no account (not shown)",
    "VA du serveur Discord Va IG": "VA on the Va IG Discord server",
    "Les VA du serveur Discord Va IG": "VAs of the Va IG Discord server",
    "Afficher seulement les VA du serveur Discord Va IG":
        "Show only the VAs of the Va IG Discord server",
    "Revenir à tous les comptes": "Back to all accounts",
    "VA Discord": "Discord VAs",
    "rattachés par handle": "matched by handle",
    "rattachés par pseudo": "matched by username",
    "rattachés par nom, pseudo à poser": "matched by name, username to set",
    "Fiche sans pseudo Discord dont le nom est le pseudo d’un membre":
        "Profile without a Discord username whose name is a member’s username",
    "Fiches rattachées par nom (pseudo Discord à poser)":
        "Profiles matched by name (Discord username to set)",
    "pseudo absent de Va IG": "username not on Va IG",
    "sans fiche": "no profile",
    "handles hors référentiel": "handles outside the registry",
    "fiches non-Discord masquées": "non-Discord profiles hidden",
    "comptes sans VA masqués": "accounts without a VA hidden",
    "identités hors liste des modèles": "identities outside the model list",
    "exclus": "excluded",
    "fiches à plusieurs VA": "profiles with several VAs",
    "Un compte déclaré sur Discord est sous cette fiche":
        "An account declared on Discord is under this profile",
    "Le pseudo Discord écrit sur la fiche est celui du membre":
        "The Discord username written on the profile is the member’s",
    "VA du serveur qu’aucune fiche ne représente : carte en lecture seule":
        "Server VAs that no profile represents: read-only card",
    "Appartenance au serveur non vérifiée (bot hors ligne)":
        "Server membership not checked (bot offline)",
    "Appartenance au serveur non vérifiée (serveur Va IG invisible pour le bot)":
        "Server membership not checked (the bot cannot see the Va IG server)",
    "Repli : les VA dont l’identité est du marché FR. Le rattachement par pseudo est suspendu.":
        "Fallback: VAs whose identity is on the FR market. Matching by username is paused.",
    "Filtre Discord impossible : page complète affichée.":
        "Discord filter unavailable: showing the full page.",
    "Handles absents du référentiel": "Handles missing from the registry",
    "Saisies illisibles": "Unreadable entries",
    "Identités hors liste des modèles": "Identities outside the model list",
    "Fiches non-Discord masquées": "Non-Discord profiles hidden",
    "Comptes sans VA masqués": "Accounts without a VA hidden",
    "Fiches à plusieurs VA": "Profiles with several VAs",
    "Exclus": "Excluded",
    "hors du serveur Va IG": "not on the Va IG server",
    "identité hors du marché FR": "identity outside the FR market",
    "sans identité": "no identity",
    "entrée illisible dans users.json": "unreadable entry in users.json",
    "Un compte déclaré est banni": "A declared account is banned",
    "Statistiques relevées": "Statistics collected",
    "Pas de statistique relevée": "No statistics collected",
    "Compte banni": "Banned account",
    "Pas encore relevé": "Not collected yet",
    "Compte du référentiel, pas encore relevé par le scrape":
        "Registry account, not collected by the scrape yet",
    "Hors scrape": "Not scraped",
    "Déclaré sur Discord, absent du référentiel : aucune statistique relevée":
        "Declared on Discord, missing from the registry: no statistics collected",
    "Aucun compte Instagram déclaré sur Discord": "No Instagram account declared on Discord",
    "saisie(s) illisible(s)": "unreadable entry(ies)",
    "compte déclaré": "declared account",
    "comptes déclarés": "declared accounts",
    "Comptes déclarés par le VA sur Discord. Lecture seule : pour les gérer ici, crée sa "
    "fiche avec « + Ajouter un VA » et ajoute-lui ces comptes.":
        "Accounts the VA declared on Discord. Read only: to manage them here, create their "
        "profile with « + Add a VA » and add these accounts to it.",
    "Membre du serveur Discord Va IG": "Member of the Va IG Discord server",
    "Plusieurs comptes Discord désignent cette fiche : à vérifier":
        "Several Discord accounts point to this profile: to check",
    "plusieurs VA Discord": "several Discord VAs",
    "Aucun VA du serveur Discord Va IG à afficher.": "No VA of the Va IG Discord server to show.",
}

# Mots GENERIQUES de l'option Discord, traduits par la page elle-meme
# (web_upload._jb_dc_tr), PAS fondus dans TRADUCTIONS : _traduire_html
# compare chaque noeud de texte du site, et « abonnés » est aussi le libelle
# des lignes va-ig3 d'autres pages -- la cle globale les passait a moitie en
# anglais (« followers » a cote de « vues 24h »).
VA_DISCORD_LOCAL = {
    "abonnés": "followers",
    "vues 24 h": "views 24h",
    "vues 7 j": "views 7d",
    "vues 14 j": "views 14d",
}

# --- Favoris automatiques, liste « À vérifier » (web_upload._favoris_auto_html)
# Une carte par reel, une ligne par proposition : « Brut », « Montage »,
# « Caption », chacune avec OK / Non. Le nombre de « OK pour les sûres » est
# dans son propre <span> : la traduction compare le noeud de texte ENTIER.
FAVORIS = {
    "Brut": "Raw",
    "Montage": "Edit",
    "Non": "No",
    "OK pour les sûres": "OK for the sure ones",
    "sûr": "sure",
    "probable": "likely",
}

# Le dictionnaire complet, dans l'ordre : les libelles les plus longs d'abord
# (sinon « Posts » remplacerait le debut de « Posts programmes »).
TRADUCTIONS = {}
for _bloc in (MENU, PAGES, ACTIONS, FORMS, ETATS, AIDES, MARQUES_MONTAGE, EQUIPE, FAVORIS,
              VA_DISCORD):
    TRADUCTIONS.update(_bloc)


def taille():
    """Nombre de paires disponibles (utilise par les tests)."""
    return len(TRADUCTIONS)
