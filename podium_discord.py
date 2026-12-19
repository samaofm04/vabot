"""Le podium de la semaine : un classement des subs, posté chaque lundi.

La semaine court du LUNDI au DIMANCHE, et le message part le lundi suivant :
il récapitule la semaine qui vient de finir, jamais celle en cours.

CE QU'ON COMPTE. « Subs » veut dire ici des clics. Sur Twitter (VA US), depuis
le 06/10/2026 : les clics des liens de tracking OnlyFans des VA, lus dans
MyPuls, et chaque VA est reconnu à son tracking (clé « mesure », voir
_classement_tracking). Ailleurs (Va IG) : les clics venus du marché du serveur
sur les liens GetMySocial — la mesure que le tableau de bord appelle « Clics
US » ou « Clics FR ».

LA LISTE DES LIENS EST LUE EN DIRECT, jamais dans le cache du site. Le cache
`gmsdash_links.json` avait treize liens quand GetMySocial en portait
trente-trois : neuf personnes manquaient, dont celle qui avait fait le plus de
subs de la semaine. Un podium bâti là-dessus payait la mauvaise personne. Si
GetMySocial ne répond pas, on se rabat sur le cache — et le message le DIT.

UNE PERSONNE, PLUSIEURS LIENS. Certains en ont quatre. Leurs clics sont
additionnés en un seul appel : GetMySocial calcule alors le détail par pays
sur l'ensemble, ce qu'une somme de relevés séparés ne sait pas faire (chaque
lien ne rend que son top ~10 de pays, et la traîne se perdait).

LE LIEN « SPAM » COMPTE À PART, comme une personne de plus — c'est la règle
voulue : il porte son propre trafic, il a son propre numéro.

LES NUMÉROS NE BOUGENT JAMAIS. Le classement est anonyme : personne ne doit
lire le prénom d'un autre à côté d'un chiffre. Mais un numéro attribué par le
rang ne voudrait rien dire — on ne se reconnaîtrait pas d'une semaine sur
l'autre. La table personne → numéro est donc gardée dans un fichier, et elle
reprend les anciens numéros de GetMySocial (VA 1 = BO7, VA 2 = Safidy…) pour
que rien ne change pour ceux qui étaient déjà là.

UN RELEVÉ RATÉ N'EST PAS UN ZÉRO. Si GetMySocial ne répond pas pour quelqu'un,
il est mis de côté et le message le dit : un zéro inventé le ferait tomber du
podium, et c'est de l'argent.

LES RÔLES NE SONT PAS POSÉS PAR LE BOT. Rien ne relie un numéro de VA à un
compte Discord, et le bot n'a pas la permission de lire la liste des membres.
Les primes se réclament à la main, comme le bonus du jour.

UN MESSAGE PAR PÉRIODE, ET IL RESTE. Propriétaire, 03/10/2026 : « il reste
fixe et un autre se lance », « que ça reste là, la période après la période,
le truc bouge plus ». Chaque semaine et chaque quinzaine a SON message, jamais
effacé : vivant pendant la période, puis figé sur place sur les chiffres de
la période entière, avec une ligne qui dit que c'est fini. Un message neuf
part ensuite, en dessous. Avant, la semaine finie restait « SEMAINE EN COURS
— Rien n'est joué » avec des chiffres vieux de deux heures, à côté d'un
podium posté à part et mêlé au message de la semaine suivante.

VA IG MONTRE AUSSI LES VA US, POUR LE MOMENT (clé « avec_us » de SERVEURS,
voir là pour couper). Les VA de Twitter y paraissent sous leur vrai libellé
anonyme (« VA 12 ») avec leurs clics US ; l'en-tête dit que le classement
couvre toute l'agence, sans marque FR/US ligne à ligne. Le relevé de
Twitter est repris en mémoire, pas refait.

LES PRIMES DE VA IG VONT AUX TROIS PREMIERS DE CE CLASSEMENT MÊLÉ, VA FR
comme VA US (propriétaire, 03/10/2026 : « les primes elles vont aux 3
meilleurs VA, c'est tout, pas de distinction pour le moment »), s'ils ont
au moins un sub. suivi_va reçoit la liste mêlée, dans l'ordre affiché : un
VA FR gagnant est prévenu dans son ticket au montant de son VRAI rang. Un
VA US n'a pas de ticket sur Va IG ; primé ici, il l'est TOUJOURS aussi sur
Twitter, pour les mêmes subs (le tri mêlé garde l'ordre de Twitter) : le
journal le dit, rang et prime Twitter à l'appui, et laisse au propriétaire
la prime Va IG (en plus, ou à personne : « un seul prix par personne »).
Sans relevé US, ce podium ne sait pas qui sont ses trois premiers : il
attend, comme sans relevé FR. Un VA US sans relevé y décale peut-être les
rangs payés : le podium part (« à confirmer avant de payer »), mais les
annonces privées attendent le relevé complet, puis le podium est corrigé
sur place. Le relevé gardé pour figer reste celui des seuls VA FR (le
relevé US vit en mémoire, voir _releve_us).

LE BOUTON « 🔄 METTRE À JOUR » (clé « bouton_maj », Va IG seulement).
Propriétaire, 03/10/2026 : « mets un truc pour reload a la main », « le
bouton refresh ». Deux heures entre deux relevés, c'est long quand un VA
vient de faire ses subs. Le message vivant de la semaine et les pages
vivantes de la quinzaine portent ce bouton ; un message figé (« terminée »,
podium, semaine ou quinzaine finie) n'en porte jamais : une période finie n'a
plus rien à mettre à jour. Réservé au staff (traiter, plus bas). Le clic
relance rafraichir puis rafraichir_subs sans attendre leur rythme, mais
leurs règles de gel restent maîtresses : un clic le lundi à 3h ne lance pas
la semaine neuve avant le podium. Un seul passage à la fois (_exclusif) :
un clic pendant le tour de la boucle, ou l'inverse, ne poste rien deux fois.

VA THREADS : LES VA DE TWITTER, À LEURS CLICS UNIQUES US + UK (profil
THREADS_ID de SERVEURS). Propriétaire, 13/10/2026, dans l'ordre : le
classement subs de Twitter repris tel quel (« subs_seul », PROFIL_THREADS),
retiré le jour même ; « pour Threads le podium c'est avec des clicks »,
primes 10/5/3 $ comme Twitter ; puis « pour Threads tu écris Threads, pour
Twitter Twitter, anonyme toujours, et pour le click uniquement les clicks
USA UK, et ça unique ». D'où :
  - les VA de Twitter, leurs liens (EQUIPES_VA), leurs numéros (registre
    des trackings, _par_tracking), affichés « Threads 12 » (clé « libelle ») ;
  - leurs clics vers OnlyFans, dédoublonnés (« button_clicks » de
    GetMySocial, gms.boutons_par_pays), des seuls US et UK (mesure
    « gms_bouton ») — ni les vues de la page, ni les trackings MyPuls ;
  - le podium de la semaine dans « ─│🏆┤-podium », le classement de la
    quinzaine, avec l'all-time, dans « ─│📊┤-l-clicks » (à la place du report
    JESSY LE RETOUR, qui y montrait noms et pseudos) ;
  - ni bonus du jour, ni synchro des liens, ni suivi des VA (clé
    « vitrine ») : Threads ne fait qu'afficher. Ses VA ont depuis leurs liens
    et leurs tickets : suivi_va annonce la prime dans le ticket du gagnant,
    avec l'adresse donnée au bouton 💳 du ticket (clé « bouton_usdc ») --
    Bowser ne lit aucun message.
Sa mesure n'étant pas celle de Twitter ni de Va IG, Threads relève lui-même :
un appel GetMySocial par VA et par passage (deux heures pour la semaine, une
heure pour la quinzaine, une fois par jour pour l'all-time).

LE THÈME MARIO (clé « theme », Va IG seulement). Propriétaire, 03/10/2026 :
« tu penses y'a moyen de faire un theme Mario pour tout ca », puis « vas-y ».
« Grand Prix des subs » pour la semaine, « Championnat des subs » pour la
quinzaine, les têtes de Mario, Luigi et Peach aux trois premières places
(emojis du serveur, posés par _assurer_emojis ; 👑 ⭐ 🍄 tant qu'ils
manquent), 🪙 à la place du 💰, une vignette du site en haut à droite, le
bouton « Relancer la course ». Rien d'autre ne bouge : mêmes chiffres, mêmes
primes, mêmes avertissements, même pied. Sans la clé, le message d'avant.
Un message figé relit la liste des têtes juste avant son rendu
(_tetes_sures) : il ne gardera jamais pour toujours une tête disparue.

Ce que podium.json en retient :
  vivants[gid]       semaine, message, vu, dernier (relevé gardé pour figer
                     sans GetMySocial), termine (le lundi, « terminée » déjà dit)
  postes["gid:lundi"]   le message du podium (celui de la semaine, figé)
  figes[gid][lundi]     historique des semaines figées (mode podium, reposte
                        ou sans_podium ; ping = la mention @everyone,
                        ping_a_refaire si Discord l'a refusée en passant ;
                        primes_attente = le relevé FR du podium, tant que
                        ses annonces privées attendent le relevé US complet)
  subs[gid]          saison, messages (les pages), vu, dernier
  subs_a_figer[gid][debut]  quinzaine finie pas encore figée (essais, depuis ;
                        pages/faites une fois calculées, pour reprendre sans
                        relever GetMySocial une seconde fois ; sans_bouton
                        quand le bouton 🔄 de ses pages est déjà retiré)
  subs_figes[gid][debut]    historique des quinzaines figées

Et podium_emojis.json : {gid: {nom: id}} des têtes du thème sur chaque
serveur, plus _essais[gid] (jour du dernier passage chez Discord, et l'échec
s'il y en a eu un) — un essai par jour au plus.
"""
from __future__ import annotations

import base64
import contextlib
import contextvars
import datetime as dt
import functools
import hashlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import safe_json

DATA_DIR = Path(__file__).resolve().parent / "data"
ETAT_FICHIER = DATA_DIR / "podium.json"
CONFIG_FICHIER = DATA_DIR / "podium_config.json"
NUMEROS_FICHIER = DATA_DIR / "podium_numeros.json"
LIENS_CACHE = DATA_DIR / "gmsdash_links.json"

SALON_PODIUM = "─│🏆┤-podium"
SALON_SUBS = "─│📊┤-subs"
# Le salon du classement subs de Twitter et de Threads, tel qu'il s'appelle
# depuis que le propriétaire l'a redécoré : sous l'ancien nom, il n'était
# retrouvé que par son nom nu, et le journal le redisait à chaque passage
# (« salon « ─│📊┤-subs » retrouvé sous le nom « ─│👤┤-subs » », 13/10/2026).
SALON_SUBS_VA = "─│👤┤-subs"
SALON_BONUS = "─│💸┤-bonus-journalier"
# Propriétaire, 25/10/2026, devant le bonus d'une autre agence : « comme
# ça », 5 / 3 / 2 $ (avant : 7,50 / 5 / 3,50)
PRIMES_JOUR = [5.00, 3.00, 2.00]
#: le barème d'une journée d'avant le 25/10 : un bonus réécrit (les bonus du
#: 20 au 24/10 passés en abonnés) garde ce qu'il promettait ce jour-là
PRIMES_JOUR_AVANT = [7.50, 5.00, 3.50]
DEBUT_BAREME_JOUR = dt.date(2026, 10, 25)
#: le minimum pour toucher la prime du jour, depuis le 25/10/2026 —
#: propriétaire : « il faut faire au moins 40 subs pour la prime
#: quotidienne » (Twitter, Instagram), « au moins 400 clics US » (Threads,
#: le « US » de ses lignes). Une place en dessous reste affichée, sans prime.
#: TRUST INSTAGRAM : 20 depuis le bonus du 12/11/2026 (propriétaire : « aussi
#: pour ig met la prime quotidienne à 20 sub »).
MINIMUM_JOUR = {"1445108485090971710": 40, "1488331963575177247": 20,
                "1498948161039896586": 400}
#: Le minimum d'AVANT un changement : {serveur: [(premier jour du minimum
#: suivant, minimum d'avant)]}. Comme le barème, le minimum est celui du JOUR
#: du bonus : jusqu'à midi, _bonus_veille réédite le bonus de la veille, et
#: celui du 11/11 de TRUST INSTAGRAM serait passé de « min. 40 » à « min. 20 »
#: sous les yeux des VA, une place sans prime devenant payée après coup.
MINIMUM_JOUR_AVANT = {"1488331963575177247": [(dt.date(2026, 11, 12), 40)]}


def minimum_jour(gid: Optional[str], jour: dt.date) -> int:
    """Le minimum de la prime du jour sur ce serveur, tel qu'il valait ce
    jour-là (0 avant le 25/10/2026 : pas de minimum)."""
    if jour < DEBUT_BAREME_JOUR:
        return 0
    g = str(gid or "")
    for suivant, avant in sorted(MINIMUM_JOUR_AVANT.get(g) or []):
        if jour < suivant:
            return int(avant)
    return int(MINIMUM_JOUR.get(g, 0))
ALLTIME_FICHIER = DATA_DIR / "podium_alltime.json"
ALLTIME_DEPUIS = "2024-01-01"     # avant les premiers liens : « depuis toujours »
# Les espaces GetMySocial qui portent des liens de VA. Il y en a DEUX : les
# anciens liens vivent dans « JESSY LE RETOUR », les nouveaux sont generes
# dans « EMY TWITTER ». N'en lire qu'un rendait l'autre invisible au
# classement — quelqu'un aurait travaille sans jamais apparaitre.
EQUIPES_VA = ["tm_6a0e4739bfa0c238f20a8bf5",   # JESSY LE RETOUR
              "tm_6ab46ebb11a0232c11211b1a"]   # EMY TWITTER
EQUIPE_VA = EQUIPES_VA[0]                      # garde l'ancien nom lisible

# Les serveurs ou le podium, les subs et le bonus sont publies, et CE QUE
# chacun compte. Threads n'a longtemps rien eu (des chiffres de Twitter y
# seraient passes pour ceux des VA Threads) ; depuis le 13/10/2026, a la
# demande du proprietaire, il a le podium de la semaine aux clics des VA de
# Twitter (« Marche US », les « VA n » de Twitter), et rien d'autre.
# Va IG (serveur FR, proprietaire 03/10/2026 : « lance le truc des subs comme
# pour Twitter avec le numero du VA », « fais aussi le podium », primes
# « comme Twitter ») a SES liens, SES pays et ses numeros « Amelia VA 3 » --
# les memes que le nom du ticket et le lien (liens_fr.numero_va).
TWITTER_ID = "1445108485090971710"
#: Propriétaire, 02/11/2026 : les liens de Twitter ne vont plus que chez Lia
#: (liens_va.LIA_SEULE), « retire les subs additionnés de l'autre chaîne, garde
#: que les subs de Lia », « ne change pas les dashboards d'avant » ; puis « mets
#: juste les subs de Seren qui ont fait hier le 1, c'est tous les mecs du 1 ».
#: Les trackings de Seren comptent jusqu'à ce jour INCLUS et plus après : la
#: quinzaine du 01/11 garde les subs Seren du 01/11, la semaine du 02/11 et les
#: bonus des jours suivants n'en ont aucun ; une période finie avant (semaines
#: et quinzaines d'avant, all-time) ne change pas. "" : Seren comptée partout.
#: Propriétaire, 03-04/11/2026 : « tu peux leur compter les subs », « même si
#: y a que Lia », puis Seren retirée de MyPuls et « remets-les » : ses subs
#: relevés du 01 au 03/11 comptent (RELEVE_SEREN, plus bas) ; plus de coupure.
TWITTER_SEREN_JUSQUAU = ""
PAGE_SEREN = "seren.vale"
VA_IG_ID = "1505418484052394004"
THREADS_ID = "1498948161039896586"         # verif_discord.THREADS_ID
AGENCY_IG_ID = "1488331963575177247"       # verif_discord.AGENCY_IG_ID
#: Le classement subs de la quinzaine que Threads a montré le 13/10/2026 au
#: matin, avant son podium aux clics (voir le commentaire dans SERVEURS) :
#: gardé pour le jour où il le redemande.
PROFIL_THREADS: Dict[str, Any] = {"reprend": TWITTER_ID, "subs_seul": True,
                                  "bot": "Bowser", "bonus": False}

SERVEURS: Dict[str, Dict[str, Any]] = {
    TWITTER_ID: {"equipes": None,                # podium_config, sinon EQUIPES_VA
                 "pays": ("US",), "marche": "US", "source": "Twitter 🐦",
                 "bot": "Luigi", "fr": False, "bonus": True, "minutes": None,
                 "alltime": None,                # ALLTIME_FICHIER
                 # Propriétaire, 06/10/2026 : « compte uniquement que les clics
                 # sur inflow », pour les seuls VA US. Les clics des liens de
                 # tracking (MyPuls), plus ceux de GetMySocial ; « pays » ne sert
                 # plus qu'au relevé GetMySocial que Va IG garde de ces VA. Voir
                 # _classement_tracking. POUR REVENIR AUX CLICS GETMYSOCIAL :
                 # retirer cette clé, rien d'autre.
                 "mesure": "tracking",
                 # Le classement de la QUINZAINE en vrais abonnés OF (MyPuls,
                 # subscribers_period), plus en visites. Propriétaire, 19/10/2026,
                 # devant « VA 43 — 711 subs » (711 clics, 84 abonnés) : « là
                 # c'est un classement de subs pas de clics tu vois », puis
                 # « faut additionner les subs du même tracking de Solen et
                 # Emy » : les trackings du registre, Emy et sa variante Seren,
                 # comme pour les clics. Le podium de la semaine et le bonus du
                 # jour gardent les clics. POUR REVENIR : retirer la clé.
                 "mesure_subs": "tracking_abonnes",
                 # … et le podium de la SEMAINE et le bonus du jour aussi.
                 # Propriétaire, 24/10/2026, devant « VA 41 — 1469 subs »
                 # (des clics, affichés « subs ») : « j'ai l'impression que
                 # c'est faux pour le calcul de la semaine ». Les primes de la
                 # semaine et du jour vont donc aux abonnés. Lu par
                 # _mesure_podium (podium, bonus, primes retenues). POUR REVENIR AUX CLICS :
                 # retirer la clé.
                 "mesure_podium": "tracking_abonnes",
                 # … et sans « 🌐 all-time » : MyPuls ne voit plus le compte de
                 # Jessye, et les abonnés d'avant le passage sur Emy (06/10)
                 # manquent à 26 VA sur 62 (leurs clics, eux, étaient gardés
                 # au registre). Un total « depuis toujours » serait faux pour
                 # eux. Lu par pages_subs et rafraichir_subs.
                 "alltime_subs": False,
                 # « 👀 Pseudos » sous le classement de la quinzaine, comme sur Va
                 # IG : le staff y lit, en privé, qui est derrière chaque « VA n »
                 # (propriétaire, 19/10/2026 : « mets des yeux pour que je check
                 # les pseudos de qui est qui »). Sans le 🔄 de Va IG. POUR LE
                 # RETIRER : False (pas la clé retirée : le bouton déjà posé
                 # s'en va alors à la prochaine édition).
                 "bouton_pseudos": True,
                 # « 📈 Mes stats » dans les tickets, comme Threads : en privé les
                 # clics de ses liens ET ses abonnés (propriétaire, 21/10/2026 :
                 # « en privé les clics et subs »). Clics au marché du serveur (US).
                 "mes_stats": True,
                 # L'adresse USDC se donne au bouton « 💳 Mon adresse USDC » du
                 # ticket (tickets_discord.boutons_va), et non plus par message :
                 # Luigi et Bowser ne lisent aucun message (REST seul, sans
                 # Message Content). Audit du 20/10/2026 : « envoie un message
                 # à @Bowser avec ton adresse » n'avait rien enregistré, les
                 # primes Threads du 12-18/10 sont parties « sans adresse ». Lu
                 # par _reclamer_prime (podium et bonus).
                 "bouton_usdc": True,
                 # 04/11/2026 : Solana ou Ethereum (tickets_discord, menu v2)
                 "usdc_reseaux": True,
                 # le nom exact du salon du classement subs (voir _salon_subs)
                 "salon_subs": SALON_SUBS_VA},
    # Va Threads : SES VA, à leurs liens Threads (EMY THREADS, « Threads VA 61
    # @pseudo », le numéro du ticket), comptés à leurs clics uniques US + UK :
    # le podium de la semaine dans « ─│🏆┤-podium », le classement de la
    # quinzaine dans « ─│📊┤-l-clicks ». Jusqu'au 14/10/2026 il comptait les
    # liens de Twitter sous les numéros du registre ; le propriétaire : « garde
    # que ceux du même groupe », « genre le truc simple de base ».
    THREADS_ID: {"equipes": ["tm_6ab51e03b299b7e3ba6ff7bf"],   # EMY THREADS (liens_va)
                 # Proprietaire, 13/10/2026 : « uniquement les clicks USA UK, et
                 # ca unique » -- les clics vers la page de destination,
                 # dedoublonnes (gms.boutons_par_pays), des seuls US et UK
                 "pays": ("US", "GB"), "marche": "US + UK", "mesure": "gms_bouton",
                 "source": "Threads 🧵", "bot": "Bowser", "fr": False,
                 # « pour Threads tu ecris Threads, pour Twitter Twitter, anonyme
                 # toujours » : « Threads 12 », le numero du VA 12 de Twitter
                 "unite": "clics", "libelle": "Threads",
                 # le numéro dans le nom du lien (entites_liens_va), celui du
                 # ticket : ni registre des trackings, ni table au nom du lien
                 "numeros_liens": True,
                 # « je veux pas les trucs là » (13/10/2026, les ⚠️ sous la
                 # quinzaine) : ni « sans relevé », ni « trackings partagés »,
                 # ni « liste non rafraîchie » dans les messages de Threads.
                 # Ils restent au journal (_taire_avert)
                 "sans_avertissements": True,
                 # ni bonus du jour, ni synchro des liens, ni suivi des VA : ce
                 # serveur ne fait qu'afficher (vitrine)
                 # le bonus du jour depuis le 25/10/2026 (propriétaire : « mets
                 # le truc quotidien pour Threads, IG et Twitter »), en clics :
                 # embed_bonus. Toujours vitrine : ni synchro, ni suivi des VA
                 "bonus": True, "vitrine": True,
                 # le podium de la semaine toutes les deux heures, le classement
                 # de la quinzaine (salon -l-clicks) toutes les heures
                 # toutes les heures depuis le 25/10/2026 (podium au format du
                 # bonus, minuteur horaire) : avant, deux heures pour le quota
                 # GetMySocial (un appel par VA, les liens internes par 20)
                 "minutes": 60, "minutes_subs": 60,
                 # « 👀 Pseudos » sous la quinzaine, comme Twitter (propriétaire,
                 # 19/10/2026 : « aussi threads refais ») : « Threads n » →
                 # le pseudo de sa fiche liens_va, pour le staff, en privé
                 "bouton_pseudos": True,
                 # l'adresse USDC au bouton du ticket, comme Twitter (Bowser ne
                 # lit pas les messages non plus)
                 "bouton_usdc": True,
                 # 04/11/2026 : Solana ou Ethereum (tickets_discord, menu v2)
                 "usdc_reseaux": True,
                 # LA QUINZAINE (salon -l-clicks) seulement, propriétaire
                 # 21/10/2026 : « add ici les va ig aussi uniquement les click
                 # threads = ig pour le moment c'est meta, prend leur click et
                 # aussi met à côté le globale, et c'est compté USA, United
                 # Kingdom et Canada », puis « je veux avoir us : et le gbl : »,
                 # « US + UK + Canada pour tous ». Les VA de Va IG (« Instagram
                 # VA n », leurs liens de liens_va_fr.json) rejoignent ce
                 # classement-là, à leurs clics, pas à leurs abonnés : une
                 # exception voulue à « chaque serveur ses VA » (14/10). Chaque
                 # ligne dit « US : n · GBL : n » (GBL : tous pays), et plus de
                 # 🌐 all-time (« 43 all-time » pour 66 clics). Le podium de la
                 # semaine et ses primes gardent US + UK et les seuls VA Threads.
                 # Le même jour : « Threads VA 023 » plutôt qu'« Instagram VA
                 # 23 » (_libelle_va_ig).
                 # Voir _quinzaine_us_gbl. POUR REVENIR : retirer ces cinq clés.
                 # Les VA de Va IG en sont ressortis le 10/11/2026 (« Threads
                 # y a que Threads ») : VA_IG_SUR_THREADS.
                 "quinzaine_va_ig": True, "pays_subs": ("US", "GB", "CA"),
                 "marche_subs": "US + UK + CA", "us_gbl": True, "alltime_subs": False,
                 # « 📈 Mes stats » à la place de « 📈 Mes subs » dans les
                 # tickets (propriétaire, 21/10/2026 : « pour mes sub change
                 # et mets mes stats, ça montre les sub et click ») : les
                 # abonnés de subs_va ET les clics de son lien, sur les mêmes
                 # périodes, comptés comme la quinzaine (« US : n · GBL : n »).
                 # Lu par subs_va.texte et tickets_discord (libellé). POUR LE
                 # DONNER À TWITTER : la même clé dans son profil.
                 "mes_stats": True,
                 # sur chaque ligne de la quinzaine, après US / GBL : « 🌐 n
                 # all-time click » (propriétaire, 21/10/2026). Ses abonnés n'y
                 # sont pas : « mets pas les subs, uniquement dans leur ticket
                 # perso quand il tape Mes stats ». Voir _alltime_clics.
                 "alltime_clics": True,
                 # les VA de Twitter aussi, lus dans JESSY LE RETOUR et EMY TWITTER
                 # (leurs liens rattachés à leur numéro par leur tracking, comme au
                 # podium de Twitter) : « Threads VA 1nn ». Voir _entites_jessye.
                 "quinzaine_jessye": True,
                 # un fichier neuf : l'ancien (podium_alltime_threads.json) range
                 # sous « Threads 12 » les totaux des liens de Twitter du VA 12 ;
                 # repris, ils seraient passés au VA Threads n° 12
                 "alltime": "podium_alltime_threads_liens.json",
                 "salon_subs": "─│📊┤-l-clicks"},
    VA_IG_ID: {"equipes": ["tm_6ac06401e06eabe3b9ef45f6"],   # VA IG DISCORD (liens_fr.EQUIPE)
               # le marche FR : les memes pays que le report des clics (clickrecap.MARCHES)
               "pays": ("FR", "BE", "CH", "LU", "MC"), "marche": "FR",
               "source": "Instagram 📸", "bot": "Luigi", "fr": True,
               # pas de salon bonus sur Va IG ; deux heures entre deux releves :
               # un appel GetMySocial par VA, et le quota est partage avec le site
               # le podium (clics GetMySocial, un appel par VA) toutes les deux
               # heures, la quinzaine (vrais abonnés, MyPuls) chaque heure :
               # « chaque heure les subs », propriétaire, 25/10/2026
               # le podium de la semaine aux VRAIS abonnés (OF + MYM, subs_va),
               # comme la quinzaine : propriétaire, 27/10/2026, devant « 208
               # subs » pour un lien d'environ 200 clics, « c'est impossible » ;
               # « Oui, vrais subs », minimum « 100 comme les autres ». Avant :
               # les clics FR de GetMySocial, affichés « subs ». Un VA tient
               # une ligne par model : un seul prix par personne, le suivant
               # passe au VA suivant (primes_semaine). Chaque heure : plus
               # d'appel GetMySocial par VA. POUR REVENIR : retirer
               # « mesure_podium » et « un_prix_par_personne », minutes 120.
               "mesure_podium": "abonnes", "un_prix_par_personne": True,
               "bonus": False, "minutes": 60, "minutes_subs": 60,
               "alltime": "podium_alltime_va_ig.json",
               # TEMPORAIRE. Avec trois VA, le podium et les subs de Va IG avaient
               # l'air vides. Proprietaire, 03/10/2026 : « pour les subs mais aussi
               # le mec du US, comme ca ca fait comme si y'a des vrais mecs », « mets
               # les VA US aussi », « juste pour le moment, je te dirai pour couper
               # plus tard ». Les VA de Twitter (« VA 7 », clics US) s'affichent
               # alors a cote des VA FR, partout sur Va IG. Les primes vont aux
               # trois premiers de ce classement mele, VA US compris (meme jour :
               # « les primes elles vont aux 3 meilleurs VA, c'est tout, pas de
               # distinction pour le moment ») ; un VA US prime ici l'est toujours
               # aussi sur Twitter (memes subs) : sa prime Va IG reste a trancher
               # par le proprietaire, le journal la lui pose.
               # Il voulait aussi les faire passer pour des VA « Alicia » :
               # refuse, ce serait preter le travail d'un VA a un autre sur un
               # classement qui paie. Compromis annonce : leur vrai libelle
               # (« VA 12 »), un en-tete « toute l'agence », aucune marque FR/US
               # ligne a ligne. POUR COUPER : retirer cette cle, rien d'autre (sans
               # elle, chaque message redevient exactement celui d'avant, et les
               # primes celles des seuls VA FR).
               # COUPÉ le 14/10/2026 (propriétaire : « pour le podium et les
               # clics, garde que ceux du même groupe », « pour les 3 groupes ») :
               # Va IG ne classe plus que ses VA. Remettre « "avec_us": True »
               # pour les ravoir.
               # Le nom des VA US sur Va IG : ils travaillent Jessye, et Amelia
               # EST Jessye sur le marche FR (proprietaire, 03/10/2026 : « c'est
               # la meme personne », « ou sinon ecris Jessye »). « Jessye VA 12 »
               # et pas « Amelia VA 12 » : Amelia a ses propres numeros FR, un
               # vrai « Amelia VA 12 » se serait cru sur le podium.
               "nom_us": "Jessye",
               # Ce que les VA lisent : « Instagram VA 43 », plus « Amelia VA
               # 43 » ni « Jessye VA 28 » (proprietaire, 13/10/2026 : « tu peux
               # ecrire Instagram a la place de Jessye etc. », comme « Threads n »
               # sur Threads). Les numeros restent ceux des liens, quitte a ce
               # que deux models aient chacune leur « VA 2 » (son choix).
               # L'AFFICHAGE seul (_marque) : totaux all-time et primes gardent
               # leurs cles. POUR COUPER : retirer cette cle.
               "marque": "Instagram",
               # Le classement de la QUINZAINE en vrais abonnés (OF + MYM des
               # trackings au nom du VA, subs_va), plus en clics FR.
               # Propriétaire, 15/10/2026, devant « Instagram VA 11 — 181 subs »
               # quand « Mes subs » disait 2 : « les vrais abonnés ». Le podium
               # de la semaine garde sa mesure. POUR REVENIR : retirer la clé.
               "mesure_subs": "abonnes",
               # « 👀 Pseudos » sous le classement de la quinzaine : le staff y
               # lit, en privé, le pseudo derrière chaque « Instagram VA n »
               # (« eux ils voient pas les pseudos, moi si »).
               "bouton_pseudos": True,
               # Le bouton « 🔄 Mettre à jour » sous les messages VIVANTS (proprietaire,
               # 03/10/2026 : « mets un truc pour reload a la main », « le bouton
               # refresh ») : deux heures entre deux releves, le staff veut voir les
               # subs tout de suite. Lu par _boutons et traiter seulement. POUR LE
               # RETIRER : False, pas la cle retiree. False enleve aussi le bouton des
               # messages deja postes, a leur prochaine edition ; sans la cle, rien
               # n'est envoye a Discord (Twitter, a l'octet pres comme avant) et un
               # bouton deja pose resterait.
               "bouton_maj": True,
               # L'habillage « Mario Kart » du podium et du classement subs.
               # Proprietaire, 03/10/2026 :
               # « tu penses y'a moyen de faire un theme Mario pour tout ca »,
               # puis « vas-y » (les bots s'appellent deja Mario, Luigi,
               # Peach…). Voir THEMES : titres, couleurs, vignette, tetes des
               # personnages au top 3, bouton « Relancer la course ».
               # Les chiffres, les primes, les avertissements et le pied ne
               # changent pas. POUR LE RETIRER : enlever cette cle ; chaque message
               # redevient celui d'avant, a l'octet pres, au passage suivant (les
               # messages deja figes gardent leur habillage).
               # RETIRÉ le 14/10/2026 (propriétaire : « pour Va IG fais plus le
               # thème Mario, mets les trucs et tout comme les autres ») : la clé
               # éteint aussi le menu des VA (theme_mario.actif). Pour le
               # rallumer : « "theme": "mario" ».
               },
    # Agency VA INSTAGRAM (22/10/2026), « comme Twitter », servi par Wario.
    # Propriétaire : podium, bonus, quinzaine et primes « oui, tout de suite »,
    # AUX SUBS (« Instagram VA 12 — 56 subs · 🌐 56 all-time ») ; les liens de
    # ses VA dans EMY IG, chacun direct vers son tracking Emy (liens_va). Rien
    # n'y est posté tant que le serveur n'est pas dans verif_discord.
    # SERVEURS_EXTRA (la boucle du podium ne parcourt qu'eux) : « 📈 Mes stats »
    # des tickets marche avant.
    AGENCY_IG_ID: {"equipes": ["tm_6ada83b07218da6450e65862"],   # EMY IG (liens_va)
                   "pays": ("US",), "marche": "US", "source": "Instagram 📸",
                   "bot": "Wario", "fr": False, "unite": "subs",
                   # « Instagram VA 12 » : la clé des VA partis (_partis) et
                   # la lecture des pages figées (_ligne_affichee)
                   "libelle": "Instagram VA",
                   # la semaine et le bonus (qui paient) : ses VA ; la
                   # quinzaine : ses VA ET ceux de Youl4b (Twitter), en trois
                   # lignes depuis le 24/10/2026 (« je parle de VA de
                   # Youl4b »), plus que ses VA depuis le 10/11/2026 (« les IG
                   # y a que IG ») : subs_va.YOULAB_SUR_AGENCY. Voir
                   # subs_va.classement_agency
                   "mesure": "agency_abonnes", "mesure_subs": "agency_quinzaine",
                   "bonus": True, "minutes": None,
                   "alltime": "podium_alltime_agency_ig.json",
                   # ses salons, les noms de Twitter (créés le 23/10/2026 dans
                   # 📣 ANNONCES ET SUIVI, droits de « 📈 performances-va » :
                   # lecture seule pour les VA). Propriétaire : « range les
                   # nouveaux trucs »
                   "salon_podium": "🏆・classement",
                   "salon_bonus": "💰・bonus-journalier",
                   "salon_subs": "📈・subs",
                   "bouton_pseudos": True, "bouton_usdc": True,
                   # « 📈 Mes stats » : ses abonnés (subs_va) et les clics de
                   # son lien, en privé, comme Twitter et Threads
                   "mes_stats": True},
}


def _profil(gid: Optional[str] = None) -> Dict[str, Any]:
    """Ce que compte ce serveur. Sans serveur (pages du site, anciens appels) :
    Twitter, comme avant. Un profil qui « reprend » un autre serveur (Threads)
    hérite de tout ce qu'il ne dit pas lui-même, relu à chaque appel."""
    p = SERVEURS.get(str(gid or "")) or SERVEURS[TWITTER_ID]
    src = p.get("reprend")
    if src and src != str(gid or "") and src in SERVEURS:
        return {**SERVEURS[src], **p}
    return p


def subs_seulement(gid: Optional[str]) -> bool:
    """Ce serveur n'a que le classement de la quinzaine (Threads) : ni podium
    de la semaine, ni bonus du jour, ni primes. La boucle de web_upload le
    lit, et chaque entrée du podium et du bonus le vérifie aussi : un appel
    venu d'ailleurs ne posterait pas un podium que personne n'a voulu."""
    return bool((SERVEURS.get(str(gid or "")) or {}).get("subs_seul"))


def podium_seulement(gid: Optional[str]) -> bool:
    """Ce serveur n'a que le podium de la semaine (Threads, aux clics) : ni
    classement de la quinzaine, ni bonus du jour, ni synchro des liens, ni
    suivi des VA. La boucle de web_upload le lit ; la quinzaine et le bonus
    le vérifient aussi à leur entrée."""
    return bool((SERVEURS.get(str(gid or "")) or {}).get("podium_seul"))


def vitrine(gid: Optional[str]) -> bool:
    """Ce serveur ne fait qu'afficher (Threads) : podium et quinzaine, mais ni
    synchro des liens GetMySocial, ni suivi des VA -- ses VA sont ceux de
    Twitter, leurs liens et leurs tickets vivent là-bas. Lu par la boucle de
    web_upload."""
    return bool((SERVEURS.get(str(gid or "")) or {}).get("vitrine"))


def _unite(gid: Optional[str]) -> str:
    """Le mot du podium : « subs » (Twitter, Va IG) ou « clics » (Threads)."""
    return str(_profil(gid).get("unite") or "subs")


def _repris_de(gid: Optional[str]) -> str:
    """Le serveur dont celui-ci reprend les chiffres, ou ""."""
    src = str((SERVEURS.get(str(gid or "")) or {}).get("reprend") or "")
    return src if src and src != str(gid or "") and src in SERVEURS else ""


def _reclamer_prime(pf: Dict[str, Any], tete: str, rang: str) -> str:
    """La consigne « Pour recevoir ta prime / ton bonus ». Twitter et Threads
    (clé « bouton_usdc ») : l'adresse au bouton du ticket, que suivi_va met
    sous l'annonce privée de la prime, et le rang écrit dans le ticket pour
    qui paie à la main. Va IG (tickets du bot principal, sans ce bouton) : la
    phrase d'avant, mot pour mot."""
    if pf.get("bouton_usdc"):
        reseau = "Solana ou Ethereum" if pf.get("usdc_reseaux") else "réseau Solana"
        return (f"{tete} enregistre **ton adresse USDC ({reseau})** avec le bouton "
                "**💳 Mon adresse USDC** du message épinglé de **ton espace perso** "
                f"(une fois suffit, elle est gardée), puis écris-y **{rang}**.")
    return (f'{tete} envoie un message à **@{pf["bot"]}** dans **ton espace perso** '
            f"avec **{rang}** et **ton adresse USDC (réseau Solana)**.")


PRIMES = [10.0, 5.0, 3.0]
#: le minimum pour toucher la prime de la SEMAINE (propriétaire, 25/10/2026 :
#: « minimum 100 subs / semaine », Twitter et Instagram). Une place en dessous
#: reste affichée, sans prime, et suivi_va ne l'annonce pas (prime_semaine_due).
MINIMUM_SEMAINE = {"1445108485090971710": 100, "1488331963575177247": 100,
                   # Threads, depuis le 27/10/2026 : « 1000 clics US » — comparés
                   # aux clics que son podium affiche (US + UK). Avant : 1, et
                   # « Threads 92 — 1 clics → 5$ » aurait été payé.
                   "1498948161039896586": 1000,
                   # Va IG, depuis le 27/10/2026 : « 100 comme les autres »
                   "1505418484052394004": 100}


def prime_semaine_due(gid: Optional[str], ligne: Dict[str, Any]) -> bool:
    """La place de `ligne` est-elle payée cette semaine ? Pas la ligne des
    comptes internes, pas sous le minimum de la semaine du serveur."""
    if ligne.get("interne"):
        return False
    # jamais à 0, minimum ou pas (Va IG le disait déjà le 03/10 : « Amelia VA 3
    # — 0 subs · 💰 3$ »)
    n = int(ligne.get("clics") or 0)
    return n > 0 and n >= int(MINIMUM_SEMAINE.get(str(gid or ""), 0))


def _personne_fr(ligne: Dict[str, Any]) -> str:
    """Qui tient cette ligne de Va IG : l'uid porté par son numéro dans sa model
    (liens_fr.NUMEROS, le même fichier que suivi_va._annoncer_primes_fr)."""
    import liens_fr
    numeros = safe_json.load(liens_fr.NUMEROS, default={}) or {}
    model, n = str(ligne.get("model") or ""), int(ligne.get("numero") or 0)
    uid = next((u for u, v in (numeros.get(model) or {}).items() if int(v) == n), None)
    return str(uid) if uid else f"{model}:{n}"


def primes_semaine(gid: Optional[str], lignes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """La prime de chaque ligne, dans l'ordre du classement : {prime, rang,
    raison}. Les PRIMES vont aux premiers qui y ont droit (prime_semaine_due) ;
    sur un serveur « un_prix_par_personne » (Va IG : une ligne par model), une
    personne déjà primée laisse le prix suivant à la personne suivante
    (propriétaire, 27/10/2026 : fahnih 1re et 2e ligne → priscah 5 $, Lumière
    3 $). raison : « minimum », « un_seul_prix », « » (hors des prix)."""
    par_personne = bool(_profil(gid).get("un_prix_par_personne"))
    out: List[Dict[str, Any]] = []
    donnes: set = set()
    for x in lignes:
        k = sum(1 for y in out if y["prime"])
        if k >= len(PRIMES):
            out.append({"prime": None, "rang": None, "raison": ""})
        elif not prime_semaine_due(gid, x):
            out.append({"prime": None, "rang": None, "raison": "minimum"})
        elif par_personne and _personne_fr(x) in donnes:
            out.append({"prime": None, "rang": None, "raison": "un_seul_prix"})
        else:
            if par_personne:
                donnes.add(_personne_fr(x))
            out.append({"prime": PRIMES[k], "rang": k, "raison": ""})
    return out
# Le nom du bot que les membres voient change : « Siri » jusqu'au 03/10/2026,
# « Luigi » depuis (son application s'appelle SEVEN dans le portail Discord, un
# nom que personne ne peut mentionner). Un VA envoye chercher « @Siri » ne
# trouvait plus personne. Le nom a mentionner se lit donc dans le profil du
# serveur, SERVEURS[gid]["bot"] -- jamais ecrit en dur dans un message.
MEDAILLES = ["🥇", "🥈", "🥉"]
COMBIEN_AFFICHES = 15
HEURE_POST = 9          # lundi, heure française
MINUTES_LIVE = 60       # entre deux rafraîchissements du message vivant
# À HEURE FIXE (propriétaire, 25/10/2026 : « il faut que chaque heure les subs
# se mettent à jour, avec un timer », « pour tous les classements subs ») : un
# message est à refaire dès que son dernier passage est d'avant le début du
# créneau en cours, calé sur l'horloge de Paris (hh:00 pour une heure, les
# heures paires pour deux). « 60 min après le dernier passage » dérivait d'un
# passage à l'autre, et le minuteur affiché (ligne_minuteur) aurait menti. La
# boucle du site se réveille aux dizaines de minutes de l'horloge.
# POUR REVENIR : HEURE_FIXE = False (rythme d'avant), MINUTEUR = False (textes
# d'avant, « mis à jour plusieurs fois par jour »). Les suites qui vérifient
# la mécanique d'avant (gel, lundi, Va IG mêlé) les coupent ; la nouvelle a
# les siennes (tests_minuteur.py).
HEURE_FIXE = True
MINUTEUR = True


def _decalage_paris(t: float) -> float:
    try:
        from zoneinfo import ZoneInfo
        off = dt.datetime.fromtimestamp(t, ZoneInfo("Europe/Paris")).utcoffset()
        return off.total_seconds() if off else 0.0
    except Exception:                                        # noqa: BLE001
        return 0.0


def debut_creneau(minutes: int, t: Optional[float] = None) -> float:
    """L'heure (epoch) où a commencé le créneau de `minutes` en cours."""
    t = time.time() if t is None else float(t)
    m = max(1, int(minutes)) * 60
    off = _decalage_paris(t)
    return ((t + off) // m) * m - off


def a_refaire(vu: Any, minutes: int, t: Optional[float] = None) -> bool:
    """Le message passé à `vu` (epoch) est-il d'avant le créneau en cours ?"""
    if not HEURE_FIXE:
        return (t or time.time()) - float(vu or 0) >= int(minutes) * 60
    return float(vu or 0) < debut_creneau(minutes, t)


def ligne_minuteur(minutes: int) -> str:
    """« 🔄 Prochaine mise à jour dans 42 minutes · mis à jour à 14:00 » : les
    deux heures en horodatage Discord, que chacun lit dans son fuseau et que
    Discord fait vivre tout seul. À l'heure du module (_maintenant) : les
    suites de tests qui figent l'horloge le figent aussi."""
    try:
        from zoneinfo import ZoneInfo
        t = _maintenant().replace(tzinfo=ZoneInfo("Europe/Paris")).timestamp()
    except Exception:                                        # noqa: BLE001
        t = time.time()
    suivant = debut_creneau(minutes, t) + max(1, int(minutes)) * 60
    return f"🔄 Prochaine mise à jour <t:{int(suivant)}:R> · mis à jour à <t:{int(t)}:t>"

# Les numéros que GetMySocial portait avant d'être renommé. Ils sont repris
# tels quels : quelqu'un qui était VA 12 reste VA 12.
NUMEROS_HISTORIQUES = {
    "BO7": 1, "Safidy": 2, "Laboule": 3, "VA 1 Noum": 4, "Bryan": 5,
    "Mykey": 6, "Miranto": 7, "VA 2 Noum": 8, "VA 3 Noum": 9,
    "Abdoul": 10, "Kylmich": 11, "Roucham": 12, "Gerome": 13,
}


def _lire(chemin: Path, defaut):
    try:
        return safe_json.load(chemin, default=defaut) or defaut
    except Exception:
        return defaut


def _etat() -> Dict[str, Any]:
    return _lire(ETAT_FICHIER, {})


def _ecrire(d: Dict[str, Any]) -> None:
    safe_json.write_text(ETAT_FICHIER, json.dumps(d, ensure_ascii=False, indent=2))


def _config() -> Dict[str, Any]:
    return _lire(CONFIG_FICHIER, {})


# Le VPS tourne en UTC, le Mac en heure de Paris : sans cela, « lundi 09h »
# tombait a 11h francaise, et la semaine basculait le lundi a 02h. Tout ce qui
# touche aux dates passe par ici.
def _maintenant() -> dt.datetime:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("Europe/Paris")).replace(tzinfo=None)
    except Exception:
        return dt.datetime.now()


def _aujourdhui() -> dt.date:
    return _maintenant().date()


def _api(methode: str, chemin: str, **kw):
    from verif_discord import api
    return api(methode, chemin, **kw)


# ─── le thème (clé « theme » de SERVEURS) ────────────────────────────────
# Un thème ne touche QUE l'habillage : titres, couleurs, vignette, marqueurs
# des places, libellé du bouton. Les rangs, les montants, les règles de prime,
# les avertissements et le pied restent ceux du message sans thème : ce
# message paie, et son sens ne doit pas dépendre d'un décor. Un serveur sans
# la clé (Twitter) reçoit exactement le message d'avant.
THEMES: Dict[str, Dict[str, Any]] = {
    "mario": {
        # le message de la semaine : vivant, « terminée » (lundi avant 9h), final
        "titres": {"en_cours": "🏁 GRAND PRIX DES SUBS — COURSE EN COURS 🍄",
                   "termine": "🏁 GRAND PRIX DES SUBS — COURSE TERMINÉE",
                   "final": "🏆 GRAND PRIX DES SUBS — PODIUM DE LA SEMAINE"},
        "lignes": {"en_cours": "🔴 _La course continue… rien n'est joué !_",
                   # même promesse que sans thème : l'heure, et CE message
                   "termine": "🏁 _Ligne d'arrivée franchie ! Le podium officiel arrive {quand}, "
                              "sur ce message._",
                   "final": "🔒 _Course terminée : le podium ne bougera plus._"},
        # rouge Mario pendant la course, or une fois la ligne franchie
        "couleurs": {"en_cours": 0xE52521, "termine": 0xF8C51C, "final": 0xF8C51C},
        "primes": "🏆 **Le podium de la course gagne des pièces :**",
        # la quinzaine : bleu Mario vivante, or figée
        "subs": "🏎️ Championnat des subs",
        "couleurs_subs": {"vivant": 0x049CD8, "final": 0xF8C51C},
        # servies par Flask (dossier static/ du dépôt), publiques pour Discord
        "vignettes": {"podium": "podium/grand_prix.png", "subs": "podium/championnat.png"},
        # 1er, 2e, 3e : les têtes des personnages (emojis du serveur, voir
        # _assurer_emojis), sinon ces trois-là
        "emojis": ["kart_mario", "kart_luigi", "kart_peach"],
        "repli": ["👑", "⭐", "🍄"],
        "piece": "🪙",                 # à la place du 💰 : même montant, même règle
        # Devant les places 4 et plus. Proprietaire, 03/10/2026 : « la liste
        # de VA et tout, et pour le podium aussi, tout le VA quoi » -- le rond
        # vert laissait le reste du classement hors de la course. Un kart dit
        # qu'ils y sont encore ; les trois premiers gardent leur tête.
        "suite": "🏎️",
        "bouton": "Relancer la course",
    },
}

# Les PNG des têtes, versionnés avec le code (le VPS n'a rien à dessiner).
EMOJIS_DOSSIER = Path(__file__).resolve().parent / "emojis"
EMOJI_MAX_OCTETS = 256 * 1024          # au-delà, Discord refuse l'emoji
# Le dossier static/ du dépôt, que Flask (web_upload) sert à /static/ : les
# vignettes y sont, Discord va les y chercher.
STATIC_DOSSIER = Path(__file__).resolve().parent / "static"


def _theme(gid: Optional[str]) -> Optional[Dict[str, Any]]:
    """L'habillage du serveur, ou None (pas de clé, thème inconnu, pas de serveur)."""
    if not gid:
        return None
    return THEMES.get(str(_profil(gid).get("theme") or ""))


def _fichier_emojis() -> Path:
    # relu à chaque appel, pas figé à l'import : les tests déplacent DATA_DIR
    # dans un dossier temporaire, et le vrai data/ ne doit jamais être touché
    return DATA_DIR / "podium_emojis.json"


def _emojis_connus(gid: str) -> Dict[str, str]:
    """{nom: id} des têtes connues sur ce serveur, lues dans le cache. Aucun réseau."""
    d = _lire(_fichier_emojis(), {})
    g = d.get(str(gid)) if isinstance(d, dict) else None
    if not isinstance(g, dict):
        return {}
    return {str(k): str(v) for k, v in g.items() if str(v).isdigit()}


def _marqueurs(gid: Optional[str], tetes: bool = True) -> List[str]:
    """Les marqueurs des trois premières places. Appelé par les rendus : il
    LIT le cache, il ne demande jamais rien à Discord (le rendu doit marcher
    sans réseau, et un relevé ne doit pas attendre des emojis).

    Les trois têtes ou aucune : un Mario à côté d'un ⭐ ferait croire à un
    message cassé. Sans thème, les médailles d'avant.
    `tetes=False` : 👑 ⭐ 🍄 même si le cache a les têtes (message figé dont
    les têtes n'ont pas pu être vérifiées, voir _tetes_sures).
    """
    th = _theme(gid)
    if not th:
        return list(MEDAILLES)
    ids = _emojis_connus(str(gid))
    if tetes and all(n in ids for n in th["emojis"]):
        return [f"<:{n}:{ids[n]}>" for n in th["emojis"]]
    return list(th["repli"])


@functools.lru_cache(maxsize=None)
def _version_statique(rel: str) -> str:
    """Les huit premiers caractères du md5 de static/<rel>, ou "" s'il manque.

    Lu une fois par processus : un déploiement redémarre le bot, et l'image
    ne change qu'avec lui.
    """
    try:
        return hashlib.md5((STATIC_DOSSIER / rel).read_bytes()).hexdigest()[:8]
    except OSError as e:
        # dit une seule fois (le résultat est gardé), pas à chaque rendu : la
        # vignette manquera sur Discord, le message, lui, part entier
        print(f"[podium] vignette static/{rel} illisible ({type(e).__name__}) : adresse "
              "sans version, l'image manquera sur Discord", flush=True)
        return ""


def _vignette(th: Dict[str, Any], quoi: str) -> Dict[str, str]:
    """La vignette en haut à droite de l'embed : une adresse publique du site,
    que Discord va chercher lui-même.

    L'adresse porte la version du fichier (« ?v= »). Le site marque toute
    réponse sous /static/, 404 compris, « public, max-age=604800, immutable »
    (web_upload._perf_after_request), et Cloudflare s'y tient : une seule
    demande de l'adresse AVANT la mise en ligne (le 03/10, en relisant ce
    thème) gardait le 404 sept jours dans le cache de Cloudflare, et le
    podium serait resté sans image. La requête fait partie de la clé de cache
    de Cloudflare (vérifié : un « ?v= » neuf repart chez Flask) ; une image
    changée plus tard sous le même nom change aussi d'adresse, et se voit
    aussitôt au lieu d'une semaine après.
    """
    from verif_discord import SITE
    rel = th["vignettes"][quoi]
    v = _version_statique(rel)
    return {"url": f'{SITE.rstrip("/")}/static/{rel}' + (f"?v={v}" if v else "")}


def _tetes_du_serveur(liste: List[Any], noms: List[str], connus: Dict[str, str]) -> Dict[str, str]:
    """{nom: id} des têtes que la liste des emojis du serveur porte vraiment.

    La liste fait foi, pas le cache. Une tête « indisponible » (perdue avec
    les boosts du serveur) ne s'affiche plus : elle ne compte pas. Deux du
    même nom : celle du cache si elle y est encore (celle des messages déjà
    postés).
    """
    sur_place: Dict[str, List[str]] = {}
    for e in liste:
        if (isinstance(e, dict) and e.get("name") in noms and str(e.get("id") or "").isdigit()
                and e.get("available", True) is not False):
            sur_place.setdefault(str(e["name"]), []).append(str(e["id"]))
    return {n: (connus[n] if connus.get(n) in sur_place[n] else sur_place[n][0])
            for n in noms if sur_place.get(n)}


def _tetes_sures(gid: str) -> bool:
    """Juste avant le rendu d'un message FIGÉ : les têtes du cache sont-elles
    encore sur le serveur ? False : ce message-là prend 👑 ⭐ 🍄.

    _assurer_emojis ne regarde la liste qu'une fois par jour. Une tête
    supprimée à la main entre-temps gardait son identifiant dans le cache,
    et un message figé l'affichait POUR TOUJOURS en « :kart_luigi: »
    (reproduit en revue : supprimée le lundi à 8h, vérifiée à 00h10, le
    podium de 9h la portait ; la pose du lendemain ne touche plus un message
    figé). Ici, une simple lecture de la liste, hors de la limite d'un essai
    par jour : aucune création, aucune permission requise, et quelques gels
    par semaine seulement. Appelé par poster_podium, _figer_semaine,
    _primes_retenues et _figer_quinzaine ; jamais par un rendu, ni pour le
    « terminée » du lundi, que le podium de 9h réécrit de toute façon.

    Une tête disparue quitte aussi le cache : les messages vivants passent
    en 👑 ⭐ 🍄 jusqu'à ce que la pose du lendemain la refasse. Liste
    illisible : False — 👑 ⭐ 🍄 sont toujours justes, une tête invérifiée
    ne l'est peut-être plus, et ce message ne sera jamais corrigé — mais le
    cache est gardé (une liste ratée ne prouve rien, voir _assurer_emojis).
    Sans thème, ou sans les trois têtes au cache, rien à relire : aucun appel.
    """
    th = _theme(gid)
    noms = list((th or {}).get("emojis") or [])
    if not noms:
        return True
    gid = str(gid)
    connus = _emojis_connus(gid)
    if not all(n in connus for n in noms):
        return True                    # le rendu est déjà en repli
    repli = " ".join(th["repli"])
    try:
        code, rep = _api("GET", f"/guilds/{gid}/emojis")
    except Exception as e:
        code, rep = None, f"{type(e).__name__}: {e}"
    if code != 200 or not isinstance(rep, list):
        print(f"[podium] {gid} : têtes du thème non vérifiées avant un message figé (liste "
              f"illisible, HTTP {code}) {str(rep)[:120]} — {repli} sur ce message", flush=True)
        return False
    neufs = _tetes_du_serveur(rep, noms, connus)
    if any(neufs.get(n) != connus.get(n) for n in noms):
        d = _lire(_fichier_emojis(), {})
        if not isinstance(d, dict):
            d = {}
        d[gid] = neufs
        safe_json.write(_fichier_emojis(), d)
        partis = [n for n in noms if n not in neufs]
        refaits = [n for n in noms if n in neufs and neufs[n] != connus[n]]
        print(f"[podium] {gid} : têtes du thème relues avant un message figé"
              + (f" — plus sur le serveur : {', '.join(partis)} (supprimée(s) à la main ?), "
                 f"{repli} sur ce message et jusqu'à la pose de demain" if partis else "")
              + (f" — reposée(s) à la main sous un autre identifiant, reprise(s) : "
                 f"{', '.join(refaits)}" if refaits else ""), flush=True)
    return True


def _assurer_emojis(gid: str) -> Dict[str, str]:
    """Pose sur le serveur les têtes des personnages (kart_mario…), une fois.

    Appelé par les passages qui parlent DÉJÀ à Discord (rafraichir,
    rafraichir_subs, poster_podium, et donc les gels), jamais par un rendu.
    Le cache data/podium_emojis.json garde {serveur: {nom: id}} ; Discord
    n'est interrogé qu'une fois par jour au plus : la liste des emojis du
    serveur (une tête supprimée à la main est vue, et refaite), puis la
    création de celles qui manquent, depuis les PNG de emojis/.

    Rien ici ne doit bloquer ni casser un podium : sans la permission
    « Gérer les expressions » (403, Discord 50013), serveur plein ou Discord
    en panne, le message part avec 👑 ⭐ 🍄, le journal le dit UNE fois, et
    l'essai suivant attend le lendemain — pas une rafale de refus toutes les
    dix minutes. Une liste illisible ne crée rien : sans elle, on ne sait pas
    si les têtes existent déjà, et Discord accepte deux emojis du même nom
    (un emplacement perdu sur cinquante).
    """
    th = _theme(gid)
    noms = list((th or {}).get("emojis") or [])
    if not noms:
        return {}
    gid = str(gid)
    try:
        return _assurer_emojis_sur(gid, noms, th)
    except Exception as e:
        # l'essai du jour est déjà noté (voir plus bas) : pas de nouvel essai
        # avant demain, même sur une erreur inattendue
        print(f"[podium] {gid} : têtes du thème : {type(e).__name__}: {e} — marqueurs "
              f"{' '.join(th['repli'])} en attendant, nouvel essai demain", flush=True)
        return _emojis_connus(gid)


def _assurer_emojis_sur(gid: str, noms: List[str], th: Dict[str, Any]) -> Dict[str, str]:
    fichier = _fichier_emojis()
    d = _lire(fichier, {})
    if not isinstance(d, dict):
        d = {}
    connus = _emojis_connus(gid)
    essais = d.get("_essais") if isinstance(d.get("_essais"), dict) else {}
    d["_essais"] = essais
    jour = _aujourdhui().isoformat()
    if (essais.get(gid) or {}).get("jour") == jour:
        return connus
    # noté AVANT d'appeler Discord : une exception plus bas, ou un arrêt du
    # bot au milieu, ne relance pas l'essai au passage suivant
    essais[gid] = {"jour": jour}
    safe_json.write(fichier, d)

    repli = " ".join(th["repli"])
    code, rep = _api("GET", f"/guilds/{gid}/emojis")
    if code != 200 or not isinstance(rep, list):
        echec = f"liste des emojis du serveur illisible (HTTP {code}) {str(rep)[:120]}"
        essais[gid]["echec"] = echec
        safe_json.write(fichier, d)
        print(f"[podium] {gid} : têtes du thème non vérifiées — {echec}. "
              + ("Têtes du cache gardées" if all(n in connus for n in noms)
                 else f"Marqueurs {repli} en attendant")
              + ", nouvel essai demain", flush=True)
        return connus

    # ce que le serveur porte vraiment : la liste fait foi, pas le cache
    neufs = _tetes_du_serveur(rep, noms, connus)
    disparus = [n for n in noms if n in connus and n not in neufs]

    crees: List[str] = []
    echec = ""
    for n in [n for n in noms if n not in neufs]:
        png = EMOJIS_DOSSIER / f"{n}.png"
        try:
            octets = png.read_bytes()
        except OSError as e:
            echec = f"{png.name} illisible ({type(e).__name__})"
            break
        if len(octets) > EMOJI_MAX_OCTETS:
            echec = f"{png.name} trop lourd ({len(octets)} octets, Discord en refuse plus de 256 Ko)"
            break
        code, rep = _api("POST", f"/guilds/{gid}/emojis", json={
            "name": n, "roles": [],
            "image": "data:image/png;base64," + base64.b64encode(octets).decode("ascii")})
        if code in (200, 201) and isinstance(rep, dict) and str(rep.get("id") or "").isdigit():
            neufs[n] = str(rep["id"])
            crees.append(n)
            continue
        dc = rep.get("code") if isinstance(rep, dict) else None
        echec = (f"création de {n} refusée (HTTP {code}" + (f", Discord {dc}" if dc else "") + ")"
                 + (" : il manque au bot la permission « Gérer les expressions »"
                    if code == 403 or dc == 50013 else f" {str(rep)[:120]}"))
        # la même cause refuserait les suivantes : on s'arrête là, demain on
        # ne refera que celles qui manquent encore
        break

    d[gid] = neufs
    if echec:
        essais[gid]["echec"] = echec
    safe_json.write(fichier, d)
    if echec:
        print(f"[podium] {gid} : têtes du thème incomplètes — {echec}. Marqueurs {repli} en "
              f"attendant, nouvel essai demain"
              + (f" (prêtes : {', '.join(sorted(neufs))})" if neufs else ""), flush=True)
    elif crees or disparus or neufs != connus:
        trouvees = [n for n in noms if n in neufs and n not in crees and connus.get(n) != neufs[n]]
        print(f"[podium] {gid} : têtes du thème prêtes"
              + (f", créées : {', '.join(crees)}" if crees else "")
              + (f", trouvées sur le serveur : {', '.join(trouvees)}" if trouvees else "")
              + (f" (supprimées à la main, refaites : {', '.join(disparus)})" if disparus else ""),
              flush=True)
    return neufs


# ─── un seul passage à la fois ───────────────────────────────────────────
# La boucle de dix minutes (web_upload) et le bouton « 🔄 Mettre à jour »
# (traiter) appellent les mêmes fonctions. Deux passages en même temps
# liraient chacun l'état, posteraient chacun le message neuf de la semaine
# (ou de la quinzaine), et le dernier à écrire effacerait l'autre : un
# message en double dans le salon, et un message vivant oublié. Le verrou est
# UN pour tout le module, pas un par serveur : podium.json est un seul
# fichier pour tous les serveurs, et un clic sur Va IG pendant que la boucle
# écrit Twitter perdrait l'écriture de l'un des deux (chacun réécrit le
# fichier entier, lu avant l'autre).
# Jamais d'attente : le clic répond « déjà en cours » (Discord ne donne que
# 3 s pour répondre), la boucle saute ce passage et le refait au tour suivant.
_VERROU = threading.Lock()
# vrai dans le travail d'un clic, qui tient déjà le verrou (pris par
# traiter, rendu par _maj_en_fond, dans un autre fil)
_TIENT = contextvars.ContextVar("podium_tient_le_verrou", default=False)


def _exclusif(f):
    @functools.wraps(f)
    def enveloppe(gid, *args, **kw):
        if _TIENT.get():
            return f(gid, *args, **kw)
        if not _VERROU.acquire(blocking=False):
            print(f"[podium] {f.__name__} {gid} : une mise à jour tourne déjà (bouton 🔄 ou "
                  "boucle), passage sauté, repris au prochain tour", flush=True)
            return ""
        jeton = _TIENT.set(True)
        try:
            return f(gid, *args, **kw)
        finally:
            _TIENT.reset(jeton)
            _VERROU.release()
    return enveloppe


# ─── la semaine ──────────────────────────────────────────────────────────
def saison_en_cours(jour: Optional[dt.date] = None) -> Tuple[dt.date, dt.date]:
    """La quinzaine : du 1er au 15, ou du 16 à la fin du mois.

    Même découpage que les rangs et les quêtes — un seul calendrier dans la
    tête des VA, sinon « la saison » ne veut plus rien dire.
    """
    j = jour or _aujourdhui()
    if j.day <= 15:
        return j.replace(day=1), j.replace(day=15)
    fin = (j.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    return j.replace(day=16), fin


def semaine_en_cours(jour: Optional[dt.date] = None) -> Tuple[dt.date, dt.date]:
    """Le lundi de la semaine où l'on est, et AUJOURD'HUI.

    La fin n'est pas le dimanche à venir : demander des clics sur des jours
    qui n'existent pas encore ne rend rien de plus, et afficher « au 28/09 »
    un mardi laisserait croire que la semaine est finie.
    """
    j = jour or _aujourdhui()
    return j - dt.timedelta(days=j.weekday()), j


def semaine_passee(jour: Optional[dt.date] = None) -> Tuple[dt.date, dt.date]:
    """Le lundi et le dimanche de la semaine QUI VIENT DE FINIR.

    Un lundi, rend la semaine d'avant. Un autre jour, la dernière semaine
    complète : un rattrapage à la main donne alors le même message.
    """
    j = jour or _aujourdhui()
    lundi = j - dt.timedelta(days=j.weekday() + 7)
    return lundi, lundi + dt.timedelta(days=6)


# ─── qui est qui ─────────────────────────────────────────────────────────
def personne(nom_du_lien: str) -> Tuple[str, bool]:
    """« (Gerome) SPAM » → (« Gerome », True). « ( BO7 ) 1 » → (« BO7 », False).
    « Roucham - ( spam ) » (nom Infloww) → (« Roucham », True)."""
    n = str(nom_du_lien or "").strip()
    # Le nom des trackings Infloww, que le propriétaire veut aussi pour les
    # liens GetMySocial (06/10/2026 : « mettre exactement le même nom que celle
    # du inflow ») : la personne est AVANT les parenthèses, qui disent seulement
    # normal ou spam. La règle des parenthèses aurait donné « normal » à tous.
    # La même règle que le report des clics (clics_personnes.nom_infloww) : deux
    # lectures d'un même nom finissent par dire deux personnes.
    import clics_personnes as _cp
    infloww = _cp.nom_infloww(n)
    if infloww:
        nom, spam = personne(infloww[0])
        return nom, spam or infloww[1]
    # « Twitter VA 1 @abdoul », « va_@abdoul » : quand le nom porte une
    # arobase, c'est le pseudo qui suit qui designe la personne. Sans cette
    # regle, le nom entier devenait la cle — un numero de VA par libelle, et
    # « Twitter VA 1 @abdoul » n'aurait rien eu a voir avec « abdoul ».
    arobase = re.search(r"@\s*([A-Za-z0-9._-]{2,32})", n)
    if arobase:
        return arobase.group(1).strip("._-"), ("SPAM" in n.upper())
    dedans = re.search(r"\(([^)]*)\)", n)
    if dedans:
        base = dedans.group(1).strip()
    else:
        # PAS de rognage du chiffre final. « BO7 » devenait « BO » : une entite
        # fantome, un numero de VA gaspille a vie, et les clics du vrai BO7
        # coupes en deux. Et rogner « VA 9 » aurait donne « VA », ce qui fond
        # en un seul compte tous les liens du cache de repli. Sans parentheses,
        # le nom est pris tel quel.
        base = re.sub(r"\s+SPAM\s*$", "", n, flags=re.IGNORECASE).strip()
    return (base or n), ("SPAM" in n.upper())


def cle_entite(nom: str, spam: bool) -> str:
    return f"{nom} SPAM" if spam else nom


#: Le temps d'un lot de la page TRUST (stats_trust : ~80 VA lus d'affilée
#: par un seul fil), chaque espace GetMySocial n'est relu qu'une fois par ce
#: fil. Sans ça, chaque VA relisait la liste de son espace en force_refresh :
#: 130 lectures de liste par page pour 4 espaces (relecture du 07/11/2026).
#: Hors d'un lot, rien ne change : le podium, la paie et la page perso gardent
#: leur force_refresh à chaque appel.
_LISTES_DU_FIL = threading.local()


@contextlib.contextmanager
def listes_du_lot(memo: Optional[Dict[str, Any]] = None):
    """`memo` : le même dictionnaire donné à chaque fil d'un lot lu à plusieurs
    fils (stats_trust, 19/12/2026) : ils partagent les listes déjà lues."""
    avant = getattr(_LISTES_DU_FIL, "memo", None)
    _LISTES_DU_FIL.memo = memo if memo is not None else ({} if avant is None else avant)
    try:
        yield
    finally:
        _LISTES_DU_FIL.memo = avant


def _liste_equipe(equipe: str) -> Dict[str, Any]:
    """gms.list_links_team(equipe, force_refresh=True), une seule fois par
    espace dans un lot (listes_du_lot). Une réponse vide ou en échec n'est pas
    gardée : le VA suivant retente, puis se replie sur le cache, comme avant."""
    import gms
    memo = getattr(_LISTES_DU_FIL, "memo", None)
    if memo is not None and equipe in memo:
        return memo[equipe]
    r = gms.list_links_team(equipe, force_refresh=True) or {}
    if memo is not None and r.get("ok") is not False and (r.get("links") or r.get("data")):
        memo[equipe] = r
    return r


def liens_bruts(gid: Optional[str] = None,
                etiquette: str = "podium") -> Tuple[List[Dict[str, Any]], bool]:
    """(liens, frais) sur TOUS les espaces de VA du serveur.

    `frais` n'est vrai que si chaque espace a repondu. Un seul repli sur le
    cache suffit a le rendre faux : le message le dira, plutot que de laisser
    croire a une liste complete.
    """
    equipes = list(_profil(gid).get("equipes") or _config().get("equipes") or
                   ([_config()["equipe"]] if _config().get("equipe") else EQUIPES_VA))
    tout: List[Dict[str, Any]] = []
    vus = set()
    frais = True
    for equipe in equipes:
        liens = None
        try:
            import gms
            # force_refresh : la liste est mise en cache deux minutes cote gms,
            # et un lien cree la veille doit apparaitre des le lendemain.
            with _etiquette(etiquette):
                r = _liste_equipe(equipe)
            vivants = r.get("links") or r.get("data") or []
            if r.get("ok") is not False and vivants:
                liens = vivants
        except Exception as e:
            print(f"[podium] liste {equipe} : {type(e).__name__}: {e}", flush=True)
        if liens is None:
            frais = False
            liens = _lire(LIENS_CACHE, {}).get(equipe) or []
            print(f"[podium] espace {equipe} : repli sur le cache "
                  f"({len(liens)} lien(s))", flush=True)
        for l in liens:
            if isinstance(l, dict) and l.get("id") and l["id"] not in vus:
                vus.add(l["id"])
                tout.append(l)
    return tout, frais


def _nom_du_lien(l: Dict[str, Any]) -> str:
    return str(l.get("display_name") or l.get("title") or l.get("shortcode") or "")


def gabarits(liens: List[Dict[str, Any]],
             rattachements: Optional[Dict[str, str]] = None) -> List[str]:
    """Les noms des liens qu'entites() écarte comme gabarits, pour le dire.

    Les pages de base des liens d'identité US (« TEMPLATE ibenhaastrup »)
    vivent dans JESSY LE RETOUR, au milieu des liens des VA : un gabarit
    écarté sans trace, c'est un lien que personne ne regarde plus."""
    import clics_personnes as _cp
    ratt = _cp.rattachements_identite() if rattachements is None else rattachements
    return sorted(_nom_du_lien(l) for l in liens
                  if _cp.commence_par_gabarit(_nom_du_lien(l)) and str(l.get("id") or "") not in ratt)


def entites(liens: List[Dict[str, Any]],
            rattachements: Optional[Dict[str, str]] = None) -> Dict[str, Dict[str, Any]]:
    """{clé: {nom, spam, ids}} — une personne, ou son lien SPAM, comptés à part.

    DEUX EXCEPTIONS AU NOM DU LIEN, et ce sont les mêmes partout (podium,
    page Infloww, paie : tous passent par ici) :
      - un GABARIT n'est personne : la page de base « TEMPLATE ibenhaastrup »
        prenait sinon un numéro de VA à vie dans podium_numeros.json, une
        ligne de la page Infloww et des appels GetMySocial chaque jour. La
        règle ÉTROITE (clics_personnes.commence_par_gabarit : le nom commence
        par le mot), pas celle du report des clics : en sous-chaîne, « Twitter
        VA 5 @teamplayer » sortait du podium, de la page Infloww et de la paie ;
      - une PAGE D'IDENTITÉ US va à la personne de son lien global, par le
        registre (clics_personnes.rattachements_identite), quel que soit son
        nom — tant que le global est dans la même liste. Ses clics comptent
        alors pour lui, et son lien de suivi est le sien.
    `rattachements` : {id page: id global}, lu dans le registre si absent."""
    import clics_personnes as _cp
    ratt = _cp.rattachements_identite() if rattachements is None else rattachements
    noms = {str(l.get("id")): _nom_du_lien(l) for l in liens if l.get("id")}
    out: Dict[str, Dict[str, Any]] = {}
    for l in liens:
        lid = str(l["id"])
        nom_l = _nom_du_lien(l)
        if _cp.commence_par_gabarit(nom_l) and lid not in ratt:
            continue
        glob = ratt.get(lid, "")
        if glob in noms and not _cp.commence_par_gabarit(noms[glob]):
            nom_l = noms[glob]
        nom, spam = personne(nom_l)
        c = cle_entite(nom, spam)
        e = out.setdefault(c, {"nom": nom, "spam": spam, "ids": []})
        e["ids"].append(lid)
    return out


def entites_fr(liens: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Va IG : {« amelia:3 »: {nom « Amelia VA 3 », model, numero, ids}}.

    Le numero est dans le nom du lien (« Amelia VA 3 @pseudo ») : c'est celui
    du VA dans sa model, le meme que son ticket. Les liens en plus d'un compte
    de test (« Amelia VA 3-2 @… ») vont au meme VA ; le lien de base « Amelia
    1 » et tout ce qui n'est pas un lien de VA est ecarte. Aucun pseudo dans
    le libelle : le classement reste anonyme, comme sur Twitter."""
    import liens_fr
    out: Dict[str, Dict[str, Any]] = {}
    for l in liens:
        dn = str(l.get("display_name") or "").strip()
        model = liens_fr.model_du_nom(dn)
        m = re.search(r" VA (\d+)(?:-\d+)? @", dn)
        if not model or not m:
            continue
        n = int(m.group(1))
        cle = f"{model}:{n}"
        e = out.setdefault(cle, {"nom": f'{liens_fr.MODELS[model]["nom"]} VA {n}', "spam": False,
                                 "ids": [], "model": model, "numero": n})
        e["ids"].append(str(l["id"]))
    return out


def entites_liens_va(liens: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Threads : {« 61 » : {nom, numero 61, ids}}, d'après le nom que liens_va
    donne à chaque lien (« Threads VA 61 @pseudo », le numéro du ticket). Le
    lien de base (emythreads) et tout lien sans « VA n @ » sont écartés, et
    dits : un lien de VA renommé à la main ne disparaît pas sans trace."""
    out: Dict[str, Dict[str, Any]] = {}
    ecartes = []
    for l in liens:
        dn = str(l.get("display_name") or "").strip()
        m = re.search(r"\bVA (\d+)(?:-\d+)? @", dn)
        if not m:
            ecartes.append(dn or str(l.get("shortcode") or l.get("id")))
            continue
        n = int(m.group(1))
        e = out.setdefault(str(n), {"nom": f"VA {n}", "spam": False, "ids": [], "numero": n})
        e["ids"].append(str(l["id"]))
    dit = "|".join(sorted(ecartes))
    if ecartes and dit not in _ECARTES_DITS:
        # une fois par liste : le relevé repasse toutes les heures
        _ECARTES_DITS.add(dit)
        print(f"[podium] {len(ecartes)} lien(s) sans numéro de VA dans leur nom, pas "
              f"comptés : {', '.join(sorted(ecartes)[:6])}", flush=True)
    return out


_ECARTES_DITS: set = set()


def _clics(pays: Optional[Dict[str, Any]], profil: Dict[str, Any]) -> int:
    return sum(int((pays or {}).get(p) or 0) for p in profil["pays"])


#: Jamais donnés à un VA : les lignes des comptes internes (fin du module),
#: « Instagram VA 141 » et « Threads 142 ». Les 140 premiers numéros étaient
#: tous pris au 25/10/2026 : les deux suivants, l'air de deux VA récents.
NUMEROS_RESERVES = frozenset({141, 142})


def numeros(cles: List[str], attribuer: bool = True) -> Dict[str, int]:
    """La table clé → numéro de VA, complétée et gardée sur disque.

    Un numéro déjà donné ne change plus. Les nouveaux sont attribués dans
    l'ordre alphabétique, pour qu'un même lot donne toujours le même résultat.
    """
    table = dict(_lire(NUMEROS_FICHIER, {}))
    if not table:
        table = {k: v for k, v in NUMEROS_HISTORIQUES.items()}
    pris = set(int(v) for v in table.values()) | set(NUMEROS_RESERVES)
    neuf = False
    if not attribuer:
        # Liste non rafraichie : les noms viennent du cache, qui porte l'ANCIENNE
        # convention (« VA 9 », « Gaspacio »). Leur donner un numero le graverait
        # pour toujours, sur une panne passagere. On rend ce qu'on sait deja.
        return {k: int(v) for k, v in table.items()}
    for c in sorted(cles):
        if c in table:
            continue
        n = 1
        while n in pris:
            n += 1
        table[c] = n
        pris.add(n)
        neuf = True
    if neuf:
        safe_json.write_text(NUMEROS_FICHIER,
                             json.dumps(table, ensure_ascii=False, indent=2, sort_keys=True))
    return {k: int(v) for k, v in table.items()}


# ─── Twitter : les clics des liens de tracking (clé « mesure ») ──────────
# Propriétaire, 06/10/2026 : « compte uniquement que les clics sur inflow ».
# Les liens de JESSY LE RETOUR venaient de passer sur des pages Emy, chacune
# avec le tracking Infloww de son VA (« Roucham - ( normal ) », emy.brw/c42),
# et il voulait nommer les liens GetMySocial exactement comme dans Infloww. Or
# le podium reconnaissait chaque VA au nom du lien. Depuis, sur Twitter :
#   - un VA est reconnu à son TRACKING : onlyfans.com/<créatrice>/cNN, l'url du
#     lien direct ou celle d'un bouton de la page ;
#   - le numéro d'un tracking est gravé à sa première lecture
#     (podium_trackings.json) : renommer le lien ou le tracking ne le change
#     plus, et plusieurs liens sur un même tracking ne le comptent qu'une fois ;
#   - les clics sont les visites du tracking sur la période, lues dans MyPuls
#     (Infloww ne donne qu'un total depuis la création). Tous pays : MyPuls ne
#     les découpe pas ;
#   - un tracking qui n'est plus derrière aucun lien actif (le VA est passé
#     sur un autre, son lien est désactivé) compte jusqu'au jour où on l'a vu
#     partir, pas après : la semaine du changement garde ses clics d'avant.
# Le registre se tient avec la liste fraîche des liens. Sans elle (GetMySocial
# en pause ou muet), on compte les trackings déjà connus : un lien tout neuf
# attend son retour, et ses clics de la période ne sont pas perdus pour autant
# (MyPuls les rend par période, une fois le tracking connu).
# Va IG garde ses clics GetMySocial, y compris pour les VA US qu'il affiche :
# ses primes mêlent les deux marchés, et les y mesurer autrement aurait changé
# ce que touchent les VA FR (propriétaire : « Seulement les VA US »).
MP_CACHE_S = 90
#: Un tracking neuf que MyPuls ne connaît pas encore : on attend qu'il le
#: connaisse (son nom peut seul départager certains VA), mais pas plus que ça.
#: Au-delà, c'est le lien qui pointe vers un tracking qui n'existe pas.
ATTENTE_MYPULS_J = 2
#: Une liste de liens lue il y a moins que ça suffit : la pause nocturne de
#: GetMySocial ne doit pas afficher « liste non rafraîchie » chaque nuit.
FRAIS_REGISTRE_H = 24
#: MyPuls met ses trackings à jour par paliers de plusieurs heures (06/10 : rien
#: entre 02h53 et 08h04, puis rien jusqu'à 10h54 au moins). Une journée finie à
#: minuit n'a donc tous ses clics que le lendemain matin : le bonus de la veille
#: est complété jusqu'à cette heure-là, et la quinzaine attend pour se figer.
RATTRAPAGE_MYPULS_H = 12
_MP_LUS: Dict[Tuple[str, str], Tuple[float, Dict[str, Dict[str, Any]]]] = {}
_URL_TRACKING = re.compile(r"onlyfans\.com/([A-Za-z0-9._-]+)/c(\d+)(?:[/?#]|$)", re.IGNORECASE)
#: Les pseudos OnlyFans qui ont changé : le nouveau → celui que nos fiches,
#: registres et relevés gardent. Constaté le 03/11/2026 vers 21 h : Emy est
#: passée de « emy.brw » à « emy.brww ». MyPuls (même compte 3352, mêmes
#: numéros, mêmes noms de liens, aucun numéro sous les deux) ne rend plus que
#: onlyfans.com/emy.brww/cN, et 37 VA des trois serveurs avaient leurs subs
#: « pas lisibles » : un de leurs trackings semblait avoir disparu. Infloww,
#: lui, l'appelle toujours emy.brw.
PSEUDOS_RENOMMES = {"emy.brww": "emy.brw"}


def pseudo_of(pseudo: Any) -> str:
    """Le pseudo OnlyFans tel que le bot le garde : en minuscules, l'ancien
    nom d'un compte renommé (PSEUDOS_RENOMMES)."""
    p = str(pseudo or "").strip().lower()
    return PSEUDOS_RENOMMES.get(p, p)


def _fichier_trackings() -> Path:
    # relu à chaque appel, comme _fichier_releves : les tests déplacent DATA_DIR
    return DATA_DIR / "podium_trackings.json"


def _source(gid: Optional[str] = None, mesure: Optional[str] = None) -> str:
    """Ce que valent les clics : « tracking » (MyPuls), « gms » (vues de la
    page GetMySocial) ou « gms_bouton » (clics vers la destination,
    dédoublonnés, GetMySocial aussi : Threads). Pour une quinzaine (clé
    « mesure_subs ») : « tracking_abonnes » (Twitter, les abonnés OF des
    mêmes trackings) ou « abonnes » (Va IG, OF + MYM, subs_va)."""
    return str(mesure or _profil(gid).get("mesure") or "gms")


def _mesure_podium(gid: Optional[str] = None) -> Optional[str]:
    """La mesure du podium de la semaine et du bonus du jour : « mesure_podium »
    du profil (Twitter : les abonnés), sinon celle du serveur (None)."""
    return _profil(gid).get("mesure_podium") or None


def _source_subs(gid: Optional[str] = None) -> str:
    """La mesure du classement de la quinzaine : « mesure_subs », sinon celle
    du podium."""
    return _source(gid, _profil(gid).get("mesure_subs"))


#: Les mesures lues chez MyPuls : Twitter (« tracking ») et Agency VA
#: INSTAGRAM (« agency_abonnes », ses abonnés). Ce qui vaut pour MyPuls (son
#: retard d'affichage, la pause GetMySocial sans effet, les primes retenues
#: d'un VA sans relevé) vaut pour les deux.
MESURES_MYPULS = ("tracking", "agency_abonnes")


def _service(gid: Optional[str] = None) -> str:
    """Le service à nommer quand un relevé manque."""
    return "MyPuls" if _source(gid) in MESURES_MYPULS else "GetMySocial"


def _pause_pour(gid: Optional[str]) -> bool:
    """La pause de GetMySocial n'arrête que ce qui en dépend. Sur Twitter, la
    liste des liens attend son retour ; le registre et MyPuls suffisent, et le
    bonus du jour (payé) ne doit pas se figer pendant des heures."""
    return _pause_gms() if _source(gid) not in MESURES_MYPULS else False


def _mesure_dite(pf: Dict[str, Any]) -> str:
    """Ce que le message dit compter : « tracking OF », « uniques US + UK »
    (Threads), ou le marché (« US »)."""
    if pf.get("mesure") == "tracking":
        return "tracking OF"
    if pf.get("mesure") == "gms_bouton":
        return f'uniques {pf["marche"]}'
    return str(pf["marche"])


def tracking_de(url: Any) -> str:
    """« https://onlyfans.com/Emy.Brw/c042/ » → « emy.brw/c42 » ; "" si l'url
    n'est pas un lien de tracking OnlyFans (« onlyfans.com/emy.brw » seul)."""
    m = _URL_TRACKING.search(str(url or "").strip())
    return f"{pseudo_of(m.group(1))}/c{int(m.group(2))}" if m else ""


def _trackings_variante(l: Dict[str, Any]) -> List[str]:
    """Le tracking de la variante A/B d'un lien de VA Twitter (liens_va) :
    la moitié Seren de ses visiteurs. La liste des liens ne le montre nulle
    part — sans lui, cette moitié des clics n'irait à personne."""
    lid = str(l.get("id") or "")
    if not lid:
        return []
    try:
        import liens_va
        return list(liens_va.trackings_variantes().get(liens_va._sans_prefixe(lid)) or [])
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] trackings des variantes illisibles : {type(e).__name__}: {e}",
              flush=True)
        return []


def trackings_du_lien(l: Dict[str, Any]) -> List[str]:
    """Les trackings d'un lien : son url (lien direct), celles de ses boutons
    (page), celui de sa variante A/B. Un bouton éteint, s'il le dit,
    n'envoie personne."""
    urls = [l.get("url")] + [
        b.get("url") for b in (l.get("buttons") or [])
        if isinstance(b, dict) and b.get("enabled") is not False and b.get("active") is not False
        and b.get("hidden") is not True and b.get("visible") is not False
    ] + _trackings_variante(l)
    out: List[str] = []
    for u in urls:
        t = tracking_de(u)
        if t and t not in out:
            out.append(t)
    return out


def _actif(l: Dict[str, Any]) -> bool:
    # un lien désactivé ne reçoit plus personne
    return str(l.get("status") or "active").strip().lower() == "active"


def _norme(cle: str) -> str:
    """« Gérôme », « GEROME », « gerome » : la même clé (MyPuls écrit « Gérôme »
    et « Eud », les liens « (Gerome) » et « EUD »)."""
    import unicodedata
    s = unicodedata.normalize("NFKD", str(cle or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().casefold()


def _base_nom(cle: str) -> str:
    """« tsiry 1 SPAM » → « tsiry » ; « VA 2 Narovana » → « narovana » : ce qui
    nomme la personne, sans SPAM, ni numéro de téléphone, ni « VA n » de tête."""
    n = re.sub(r"\s+SPAM$", "", str(cle or "").strip(), flags=re.IGNORECASE)
    n = re.sub(r"\s+\d+$", "", n)
    n = re.sub(r"^va\s*\d+\s+", "", _norme(n))
    return n.strip()


def _meme_personne(a: str, b: str) -> bool:
    """« tsiry 1 » et « tsiry 2 » (deux téléphones), « (VA 2 Narovana) » et
    « Narovana - ( normal ) » (un renommage à moitié fait) : une personne.
    « VA 1 Noum » et « VA 2 Noum » restent deux personnes."""
    x, y = _base_nom(a), _base_nom(b)
    if not x or not y:
        return False
    if x == y:
        return _norme(a) == _norme(b) or not (re.match(r"^va\s*\d", _norme(a))
                                              and re.match(r"^va\s*\d", _norme(b)))
    return len(x) >= 3 and len(y) >= 3 and (x in y or y in x)


def _personnes(cles: List[str]) -> List[List[str]]:
    """Les clés regroupées par personne (voir _meme_personne)."""
    groupes: List[List[str]] = []
    for c in cles:
        for g in groupes:
            if any(_meme_personne(c, x) for x in g):
                g.append(c)
                break
        else:
            groupes.append([c])
    return groupes


def _proche(nom: str, cles: List[str]) -> bool:
    """Le nom d'un tracking neuf ressemble-t-il à l'un des noms connus d'un
    numéro ? « Ricrado » / « Ricardo », « Niavo » / « VA 1 Niavo » : oui.
    Sert à ne pas donner à un VA neuf, sur un lien repris, le numéro de celui
    qui l'avait avant lui."""
    import difflib
    x = _base_nom(nom)
    for c in cles:
        y = _base_nom(c)
        if x and y and (x in y or y in x or difflib.SequenceMatcher(None, x, y).ratio() >= 0.6):
            return True
    return False


def _lire_mypuls(du: str, au: str, forcer: bool = False
                 ) -> Tuple[Optional[Dict[str, Dict[str, Any]]], str]:
    """{tracking: {visites, total, nom}} de TOUS les trackings MyPuls sur
    [du, au] (jours de Paris, bornes comprises), ou (None, pourquoi).
    visites : sur la période ; total : depuis la création, jusqu'à `au`.

    L'API brute, pas mypuls.api_tracking_links : celle-ci rend [] (ou une
    vieille liste) quand l'API tombe, et une panne serait passée pour des
    zéros — de l'argent. Les bornes que MyPuls dit avoir comptées sont
    vérifiées, et une liste tronquée est refusée."""
    t0 = time.time()
    deja = _MP_LUS.get((du, au))
    if deja and not forcer and 0 <= t0 - deja[0] < MP_CACHE_S:
        return deja[1], ""
    try:
        import mypuls
        r = mypuls.api_get("tracking-links", {"per_page": 500, "from": du, "to": au})
    except Exception as e:                                   # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"
    if not isinstance(r, dict) or not r.get("ok"):
        return None, (str((r or {}).get("error") if isinstance(r, dict) else r or "")[:200]
                      or "pas de réponse")
    d = r.get("data")
    items = d.get("data") if isinstance(d, dict) else None
    if not isinstance(items, list):
        return None, "réponse MyPuls sans liste de trackings"
    per = d.get("period") if isinstance(d.get("period"), dict) else {}
    if str(per.get("from") or "")[:10] != du or str(per.get("to") or "")[:10] != au:
        return None, (f'MyPuls a compté du {str(per.get("from") or "?")[:10]} au '
                      f'{str(per.get("to") or "?")[:10]}, pas du {du} au {au}')
    try:
        compte = int(d.get("count"))
    except (TypeError, ValueError):
        compte = None
    if compte is not None and compte > len(items):
        # l'API rend tout d'un coup (vérifié le 06/10 : 654 sur 654, `page`
        # ignoré). Si un jour elle découpe : les pages suivantes, et si le
        # compte n'y est toujours pas, on le dit au lieu de compter zéro
        vus_url = {str(it.get("url") or "").lower() for it in items if isinstance(it, dict)}
        for page in range(2, 21):
            try:
                r2 = mypuls.api_get("tracking-links", {"per_page": 500, "from": du, "to": au,
                                                       "page": page})
            except Exception:                                # noqa: BLE001
                break
            d2 = r2.get("data") if isinstance(r2, dict) and r2.get("ok") else None
            neufs = [it for it in ((d2 or {}).get("data") or []) if isinstance(it, dict)
                     and str(it.get("url") or "").lower() not in vus_url]
            if not neufs:
                break
            items = items + neufs
            vus_url |= {str(it.get("url") or "").lower() for it in neufs}
            if len(items) >= compte:
                break
        if compte > len(items):
            return None, f"MyPuls annonce {compte} trackings et n'en rend que {len(items)}"
    out: Dict[str, Dict[str, Any]] = {}
    ecartes, doublons = 0, 0
    for it in items:
        t = tracking_de(it.get("url")) if isinstance(it, dict) else ""
        if not t:
            ecartes += 1
            continue
        if t in out:
            # la première ligne fait foi, comme sur la page Liens Infloww
            doublons += 1
            continue

        def _n(x):
            try:
                return int(x)
            except (TypeError, ValueError):
                return None
        # « subs » : les VRAIS abonnés de la période (subscribers_period), à
        # côté des visites. « Mes subs » (subs_va) les montre ; le classement,
        # lui, compte toujours les visites (15/10/2026 : VA 60, 2 visites, 0 sub)
        # « net » : le revenu NET de la période, en centimes (la page perso du
        # VA, stats_va, en tire son $ par sub ; même lecture que ses subs)
        rev = it.get("revenue")
        rev = rev.get("total") if isinstance(rev, dict) else rev
        try:
            net = None if rev is None or isinstance(rev, bool) else int(round(float(rev) * 100))
        except (TypeError, ValueError):
            net = None
        out[t] = {"visites": _n(it.get("visits_period")), "total": _n(it.get("visits_total")),
                  "subs": _n(it.get("subscribers_period")),
                  "subs_total": _n(it.get("subscribers_total")),
                  "nom": str(it.get("name") or "").strip(), "net": net}
    if ecartes or doublons:
        print(f"[podium] MyPuls {du} → {au} : {ecartes} ligne(s) sans url de tracking, "
              f"{doublons} en double (la première gardée)", flush=True)
    _MP_LUS[(du, au)] = (t0, out)
    for k in [k for k, (t, _) in _MP_LUS.items() if not 0 <= t0 - t < MP_CACHE_S]:
        _MP_LUS.pop(k, None)
    return out, ""


def _lire_registre() -> Dict[str, Any]:
    """{trackings: {t: entrée}, attente: {t: …}, frais: dernière liste fraîche}."""
    reg = _lire(_fichier_trackings(), {})
    if not isinstance(reg, dict):
        reg = {}
    for k in ("trackings", "attente"):
        if not isinstance(reg.get(k), dict):
            reg[k] = {}

    def jour_ok(x) -> bool:
        try:
            return len(str(x)) == 10 and bool(dt.date.fromisoformat(str(x)))
        except ValueError:
            return False
    # Le registre se corrige à la main (un tracking passé à quelqu'un d'autre) :
    # une entrée mal écrite est écartée et dite, jamais une exception qui
    # arrêterait toute la boucle (Va IG, les liens, le Drive passent après)
    for t, e in list(reg["trackings"].items()):
        ok = isinstance(e, dict) and jour_ok(e.get("vu")) and jour_ok(e.get("premier"))
        try:
            ok = ok and int(e.get("numero")) > 0
        except (TypeError, ValueError):
            ok = False
        if not ok:
            print(f"[podium] podium_trackings.json : entrée {t} illisible, écartée : "
                  f"{str(e)[:160]}", flush=True)
            reg["trackings"].pop(t)
    for t, e in list(reg["attente"].items()):
        if not isinstance(e, dict) or not jour_ok(e.get("premier")):
            reg["attente"].pop(t)
    return reg


def _suivre_trackings(reg: Dict[str, Any], liens: List[Dict[str, Any]],
                      noms_mp: Dict[str, str], jour: str, maintenant: str
                      ) -> Dict[str, Any]:
    """Tient le registre à jour sur la liste FRAÎCHE des liens et une lecture
    MyPuls RÉUSSIE (sans elles, ne pas l'appeler : un numéro gravé sur une
    information incomplète l'est pour toujours).

    Un tracking neuf prend le numéro que donnent, ensemble :
      a. ses liens, quand ils portaient déjà un tracking enregistré (le même
         lien GetMySocial passé de jessyewdiference/c88 à emy.brw/c42 : même
         VA, même normal ou spam) ;
      b. le nom de ses liens (« (Roucham) 1 » → 12 ; « tsiry 1 » et « tsiry 2 »,
         deux téléphones d'une même personne, → le plus petit) ;
      c. son nom dans MyPuls (« Laboule ( X ) » → 34).
    Un seul numéro : il le prend. Aucun : un numéro neuf, comme un VA neuf.
    Plusieurs, ou des liens qui nomment plusieurs personnes : CONFLIT, il
    n'est pas enregistré et les VA en cause passent « sans relevé » tant que
    ça dure (le journal dit pourquoi) — jamais les clics d'un autre sur un VA
    au hasard. Seul le lien le dit (a), et le nom ne ressemble à aucun de ceux
    du numéro : un lien repris par un autre VA, conflit aussi.
    Un tracking que MyPuls ne connaît pas encore attend son nom (au plus
    ATTENTE_MYPULS_J jours) : « Ricrado » ou un bouton spam sur la page d'un
    VA ne se départagent qu'avec lui. Ses VA probables passent sans relevé.
    Son nom Infloww (« Ricrado - ( normal ) ») devient alias du numéro trouvé :
    un lien renommé comme dans Infloww retrouve le même VA, ici comme dans le
    relevé GetMySocial que garde Va IG.
    Rend {sans_tracking, conflits: {tracking enregistré: VA en doute}}."""
    import clics_personnes as _cp
    regs: Dict[str, Dict[str, Any]] = reg["trackings"]
    attente: Dict[str, Dict[str, Any]] = reg["attente"]
    ratt = _cp.rattachements_identite()
    noms = {str(l.get("id")): _nom_du_lien(l) for l in liens if l.get("id")}
    derriere: Dict[str, List[Tuple[str, str]]] = {}
    sans: List[str] = []
    for l in liens:
        lid = str(l.get("id") or "")
        nom_l = _nom_du_lien(l)
        if not _actif(l) or (_cp.commence_par_gabarit(nom_l) and lid not in ratt):
            continue
        # une page d'identité US est à la personne de son lien global (entites)
        glob = ratt.get(lid, "")
        if glob in noms and not _cp.commence_par_gabarit(noms[glob]):
            nom_l = noms[glob]
        ts = trackings_du_lien(l)
        # « Gabarit Twitter (page de base) », « Gabarit lien Twitter (page
        # General) » : nos pages modèles, sans tracking par nature. Elles
        # laissaient « 2 liens sans tracking » en permanence sous le
        # classement, une alerte que rien ne pouvait lever (06/12/2026).
        # commence_par_gabarit ne connaît que « template » : ne pas l'élargir,
        # la paie et les identités US s'en servent aussi.
        if not ts and not _norme(nom_l).startswith("gabarit"):
            sans.append(nom_l)
        for t in ts:
            if (lid, nom_l) not in derriere.setdefault(t, []):
                derriere[t].append((lid, nom_l))

    table = dict(_lire(NUMEROS_FICHIER, {})) or dict(NUMEROS_HISTORIQUES)

    def bord(cle: str) -> str:
        # la table est au pseudo exact (liens_va.numero_de : « steve230_ »),
        # personne() le rend sans « ._- » au bord (« steve230 ») : la
        # recherche ratait, et « Twitter VA 75 @steve230_ » a reçu un numéro
        # neuf, VA 79 au podium (audit du 20/10/2026)
        return re.sub(r"[._-]+(?=( spam)?$)", "", _norme(cle))

    index: Dict[str, set] = {}
    for k, v in table.items():
        index.setdefault(bord(k), set()).add(int(v))

    def num(cle: str) -> Optional[int]:
        s = index.get(bord(cle)) or set()
        return next(iter(s)) if len(s) == 1 else None

    def par_les_noms(liens_t: List[Tuple[str, str]], spam: bool) -> Tuple[set, int]:
        """(numéros que donnent les noms des liens, nombre de personnes qu'ils
        nomment). Le nom dit la personne ; normal ou spam, c'est le tracking
        qui le dit (une page porte souvent les deux boutons)."""
        cles = sorted({cle_entite(personne(nom)[0], spam) for _, nom in liens_t})
        groupes = _personnes(cles)
        nums: set = set()
        for g in groupes:
            # deux téléphones d'une personne, deux numéros : le plus petit
            ng = {n for n in (num(c) for c in g) if n is not None}
            if ng:
                nums.add(min(ng))
        return nums, len(groupes)

    def par_le_nom_mypuls(nom_mp: str) -> str:
        # seul un nom de VA en dit quelque chose : « Roucham - ( normal ) » ou
        # « Twitter VA 31 @pseudo ». « Twitter », « VA 3 », « E » ou « SFS 06/10 »
        # sont des libellés, qui rencontreraient par hasard une clé du tableau
        if nom_mp and (_cp.nom_infloww(nom_mp) or "@" in nom_mp):
            return cle_entite(*personne(nom_mp))
        return ""

    conflits: Dict[str, List[int]] = {}
    for t, e in regs.items():
        cede = str(e.get("cede") or "")
        if cede:
            # « cede » : "AAAA-MM-JJ", posé à la main dans podium_trackings.json.
            # Le code sert maintenant à autre chose (les emy.brw/cN de
            # l'ancienne Emy, recréés pour Amy le 09/11/2026 : 12 trackings
            # « changés de mains » et leurs VA sans relevé pendant des
            # semaines, sans qu'aucun lien soit à corriger). Il ne compte
            # plus après ce jour, ne met personne en doute, et ses liens
            # restent allumés. Retirer la clé le rend au classement.
            if len(cede) == 10 and cede[:2] == "20":
                e.update(actif=False, vu=min(str(e.get("vu") or cede), cede))
                e.pop("doute", None)
                continue
            print(f"[podium] tracking {t} : « cede » illisible ({cede[:40]}), ignoré — "
                  "attendu AAAA-MM-JJ", flush=True)
        if t in derriere:
            e.update(actif=True, vu=jour,
                     ids=sorted({lid for lid, _ in derriere[t]} | set(e.get("ids") or []))[-12:],
                     liens=sorted({nom for _, nom in derriere[t]})[:8])
            # un tracking derrière les liens d'une autre personne aussi, ou
            # dont les liens disent aujourd'hui un autre VA : il a peut-être
            # changé de mains. Le numéro gravé reste, mais ses VA passent sans
            # relevé tant que ça dure — pas de prime sur les clics d'un autre
            nums, n_pers = par_les_noms(derriere[t], bool(e.get("spam")))
            doute = sorted((nums | {int(e["numero"])}) if n_pers > 1 or nums - {int(e["numero"])}
                           else [])
            if doute:
                conflits[t] = doute
            if doute != (e.get("doute") or []):
                print(f'[podium] tracking {t} (VA {e["numero"]}) : ses liens '
                      f'{sorted({nom for _, nom in derriere[t]})[:6]} disent VA {doute} — '
                      "sans relevé jusqu'à ce que GetMySocial ou podium_trackings.json soit "
                      "corrigé" if doute else
                      f"[podium] tracking {t} (VA {e['numero']}) : liens et numéro de nouveau "
                      "d'accord", flush=True)
                if doute:
                    e["doute"] = doute
                else:
                    e.pop("doute", None)
        elif e.get("actif"):
            # parti aujourd'hui : il compte jusqu'à aujourd'hui compris
            e.update(actif=False, vu=jour)
            print(f'[podium] tracking {t} (VA {e["numero"]}) : plus derrière aucun lien actif, '
                  f"compté jusqu'au {jour}", flush=True)

    a_numeroter: List[Tuple[str, str]] = []
    alias: Dict[str, int] = {}
    for t in sorted(derriere):
        if t in regs:
            attente.pop(t, None)
            continue
        nom_mp = noms_mp.get(t, "")
        att = attente.setdefault(t, {"premier": jour})
        att.update(liens=sorted({nom for _, nom in derriere[t]})[:8],
                   ids=sorted({lid for lid, _ in derriere[t]}))
        cle_t = par_le_nom_mypuls(nom_mp)
        if nom_mp and (_cp.nom_infloww(nom_mp) or "@" in nom_mp):
            spam = personne(nom_mp)[1]
        else:
            spam = any(personne(nom)[1] for _, nom in derriere[t])
        ids_t = {lid for lid, _ in derriere[t]}
        # a : le même lien portait, avant, un tracking aujourd'hui quitté
        quittes = {u: e for u, e in regs.items()
                   if not e.get("actif") and ids_t & set(e.get("ids") or [])
                   and bool(e.get("spam")) == spam}
        a = {int(e["numero"]) for e in quittes.values()}
        b, n_pers = par_les_noms(derriere[t], spam)
        c = {num(cle_t)} - {None} if cle_t else set()
        cands = a | b | c
        trop_tot = (not nom_mp
                    and (dt.date.fromisoformat(jour) - dt.date.fromisoformat(att["premier"])).days
                    < ATTENTE_MYPULS_J)
        pourquoi = ""
        if trop_tot:
            pourquoi = "pas encore dans MyPuls"
        elif n_pers > 1:
            pourquoi = f"derrière les liens de {n_pers} personnes"
        elif len(cands) > 1:
            pourquoi = f"liens et nom aux numéros {sorted(cands)}"
        elif a and not (b | c):
            # seul le lien le dit : renommé, ou repris par quelqu'un d'autre ?
            # Le nom tranche, s'il ressemble à l'un de ceux du numéro
            nom_neuf = cle_t or cle_entite(*personne(derriere[t][0][1]))
            n_a = next(iter(a))
            if not _proche(nom_neuf, [k for k, v in table.items() if int(v) == n_a]
                           + [str(e.get("cle") or "") for e in quittes.values()]):
                pourquoi = f"lien repris par quelqu'un d'autre ? (il était au VA {n_a})"
        if pourquoi:
            if att.get("pourquoi") != pourquoi:
                print(f"[podium] tracking {t} ({nom_mp or '?'}) en attente : {pourquoi} — "
                      f"liens {att['liens']}", flush=True)
            att.update(pourquoi=pourquoi, numeros=sorted(cands),
                       conflit=not trop_tot)
            continue
        cle = cle_t or cle_entite(personne(derriere[t][0][1])[0], spam)
        n = next(iter(cands)) if cands else None
        regs[t] = {"numero": n, "cle": cle, "spam": spam, "nom": nom_mp,
                   "liens": att["liens"], "ids": att["ids"], "mp": bool(nom_mp),
                   "premier": att["premier"], "vu": jour, "actif": True}
        attente.pop(t, None)
        # le lien passe au nouveau tracking : l'ancien n'en témoigne plus (un
        # lien repris plus tard par quelqu'un d'autre n'hérite pas de ce VA)
        for e in quittes.values():
            e["ids"] = sorted(set(e.get("ids") or []) - ids_t)
        if n is None:
            a_numeroter.append((t, cle))
        elif cle_t and _cp.nom_infloww(nom_mp) and num(cle_t) is None:
            alias[cle_t] = n
        print(f"[podium] tracking {t} ({nom_mp or 'inconnu de MyPuls'}) : "
              + (f"VA {n}" if n is not None else "numéro neuf")
              + f" (liens {att['liens'][:4]})", flush=True)
    for t in [t for t in attente if t not in derriere]:
        attente.pop(t, None)
    if a_numeroter:
        tab = numeros(sorted({c for _, c in a_numeroter}))
        for t, c in a_numeroter:
            regs[t]["numero"] = int(tab[c])
            print(f"[podium] tracking {t} : VA {tab[c]} (neuf)", flush=True)
            # Va IG compte encore ces VA par le nom de leurs liens (relevé
            # GetMySocial) : le même numéro des deux côtés, pas « VA 46 » ici et
            # « VA 47 » là-bas pour la même personne
            for nom in regs[t]["liens"]:
                k = cle_entite(personne(nom)[0], bool(regs[t]["spam"]))
                if num(k) is None:
                    alias.setdefault(k, int(tab[c]))
    if alias:
        tab = dict(_lire(NUMEROS_FICHIER, {})) or dict(NUMEROS_HISTORIQUES)
        ajoute = {k: v for k, v in alias.items() if k not in tab}
        if ajoute:
            tab.update(ajoute)
            safe_json.write_text(NUMEROS_FICHIER, json.dumps(tab, ensure_ascii=False,
                                                             indent=2, sort_keys=True))
    reg["frais"] = maintenant
    return {"sans_tracking": sorted(sans), "conflits": conflits}


def _classement_tracking(debut: dt.date, fin: dt.date, gid: Optional[str] = None,
                         cumul: bool = False, abonnes: bool = False) -> Dict[str, Any]:
    """classement() sur les clics des liens de tracking : la même forme
    {lignes, illisibles, frais, …}, pour que le reste (numéros affichés, gel,
    primes) ne voie pas la différence. En plus : sans_tracking (liens actifs
    sans tracking, pas comptés), introuvables (trackings que MyPuls n'a jamais
    rendus, au-delà de l'attente : comptés zéro), en_attente (trackings neufs
    sans numéro encore), source, erreur.
    `cumul` : le total depuis la création (visits_total) au lieu des visites
    de la période — MyPuls ne garde pas tout l'historique jour par jour.
    `abonnes` : les abonnés des mêmes trackings (subscribers_period, ou
    subscribers_total avec `cumul`) au lieu des visites — la quinzaine de
    Twitter (« tracking_abonnes »). « clics » porte alors des abonnés.

    UNE LECTURE RATÉE N'EST JAMAIS UN ZÉRO. MyPuls muet : aucun relevé (les
    messages restent tels quels). Un tracking qu'il a déjà rendu et qu'il ne
    rend plus (une clé qui ne voit pas cette créatrice) : relu une fois, puis
    son VA passe sans relevé."""
    d0, d1 = debut.isoformat(), fin.isoformat()
    aujourd = _aujourdhui()
    jour = aujourd.isoformat()
    vide = {"lignes": [], "illisibles": [], "frais": False, "entites": 0, "liens": 0,
            "sans_numero": [], "gabarits": [], "sans_tracking": [], "introuvables": [],
            "en_attente": [], "conflits": [], "source": "tracking", "erreur": ""}
    liens, frais_liste = liens_bruts(gid)
    reg = _lire_registre()
    avant = json.dumps(reg, sort_keys=True, ensure_ascii=False)
    regs = reg["trackings"]
    lus: Dict[Tuple[str, str], Tuple[Optional[Dict[str, Dict[str, Any]]], str]] = {}

    def lire(du: str, au: str):
        if (du, au) not in lus:
            vus, raison = _lire_mypuls(du, au)
            connus = {t for t, e in regs.items() if isinstance(e, dict) and e.get("mp")}
            if vus is not None and connus - set(vus):
                # les clés MyPuls ne voient pas toutes les mêmes créatrices,
                # et l'appel tourne de l'une à l'autre : une seconde chance
                vus2, raison2 = _lire_mypuls(du, au, forcer=True)
                if vus2 is not None and len(connus - set(vus2)) < len(connus - set(vus)):
                    vus = vus2
            lus[(du, au)] = (vus, raison)
        return lus[(du, au)]

    principal, raison = lire(d0, d1)
    if principal is None:
        print(f"[podium] MyPuls {d0} → {d1} : {raison} — aucun relevé", flush=True)
        return dict(vide, erreur=raison, liens=len(liens))
    for t, e in regs.items():
        if isinstance(e, dict) and t in principal:
            e["mp"] = True          # MyPuls l'a rendu : son absence, un jour, sera une panne
    import clics_personnes as _cp
    info: Dict[str, Any] = {"sans_tracking": [], "conflits": {}}
    if frais_liste:
        info = _suivre_trackings(reg, liens, {t: v["nom"] for t, v in principal.items()},
                                 jour, _maintenant().isoformat(timespec="minutes"))
    gab = gabarits(liens, _cp.rattachements_identite())
    # une liste lue il y a peu suffit : la pause de GetMySocial chaque nuit ne
    # doit pas dire « des comptes peuvent manquer » à chaque passage
    try:
        recente = (_maintenant() - dt.datetime.fromisoformat(str(reg.get("frais") or ""))
                   ).total_seconds() < FRAIS_REGISTRE_H * 3600
    except ValueError:
        recente = False
    frais = bool(frais_liste or recente)

    par_va: Dict[int, List[Tuple[str, str, Dict[str, Any]]]] = {}
    for t, e in regs.items():
        if not isinstance(e, dict) or e.get("numero") is None:
            continue
        fin_t = d1 if e.get("actif") else min(d1, str(e.get("vu") or ""))
        if fin_t < d0:
            continue
        par_va.setdefault(int(e["numero"]), []).append((t, fin_t, e))

    illisibles: set = set()
    introuvables: List[str] = []
    totaux: Dict[int, int] = {}
    # ce que MyPuls a rendu, tracking par tracking : le plafond d'un VA sans
    # relevé s'en sert (_plafonds_illisibles)
    lus_t: Dict[str, int] = {}
    # le total gardé d'un tracking quitté : un par mesure, les visites et les
    # abonnés d'un même tracking ne se remplacent pas l'un l'autre
    cle_garde = "cumul_abonnes" if abonnes else "cumul"
    # Twitter sans Seren : voir TWITTER_SEREN_JUSQUAU
    seren_jusquau = (TWITTER_SEREN_JUSQUAU if str(gid or TWITTER_ID) == TWITTER_ID else "")
    for n in sorted(par_va):
        total = 0
        for t, fin_t, e in par_va[n]:
            if seren_jusquau and t.startswith(PAGE_SEREN + "/"):
                if d0 > seren_jusquau:
                    continue
                fin_t = min(fin_t, seren_jusquau)
            garde = e.get(cle_garde) or {}
            if cumul and not e.get("actif") and garde.get("au") == fin_t:
                # un tracking quitté ne bouge plus : son total est gardé
                total += int(garde.get("n") or 0)
                continue
            vus, _ = lire(d0, fin_t)
            v = (vus or {}).get(t)
            if vus is None:
                illisibles.add(n)
            elif v is None:
                deja = bool(e.get("mp"))
                jeune = (aujourd - dt.date.fromisoformat(str(e.get("premier") or jour))
                         ).days < ATTENTE_MYPULS_J
                if deja or jeune:
                    illisibles.add(n)
                else:
                    # jamais rendu par MyPuls, bien au-delà de l'attente : le
                    # lien pointe vers un tracking qui n'existe pas. Zéro, et dit
                    introuvables.append(t)
            else:
                if abonnes:
                    x = v.get("subs_total") if cumul else v.get("subs")
                else:
                    x = v["total"] if cumul else v["visites"]
                if x is None:
                    illisibles.add(n)
                else:
                    total += x
                    lus_t[t] = int(x)
                    if cumul and not e.get("actif"):
                        e[cle_garde] = {"au": fin_t, "n": x}
        totaux[n] = total
    en_attente: List[str] = []
    # ses liens disent un autre VA, ou plusieurs, ou un tracking neuf en
    # conflit : à corriger à la main (la même règle pour les relevés
    # GetMySocial de Threads et de Va IG, voir _va_en_doute)
    d_nums, conflits = _va_en_doute(reg, d0, d1)
    illisibles.update(d_nums)
    for t, att in reg["attente"].items():
        if str(att.get("premier") or "") > d1:
            continue            # vu après la période : il n'y était pour rien
        nums = [int(x) for x in (att.get("numeros") or [])]
        if nums:
            # un VA dont un tracking attend : son compte n'est pas complet
            illisibles.update(nums)
        elif not att.get("conflit"):
            en_attente.append(t)
    lignes = [{"va": f"VA {n}", "numero": n, "clics": totaux[n],
               "liens": len(par_va[n]),
               "spam": any(bool(e.get("spam")) for _, _, e in par_va[n]), "model": ""}
              for n in sorted(par_va) if n not in illisibles]
    if json.dumps(reg, sort_keys=True, ensure_ascii=False) != avant:
        safe_json.write(_fichier_trackings(), reg)
    if not lignes:
        # tout le monde sans relevé, c'est que la lecture n'a rien donné :
        # « aucun relevé », et les messages restent comme ils sont
        print(f"[podium] {d0} → {d1} : aucun VA lisible ({len(illisibles)} sans relevé)",
              flush=True)
        return dict(vide, erreur="aucun VA lisible", liens=len(liens), frais=frais)
    if info["sans_tracking"]:
        print(f'[podium] {len(info["sans_tracking"])} lien(s) actif(s) sans tracking OnlyFans, '
              "pas comptés : " + ", ".join(info["sans_tracking"][:8]), flush=True)
    if introuvables:
        print(f"[podium] {len(introuvables)} tracking(s) que MyPuls n'a jamais rendus, comptés "
              "à zéro (lien à vérifier) : " + ", ".join(sorted(introuvables)[:8]), flush=True)
    lignes.sort(key=lambda x: (-x["clics"], x["model"], x["numero"]))
    return {"lignes": lignes, "illisibles": sorted(f"VA {n}" for n in illisibles),
            "frais": frais, "entites": len(par_va), "liens": len(liens), "sans_numero": [],
            "gabarits": gab, "sans_tracking": info["sans_tracking"],
            "introuvables": sorted(set(introuvables)), "en_attente": sorted(en_attente),
            "conflits": sorted(set(conflits)), "source": "tracking", "erreur": "",
            "par_tracking": lus_t}


# ─── le classement ───────────────────────────────────────────────────────
def _va_en_doute(reg: Dict[str, Any], d0: str = "",
                 d1: str = "9999-12-31") -> Tuple[set, List[str]]:
    """(numéros de VA, trackings) que le registre met en doute sur la période :
    un tracking dont les liens disent un autre VA, ou plusieurs (« doute »,
    voir _suivre_trackings), ou un tracking neuf en conflit (« attente »).
    Ces VA restent SANS RELEVÉ jusqu'à correction des liens : pas de prime
    sur les clics d'un autre. UNE décision, pour Twitter (_classement_tracking)
    comme pour les relevés GetMySocial (_par_tracking) : sans elle, le
    13/10/2026, Threads et Va IG donnaient les clics d'un lien repris par un
    autre VA au numéro gravé, que Twitter, lui, mettait sans relevé."""
    nums: set = set()
    ts: List[str] = []
    for t, e in (reg.get("trackings") or {}).items():
        if e.get("doute") and (e.get("actif") or str(e.get("vu") or "") >= d0):
            nums.update(int(x) for x in e["doute"])
            ts.append(t)
    for t, att in (reg.get("attente") or {}).items():
        if att.get("conflit") and str(att.get("premier") or "") <= d1:
            nums.update(int(x) for x in (att.get("numeros") or []))
            ts.append(t)
    return nums, ts


def _par_tracking(liens: List[Dict[str, Any]], ents: Dict[str, Dict[str, Any]],
                  table: Dict[str, int], d0: str = "", d1: str = "9999-12-31"
                  ) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, int], set, List[str]]:
    """Les entités GetMySocial des VA de Twitter, regroupées par NUMÉRO DE VA,
    celui du registre des trackings — le même que Twitter affiche.

    Constaté le 13/10/2026 : les liens renommés comme dans Infloww (« VA 3 -
    Roucham 1 ( normal ) ») n'avaient plus de numéro dans podium_numeros.json,
    qui va au NOM du lien. Dix-sept comptes, dont Roucham (VA 12) et Abdoul
    (VA 10), sortaient du podium de Threads et des VA US de Va IG, quand
    Twitter les comptait, à leur tracking. Et deux téléphones sur le même
    tracking (« eddy 1 », « eddy 2 ») faisaient deux lignes ici, une là-bas.

    Chaque LIEN suit ses trackings, ceux de ses boutons ou de son url ; sans
    eux (liste de repli, qui ne garde pas les boutons), ceux sous lesquels le
    registre l'a vu. Un seul numéro : c'est le sien. Plusieurs : une page
    porte souvent les deux boutons d'une même personne, normal et spam (VA 12
    et VA 24 pour Roucham) — le genre du lien tranche, puis le numéro de son
    nom ; sinon, mis de côté (ses clics ne se partagent pas par bouton) et
    ses VA sans relevé, comme Twitter le fait d'un tracking partagé. Sans
    tracking du tout : le numéro de son nom (podium_numeros.json, jamais
    attribué ici), sinon sans numéro, et dit.

    Rend (entités, table, numéros sans relevé, trackings en cause) : une clé
    « #12 » par numéro (ses liens réunis), les clés sans numéro telles
    quelles ; les numéros en doute au registre (_va_en_doute) ou pris dans
    un lien mis de côté ne sont pas à relever."""
    try:
        reg_tout = _lire_registre()
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] registre des trackings illisible ({type(e).__name__}: {e}) : "
              "numéros au nom des liens", flush=True)
        reg_tout = {"trackings": {}, "attente": {}}
    reg = reg_tout["trackings"]
    doute, en_cause = _va_en_doute(reg_tout, d0, d1)
    par_id = {str(l.get("id")): l for l in liens if isinstance(l, dict)}
    # les liens vus par le registre derrière chaque tracking actif : la liste
    # de repli n'a pas les boutons, et sans ceci un passage sur elle rendait
    # « eddy 2 » au VA 42 de son nom, puis au 41 de son tracking au suivant
    vus: Dict[str, List[str]] = {}
    for t, e in reg.items():
        if e.get("actif"):
            for lid in e.get("ids") or []:
                vus.setdefault(str(lid), []).append(t)
    out: Dict[str, Dict[str, Any]] = {}
    num: Dict[str, int] = {}
    for cle, e in ents.items():
        for lid in e["ids"]:
            ts = [t for t in (trackings_du_lien(par_id.get(lid) or {}) or vus.get(lid, []))
                  if t in reg]
            nums = {int(reg[t]["numero"]) for t in ts}
            if len(nums) > 1:
                meme = {int(reg[t]["numero"]) for t in ts
                        if bool(reg[t].get("spam")) == bool(e["spam"])}
                n_nom = table.get(cle)
                nums = (meme if len(meme) == 1
                        else {int(n_nom)} if n_nom is not None and int(n_nom) in nums
                        else nums)
            if len(nums) > 1:
                c = f'{e["nom"]} (trackings de VA {", ".join(str(n) for n in sorted(nums))})'
                out.setdefault(c, {"nom": e["nom"], "spam": e["spam"], "ids": []})["ids"].append(lid)
                doute |= nums
                en_cause += [t for t in ts if t not in en_cause]
                continue
            n = nums.pop() if nums else table.get(cle)
            if n is None:
                out.setdefault(cle, {"nom": e["nom"], "spam": e["spam"], "ids": []})["ids"].append(lid)
                continue
            c = f"#{int(n)}"
            g = out.setdefault(c, {"nom": e["nom"], "spam": e["spam"], "ids": []})
            g["spam"] = g["spam"] or e["spam"]
            if lid not in g["ids"]:
                g["ids"].append(lid)
            num[c] = int(n)
    return out, num, doute, sorted(set(en_cause))


#: L'étiquette des relevés qui ne paient rien (la quinzaine, son all-time) :
#: absente de gms.PRIORITES, donc rang « normal ». Elle s'efface devant la
#: réserve gardée pour ce qui paie (« podium ») au lieu de la vider : la
#: quinzaine de Threads, c'est un appel par VA chaque heure.
ETIQUETTE_QUINZAINE = "quinzaine"


def _releve_liens(gid: Optional[str], ids: List[str], d0: str, d1: str,
                  mesure: Optional[str] = None, etiquette: str = "podium",
                  directs: Optional[set] = None):
    """(total, {pays: clics}) d'un lot de liens dans la mesure du serveur :
    les vues de la page (« gms ») ou les passages vers la destination
    (« gms_bouton », Threads : clics de bouton dédoublonnés d'une page, et
    visites d'un lien direct, qui n'a pas de bouton). (None, None) si
    GetMySocial n'a pas répondu."""
    import gms
    with _etiquette(etiquette):
        if _source(gid, mesure) == "gms_bouton":
            return gms.boutons_par_pays(ids, d0, d1,
                                        directs=[i for i in ids if i in (directs or set())])
        return gms.analytics_for_links(ids, d0, d1)


def _directs(liens: List[Dict[str, Any]]) -> set:
    """Les liens directs : sans page ni bouton, chaque visite part sur OnlyFans."""
    return {str(l.get("id")) for l in liens
            if isinstance(l, dict) and str(l.get("type") or "") == "directlink"}


def classement(debut: dt.date, fin: dt.date, pause: float = 0.3,
               gid: Optional[str] = None, mesure: Optional[str] = None,
               etiquette: str = "podium") -> Dict[str, Any]:
    """{lignes, illisibles, frais} — les clics du marché du serveur (US pour
    Twitter) par entité, du plus fort au plus faible. Twitter : les clics
    des liens de tracking (_classement_tracking). `mesure="gms"` force les
    clics GetMySocial (le relevé US que Va IG garde, voir _releve_us).
    Un serveur qui en reprend un autre (clé « reprend », PROFIL_THREADS) : le
    relevé de celui-ci, voir _classement_repris, dans SA mesure à lui. Threads,
    depuis le 13/10/2026, a son relevé à lui : les liens et les numéros de
    Twitter, ses clics uniques US + UK (mesure « gms_bouton »)."""
    if _repris_de(gid):
        return _classement_repris(debut, fin, str(gid), _source(gid, mesure))
    if _source(gid, mesure) == "abonnes":
        # Va IG, quinzaine : les vrais abonnés de ses trackings (subs_va)
        import subs_va
        return subs_va.classement_va_ig(debut, fin)
    if _source(gid, mesure) in ("agency_abonnes", "agency_quinzaine"):
        # Agency VA INSTAGRAM : les abonnés du tracking de chaque VA. Sa
        # quinzaine a mêlé ceux de Youl4b (Twitter) en trois lignes
        # (subs_va.LIGNES_YOULAB) jusqu'au 10/11/2026 : subs_va.YOULAB_SUR_AGENCY
        import subs_va
        return subs_va.classement_agency(
            debut, fin, avec_youl4b=(_source(gid, mesure) == "agency_quinzaine"
                                     and subs_va.YOULAB_SUR_AGENCY))
    if _source(gid, mesure) == "tracking_abonnes":
        # Twitter, quinzaine : les abonnés OF des trackings du registre (Emy
        # et sa variante Seren additionnées), plus leurs visites
        cl_t = _classement_tracking(debut, fin, gid, abonnes=True)
        _garder_repris(gid, debut, fin, cl_t, "tracking_abonnes")
        return cl_t
    if _source(gid, mesure) == "tracking":
        # pas gardé pour Va IG : il mêle des clics GetMySocial (_releve_us)
        cl_t = _classement_tracking(debut, fin, gid)
        _garder_repris(gid, debut, fin, cl_t, "tracking")
        return cl_t
    profil = _profil(gid)
    d0, d1 = debut.isoformat(), fin.isoformat()
    liens, frais = liens_bruts(gid, etiquette)
    gab: List[str] = []
    doute: set = set()
    en_cause: List[str] = []
    if profil["fr"]:
        ents = entites_fr(liens)
        # le numero vient du nom du lien : rien a attribuer ici, et la table
        # de Twitter (podium_numeros.json) n'est pas touchee
        table = {c: e["numero"] for c, e in ents.items()}
    elif profil.get("numeros_liens"):
        ents = entites_liens_va(liens)
        table = {c: e["numero"] for c, e in ents.items()}
    else:
        import clics_personnes as _cp
        ratt = _cp.rattachements_identite()
        ents = entites(liens, ratt)
        gab = gabarits(liens, ratt)
        if gab:
            # ni numero, ni ligne, ni appel : mais dit, une fois par releve
            print(f"[podium] {len(gab)} gabarit(s) ecarte(s) : " + ", ".join(gab[:6]), flush=True)
        # Twitter compte ses VA aux trackings : là, et là seulement, naissent
        # les numéros. Le relevé GetMySocial que Va IG garde de ces VA n'en
        # invente pas (un lien renommé avant que le registre ne le voie aurait
        # pris un numéro neuf, puis disputé le sien à son tracking)
        table = numeros(list(ents.keys()), attribuer=frais and _source(gid) == "gms")
        if profil.get("numeros_registre"):
            ents, table, doute, en_cause = _par_tracking(liens, ents, table, d0, d1)
            if profil.get("clics_seuls"):
                doute, en_cause = set(), []
    sans_numero = [c for c in ents if c not in table]
    directs = _directs(liens)
    if sans_numero:
        print(f"[podium] {len(sans_numero)} compte(s) sans numero, ecartes : "
              + ", ".join(sorted(sans_numero)[:6]), flush=True)
    lignes: List[Dict[str, Any]] = []
    illisibles: List[str] = []
    for cle, e in ents.items():
        if cle not in table:
            continue
        # « Threads 12 » sur Threads (clé « libelle »), « VA 12 » ailleurs
        va = (e["nom"] if profil["fr"]
              else f'{profil.get("libelle") or "VA"} {table.get(cle, 0)}')
        if not profil["fr"] and table[cle] in doute:
            # tracking en doute ou partagé : sans relevé, comme sur Twitter
            illisibles.append(va)
            continue
        try:
            total, pays = _releve_liens(gid, e["ids"], d0, d1, mesure, etiquette, directs)
        except Exception:
            total, pays = None, None
        if pays is None:
            illisibles.append(va)
        else:
            ligne = {"va": va, "numero": table.get(cle, 999),
                     "clics": _clics(pays, profil),
                     "liens": len(e["ids"]), "spam": e["spam"],
                     "model": e.get("model", "")}
            if profil.get("us_gbl"):
                # la quinzaine de Threads (_quinzaine_us_gbl) : ses pays à
                # elle, et tous pays ; le podium de la semaine lit « clics »
                ligne["clics_subs"] = _clics(pays, {"pays": profil.get("pays_subs")
                                                    or profil["pays"]})
                ligne["gbl"] = int(total if total is not None
                                   else sum(int(v or 0) for v in pays.values()))
            lignes.append(ligne)
        time.sleep(pause)
    # à égalité, le numéro départage : deux relevés de la même semaine doivent
    # rendre le même ordre, sinon le podium changerait tout seul d'un appel à l'autre
    lignes.sort(key=lambda x: (-x["clics"], x["model"], x["numero"]))
    out = {"lignes": lignes, "illisibles": sorted(illisibles), "frais": frais,
           "entites": len(ents), "liens": len(liens),
           "sans_numero": sorted(sans_numero), "gabarits": gab,
           # dit par _notes_tracking, comme sur Twitter
           "conflits": en_cause}
    # Twitter relève de toute façon ses VA pour ses propres messages : Va IG
    # reprend ce relevé au lieu d'en refaire un (voir _releve_us)
    _retenir(gid, debut, fin, out)
    _garder_repris(gid, debut, fin, out, _source(gid, mesure))
    return out


def _partis_va_ig() -> Dict[str, float]:
    """{uid : heure du départ} des VA partis de Va IG, tels que cogs/welcome.py
    les tient (partis_fr : data/pending_deletions.json, entrées « garder »)."""
    try:
        from cogs.welcome import partis_fr
        return {str(k): float(v or 0) for k, v in (partis_fr() or {}).items()}
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] VA partis de Va IG illisibles : {type(e).__name__}: {e}", flush=True)
        return {}


def _partis(gid: Optional[str]) -> Dict[str, str]:
    """{clé de ligne : jour où son départ a été constaté} pour ce serveur.
    Twitter et Threads : « VA n » / « Threads n », la fiche « parti » de
    tickets_discord au numéro de son lien (liens_va) — un VA sans lien du
    registre n'a pas de numéro ici, il reste. Va IG : « model:n », un numéro
    n'y étant unique que dans sa model (cogs.welcome.partis_fr, numéros des
    fiches liens_fr)."""
    g = str(gid or "")
    out: Dict[str, str] = {}
    try:
        if _profil(gid).get("fr"):
            import liens_fr
            partis = _partis_va_ig()
            for cle, f in (liens_fr._etat().get("liens") or {}).items():
                uid, _, model = str(cle).partition(":")
                if uid in partis and isinstance(f, dict) and str(f.get("numero") or "").isdigit():
                    out[f"{model}:{int(f['numero'])}"] = dt.date.fromtimestamp(partis[uid]).isoformat()
            return out
        import liens_va as lv
        import tickets_discord as tk
        lib = str(_profil(gid).get("libelle") or "VA")
        for uid, quand in tk.partis(g).items():
            n = lv.lien_de(g, uid).get("numero")
            if n:
                out[f"{lib} {int(n)}"] = dt.date.fromtimestamp(quand).isoformat()
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] VA partis illisibles : {type(e).__name__}: {e}", flush=True)
    return out


def _cle_ligne(gid: Optional[str], va: Any, x: Optional[Dict[str, Any]] = None) -> str:
    """La clé de _partis d'une ligne (ou d'un « sans relevé ») de ce serveur.
    Le libellé entier compte : « Threads VA 023 », un VA de Va IG mêlé à la
    quinzaine de Threads, n'est jamais un « Threads 23 » parti."""
    if not _profil(gid).get("fr"):
        return str(va or "").strip()
    import liens_fr
    if x and x.get("model") and str(x.get("numero") or "").isdigit():
        return f'{x["model"]}:{int(x["numero"])}'
    m = re.fullmatch(r"(\S+) VA (\d+)", str(va or "").strip())
    noms = {str(v.get("nom") or ""): k for k, v in liens_fr.MODELS.items()}
    noms["Amélia"] = "amelia"
    return f"{noms[m.group(1)]}:{int(m.group(2))}" if m and m.group(1) in noms else ""


def _sans_partis(gid: Optional[str], cl: Dict[str, Any], fin: dt.date) -> Dict[str, Any]:
    """Le classement sans les VA partis du serveur, pour toute période qui va
    jusqu'à leur départ ou au-delà : semaine et quinzaine en cours, bonus du
    jour (propriétaire, 21/10/2026 : « sorti des classements »). Une période
    finie avant leur départ les garde — leurs clics y étaient vrais ; leur
    prime, elle, n'est pas annoncée (suivi_va). Ceux qu'on retire sont notés
    dans « partis », pas avalés."""
    partis = {k for k, jour in _partis(gid).items() if jour <= fin.isoformat()}
    if not partis or not isinstance(cl, dict):
        return cl
    out = dict(cl)
    out["lignes"] = [x for x in cl.get("lignes") or []
                     if _cle_ligne(gid, x.get("va"), x) not in partis]
    out["illisibles"] = [v for v in cl.get("illisibles") or []
                         if _cle_ligne(gid, v) not in partis]
    out["partis"] = sorted({str(x.get("va")) for x in cl.get("lignes") or []
                            if x not in out["lignes"]}
                           | {str(v) for v in cl.get("illisibles") or []
                              if v not in out["illisibles"]})
    return out


_classement_avec_partis = classement


def classement(debut: dt.date, fin: dt.date, pause: float = 0.3,
               gid: Optional[str] = None, mesure: Optional[str] = None,
               etiquette: str = "podium") -> Dict[str, Any]:
    """Le classement du serveur (voir _classement_avec_partis), sans ses VA
    partis (_sans_partis)."""
    return _sans_partis(gid, _classement_avec_partis(debut, fin, pause=pause, gid=gid,
                                                     mesure=mesure, etiquette=etiquette), fin)


def _fichier_alltime(gid: Optional[str] = None, mesure: Optional[str] = None) -> Path:
    """Un fichier par serveur, et par mesure : les totaux GetMySocial des VA US
    (que Va IG affiche encore) et ceux de leurs trackings (Twitter, depuis le
    06/10/2026) ne se mêlent jamais."""
    profil = _profil(gid)
    if _source(gid, mesure) == "tracking":
        return DATA_DIR / "podium_alltime_tracking.json"
    if _source(gid, mesure) == "tracking_abonnes":
        return DATA_DIR / "podium_alltime_tracking_abonnes.json"
    if _source(gid, mesure) == "abonnes":
        return DATA_DIR / "podium_alltime_va_ig_abonnes.json"
    if _source(gid, mesure) in ("agency_abonnes", "agency_quinzaine"):
        return DATA_DIR / "podium_alltime_agency_ig.json"
    return DATA_DIR / profil["alltime"] if profil.get("alltime") else ALLTIME_FICHIER


def alltime(gid: Optional[str] = None, mesure: Optional[str] = None) -> Dict[str, int]:
    """Le total « depuis toujours » par entité, recalculé une fois par jour.

    Ce chiffre ne bouge presque pas d'une heure à l'autre : le redemander à
    chaque rafraîchissement doublait le nombre d'appels pour rien, et volait
    le quota du tableau de bord. Un fichier par serveur : « VA 3 » de Twitter
    et « Amelia VA 3 » de Va IG ne sont pas la même personne.
    Threads (clé « reprend ») : les totaux de Twitter, son fichier et son
    relevé du jour — jamais un second relevé pour les mêmes VA.
    """
    if _repris_de(gid):
        return alltime(_repris_de(gid), mesure)
    profil = _profil(gid)
    fichier = _fichier_alltime(gid, mesure)
    cache = _lire(fichier, {})
    # le format dans le cache : un total du jour compté autrement (numéros au
    # nom des liens, avant le 13/10/2026) est refait, pas repris
    if (cache.get("jour") == _aujourdhui().isoformat() and cache.get("totaux")
            and cache.get("format") == FORMAT_AFFICHAGE):
        return {k: int(v) for k, v in cache["totaux"].items()}
    if _source(gid, mesure) in ("agency_abonnes", "agency_quinzaine"):
        # les VA d'Agency seuls : ceux de Youl4b (« Instagram VA 012 ») n'ont
        # pas de 🌐 all-time, comme à Twitter (voir subs_va.totaux_agency)
        import subs_va
        totaux = dict(cache.get("totaux") or {})
        neufs = subs_va.totaux_agency()
        totaux.update(neufs)
        if totaux:
            safe_json.write_text(fichier, json.dumps(
                {"jour": _aujourdhui().isoformat() if neufs else str(cache.get("jour") or ""),
                 "totaux": totaux, "format": FORMAT_AFFICHAGE}, ensure_ascii=False, indent=2))
        return {k: int(v) for k, v in totaux.items()}
    if _source(gid, mesure) == "abonnes":
        import subs_va
        totaux = dict(cache.get("totaux") or {})
        neufs = subs_va.totaux_va_ig()
        totaux.update(neufs)
        if totaux:
            safe_json.write_text(fichier, json.dumps(
                {"jour": _aujourdhui().isoformat() if neufs else str(cache.get("jour") or ""),
                 "totaux": totaux, "format": FORMAT_AFFICHAGE}, ensure_ascii=False, indent=2))
        return {k: int(v) for k, v in totaux.items()}
    if _source(gid, mesure) in ("tracking", "tracking_abonnes"):
        # le total cumulé de chaque tracking : MyPuls ne garde pas tout
        # l'historique jour par jour (c47 : 20 378 visites rendues sur
        # « 2024 → 2026 », 31 030 au compteur). En abonnés pour la quinzaine
        # de Twitter : son 🌐 all-time compte la même chose que sa colonne
        cl = _classement_tracking(dt.date.fromisoformat(ALLTIME_DEPUIS), _aujourdhui(), gid,
                                  cumul=True,
                                  abonnes=_source(gid, mesure) == "tracking_abonnes")
        totaux = dict(cache.get("totaux") or {})
        for x in cl["lignes"]:
            totaux[x["va"]] = int(x["clics"])
        # un relevé troué garde l'ancien total de ceux qui manquent. Gravé pour
        # la journée quand même : un conflit qui dure le referait à chaque
        # passage (deux listes GetMySocial et MyPuls), pour un chiffre qui ne
        # paie rien. Sans aucune ligne, il sera refait au prochain passage
        jour = _aujourdhui().isoformat() if cl["lignes"] else str(cache.get("jour") or "")
        if totaux:
            safe_json.write_text(fichier, json.dumps({"jour": jour, "totaux": totaux,
                                                      "format": FORMAT_AFFICHAGE},
                                                     ensure_ascii=False, indent=2,
                                                     sort_keys=True))
        return {k: int(v) for k, v in totaux.items()}
    # l'étiquette qui cède la réserve de la paie : Threads seul (Va IG garde la sienne)
    etiq = ETIQUETTE_QUINZAINE if profil.get("vitrine") else "podium"
    liens, _ = liens_bruts(gid, etiq)
    doute: set = set()
    if profil["fr"]:
        ents = entites_fr(liens)
        table = {c: e["numero"] for c, e in ents.items()}
    elif profil.get("numeros_liens"):
        ents = entites_liens_va(liens)
        table = {c: e["numero"] for c, e in ents.items()}
    else:
        ents = entites(liens)
        table = numeros(list(ents.keys()), attribuer=_source(gid) == "gms")
        # les mêmes numéros que le classement (registre des trackings) : un
        # total « depuis toujours » au nom d'un autre VA serait faux en silence
        if profil.get("numeros_registre"):
            ents, table, doute, _t = _par_tracking(liens, ents, table, ALLTIME_DEPUIS)
            if profil.get("clics_seuls"):
                doute = set()
    fin = _aujourdhui().isoformat()
    directs = _directs(liens)
    totaux = dict(cache.get("totaux") or {})
    for cle, e in ents.items():
        if cle not in table or table[cle] in doute:
            # sans numéro (voir classement) : pas de « VA 0 » ; en doute : son
            # ancien total reste, plutôt qu'un total au nom d'un autre
            continue
        try:
            _, pays = _releve_liens(gid, e["ids"], ALLTIME_DEPUIS, fin, mesure,
                                    etiq, directs)
        except Exception:
            pays = None
        if pays is not None:
            # un relevé raté garde l'ancien total plutôt que de l'effacer
            nom = (e["nom"] if profil["fr"]
                   else f'{profil.get("libelle") or "VA"} {table.get(cle, 0)}')
            totaux[nom] = _clics(pays, profil)
        time.sleep(0.3)
    safe_json.write_text(fichier,
                         json.dumps({"jour": fin, "totaux": totaux, "format": FORMAT_AFFICHAGE},
                                    ensure_ascii=False, indent=2, sort_keys=True))
    return {k: int(v) for k, v in totaux.items()}


# ─── Va IG : les VA US à côté des VA FR (temporaire, clé « avec_us ») ─────
# Les relevés de Twitter gardés en mémoire : {(gid, début, fin): {t, jour, cl}}.
# Un relevé, c'est un appel GetMySocial par VA de Twitter (une trentaine) :
# Twitter le fait déjà pour ses propres messages, Va IG le reprend. Un relevé
# de moins de deux heures (le rythme de Va IG) est repris tel quel ; un relevé
# pris APRÈS la fin de sa période la compte entière, et vaut pour toujours.
CACHE_US_MIN = 120
#: Les relevés de Twitter gardés pour Va IG. SUR DISQUE, pas seulement en
#: mémoire : le bot redémarre à chaque déploiement — soixante-six fois le
#: 03/10/2026 — et chaque redémarrage jetait ce que _releve_us est fait pour
#: réutiliser. Résultat : un relevé complet de vingt-sept appels refait au
#: passage suivant (et la quota GetMySocial, commune aux quatre clés du compte,
#: épuisée en fin de journée), ou, quand elle l'était déjà, les VA de Jessye
#: absents du podium alors qu'on les avait lus une heure plus tôt.
_RELEVES: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
_RELEVES_LUS = False


def _fichier_releves() -> Path:
    # relu à chaque appel, pas figé à l'import : les tests déplacent DATA_DIR
    # dans un dossier temporaire, et le vrai data/ ne doit jamais être touché
    return DATA_DIR / "podium_releves.json"


def _cle_releve(cle: Tuple[str, str, str]) -> str:
    return "|".join(cle)


def _charger_releves() -> None:
    """Reprend les relevés du disque, une fois par processus."""
    global _RELEVES_LUS
    if _RELEVES_LUS:
        return
    _RELEVES_LUS = True
    d = _lire(_fichier_releves(), {})
    if not isinstance(d, dict):
        return
    t = time.time()
    repris = 0
    for k, e in d.items():
        bouts = str(k).split("|")
        if len(bouts) != 3 or not isinstance(e, dict):
            continue
        cl = e.get("cl")
        if not isinstance(cl, dict) or not cl.get("lignes"):
            continue
        # la même fenêtre de quatre jours qu'en mémoire : un relevé plus vieux
        # ne dit plus rien de la période en cours
        if not 0 <= t - float(e.get("t") or 0) <= 4 * 86400:
            continue
        _RELEVES[(bouts[0], bouts[1], bouts[2])] = {
            "t": float(e.get("t") or 0), "essai": float(e.get("essai") or e.get("t") or 0),
            "jour": str(e.get("jour") or ""), "cl": cl, "format": str(e.get("format") or "")}
        repris += 1
    if repris:
        print(f"[podium] {repris} relevé(s) repris du disque (les VA de l'autre "
              "marché restent affichés après un redémarrage)", flush=True)


def _sauver_releves() -> None:
    """Écriture atomique : une coupure au mauvais moment laisserait un JSON
    tronqué, et le podium repartirait sans aucun relevé gardé."""
    try:
        safe_json.write(_fichier_releves(),
                        {_cle_releve(k): v for k, v in _RELEVES.items()})
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] relevés non enregistrés ({type(e).__name__}: {e}) — ils "
              "seront perdus au prochain redémarrage", flush=True)


def _qualite(cl: Dict[str, Any]) -> Tuple[bool, int, int]:
    """Plus grand = plus complet : liste des liens fraîche, moins de VA
    illisibles, plus de VA classés."""
    return (bool(cl.get("frais", True)), -len(cl.get("illisibles") or []),
            len(cl.get("lignes") or []))


def _retenir(gid: Optional[str], debut: dt.date, fin: dt.date, cl: Dict[str, Any]) -> None:
    """Garde un relevé de Twitter pour Va IG. Un relevé vide ne remplace rien,
    et un relevé plus pauvre ne remplace pas celui, plus complet, d'une
    période déjà finie."""
    if str(gid or "") != TWITTER_ID or not (cl or {}).get("lignes"):
        return
    _charger_releves()
    t = time.time()
    # quatre jours : une quinzaine figée au bout de 48 h (ABANDON_FIGER_H)
    # trouve encore le relevé de sa période entière
    for k in [k for k, e in _RELEVES.items() if not 0 <= t - e["t"] <= 4 * 86400]:
        _RELEVES.pop(k, None)
    cle = (TWITTER_ID, debut.isoformat(), fin.isoformat())
    jour = _aujourdhui().isoformat()
    neuf = {"lignes": [dict(x) for x in cl["lignes"]],
            "illisibles": list(cl.get("illisibles") or []),
            "frais": bool(cl.get("frais", True))}
    ancien = _RELEVES.get(cle)
    if (ancien and ancien["jour"] > fin.isoformat() and jour > fin.isoformat()
            and ancien.get("format") == FORMAT_AFFICHAGE
            and _qualite(ancien["cl"]) > _qualite(neuf)):
        # la période est finie, ses clics ne bougent plus : le relevé complet
        # de 00h10 restait écrasé par celui du podium de 9h où un VA n'avait
        # pas répondu, et Va IG figeait son podium sans ce VA, sans un mot
        ancien["essai"] = t
        _sauver_releves()
        return
    # la façon de compter (numéros, mesure) : un relevé d'un autre format
    # n'est pas repris (_releve_us)
    _RELEVES[cle] = {"t": t, "essai": t, "jour": jour, "cl": neuf, "format": FORMAT_AFFICHAGE}
    _sauver_releves()


def _releve_us(debut: dt.date, fin: dt.date) -> Optional[Dict[str, Any]]:
    """Le classement des VA de Twitter sur cette période, sans le refaire si
    Twitter vient de le faire. None si on ne l'a pas (pause, panne, vide).

    Un relevé pris après la fin de sa période la compte entière. S'il lui
    manque des VA (illisibles), il est relu, deux heures au moins après le
    dernier essai ; en attendant il est rendu tel quel, et le message dit
    qui manque (un VA illisible n'est pas un zéro, ni un absent)."""
    _charger_releves()
    cle = (TWITTER_ID, debut.isoformat(), fin.isoformat())
    e = _RELEVES.get(cle)
    t = time.time()
    entier = bool(e) and e["jour"] > fin.isoformat()
    if e and e.get("format") != FORMAT_AFFICHAGE:
        # pris par un code qui comptait autrement (le 13/10/2026 : numéros au
        # nom des liens, dix-sept VA US absents) : sans ça, le message refait
        # tout de suite pour le nouveau format reprenait l'ancien relevé, et
        # se croyait à jour pour deux heures
        e, entier = None, False
    if e:
        if entier:
            if (not e["cl"]["illisibles"] or _pause_gms()
                    or 0 <= t - float(e.get("essai") or e["t"]) < CACHE_US_MIN * 60):
                return e["cl"]
        # moins de deux heures ne suffit que pour une période en cours : la
        # quinzaine figée à 00h10 n'a pas à reprendre le relevé de 23h50,
        # qui n'a pas les clics de la dernière demi-heure
        elif fin >= _aujourdhui() and 0 <= t - e["t"] < CACHE_US_MIN * 60:
            return e["cl"]
    if _pause_gms():
        # quota épuisé : des chiffres US périmés, ou pris avant la fin de la
        # période (et figés pour toujours), seraient pires que de ne pas les
        # montrer — le message reste alors celui des seuls VA FR
        return None
    try:
        # les clics GetMySocial, même quand Twitter compte ceux des trackings :
        # Va IG les mêle à ses VA FR, mesurés ainsi, et les paie au rang
        cl = classement(debut, fin, gid=TWITTER_ID, mesure="gms")
    except Exception as ex:
        print(f"[podium] relevé US pour Va IG : {type(ex).__name__}: {ex}", flush=True)
        cl = {}
    _retenir(TWITTER_ID, debut, fin, cl)
    e2 = _RELEVES.get(cle)
    if e2 and ((cl or {}).get("lignes") or entier):
        # relevé raté : un relevé entier déjà gardé, même troué, vaut mieux que
        # rien (ses absents sont dits) ; un relevé d'avant la fin, non
        e2["essai"] = t
        _sauver_releves()
        return e2["cl"]
    return None


#: « Instagram VA n » (Va IG) : les VA FR n'ont qu'un numéro PAR MODEL
#: (Amelia VA 2, Lola VA 2…), et deux lignes se lisaient « Instagram VA 2 ».
#: Propriétaire, 13/10/2026 : « donne-leur un numéro exprès pour que personne
#: n'ait le même ». Chaque VA FR (sa model, son numéro) reçoit un numéro
#: Instagram à lui, fixe. D'abord à partir de 100, loin des VA US alors mêlés ;
#: le 14/10, les VA US partis, « Instagram VA 236 » : « y a pas de VA comme
#: ça, c'est faux ». Depuis : à partir de 1, et seulement les VA qui
#: paraissent au classement. Si les VA US revenaient (« avec_us »), leurs
#: numéros du registre seraient sautés.
DEBUT_INSTAGRAM = 1
_VERROU_INSTAGRAM = threading.Lock()


def _fichier_instagram() -> Path:
    # une table neuve le 14/10/2026 : l'ancienne (numeros_instagram.json, à
    # partir de 100, tous les VA FR connus) reste sur disque, plus lue
    return DATA_DIR / "numeros_va_instagram.json"


def numeros_instagram(vues=(), eviter=()) -> Dict[str, int]:
    """{« amelia:3 » : 4, …} : le numéro Instagram de chaque VA FR vu.

    Les clés `vues` encore sans numéro en reçoivent un, dans l'ordre (model,
    numéro) pour qu'un même lot donne toujours le même résultat, en sautant
    `eviter` (les numéros des VA US quand ils sont mêlés). Un numéro donné ne
    change plus."""
    with _VERROU_INSTAGRAM:
        table = _lire(_fichier_instagram(), {})
        table = {str(k): int(v) for k, v in table.items()
                 if isinstance(v, int) or str(v).isdigit()} if isinstance(table, dict) else {}
        neuves = set(vues) - set(table)
        if neuves:
            pris = set(table.values()) | {int(x) for x in eviter}
            n = DEBUT_INSTAGRAM
            for cle in sorted(neuves, key=lambda c: (c.split(":")[0], int(c.split(":")[1]))):
                while n in pris:
                    n += 1
                table[cle] = n
                pris.add(n)
            safe_json.write_text(_fichier_instagram(),
                                 json.dumps(table, ensure_ascii=False, indent=2, sort_keys=True))
            print(f"[podium] numéros Instagram : {len(neuves)} VA FR numérotés "
                  f"({', '.join(f'{c} -> {table[c]}' for c in sorted(neuves)[:8])}"
                  f"{'…' if len(neuves) > 8 else ''})", flush=True)
        return table


#: Les VA de Va IG dans la quinzaine de Threads : « Threads VA 023 », leur
#: numéro Instagram (numeros_instagram, celui que Va IG affiche) sur trois
#: chiffres. Propriétaire, 21/10/2026 : « écris Threads VA 023 pour que ce soit
#: courant qui c'est » (Instagram VA 23). Ni « Instagram VA n » (« ça fait
#: bizarre »), ni une numérotation à part (« Threads 01 », 84f42ad, une heure) :
#: « Threads VA » et trois chiffres ne croisent jamais un « Threads 92 » de
#: Threads.
def _libelle_va_ig(n: int) -> str:
    return f"Threads VA 0{int(n):02d}"


#: … et ceux de Twitter lus dans JESSY LE RETOUR et EMY TWITTER (_liens_twitter) :
#: « Threads VA 112 », un 1
#: devant leur numéro de Twitter (registre des trackings). Propriétaire,
#: 21/10/2026 : « lis aussi Jessye pour les liens, pour les clics, toujours
#: avec le truc pour différencier ». Le premier chiffre dit d'où vient le VA :
#: 0 Va IG, 1 Twitter ; un VA de Threads n'a pas de « VA ».
def _libelle_va_jessye(n: int) -> str:
    return f"Threads VA 1{int(n):02d}"


def _marque(gid: Optional[str], texte: str) -> str:
    """« Amelia VA 43 », « Jessye VA 28 » tels que ce serveur les montre : sous
    sa marque (clé « marque ») s'il en a une, sinon tels quels. Appliqué au
    texte assemblé, lignes ET avertissements (« Sans relevé : Jessye VA 5 ») :
    un nom de model oublié dans un coin la trahirait.

    Un VA US garde son numéro (« Instagram VA 28 ») ; un VA FR prend le sien
    (numeros_instagram), pour que deux lignes ne disent jamais la même chose."""
    pf = _profil(gid)
    marque = pf.get("marque")
    if not marque or not texte:
        return texte
    import liens_fr
    fr = {str(m.get("nom") or ""): k for k, m in liens_fr.MODELS.items()}
    fr["Amélia"] = "amelia"
    fr.pop("", None)
    us = str(pf.get("nom_us") or "")
    noms = set(fr) | ({us} if us else set())
    motif = re.compile(r"(?<![\w-])(" + "|".join(re.escape(n) for n in sorted(noms, key=len, reverse=True))
                       + r") VA (\d+)")
    vues = {f"{fr[m.group(1)]}:{int(m.group(2))}" for m in motif.finditer(texte) if m.group(1) in fr}
    eviter = set()
    if vues and _mele(gid):
        # VA US mêlés : leurs numéros (registre) ne sont donnés à aucun VA FR
        eviter = {int(e["numero"]) for e in (_lire_registre().get("trackings") or {}).values()
                  if isinstance(e, dict) and str(e.get("numero") or "").isdigit()}
    table = numeros_instagram(vues, eviter) if vues else {}

    def nom(m) -> str:
        if m.group(1) in fr:
            return f"{marque} VA {table[f'{fr[m.group(1)]}:{int(m.group(2))}']}"
        return f"{marque} VA {m.group(2)}"
    return motif.sub(nom, texte)


def _marque_lignes(gid: Optional[str], lignes: List[str]) -> List[str]:
    """_marque sur une liste de lignes, en une fois (une seule lecture de la
    table pour tout un classement)."""
    if not _profil(gid).get("marque") or not lignes:
        return lignes
    return _marque(gid, "\n".join(lignes)).split("\n")


def _nom_us(pf: Dict[str, Any], va: str) -> str:
    """« VA 12 » de Twitter tel qu'il s'affiche sur ce serveur (« Jessye VA 12 »)."""
    return f'{pf["nom_us"]} {va}' if pf.get("nom_us") else str(va)


def _us_manquants(us: Optional[Dict[str, Any]]) -> List[str]:
    """Les VA US sans relevé, absents d'un classement mêlé : à dire, jamais à taire."""
    return list((us or {}).get("illisibles") or []) if (us or {}).get("lignes") else []


def _mele(gid: Optional[str]) -> bool:
    """Ce serveur montre-t-il les VA US à côté des siens ? Le seul endroit qui
    lit la clé « avec_us » : la retirer coupe tout d'un coup."""
    return str(gid or "") != TWITTER_ID and bool(_profil(gid).get("avec_us"))


def _us_pour(gid: Optional[str], debut: dt.date, fin: dt.date,
             cl: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Les VA US à montrer à côté des VA FR de ce serveur, ou None.

    None aussi quand le relevé FR est vide : un classement fait des seuls VA
    US ne doit jamais paraître sur Va IG (personne n'y serait payable).
    """
    if not _mele(gid):
        return None
    if not (cl or {}).get("lignes"):
        return None
    us = _releve_us(debut, fin)
    if us is None:
        print(f"[podium] {gid} : VA US non affichés ({debut} → {fin}), relevé Twitter "
              "indisponible — message avec les seuls VA FR", flush=True)
    elif us.get("illisibles"):
        print(f'[podium] {gid} : {len(us["illisibles"])} VA US sans relevé, signalés dans le '
              "message : " + ", ".join(us["illisibles"][:8]), flush=True)
    return us


def _melange(cl: Dict[str, Any], us: Optional[Dict[str, Any]],
             pf: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    """Les lignes FR et US en une seule liste, du plus fort au plus faible.

    None quand il n'y a rien à mêler : le message est alors exactement celui
    d'avant. Chaque ligne garde son marché en interne (rien ne l'affiche :
    il sert à garder les VA FR visibles, à prendre le bon all-time, à nommer
    au journal les VA US primés, déjà primés sur Twitter).

    « prime » va aux trois premiers de CETTE liste, quel que soit leur marché
    (propriétaire, 03/10/2026 : « les primes elles vont aux 3 meilleurs VA,
    c'est tout »), au montant de leur rang, s'ils ont au moins un sub — la
    règle de suivi_va._annoncer_primes_fr, qui reçoit cette même liste (voir
    _classement_paye) et passe un gagnant à zéro sans donner sa prime au
    suivant. À égalité de clics, le tri stable garde l'ordre de chaque
    classement, VA FR d'abord : le même ordre à chaque relevé, et donc la
    même prime.
    """
    if not us or not us.get("lignes") or not cl.get("lignes"):
        return None
    tw = SERVEURS[TWITTER_ID]
    fr = [dict(x, marche=pf["marche"]) for x in cl["lignes"]]
    # « affiche » : le nom montre ; « va » reste le libelle de Twitter, celui
    # des totaux all-time et du journal des primes a payer a la main
    autres = [dict(x, marche=tw["marche"], affiche=_nom_us(pf, x["va"])) for x in us["lignes"]]
    mix = sorted(fr + autres, key=lambda x: (-int(x.get("clics") or 0),
                                             x["marche"] != pf["marche"]))
    for rang, x in enumerate(mix[:len(PRIMES)]):
        if int(x.get("clics") or 0) > 0:
            x["prime"] = PRIMES[rang]
    return mix


def _classement_paye(gid: Optional[str], cl: Dict[str, Any],
                     us: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Le classement que suivi_va paie : celui que le podium AFFICHE.

    Mêlé (Va IG, clé « avec_us ») : la liste de toute l'agence, dans l'ordre
    du message. suivi_va annonce au rang de la ligne : un VA FR 2e derrière un
    VA US apprend « 2e — 5$ », comme le dit son 💰. Avant, il recevait le
    classement FR seul, et l'aurait annoncé 1er. Une ligne US n'a pas de
    model : suivi_va ne lui trouve aucun ticket et la range dans « inconnus »
    — _payer la nomme au journal, avec sa prime Twitter.
    Sans VA US à côté, le classement FR, comme avant.
    """
    mix = _melange(cl, us, _profil(gid))
    return cl if mix is None else dict(cl, lignes=mix)


# ─── Threads : le relevé de Twitter, repris (clé « reprend ») ────────────
#: Les relevés complets d'un serveur que reprend un autre : {(gid, mesure,
#: début, fin): {t, jour, le, iso, cl}}. Le classement de Threads est celui de
#: Twitter : le refaire, c'était relire MyPuls et les listes GetMySocial que
#: Twitter venait de lire, pour les mêmes chiffres. SUR DISQUE, comme
#: _RELEVES : le bot redémarre à chaque déploiement, et chaque redémarrage
#: aurait fait relire à Threads ce que Twitter avait lu une heure plus tôt.
#: Quatre jours, comme _RELEVES : une quinzaine figée au bout de 48 h y
#: trouve encore le relevé de sa période entière.
_REPRIS: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
_REPRIS_LUS = False
GARDE_REPRIS_S = 4 * 86400


def _fichier_repris() -> Path:
    # relu à chaque appel : les tests déplacent DATA_DIR
    return DATA_DIR / "podium_repris.json"


def _charger_repris() -> None:
    """Reprend les relevés du disque, une fois par processus."""
    global _REPRIS_LUS
    if _REPRIS_LUS:
        return
    _REPRIS_LUS = True
    d = _lire(_fichier_repris(), {})
    if not isinstance(d, dict):
        return
    t = time.time()
    ecartes = 0
    for k, e in d.items():
        bouts = str(k).split("|")
        if len(bouts) != 4 or not isinstance(e, dict) or not isinstance(e.get("cl"), dict):
            ecartes += 1
            continue
        if 0 <= t - float(e.get("t") or 0) <= GARDE_REPRIS_S:
            _REPRIS[(bouts[0], bouts[1], bouts[2], bouts[3])] = e
    if ecartes:
        # une entrée abîmée n'arrête rien : Threads relira, et le journal le dit
        print(f"[podium] podium_repris.json : {ecartes} entrée(s) illisible(s), écartée(s)",
              flush=True)


def _garder_repris(gid: Optional[str], debut: dt.date, fin: dt.date,
                   cl: Dict[str, Any], source: str) -> None:
    """Garde le relevé d'un serveur que d'autres reprennent (Twitter, pour
    Threads). Un relevé raté est gardé aussi : Threads ne relit pas la source
    derrière Twitter qui vient d'échouer — il attend son prochain essai."""
    gid = str(gid or "")
    if not gid:
        return
    # Seulement ce qu'un serveur qui reprend celui-ci montrera : SA mesure, et
    # SA période — la quinzaine (« subs_seul ») ou la semaine du podium
    # (« podium_seul », qui commence un lundi). Les trackings de Twitter
    # quand Threads compte des clics, le jour du bonus : rien à garder (autant
    # d'écritures de moins par heure).
    if not any(_repris_de(g) == gid
               and (_source_subs(g) if subs_seulement(g) else _source(g)) == str(source)
               and (debut == saison_en_cours(debut)[0] if subs_seulement(g)
                    else debut.weekday() == 0 if podium_seulement(g) else True)
               for g in SERVEURS):
        return
    _charger_repris()
    t = time.time()
    for k in [k for k, e in _REPRIS.items()
              if not 0 <= t - float(e.get("t") or 0) <= GARDE_REPRIS_S]:
        _REPRIS.pop(k, None)
    _REPRIS[(gid, str(source), debut.isoformat(), fin.isoformat())] = {
        "t": t, "jour": _aujourdhui().isoformat(), "le": _horodatage(),
        "iso": _maintenant().isoformat(timespec="minutes"),
        "cl": json.loads(json.dumps(cl, ensure_ascii=False))}
    try:
        safe_json.write(_fichier_repris(), {"|".join(k): v for k, v in _REPRIS.items()})
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] relevé gardé pour les serveurs qui le reprennent, non enregistré "
              f"({type(e).__name__}: {e}) — perdu au prochain redémarrage", flush=True)


def _minutes_subs(gid: Optional[str]) -> int:
    """Le rythme du classement vivant de la quinzaine, en minutes."""
    return int(_profil(gid).get("minutes_subs") or _profil(gid).get("minutes")
               or _config().get("minutes_subs") or _config().get("minutes") or MINUTES_LIVE)


def _repris_rendu(e: Dict[str, Any]) -> Dict[str, Any]:
    """Une copie du relevé gardé, avec son heure : le pied du message dit
    l'heure du RELEVÉ (celle que Twitter affiche), pas celle de l'envoi."""
    cl = json.loads(json.dumps(e.get("cl") or {}, ensure_ascii=False))
    cl["releve_le"] = str(e.get("le") or "")
    cl["releve_iso"] = str(e.get("iso") or "")
    return cl


def _classement_repris(debut: dt.date, fin: dt.date, gid: str,
                       mesure: Optional[str] = None) -> Dict[str, Any]:
    """Le classement d'un serveur qui reprend un autre (Threads ← Twitter).

    Le relevé de Twitter pour la MÊME période, s'il a moins d'un passage
    (_minutes_subs), ou s'il a été pris après la fin de la période sans
    personne de manquant : le même classement, aucun appel. Sinon (Twitter
    n'a rien relevé depuis un passage : son salon introuvable, par exemple),
    un relevé neuf avec les sources de Twitter (classement(gid=Twitter)),
    gardé sous son nom : Threads ne le refait pas au tour suivant."""
    src = _repris_de(gid)
    cle = (src, _source(src, mesure), debut.isoformat(), fin.isoformat())
    _charger_repris()
    e = _REPRIS.get(cle)
    if e:
        cl_e = e.get("cl") or {}
        age = time.time() - float(e.get("t") or 0)
        entier = str(e.get("jour") or "") > fin.isoformat()
        if (0 <= age < _minutes_subs(gid) * 60
                or (entier and cl_e.get("lignes") and not cl_e.get("illisibles"))):
            print(f"[podium] {gid} : relevé de {src} du {e.get('le')} repris "
                  f"({debut} → {fin}), aucun appel", flush=True)
            return _repris_rendu(e)
    print(f"[podium] {gid} : aucun relevé récent de {src} pour {debut} → {fin} — "
          f"relevé ici avec les sources de {src}", flush=True)
    classement(debut, fin, gid=src, mesure=mesure)
    e = _REPRIS.get(cle)
    if e:
        return _repris_rendu(e)
    # classement() garde toujours ce qu'il rend : n'arrive que si l'écriture
    # en mémoire a été défaite entre-temps. Aucun relevé, jamais des zéros.
    print(f"[podium] {gid} : relevé de {src} introuvable après lecture — aucun relevé",
          flush=True)
    return {"lignes": [], "illisibles": [], "frais": False, "entites": 0, "liens": 0,
            "sans_numero": [], "gabarits": [], "erreur": f"relevé de {src} indisponible"}


def _repris_t(gid: Optional[str], jour: Optional[dt.date] = None) -> float:
    """L'heure du dernier relevé repris pour la quinzaine en cours (0 sans)."""
    src = _repris_de(gid)
    if not src:
        return 0.0
    debut, fin = saison_en_cours(jour)
    _charger_repris()
    # la mesure de CE serveur (classement la passe à _classement_repris)
    e = _REPRIS.get((src, _source_subs(gid), debut.isoformat(),
                     min(jour or _aujourdhui(), fin).isoformat()))
    return float((e or {}).get("t") or 0)


# ─── le message ──────────────────────────────────────────────────────────
def _heure_podium() -> int:
    return int(_config().get("heure") or HEURE_POST)


def _horodatage() -> str:
    return _maintenant().strftime("%d/%m à %Hh%M")


def _instantane(cl: Dict[str, Any], fin: Optional[dt.date] = None) -> Dict[str, Any]:
    """Ce qu'on garde du dernier relevé réussi, pour pouvoir figer sans GetMySocial.

    Si GetMySocial ne rend rien le jour où une période se termine, son message
    doit quand même cesser de se dire « en cours » : on le fige alors sur ces
    chiffres-là, et le message dit de quand ils datent. `fin` : le dernier
    jour que ce relevé demandait (voir _couvre).
    """
    return {"lignes": [dict(x) for x in (cl.get("lignes") or [])],
            "illisibles": list(cl.get("illisibles") or []),
            "frais": bool(cl.get("frais", True)),
            "sans_numero": list(cl.get("sans_numero") or []),
            "sans_tracking": list(cl.get("sans_tracking") or []),
            "introuvables": list(cl.get("introuvables") or []),
            "en_attente": list(cl.get("en_attente") or []),
            "conflits": list(cl.get("conflits") or []),
            # un relevé repris (Threads) date de quand Twitter l'a fait : figer
            # dessus doit dire cette heure-là, et _couvre en juger sur elle
            "le": cl.get("releve_le") or _horodatage(),
            "jusqu_au": fin.isoformat() if fin else "",
            "le_iso": cl.get("releve_iso") or _maintenant().isoformat(timespec="minutes")}


def _couvre(snap: Dict[str, Any], fin: dt.date) -> bool:
    """Le relevé gardé compte-t-il la période ENTIÈRE, son dernier jour compris ?

    Il faut qu'il ait demandé ce jour-là ET qu'il ait été pris après : un
    relevé du dimanche 20h n'a pas les clics du dimanche soir. Celui du lundi
    00h10 (« semaine terminée ») les a : figer dessus ne trompe personne, et
    se passe d'un nouvel appel à GetMySocial.
    """
    try:
        return (bool(snap.get("lignes"))
                and str(snap.get("jusqu_au") or "") >= fin.isoformat()
                and str(snap.get("le_iso") or "")[:10] > fin.isoformat())
    except Exception:
        return False


# Un 403 de Discord n'est pas toujours définitif : 50001 (Missing Access) et
# 50013 (Missing Permissions) viennent des réglages du salon, et l'accès revient
# quand on le rend. Les prendre pour « message supprimé » notait la semaine
# figée et l'oubliait : une fois l'accès rendu, elle restait « SEMAINE EN
# COURS » pour toujours.
ACCES_RETIRE = (50001, 50013)


def _passager(code: Any, rep: Any = None) -> bool:
    """Discord injoignable, qui freine, ou un salon dont l'accès a été retiré :
    ça repassera, on réessaie plus tard sur le MÊME message.

    Un 404 (message supprimé à la main) ou un 403 50005 (message posté par un
    autre bot, que celui-ci ne peut pas éditer) ne repassera jamais : là, on
    se rabat tout de suite au lieu d'attendre pour rien.
    """
    try:
        c = int(code)
    except Exception:
        return True
    if c == 403 and isinstance(rep, dict):
        try:
            return int(rep.get("code") or 0) in ACCES_RETIRE
        except Exception:
            return False
    return c <= 0 or c == 429 or c >= 500


BOUTON_MAJ = "podium:maj"
#: « 👀 Pseudos » sous le classement de la quinzaine (clé « bouton_pseudos »).
BOUTON_PSEUDOS = "podium:pseudos"


#: « 👀 Pseudos » sous le bonus du jour et le podium de la semaine
#: (propriétaire, 24/10/2026, devant le bonus du jour de TRUST TWITTER : « tu
#: peux me mettre les yeux pour mettre les pseudos »). La réponse lit le
#: message cliqué lui-même : le bonus d'un jour passé, ou une semaine figée,
#: montrent leurs propres VA, sans relevé ni état à garder.
BOUTON_PSEUDOS_MSG = "podium:pseudos:msg"
YEUX_SOUS_PODIUM = {TWITTER_ID, THREADS_ID, AGENCY_IG_ID}


def _yeux_qui_lisent() -> Dict[str, Any]:
    """Une rangée « 👀 Pseudos » qui lit le message cliqué lui-même."""
    return {"components": [{"type": 1, "components": [
        {"type": 2, "style": 2, "label": "Pseudos", "emoji": {"name": "👀"},
         "custom_id": BOUTON_PSEUDOS_MSG}]}]}


def _rangee_yeux_message(gid: Optional[str]) -> Dict[str, Any]:
    """La rangée « 👀 Pseudos » d'un podium ou d'un bonus, sur un serveur qui
    la veut ; {} ailleurs (le message reste celui d'avant)."""
    if str(gid or "") not in YEUX_SOUS_PODIUM or not _profil(gid).get("bouton_pseudos"):
        return {}
    return _yeux_qui_lisent()


def _bouton_yeux() -> Dict[str, Any]:
    return {"type": 2, "style": 2, "label": "Pseudos",
            "emoji": {"name": "👀"}, "custom_id": BOUTON_PSEUDOS}


def _boutons(gid: Optional[str], vivant: bool, pseudos: bool = False) -> Dict[str, Any]:
    """Ce qu'un message envoyé à Discord porte en plus de son embed.

    Vivant, sur un serveur à bouton : le bouton « 🔄 Mettre à jour ». Figé :
    « components » vide, envoyé exprès. Une édition qui ne dit rien des
    composants les GARDE : le message figé aurait encore proposé de mettre à
    jour une période finie. Serveur sans aucune des deux clés (« bouton_maj »,
    « bouton_pseudos ») : rien du tout, le message est celui d'avant, à
    l'octet près. Twitter, Threads : « 👀 Pseudos » seul, sous la quinzaine
    vivante. `pseudos` et non vivant (les pages d'une quinzaine finie) :
    « 👀 Pseudos » qui lit la page elle-même, sur tout serveur qui a les yeux.
    Avec un thème, seul le libellé change (« Relancer la course ») : l'emoji
    et le custom_id restent, un bouton déjà posé continue de marcher.
    """
    pf = _profil(gid)
    if pseudos and not vivant and pf.get("bouton_pseudos"):
        # Propriétaire, 01/11/2026, devant la quinzaine finie de Va IG : « dis-moi
        # pourquoi là y a pas les yeux pour voir leur pseudo ». Le 👀 de la
        # quinzaine vivante (BOUTON_PSEUDOS) montre la quinzaine EN COURS : ses
        # pages figées le perdaient, au moment même de payer. Celui-ci lit la
        # page cliquée (_voir_pseudos_message), sans relevé ni état.
        return _yeux_qui_lisent()
    if "bouton_maj" not in pf:
        # Twitter, Threads : pas de 🔄, seulement « 👀 Pseudos » sous la
        # quinzaine vivante. Le podium de la semaine, vivant ou figé :
        # « 👀 Pseudos » qui lit le message lui-même (_rangee_yeux_message,
        # 24/10/2026)
        if not pseudos:
            return _rangee_yeux_message(gid)
        if "bouton_pseudos" not in pf:
            return {}
        if vivant and pf["bouton_pseudos"]:
            return {"components": [{"type": 1, "components": [_bouton_yeux()]}]}
        return {"components": []}
    if not (vivant and pf["bouton_maj"]):
        return {"components": []}
    th = _theme(gid)
    rang = [{"type": 2, "style": 2, "label": th["bouton"] if th else "Mettre à jour",
             "emoji": {"name": "🔄"}, "custom_id": BOUTON_MAJ}]
    # `pseudos` : le classement de la quinzaine seulement, sur un serveur qui
    # le veut (le staff y lit qui est derrière chaque numéro, en privé)
    if pseudos and pf.get("bouton_pseudos"):
        rang.append(_bouton_yeux())
    return {"components": [{"type": 1, "components": rang}]}


def _notes_tracking(cl: Dict[str, Any]) -> List[str]:
    """Ce que le comptage par tracking (Twitter) laisse de côté, dit en
    nombre seulement : le classement est anonyme, un nom de lien n'y a pas
    sa place (le journal les nomme)."""
    out: List[str] = []
    n = len(cl.get("sans_tracking") or [])
    if n:
        out.append(f"ℹ️ _{n} lien{'s' if n > 1 else ''} sans tracking OnlyFans, "
                   f"pas compté{'s' if n > 1 else ''}._")
    n = len(cl.get("en_attente") or [])
    if n:
        # un VA neuf : pas encore de numéro, il paraîtra quand MyPuls le
        # connaîtra, avec tous ses clics de la période
        out.append(f"ℹ️ _{n} tracking{'s' if n > 1 else ''} neuf{'s' if n > 1 else ''} "
                   f"pas encore dans MyPuls, pas encore classé{'s' if n > 1 else ''}._")
    n = len(cl.get("conflits") or [])
    if n:
        # ne se règle pas tout seul : un lien GetMySocial à corriger
        out.append(f"⚠️ _{n} tracking{'s' if n > 1 else ''} partagé{'s' if n > 1 else ''} entre "
                   f"plusieurs VA ou changé{'s' if n > 1 else ''} de mains : leurs VA restent "
                   "sans relevé jusqu'à correction des liens._")
    n = len(cl.get("introuvables") or [])
    if n:
        out.append(f"⚠️ _{n} tracking{'s' if n > 1 else ''} introuvable{'s' if n > 1 else ''} "
                   f"dans MyPuls, compté{'s' if n > 1 else ''} à zéro : lien à vérifier._")
    return out


def _avert_dernier_releve(snap: Dict[str, Any], periode: str, gid: Optional[str] = None) -> str:
    return (f'⚠️ _Chiffres du dernier relevé ({snap.get("le") or "date inconnue"}) : '
            f"{_service(gid)} n'a pas rendu {periode} entière._")


def _avert_us(us: Optional[Dict[str, Any]], etat: str, liste_dite: bool = False,
              pf: Optional[Dict[str, Any]] = None) -> List[str]:
    """Les lignes « ⚠️ » d'un classement mêlé pour les VA US qui y manquent.

    Avant, un VA de Twitter sans relevé disparaissait du message de Va IG sans
    un mot (le journal seul le disait), et les médailles glissaient d'un cran.
    Les mots restent neutres (« Sans relevé », pas « VA US ») : le classement
    se présente comme celui de toute l'agence, sans marché ligne à ligne,
    mais qui manque est toujours dit, nom par nom.
    `etat` : en_cours, termine, paie (podium arrêté) ou final (quinzaine,
    sans prime) — ce qui sera encore relu, ou ce qu'il reste à faire.
    `liste_dite` : la liste FR, elle aussi périmée, l'a déjà dit — sans
    marché, une seconde ligne presque identique ne dirait rien de plus.
    """
    out: List[str] = []
    # les noms tels que le classement les montre (« Jessye VA 3 »)
    manque = [_nom_us(pf or {}, v) for v in _us_manquants(us)]
    if manque:
        plus = len(manque) > 1
        suite = {"en_cours": (", ils remonteront" if plus else ", il remontera")
                             + " au prochain passage.",
                 "termine": (", ils seront relus" if plus else ", il sera relu")
                            + " pour le podium officiel.",
                 # le podium arrêté paie les trois premiers de toute l'agence :
                 # un VA US absent a pu en être, et décaler les rangs payés —
                 # le même avertissement qu'un VA FR illisible
                 "paie": ", à confirmer avant de payer."}.get(etat, ".")
        out += ["", "⚠️ **Sans relevé** : " + ", ".join(manque)
                + f' — {"absents" if plus else "absent"} de ce classement' + suite]
    if (us or {}).get("lignes") and not us.get("frais", True) and not liste_dite:
        out += ["", "⚠️ _Liste des liens non rafraîchie : des VA peuvent manquer._"]
    return out


def _lignes_podium_mix(mix: List[Dict[str, Any]], pf: Dict[str, Any],
                       med: Optional[List[str]] = None,
                       th: Optional[Dict[str, Any]] = None) -> List[str]:
    """Les lignes du podium quand VA FR et VA US sont mêlés.

    Médailles et 💰 aux trois premières places, quel que soit le marché — le
    💰 seulement sur une ligne d'au moins un sub (voir _melange). Rien d'autre
    à côté du montant : le rang de la ligne EST celui que suivi_va annonce, et
    celui qu'on donne pour réclamer. Tous les VA FR restent visibles, même
    au-delà des quinze premiers : ce sont eux qui lisent ce salon, et un VA US
    plus fort en clics ne doit pas leur cacher leur rang.
    `med`, `th` : les marqueurs et le thème du serveur (têtes, 🪙, 🏎️) ; sans
    eux, les médailles et le 💰 d'avant.
    """
    med = med or MEDAILLES
    piece = th["piece"] if th else "💰"
    suite = f'{th["suite"]} ' if th else ""
    montres = [i for i, x in enumerate(mix)
               if i < COMBIEN_AFFICHES or x["marche"] == pf["marche"]]
    out: List[str] = []
    avant = -1
    for i in montres:
        x = mix[i]
        if i != avant + 1:
            out.append("…")
        avant = i
        if i < 3:
            # le même 💰 que Twitter ; absent sur une ligne à zéro sub, que
            # suivi_va ne paie pas (signalé le 03/10 : « 0 subs · 💰 3$ »)
            queue = f' · {piece} **{x["prime"]:.0f}$**' if x.get("prime") else ""
            out.append(f'{med[i]} **{x.get("affiche") or x["va"]}** — **{x["clics"]}** subs{queue}')
        else:
            out.append(f'{i + 1}. {suite}{x.get("affiche") or x["va"]} — **{x["clics"]}** subs')
    reste = len(mix) - len(montres)
    if reste > 0:
        out.append(f'… _et {reste} autre{"s" if reste > 1 else ""}_ 👏')
    return out


#: Le podium de la semaine au format du bonus du jour (propriétaire,
#: 25/10/2026, devant le podium de Twitter : « prime pour le classement sur la
#: semaine, que les 3 premiers, comme bonus journalier, pour les 3 serveurs »).
PODIUM_COURT = {TWITTER_ID, THREADS_ID, AGENCY_IG_ID}


def _embed_podium_court(cl: Dict[str, Any], debut: dt.date, fin: dt.date, en_cours: bool,
                        gid: Optional[str], termine: bool, avertissement: str) -> Dict[str, Any]:
    """Le podium de la semaine comme le bonus du jour : les trois premiers et
    leur prime (PRIMES), le minuteur tant que la semaine court, la consigne,
    « Un seul prix par personne ». Ni places 4 et plus, ni « … et N autres »,
    ni bloc des primes en double, ni « 🔢 ton numéro », ni avertissements :
    ceux-là vont au journal (_taire_avert), et le staff lit les « sans
    relevé » au bouton 👀. Sous le minimum de la semaine (MINIMUM_SEMAINE),
    la place reste affichée, « → pas de prime (min. 100) », et suivi_va ne
    l'annonce pas (prime_semaine_due)."""
    pf = _profil(gid)
    unite = _unite(gid)
    lignes = cl["lignes"]
    mini = int(MINIMUM_SEMAINE.get(str(gid or ""), 0))
    c = []
    for i in range(len(PRIMES)):
        x = lignes[i] if i < len(lignes) else None
        if x is None:
            c.append(f'{MEDAILLES[i]} **—** → **{PRIMES[i]:.0f}$**')
            continue
        # la ligne interne (VA 41) garde l'affichage de sa prime, comme au
        # bonus du jour : personne ne la touche (prime_semaine_due)
        paye = x.get("interne") or int(x.get("clics") or 0) >= mini
        c.append(f'{MEDAILLES[i]} **{x["va"]}** — **{x["clics"]} {unite}** → '
                 + (f'**{PRIMES[i]:.0f}$**' if paye
                    else f'pas de prime (min. {mini})' if mini > 1 else "pas de prime"))
    if mini > 1:
        c += ["", f"Minimum {mini} {unite} dans la semaine pour toucher la prime."]
    if en_cours and MINUTEUR:
        c += ([] if mini > 1 else [""]) + [ligne_minuteur(_minutes_podium(gid))]
    c += ["", "——————————",
          _reclamer_prime(pf, "💸 **Pour recevoir ta prime :**", "ton rang de la semaine")]
    taire = []
    if cl["illisibles"]:
        taire.append("Sans relevé : " + ", ".join(cl["illisibles"]))
    if not cl["frais"]:
        taire.append("Liste des liens non rafraîchie : des comptes peuvent manquer.")
    taire += _notes_tracking(cl) + ([avertissement] if avertissement else [])
    if taire:
        _taire_avert(gid, "le podium", taire)
    semaine = f'{debut.strftime("%d/%m")} → {(debut + dt.timedelta(days=6)).strftime("%d/%m")}'
    return {"title": (f"🔴 Podium {unite} de la semaine · {semaine}" if en_cours
                      else f"🏁 Podium {unite} · semaine du {semaine} terminée" if termine
                      else f"🏆 Podium {unite} de la semaine · {semaine}"),
            "color": 0xE67E22 if en_cours else 0x95A5A6 if termine else 0xF1C40F,
            "description": _marque(gid, "\n".join(c))[:4096],
            "footer": {"text": "Un seul prix par personne · payé à la main après vérification"
                               + ("" if en_cours else " · semaine terminée" if termine
                                  else " · résultat final")}}


def embed_podium(cl: Dict[str, Any], debut: dt.date, fin: dt.date,
                 en_cours: bool = False, gid: Optional[str] = None,
                 termine: bool = False, avertissement: str = "",
                 us: Optional[Dict[str, Any]] = None, tetes: bool = True) -> Dict[str, Any]:
    """Le message de la semaine, dans l'un de ses trois états :

    - `en_cours` : le message vivant, réédité tout au long de la semaine ;
    - `termine` : le lundi avant l'heure du podium — la semaine entière est
      comptée, le podium officiel est annoncé pour l'heure dite ;
    - ni l'un ni l'autre : le résultat final. Il ne bougera plus, et il le dit.

    `us` (Va IG, clé « avec_us ») : le classement des VA de Twitter, mêlé à
    celui des VA FR (`cl`) ; les primes vont aux trois premiers de la liste
    mêlée, celle que suivi_va reçoit (_classement_paye).

    `tetes=False` (thème) : 👑 ⭐ 🍄 au lieu des têtes du cache — un message
    figé dont les têtes n'ont pas pu être vérifiées (_tetes_sures).
    """
    pf = _profil(gid)
    lignes = cl["lignes"]
    mix = _melange(cl, us, pf)
    if str(gid or "") in PODIUM_COURT and mix is None:
        return _embed_podium_court(cl, debut, fin, en_cours, gid, termine, avertissement)
    tw = SERVEURS[TWITTER_ID]
    # le thème ne change que l'habillage (voir THEMES) ; sans lui, chaque
    # chaîne ci-dessous est celle d'avant
    th = _theme(gid)
    etat = "en_cours" if en_cours else "termine" if termine else "final"
    med = _marqueurs(gid, tetes)
    # mêlé, l'en-tête dit seulement que le classement couvre toute l'agence :
    # c'est vrai, et c'est le compromis annoncé au propriétaire (pas de VA US
    # rebaptisés en VA FR, pas de marché ligne à ligne)
    abo = (f'Abonnements via {pf["source"]} — clics **{_mesure_dite(pf)}**' if mix is None
           else "Abonnements de **toute l'agence**")
    unite = _unite(gid)
    if unite != "subs":
        # Threads : des clics, pas des abonnements, ni « via Twitter » ni
        # « tracking » : ses clics uniques vers OnlyFans, US + UK
        abo = f'Clics **{_mesure_dite(pf)}** vers OnlyFans'
    elif pf.get("mesure") == "agency_abonnes" or pf.get("mesure_podium") == "tracking_abonnes":
        # Agency, et Twitter depuis le 24/10/2026 : des abonnés, pas des clics
        abo = f'Abonnés **tracking OF** via {pf["source"]}'
    elif pf.get("mesure_podium") == "abonnes":
        # Va IG depuis le 27/10/2026 : ses vrais abonnés, plus « clics FR »
        abo = f'Abonnés **OF + MYM** via {pf["source"]}'
    if en_cours:
        c = [f'🗓️ **Semaine en cours** — depuis le **{debut.strftime("%d/%m")}**, '
             f'arrêté au **{fin.strftime("%d/%m")}**',
             abo,
             # le minuteur (25/10/2026) à la place de « mis à jour plusieurs
             # fois par jour » : il dit quand
             (th["lignes"]["en_cours"] if th
              else ligne_minuteur(_minutes_podium(gid)) if MINUTEUR
              else "🔴 _Mis à jour tout seul, plusieurs fois par jour. Rien n'est joué._"), ""]
    else:
        # passé l'heure (bot redémarré pendant que le podium échoue), « à 9h »
        # serait déjà faux
        quand = (f"ce lundi à {_heure_podium()}h" if _maintenant().hour < _heure_podium()
                 else "dans la journée")
        if th:
            dit = th["lignes"][etat].format(quand=quand)
        else:
            dit = (f"🏁 _Semaine terminée. Le podium officiel arrive {quand}, sur ce message._"
                   if termine
                   else "🔒 _Semaine terminée : classement arrêté, il ne bougera plus._")
        c = [f'🗓️ Semaine du **{debut.strftime("%d/%m")}** au **{fin.strftime("%d/%m/%Y")}**',
             abo, dit, ""]
    if mix is not None:
        c += _lignes_podium_mix(mix, pf, med, th)
    else:
        piece = th["piece"] if th else "💰"
        suite = f'{th["suite"]} ' if th else ""
        # la prime de chaque ligne : celle de son rang tant qu'aucun minimum
        # ni « un seul prix par personne » ne s'en mêle (Twitter d'avant, à
        # l'octet près), sinon primes_semaine — ce que suivi_va paiera
        mini = int(MINIMUM_SEMAINE.get(str(gid or ""), 0))
        primes = (primes_semaine(gid, lignes) if mini or pf.get("un_prix_par_personne")
                  else [{"prime": PRIMES[i] if i < len(PRIMES) else None, "raison": ""}
                        for i in range(len(lignes))])
        for i, x in enumerate(lignes[:COMBIEN_AFFICHES]):
            pr = primes[i]
            gain = (f' · {piece} **{pr["prime"]:.0f}$**' if pr["prime"]
                    else f' · pas de prime (min. {mini})' if pr["raison"] == "minimum" and i < 3
                    else " · déjà primé (un seul prix par personne)" if pr["raison"] == "un_seul_prix"
                    else "")
            if i < 3:
                c.append(f'{med[i]} **{x["va"]}** — **{x["clics"]}** {unite}{gain}')
            else:
                c.append(f'{i + 1}. {suite}{x["va"]} — **{x["clics"]}** {unite}{gain}')
        reste = len(lignes) - COMBIEN_AFFICHES
        if reste > 0:
            c.append(f'… _et {reste} autre{"s" if reste > 1 else ""}_ 👏')
    if not lignes:
        c.append("_Aucun relevé cette semaine._")

    # mêlé aussi, les mots de Twitter : les primes vont aux trois premiers du
    # classement affiché, VA US compris (propriétaire, 03/10/2026), et le rang
    # affiché est celui qu'on réclame. Avant, « 🥈 2e VA FR » renvoyait à un
    # second classement, celui des seuls VA FR, que le message ne montrait pas.
    c += ["", th["primes"] if th else "🎁 **Les 3 meilleurs de la semaine touchent une prime :**"]
    for i, p in enumerate(PRIMES):
        c.append(f'{med[i]} {i + 1}{"er" if i == 0 else "e"} → **{p:.0f}$**')
    if int(MINIMUM_SEMAINE.get(str(gid or ""), 0)) > 1 and mix is None:
        c.append(f'Minimum {int(MINIMUM_SEMAINE[str(gid)])} {unite} dans la semaine pour toucher la prime.')
    c += ["", _reclamer_prime(pf, "💸 **Pour recevoir ta prime :**", "ton rang de la semaine"),
          "Un seul prix par personne · payé à la main après vérification",
          "", "🔢 _Ton numéro de VA ne change jamais : c'est le même chaque semaine._"]

    debut_avert = len(c)
    if cl["illisibles"]:
        # « il remontera au prochain passage » n'est vrai que du message
        # vivant : un message figé n'a plus de prochain passage
        c += ["", "⚠️ **Classement incomplet** : " + ", ".join(cl["illisibles"])
                  + " — relevé indisponible"
                  + (", il remontera au prochain passage." if en_cours
                     else ", il sera relu pour le podium officiel." if termine
                     else ", à confirmer avant de payer.")]
    if not cl["frais"]:
        c += ["", "⚠️ _Liste des liens non rafraîchie (GetMySocial injoignable) : "
                  "des comptes peuvent manquer._"]
    if cl.get("sans_numero"):
        c += [f'ℹ️ _{len(cl["sans_numero"])} compte(s) pas encore numéroté(s), '
              "écarté(s) le temps que la liste revienne._"]
    c += _notes_tracking(cl)
    if mix is not None:
        c += _avert_us(us, "en_cours" if en_cours else "termine" if termine else "paie",
                       liste_dite=not cl["frais"], pf=pf)
    if avertissement:
        c += ["", avertissement]
    if pf.get("sans_avertissements"):
        _taire_avert(gid, "le podium", c[debut_avert:])
        c = c[:debut_avert]

    pied = (f'YOULAB • Marché {pf["marche"]} · comptes VA, sans pseudo' if mix is None
            else f'YOULAB • Marchés {pf["marche"]} + {tw["marche"]} · comptes VA, sans pseudo')
    if en_cours:
        pied += " · mis à jour " + _horodatage()
    elif termine:
        pied += " · semaine terminée · relevé du " + _horodatage()
    else:
        pied += " · résultat final"
    texte = _marque(gid, "\n".join(c))
    if len(texte) > 4096 and th:
        # L'habillage rallonge le message. Une tête de personnage s'écrit
        # « <:kart_mario:1234…> », 33 caractères contre un pour 👑, et il y en
        # a six (podium et bloc des primes) : près de deux cents de plus. Le
        # kart des places 4 et plus en ajoute trois par ligne : une centaine
        # de VA FR, encore deux cents. Relu en revue : à 100 VA FR, le message
        # sans thème tenait, celui du thème était coupé au milieu de la
        # réclamation des primes. Le thème ne doit jamais faire couper ce qui
        # tiendrait sans lui : il cède son habillage, le plus lourd d'abord,
        # tant que ça ne tient pas. Ainsi réduit, il n'est jamais plus long
        # que sans thème (ses lignes d'état et de primes sont plus courtes, ou
        # égales pour « terminée »). Les remplacements donnent exactement le
        # rendu sans cet habillage : aucun nom de VA ne contient « <:kart_ »,
        # et seules les lignes de rang commencent par « 4. 🏎️ ».
        retire = []
        if med != th["repli"]:
            for tete, repli in zip(med, th["repli"]):
                texte = texte.replace(tete, repli)
            retire.append(f"les têtes ({' '.join(th['repli'])} à la place)")
        if len(texte) > 4096:
            texte = re.sub(rf"^(\d+)\. {re.escape(th['suite'])} ", r"\1. ", texte, flags=re.M)
            retire.append(f"le {th['suite']} des places 4 et plus")
        print(f"[podium] {gid} : podium trop long avec l'habillage du thème — retiré : "
              f"{', '.join(retire)}", flush=True)
    if len(texte) > 4096:
        # Discord refuse au-delà : coupé, mais jamais sans le dire
        print(f"[podium] {gid} : podium de {len(texte)} caractères, coupé à 4096 (limite de "
              f"Discord) : la fin du message manque", flush=True)
    if th:
        return {"title": th["titres"][etat],
                "color": th["couleurs"][etat],
                "thumbnail": _vignette(th, "podium"),
                "description": texte[:4096],
                "footer": {"text": pied}}
    mot = unite.upper()
    return {"title": (f"🔴 PODIUM {mot} — SEMAINE EN COURS" if en_cours
                      else f"🏁 PODIUM {mot} — SEMAINE TERMINÉE" if termine
                      else f"🏆 PODIUM {mot} DE LA SEMAINE"),
            "color": 0xE67E22 if en_cours else 0x95A5A6 if termine else 0xF1C40F,
            "description": texte[:4096],
            "footer": {"text": pied}}


def pages_subs(cl: Dict[str, Any], debut: dt.date, fin: dt.date,
               totaux: Dict[str, int], gid: Optional[str] = None,
               final: bool = False, avertissement: str = "",
               us: Optional[Dict[str, Any]] = None,
               totaux_us: Optional[Dict[str, int]] = None,
               tetes: bool = True) -> List[Dict[str, Any]]:
    """Le classement de la quinzaine, découpé en autant de messages qu'il faut.

    Discord coupe une description à 4096 caractères. Plutôt que de tronquer —
    ce qui ferait croire à quelqu'un du bas de tableau qu'il n'existe pas —, on
    répartit sur plusieurs messages, numérotés « page 2/3 ». Le total de la
    période va sur la dernière page : c'est là qu'on le cherche.

    `final` : la quinzaine est finie, ces pages ne bougeront plus. Le titre
    porte ses dates (plusieurs quinzaines figées se suivent dans le salon) et
    plus rien ne promet un « prochain passage ».

    `us`, `totaux_us` (Va IG, clé « avec_us ») : les VA de Twitter et leurs
    totaux « depuis toujours », mêlés aux VA FR.
    `tetes=False` : comme embed_podium (page figée aux têtes invérifiées).
    """
    p = _profil(gid)
    lignes = cl["lignes"]
    mix = _melange(cl, us, p)
    tw = SERVEURS[TWITTER_ID]
    # « clics » sur Threads (clé « unite »), « subs » ailleurs, comme avant
    unite = _unite(gid)
    # le thème : titre, couleur, vignette, têtes au top 3 et 🏎️ ensuite. La
    # quinzaine ne paie rien : pas de 🪙 ici, comme pas de 💰 sans thème
    th = _theme(gid)
    med = _marqueurs(gid, tetes)
    suite = f'{th["suite"]} ' if th else ""
    if mix is None:
        tete = (f'🗓️ Période **{debut.strftime("%d/%m")} → {fin.strftime("%d/%m/%Y")}** '
                f'· depuis le {debut.strftime("%d/%m")} à 00h00\n'
                + (f'Abonnés **OF + MYM** · **{len(lignes)}** comptes classés\n'
                   if p.get("mesure_subs") == "abonnes" else
                   f'Abonnés **tracking OF** · **{len(lignes)}** comptes classés\n'
                   if p.get("mesure_subs") in ("tracking_abonnes", "agency_quinzaine") else
                   f'Clics **uniques {p["marche_subs"]}** · **{len(lignes)}** comptes classés\n'
                   "_US : clics uniques US + UK + Canada · GBL : clics de tous les pays_\n"
                   if p.get("us_gbl") and p.get("marche_subs") else
                   f'Clics **{_mesure_dite(p)}** · **{len(lignes)}** comptes classés\n'))
    else:
        # le même en-tête que le podium mêlé : toute l'agence, sans marché
        tete = (f'🗓️ Période **{debut.strftime("%d/%m")} → {fin.strftime("%d/%m/%Y")}** '
                f'· depuis le {debut.strftime("%d/%m")} à 00h00\n'
                f"Subs de **toute l'agence** · **{len(mix)}** comptes classés\n")
    if final:
        tete += "🔒 _Période terminée : classement arrêté, il ne bougera plus._\n"
    elif MINUTEUR:
        tete += ligne_minuteur(_minutes_subs(gid)) + "\n"

    rangs = []
    for i, x in enumerate(lignes if mix is None else mix):
        if mix is None:
            at = totaux.get(x["va"])
        else:
            # « VA 3 » de Twitter et « Amelia VA 3 » ne sont pas la même
            # personne : chaque total vient du fichier de son serveur
            at = (totaux if x["marche"] == p["marche"] else (totaux_us or {})).get(x["va"])
        # le total « depuis toujours » est relevé une fois par jour, la période
        # en direct : « 47 clics · 🌐 41 all-time » se lisait sur Threads et Va IG
        # (audit du 20/10/2026). Il contient la période : jamais moins qu'elle.
        if at is not None:
            at = max(int(at), int(x["clics"] or 0))
        suffixe = (f' · 🌐 {at} all-time'
                   if at is not None and p.get("alltime_subs", True) else "")
        nom = x.get("affiche") or x["va"]
        if p.get("us_gbl") and "gbl" in x:
            # Threads (propriétaire, 21/10/2026 : « je veux avoir us : et le
            # gbl : ») : ce qui classe, puis tous pays, puis l'all-time des
            # clics (_alltime_clics), « — » quand illisible
            g = "**" if i < 3 else ""
            def v(n):
                return "—" if n is None else n
            # sur une ligne (propriétaire, 21/10/2026 : « pas possible de faire
            # en une ligne ? ») ; les abonnés restent dans « 📈 Mes stats »
            reste = (f' · 🌐 {v(x["at_clics"])} all-time click' if "at_clics" in x else "")
            rangs.append(f'{med[i]} **{nom}** — US : **{x["clics"]}** · GBL : **{x["gbl"]}**{reste}'
                         if i < 3 else
                         f'{i + 1}. {suite}{nom} — US : {x["clics"]} · GBL : {x["gbl"]}{reste}')
            continue
        rangs.append(f'{med[i]} **{nom}** — **{x["clics"]}** {unite}{suffixe}'
                     if i < 3 else
                     f'{i + 1}. {suite}{nom} — {x["clics"]} {unite}{suffixe}')
    if not rangs:
        rangs = ["_Aucun relevé pour cette période._"]

    # mêlé : un seul total, celui de toutes les lignes affichées — l'en-tête
    # annonce toute l'agence, un total par marché redirait ce qu'on ne dit plus
    total = sum(int(x["clics"]) for x in (lignes if mix is None else mix))
    queue = [f'\n👥 **Total période**\n**{total}** {unite}']
    if p.get("us_gbl") and mix is None and all("gbl" in x for x in lignes):
        queue = [f'\n👥 **Total période**\nUS : **{total}** · GBL : '
                 f'**{sum(int(x["gbl"]) for x in lignes)}**']

    if cl["illisibles"]:
        if final:
            queue.append("\n⚠️ Relevé indisponible : " + ", ".join(cl["illisibles"])
                         + " — à confirmer.")
        else:
            # la quota GetMySocial n'explique rien quand les clics viennent
            # de MyPuls (Twitter) : les noms, alors
            pourquoi = _quota_dit() if _source(gid) not in MESURES_MYPULS else ""
            if pourquoi:
                # la raison, pas le mur de noms : vingt-trois lignes de VA
                # prenaient la moitié du message sans rien expliquer
                queue.append(f'\n⚠️ **{len(cl["illisibles"])}** compte(s) sans relevé '
                             f'— {pourquoi}.')
            else:
                queue.append("\n⚠️ Sans relevé cette fois : " + ", ".join(cl["illisibles"])
                             + " — ils remonteront au prochain passage.")
    if not cl["frais"]:
        queue.append("\n⚠️ _Liste des liens non rafraîchie : des comptes peuvent manquer._")
    queue += ["\n" + x for x in _notes_tracking(cl)]
    if mix is not None:
        queue += ["\n" + x for x in _avert_us(us, "final" if final else "en_cours",
                                               liste_dite=not cl["frais"], pf=p) if x]
    if avertissement:
        queue.append("\n" + avertissement)
    if p.get("sans_avertissements"):
        _taire_avert(gid, "la quinzaine", queue[1:])
        queue = queue[:1]
    # sous la marque du serveur AVANT le découpage : « Instagram » est plus
    # long que « Amelia », les pages se mesurent telles qu'elles partiront.
    # Les lignes d'abord : un VA classé prend son numéro avant un absent
    rangs = _marque_lignes(gid, rangs)
    bas = _marque(gid, "\n".join(queue))

    # on remplit page par page, en gardant de la place pour l'en-tête ; la
    # dernière doit aussi loger le total, d'où la marge plus large. Les
    # lignes sont comptées telles qu'écrites : une tête du thème (« <:kart_
    # mario:…> », 33 caractères) pèse ce qu'elle pèse, et pousse la ligne
    # suivante sur une autre page plutôt que de la faire couper
    MARGE = 3600
    pages: List[List[str]] = [[]]
    taille = len(tete)
    for r in rangs:
        if taille + len(r) + 1 > MARGE and pages[-1]:
            pages.append([])
            taille = len(tete)
        pages[-1].append(r)
        taille += len(r) + 1
    # le total ne tient plus sur la dernière page : il prend la sienne
    if len("\n".join([tete] + pages[-1])) + len(bas) > 4000:
        pages.append([])

    out = []
    for n, page in enumerate(pages, start=1):
        corps = tete + "\n" + "\n".join(page)
        if n == len(pages):
            corps += "\n" + bas
        # la quinzaine de Threads compte aussi le Canada (« marche_subs »)
        marche = (p.get("us_gbl") and p.get("marche_subs")) or p["marche"]
        marches = (f'Marché {marche}' if mix is None
                   else f'Marchés {p["marche"]} + {tw["marche"]}')
        # l'heure du relevé quand il est repris de Twitter (Threads) : celle
        # que Twitter affiche pour les mêmes chiffres, pas celle de l'envoi
        pied = (f'YOULAB • {marches} · comptes VA, sans pseudo · '
                + ("résultat final" if final
                   else "mis à jour " + (cl.get("releve_le") or _horodatage())))
        if len(pages) > 1:
            pied = f"page {n}/{len(pages)} · " + pied
        if len(corps) > 4096:
            # un bas de page démesuré (des dizaines d'illisibles) : Discord
            # refuse au-delà, la coupe est dite au journal
            print(f"[podium] {gid} : page {n}/{len(pages)} de la quinzaine, {len(corps)} "
                  "caractères, coupée à 4096 (limite de Discord)", flush=True)
        if th:
            nom_q = th["subs"]
            out.append({"title": (f'{nom_q} — quinzaine du {debut.strftime("%d/%m")} '
                                  f'au {fin.strftime("%d/%m")} (terminée)' if final
                                  else f"{nom_q} — la quinzaine")
                                 + (f" ({n}/{len(pages)})" if len(pages) > 1 else ""),
                        "color": th["couleurs_subs"]["final" if final else "vivant"],
                        "thumbnail": _vignette(th, "subs"),
                        "description": corps[:4096],
                        "footer": {"text": pied}})
            continue
        titre = (f'📊 Classement {unite} — quinzaine du {debut.strftime("%d/%m")} '
                 f'au {fin.strftime("%d/%m")} (terminée)' if final
                 else f"📊 Classement {unite} — la quinzaine")
        out.append({"title": titre + (f" ({n}/{len(pages)})" if len(pages) > 1 else ""),
                    "color": 0x64748B if final else 0x3B82F6,
                    "description": corps[:4096],
                    "footer": {"text": pied}})
    return out


def _alltime_lu(gid: Optional[str] = None, mesure: Optional[str] = None) -> Dict[str, int]:
    """Le dernier total « depuis toujours » connu, SANS appeler GetMySocial.

    Figer une quinzaine ne doit rien coûter de plus au quota, et doit marcher
    pendant une pause de GetMySocial : le total relevé le jour de la fin (ou
    la veille) est le bon chiffre pour une page qui ne bougera plus.
    """
    if _repris_de(gid):
        return _alltime_lu(_repris_de(gid), mesure)
    try:
        return {k: int(v) for k, v in
                (_lire(_fichier_alltime(gid, mesure), {}).get("totaux") or {}).items()}
    except Exception:
        return {}


# Une quinzaine finie dont le relevé complet rate (GetMySocial en pause, muet,
# ou un VA illisible) est réessayée, mais pas à chaque tour : chaque essai
# coûte un appel par VA, et le quota est partagé avec le tableau de bord.
# Au bout de 48 h, on fige avec ce qu'on a — rien ne reste « vivant » à vie.
ESSAI_FIGER_MIN = 120
ABANDON_FIGER_H = 48


@_exclusif
def rafraichir_subs(gid: str, jour: Optional[dt.date] = None, forcer: bool = False) -> str:
    """Met à jour (ou crée) le classement vivant de la quinzaine, sur N pages.

    Une quinzaine nouvelle veut des messages neufs. Mais AVANT de les poster,
    les pages de la quinzaine finie sont figées sur place, sur les chiffres de
    la période entière (propriétaire, 03/10/2026 : « que ça reste là, la
    période après la période, le truc bouge plus »). Avant, elles restaient
    telles quelles : « mis à jour », « ils remonteront au prochain passage »,
    et des chiffres vieux d'une heure ou deux.

    `forcer` (bouton « 🔄 Mettre à jour ») : relève la quinzaine vivante même
    si son dernier relevé a moins de deux heures. Le gel des quinzaines finies
    n'en est pas changé (ses essais gardent leur espacement).
    """
    gid = str(gid)
    if podium_seulement(gid):
        # Threads : le podium de la semaine seulement (voir l'en-tête)
        print(f"[podium] {gid} : pas de classement de la quinzaine sur ce serveur", flush=True)
        return ""
    debut, fin_saison = saison_en_cours(jour)
    aujourd = jour or _aujourdhui()
    d = _etat()
    vivants = d.setdefault("subs", {})
    garde = vivants.get(gid) or {}
    salon = _salon_subs(gid)
    if not salon:
        print(f"[podium] salon {_nom_salon_subs(gid)} introuvable sur {gid}", flush=True)
        return ""
    # les têtes du thème avant tout rendu (pages vivantes ET figées) : ici, où
    # l'on parle déjà à Discord, jamais dans pages_subs
    _assurer_emojis(gid)

    # `message` (au singulier) est l'ancien format : un seul identifiant
    ids = list(garde.get("messages") or ([garde["message"]] if garde.get("message") else []))
    ancienne = str(garde.get("saison") or "")
    if ancienne != debut.isoformat():
        if ids and ancienne and ancienne < debut.isoformat():
            # noté AVANT d'essayer : si le relevé rate ou si le bot redémarre
            # au milieu, la quinzaine reste à figer, elle n'est pas oubliée
            d.setdefault("subs_a_figer", {}).setdefault(gid, {})[ancienne] = {
                "fin": saison_en_cours(dt.date.fromisoformat(ancienne))[1].isoformat(),
                "messages": [str(x) for x in ids], "depuis": time.time(), "essais": 0,
                "dernier": garde.get("dernier") or {}}
            vivants.pop(gid, None)
            _ecrire(d)
            print(f"[podium] quinzaine {ancienne} finie sur {gid} : {len(ids)} page(s) à figer",
                  flush=True)
        ids = []                      # quinzaine nouvelle : messages neufs
    # les quinzaines finies d'abord : leurs pages restent AU-DESSUS des neuves
    _figer_quinzaines(gid, d, salon)
    # figer a pu reprendre des pages vivantes de la quinzaine neuve (voir
    # _page_neuve) : on repart de ce qu'il en reste
    garde = vivants.get(gid) or {}
    if str(garde.get("saison") or "") == debut.isoformat():
        ids = [str(x) for x in (garde.get("messages")
                                or ([garde["message"]] if garde.get("message") else []))]
    if jour is None and not forcer and not _subs_du(gid, garde):
        # on n'est passé que pour réécrire des pages figées déjà calculées
        # (Discord les avait refusées) : la quinzaine vivante garde son rythme,
        # et ce passage ne coûte aucun relevé. Le bouton 🔄 passe outre : sans
        # ça, un clic moins de deux heures après le dernier relevé ne
        # changeait rien au classement
        return str((ids or [""])[0])

    if _pause_pour(gid):
        # on n'est passé que pour figer sans GetMySocial (48 h écoulées)
        print("[podium] GetMySocial en pause : classement de la quinzaine remis au prochain tour",
              flush=True)
        return ""
    # on s'arrête à aujourd'hui : demander des jours qui n'existent pas encore
    # ne rend rien de plus, et laisserait croire que la quinzaine est finie
    # la quinzaine ne paie rien : elle cède la réserve de la paie au podium
    # Va IG et Twitter : la quinzaine aux vrais abonnés (clé « mesure_subs »)
    cl = _classement_quinzaine(debut, min(aujourd, fin_saison), gid)
    if not cl["lignes"] and not cl["illisibles"]:
        print("[podium] aucun relevé, classement subs laissé tel quel", flush=True)
        return str((ids or [""])[0])
    try:
        # pas affiché (clé « alltime_subs ») : pas relevé non plus
        totaux = (alltime(gid, _profil(gid).get("mesure_subs"))
                  if _profil(gid).get("alltime_subs", True) else {})
    except Exception as e:
        print(f"[podium] all-time indisponible : {type(e).__name__}: {e}", flush=True)
        totaux = {}
    us = _us_pour(gid, debut, min(aujourd, fin_saison), cl)
    # le total « depuis toujours » des VA US : celui que Twitter relève chaque
    # jour pour lui-même, lu sans appeler GetMySocial
    pages = pages_subs(cl, debut, fin_saison, totaux, gid=gid, us=us,
                       # les totaux GetMySocial des VA US, comme leurs clics ici
                       totaux_us=alltime(TWITTER_ID, mesure="gms") if us else None)

    neufs: List[str] = []
    for i, page in enumerate(pages):
        corps = {"embeds": [page], **_boutons(gid, True, pseudos=True)}
        if i < len(ids):
            code, rep = _api("PATCH", f"/channels/{salon}/messages/{ids[i]}", json=corps)
            if code == 200:
                neufs.append(ids[i])
                continue
            if _passager(code, rep):
                # la page est toujours là : en poster une autre laissait celle-ci
                # « mis à jour » pour toujours, jamais figée, à côté de la neuve
                print(f"[podium] page {i + 1} : Discord indisponible (HTTP {code}), "
                      "gardée pour le prochain passage", flush=True)
                neufs.append(ids[i])
                continue
            # supprimé à la main : on en refait un plutôt que de rester muet
            print(f"[podium] page {i + 1} inéditable (HTTP {code}), reposte", flush=True)
        code, rep = _api("POST", f"/channels/{salon}/messages", json=corps)
        if code != 200 or not rep.get("id"):
            print(f"[podium] page {i + 1} refusée (HTTP {code}) {str(rep)[:140]}", flush=True)
            continue
        neufs.append(str(rep["id"]))

    # la liste a raccourci : les pages en trop diraient n'importe quoi
    for surplus in ids[len(pages):]:
        c, _r = _api("DELETE", f"/channels/{salon}/messages/{surplus}")
        print(f"[podium] page en trop {surplus} retirée (HTTP {c})", flush=True)

    if not neufs:
        return ""
    vivants[gid] = {"saison": debut.isoformat(), "messages": neufs, "vu": time.time(),
                    "dernier": _instantane(cl, min(aujourd, fin_saison)),
                    "format": _format_subs(gid)}
    _ecrire(d)
    print(f'[podium] classement subs {debut} → {fin_saison} : {len(cl["lignes"])} comptes, '
          f'{len(neufs)} page(s)', flush=True)
    return neufs[0]


def _figer_quinzaines(gid: str, d: Dict[str, Any], salon: str) -> None:
    attente = (d.get("subs_a_figer") or {}).get(gid) or {}
    for saison in sorted(attente):
        fige = False
        try:
            fige = _figer_quinzaine(gid, d, salon, saison, attente[saison])
        except Exception as e:
            # une quinzaine qui ne se fige pas ne doit pas bloquer la neuve
            print(f"[podium] quinzaine {saison} à figer sur {gid} : {type(e).__name__}: {e}",
                  flush=True)
        if not fige:
            try:
                _quinzaine_sans_bouton(gid, d, salon, saison)
            except Exception as e:
                print(f"[podium] quinzaine {saison} sur {gid}, bouton 🔄 à retirer : "
                      f"{type(e).__name__}: {e}", flush=True)


def _quinzaine_sans_bouton(gid: str, d: Dict[str, Any], salon: str, saison: str) -> None:
    """Retire le bouton 🔄 des pages d'une quinzaine finie qui attend son gel.

    Figée tout de suite (le cas courant), ses pages perdent le bouton avec
    leur embed final : rien à faire ici. Mais un VA illisible à minuit, une
    pause de GetMySocial ou un refus de Discord la laissent en attente jusqu'à
    48 h, et ses pages gardaient le bouton tout ce temps : un clic répondait
    « mise à jour lancée » sans jamais les toucher (le clic relève la
    quinzaine VIVANTE). La semaine, elle, le perd dès « terminée » le lundi.
    Seuls les composants sont envoyés : Discord garde l'embed qu'on ne lui
    renvoie pas, les derniers chiffres restent affichés jusqu'au gel.
    Une fois par quinzaine (« sans_bouton ») ; Discord en panne passagère :
    nouvel essai au passage suivant. Un serveur sans aucun bouton : rien,
    aucun appel. Un serveur à « 👀 Pseudos » le garde, celui qui lit la page.
    """
    retrait = _boutons(gid, False, pseudos=True)
    rec = (((d.get("subs_a_figer") or {}).get(gid) or {}).get(saison))
    if not retrait or not isinstance(rec, dict) or rec.get("sans_bouton"):
        return
    ids = [str(x) for x in (rec.get("messages") or [])]
    # les pages déjà réécrites figées (« faites ») n'ont plus de bouton
    reste, perdues = 0, []
    for mid in ids[int(rec.get("faites") or 0):]:
        if not mid:
            continue
        code, rep = _api("PATCH", f"/channels/{salon}/messages/{mid}", json=retrait)
        if code != 200 and _passager(code, rep):
            reste += 1
        elif code != 200:
            # supprimée à la main (404) : plus de bouton à retirer, le gel la
            # refera ; dit au journal, pas oublié
            perdues.append(f"{mid} (HTTP {code})")
    if reste:
        print(f"[podium] quinzaine {saison} sur {gid} : bouton 🔄 de {reste} page(s) pas "
              "retiré (Discord indisponible), nouvel essai au prochain passage", flush=True)
        return
    rec["sans_bouton"] = True
    _ecrire(d)
    print(f"[podium] quinzaine {saison} sur {gid} : finie, pas encore figée — bouton 🔄 retiré "
          f"de ses pages" + (f", page(s) introuvable(s) : {', '.join(perdues)}" if perdues else ""),
          flush=True)


def _page_neuve(gid: str, d: Dict[str, Any], salon: str, saison: str,
                corps: Dict[str, Any]) -> Tuple[str, int, Any]:
    """Un message de plus pour une quinzaine figée, à SA place dans le salon.

    Figée en retard (relevé raté à minuit, page supprimée à la main), elle a
    déjà sous elle les pages de la quinzaine neuve : un POST passerait en
    dessous, et les deux périodes se mêleraient dans le salon. La première
    page vivante de la quinzaine neuve, qui la suit immédiatement, est donc
    reprise et devient la page figée ; la quinzaine neuve repart en messages
    neufs, en dessous, au même passage (« vu » remis à zéro).
    Rend (id, code, réponse) ; id vide si rien n'a pu être écrit.
    """
    vif = (d.get("subs") or {}).get(gid) or {}
    attente = (d.get("subs_a_figer") or {}).get(gid) or {}
    pages = vif.get("messages")
    # une quinzaine plus récente encore en attente se placera elle-même :
    # on ne lui vole pas la place
    if (str(vif.get("saison") or "") > saison and isinstance(pages, list)
            and not any(s > saison for s in attente)):
        while pages:
            cand = str(pages[0])
            code, rep = _api("PATCH", f"/channels/{salon}/messages/{cand}", json=corps)
            if code == 200:
                pages.pop(0)
                vif["vu"] = 0
                print(f"[podium] page vivante {cand} de la quinzaine {vif.get('saison')} reprise "
                      f"pour la quinzaine figée {saison} (elle repart en dessous)", flush=True)
                return cand, code, rep
            if _passager(code, rep):
                return "", code, rep
            pages.pop(0)               # supprimée à la main : la suivante
    code, rep = _api("POST", f"/channels/{salon}/messages", json=corps)
    if code == 200 and isinstance(rep, dict) and rep.get("id"):
        return str(rep["id"]), code, rep
    return "", code, rep


def _figer_quinzaine(gid: str, d: Dict[str, Any], salon: str, saison: str,
                     rec: Dict[str, Any]) -> bool:
    """Fige les pages d'une quinzaine finie, sur les chiffres de la période entière.

    Rend True une fois figée (elle quitte alors `subs_a_figer` et n'est plus
    jamais retouchée). Un relevé incomplet laisse la quinzaine en attente :
    nouvel essai dans ESSAI_FIGER_MIN minutes, et passé ABANDON_FIGER_H
    heures, on fige avec ce qu'on a, en le disant.

    Les pages, une fois calculées, sont gardées dans l'état, et chaque page
    écrite y est notée aussitôt. Si Discord refuse une page en passant, le
    tour suivant reprend là où on en était : sans relever GetMySocial une
    seconde fois (un appel par VA), sans reposter une page déjà refaite, et
    sans jamais noter « figée » une quinzaine à qui il manque une page.
    """
    t = time.time()
    abandon = t - float(rec.get("depuis") or t) >= ABANDON_FIGER_H * 3600
    # le premier passage après 48 h n'attend pas l'espacement des essais : il
    # fige avec ce qu'on a, quoi que rende GetMySocial
    premier_abandon = abandon and not rec.get("abandon")
    if abandon:
        rec["abandon"] = True
    debut, fin = dt.date.fromisoformat(saison), dt.date.fromisoformat(str(rec["fin"]))
    if (not rec.get("pages") and not abandon and _source(gid) in MESURES_MYPULS
            and _maintenant() < dt.datetime.combine(fin + dt.timedelta(days=1),
                                                    dt.time(RATTRAPAGE_MYPULS_H))):
        # figée à 00h10, elle aurait gardé pour toujours les chiffres du
        # dernier palier de MyPuls, sans les dernières heures de la période
        return False
    if not rec.get("pages"):
        if (not premier_abandon and rec.get("essai")
                and t - float(rec["essai"]) < ESSAI_FIGER_MIN * 60):
            return False
        cl: Optional[Dict[str, Any]] = None
        raison = ""
        if _pause_pour(gid):
            raison = "GetMySocial en pause"
        else:
            cl = _classement_quinzaine(debut, fin, gid)
            rec["essais"] = int(rec.get("essais") or 0) + 1
            if not cl["lignes"]:
                raison = "aucun relevé"
            elif cl["illisibles"]:
                raison = "relevé illisible : " + ", ".join(cl["illisibles"])
        us: Optional[Dict[str, Any]] = None
        us_lu = False
        if not raison:
            # Va IG (clé « avec_us ») : les VA US affichés doivent être entiers
            # eux aussi. Figée à 00h10 sur un relevé de Twitter où un VA n'avait
            # pas répondu, la page le perdait pour toujours, alors que Twitter,
            # lui, attendait et figeait complet deux heures plus tard.
            us, us_lu = _us_pour(gid, debut, fin, cl), True
            if _us_manquants(us):
                raison = "relevé US illisible : " + ", ".join(_us_manquants(us))
        rec["essai"] = t
        avert = ""
        if raison:
            if not abandon:
                print(f"[podium] quinzaine {debut} → {fin} pas encore figée sur {gid} ({raison}) : "
                      f"nouvel essai dans {ESSAI_FIGER_MIN} min, figée quoi qu'il arrive "
                      f"{ABANDON_FIGER_H} h après la fin", flush=True)
                _ecrire(d)
                return False
            if cl is None or not cl["lignes"]:
                snap = rec.get("dernier") or {}
                if snap.get("lignes"):
                    cl = snap
                    avert = "" if _couvre(snap, fin) else _avert_dernier_releve(snap, "la période", gid)
                else:
                    cl = {"lignes": [], "illisibles": list((cl or {}).get("illisibles") or []),
                          "frais": bool((cl or {}).get("frais", True))}
                    avert = f"⚠️ _{_service(gid)} n'a rendu aucun chiffre pour cette période._"
            print(f"[podium] quinzaine {debut} → {fin} sur {gid} : {raison} depuis "
                  f"{ABANDON_FIGER_H} h, figée avec ce qu'on a", flush=True)
        # gardées AVANT d'écrire : un refus de Discord ou un redémarrage au
        # milieu reprend ces pages-là, il ne relève pas GetMySocial à nouveau
        # (et ne risque pas de remplacer des chiffres complets par un relevé
        # plus pauvre, deux heures plus tard)
        if not us_lu:
            us = _us_pour(gid, debut, fin, cl)
        # figées pour toujours : les têtes du thème relues juste avant
        tetes = _tetes_sures(gid)
        rec["pages"] = pages_subs(cl, debut, fin, _alltime_lu(gid, _profil(gid).get("mesure_subs")),
                                  gid=gid, final=True,
                                  avertissement=avert, us=us,
                                  totaux_us=_alltime_lu(TWITTER_ID, mesure="gms") if us else None,
                                  tetes=tetes)
        rec["complet_calc"] = not raison
        rec["comptes"] = len(cl["lignes"])
        try:
            # les noms de « 👀 Pseudos » de CETTE période, gardés avec elle :
            # relus plus tard, un numéro changé de sens (VA 41, le 25/10/2026)
            # ou un VA renommé montreraient d'autres noms
            rec["noms"] = _noms_des_pages(gid, rec["pages"], fin)
        except Exception as e:                               # noqa: BLE001
            print(f"[podium] quinzaine {debut} sur {gid} : noms non gardés "
                  f"({type(e).__name__}: {e}), relus au clic", flush=True)
        rec["faites"] = 0
        _ecrire(d)

    pages = list(rec["pages"])
    # une entrée par page, à sa place : la page i du salon est ids[i]
    ids = [str(x) for x in (rec.get("messages") or [])]
    manquantes = [int(x) for x in (rec.get("manquantes") or [])]

    def en_attente(faites: int) -> bool:
        rec["messages"] = ids
        rec["faites"] = faites
        _ecrire(d)
        return False

    for i in range(int(rec.get("faites") or 0), len(pages)):
        # figée : le bouton 🔄 (ou 👀) de la page vivante s'en va avec elle
        corps = {"embeds": [pages[i]], **_boutons(gid, False, pseudos=True)}
        mid = ""
        if i < len(ids) and ids[i]:
            code, rep = _api("PATCH", f"/channels/{salon}/messages/{ids[i]}", json=corps)
            if code == 200:
                mid = ids[i]
            elif _passager(code, rep):
                print(f"[podium] quinzaine {debut} : page {i + 1} — Discord indisponible "
                      f"(HTTP {code}), reprise au prochain tour", flush=True)
                return en_attente(i)
            else:
                # supprimée à la main : refaite, sinon des VA disparaîtraient du
                # classement final
                print(f"[podium] page figée {i + 1} inéditable (HTTP {code}), reposte", flush=True)
        if not mid:
            mid, code, rep = _page_neuve(gid, d, salon, saison, corps)
        if not mid:
            if abandon and not _passager(code, rep):
                # 48 h passées et Discord refuse pour de bon : figée sans
                # cette page, et l'historique le dit
                print(f"[podium] quinzaine {debut} : page figée {i + 1} refusée pour de bon "
                      f"(HTTP {code}) {str(rep)[:140]} — figée SANS elle", flush=True)
                manquantes.append(i + 1)
                rec["manquantes"] = manquantes
                continue
            # pas noté figé avec une page en moins : les VA de cette page et le
            # total (sur la dernière) disparaîtraient du classement final
            print(f"[podium] quinzaine {debut} : page figée {i + 1} refusée (HTTP {code}) "
                  f"{str(rep)[:140]} — reprise au prochain tour", flush=True)
            return en_attente(i)
        if i < len(ids):
            ids[i] = mid
        else:
            ids.append(mid)
        # noté page par page : un échec plus loin ne la fera pas reposter
        rec["messages"] = ids
        rec["faites"] = i + 1
        _ecrire(d)

    # moins de pages qu'en direct : les pages en trop diraient n'importe quoi
    reste = []
    for surplus in ids[len(pages):]:
        c, r = _api("DELETE", f"/channels/{salon}/messages/{surplus}")
        print(f"[podium] page en trop {surplus} retirée (HTTP {c})", flush=True)
        if c not in (200, 204) and _passager(c, r):
            reste.append(surplus)     # encore « mis à jour » : à retirer au prochain tour
    if reste:
        ids[len(pages):] = reste
        return en_attente(len(pages))

    ecrites = [ids[k] for k in range(len(pages)) if k + 1 not in manquantes and k < len(ids)]
    complet = bool(rec.get("complet_calc")) and not manquantes
    fige = {"fin": fin.isoformat(), "messages": ecrites, "complet": complet,
            "essais": int(rec.get("essais") or 0),
            "le": _maintenant().isoformat(timespec="minutes")}
    if manquantes:
        fige["manquantes"] = manquantes
    if rec.get("noms"):
        fige["noms"] = rec["noms"]
    d.setdefault("subs_figes", {}).setdefault(gid, {})[saison] = fige
    attente = (d.get("subs_a_figer") or {}).get(gid) or {}
    attente.pop(saison, None)
    if not attente:
        (d.get("subs_a_figer") or {}).pop(gid, None)
    _ecrire(d)
    print(f'[podium] quinzaine {debut} → {fin} figée sur {gid} : {rec.get("comptes", 0)} comptes, '
          f'{len(ecrites)} page(s){"" if complet else " (incomplète)"}'
          + (f", page(s) {manquantes} MANQUANTE(S)" if manquantes else ""), flush=True)
    return True


def _subs_du(gid: str, garde: Dict[str, Any], t: Optional[float] = None) -> bool:
    """Le classement vivant de la quinzaine a-t-il passé l'âge (ou n'existe pas) ?"""
    if garde.get("saison") != saison_en_cours()[0].isoformat():
        return True
    if not (garde.get("messages") or garde.get("message")):
        return True
    if garde.get("format") != _format_subs(gid):
        # presentation changee : refaire tout de suite. ICI, et pas seulement
        # dans a_rafraichir_subs : rafraichir_subs repose la meme question et
        # sortait sans rien faire (constate le 03/10 apres f6b44cf)
        return True
    if _repris_de(gid) and _repris_t(gid) > float(garde.get("vu") or 0):
        # Threads suit Twitter : un relevé de Twitter plus récent que le
        # message de Threads, et Threads se refait au même passage, sans
        # relevé à lui. À son propre rythme, il pouvait garder une heure de
        # retard sur Twitter, pour les mêmes VA
        return True
    return a_refaire(garde.get("vu"), _minutes_subs(gid), t)


def _format_subs(gid: Optional[str]) -> str:
    """Le format des pages de la quinzaine : celui des messages vivants, plus
    « US / GBL » sur Threads (21/10/2026) — la quinzaine se refait au premier
    passage, sans toucher au podium de la semaine."""
    return (_format_affiche(gid) + ("+us-gbl-va-at-j2" if _profil(gid).get("us_gbl") else "")
            # les VA de Twitter retirés (25/10/2026) : refaite au premier passage
            + ("+sans-va-twitter" if _profil(gid).get("quinzaine_jessye")
               and not VA_TWITTER_SUR_THREADS else "")
            # chaque serveur TRUST ses VA (10/11/2026) : refaite au premier passage
            + ("+seuls-ses-va" if _seuls_ses_va(gid) else ""))


def _seuls_ses_va(gid: Optional[str]) -> bool:
    """La quinzaine de ce serveur a perdu, le 10/11/2026, des lignes venues
    d'un autre (subs_va.YOULAB_SUR_AGENCY, VA_IG_SUR_THREADS, INTERNES_SUR)."""
    import subs_va
    g = str(gid or "")
    if g == AGENCY_IG_ID:
        return not subs_va.YOULAB_SUR_AGENCY
    if g == THREADS_ID:
        return not VA_IG_SUR_THREADS or not _internes_sur(THREADS_ID)
    if g == TWITTER_ID:
        # VA 41 sorti de sa quinzaine (INTERNES_SUR sans Twitter) : refaite au
        # premier passage. Le bonus du jour seul (INTERNES_HORS_BONUS) n'y
        # change rien
        return not _internes_sur(TWITTER_ID)
    return False


def _format_affiche(gid: Optional[str]) -> str:
    """Le format des messages vivants de CE serveur : FORMAT_AFFICHAGE, plus ce
    que son profil change à l'affichage seul. Les avertissements retirés de
    Threads le 13/10/2026 l'ont refait tout de suite, sans refaire (ni
    relever) ceux de Twitter et de Va IG."""
    return FORMAT_AFFICHAGE + ("+sans-avertissements"
                               if _profil(gid).get("sans_avertissements") else "")


_AVERT_DITS: Dict[str, str] = {}


def _taire_avert(gid: Optional[str], quoi: str, lignes: List[str]) -> None:
    """Les avertissements qu'un serveur n'affiche pas (« sans_avertissements »,
    Threads) vont au journal, une fois tant qu'ils ne changent pas : retirés
    du message, jamais écartés en silence."""
    texte = " / ".join(str(x).strip() for x in lignes if str(x or "").strip())
    cle = f"{gid}:{quoi}"
    if texte and _AVERT_DITS.get(cle) != texte:
        print(f"[podium] {gid} : non affiché dans {quoi} : {texte[:500]}", flush=True)
    _AVERT_DITS[cle] = texte


#: La presentation des messages vivants. A CHANGER a chaque modification de ce
#: qu'ils affichent (libelles, primes, bouton…) : un message ecrit dans un
#: autre format est refait au passage suivant, sans attendre sa cadence (deux
#: heures sur Va IG). Le 03/10/2026, le nouveau podium (primes au top 3,
#: « Jessye VA n ») n'aurait paru que deux heures apres sa mise en ligne.
#: Le 03/10/2026 au soir : le thème Mario de Va IG (titres, têtes, bouton
#: « Relancer la course ») — sans ce changement, il n'aurait paru qu'au relevé
#: suivant, deux heures après la mise en ligne. Puis le kart des places 4 et
#: plus : marqueur change, donc format change — le message avait justement
#: garde son rond vert apres la mise en ligne, faute d'avoir touche a cette
#: ligne.
#: Le 06/10/2026 : Twitter compte les clics des trackings (« clics tracking
#: OF » au lieu de « clics US »).
#: Le 13/10/2026 : les VA de Twitter numérotés par le registre des trackings
#: partout (_par_tracking : dix-sept VA US revenaient sur Va IG), et Threads
#: en « Threads n », clics uniques US + UK.
#: Puis le même jour : le registre réservé à Threads, Va IG revenu à ses numéros
#: au nom du lien (« ne touche pas Va IG »).
#: Le 14/10/2026 : chaque serveur ses VA (« garde que ceux du même groupe ») :
#: Va IG sans les VA US, Threads à ses propres liens, numéros de ses tickets.
#: Puis : Va IG sans le thème Mario, numéros Instagram à partir de 1.
#: Le 24/10/2026 : la semaine et le bonus du jour de Twitter aux abonnés
#: (« mesure_podium ») : sans ce changement, le podium en cours aurait gardé
#: ses clics affichés « subs » jusqu'à son prochain relevé.
FORMAT_AFFICHAGE = "2026-10-24-twitter-semaine-aux-subs"


def a_rafraichir_subs(gid: str, maintenant: Optional[float] = None) -> bool:
    gid = str(gid)
    if podium_seulement(gid):
        return False
    t = maintenant or time.time()
    d = _etat()
    # une quinzaine finie qui attend depuis 48 h se fige MAINTENANT, sans
    # attendre le prochain passage (deux heures sur Va IG) ni la fin d'une
    # pause de GetMySocial : elle se fige alors sur son dernier relevé.
    # Une fois : ce passage calcule ses pages, et si Discord refuse alors
    # d'écrire, c'est la règle suivante (pages gardées) qui le fait repasser
    attente = (d.get("subs_a_figer") or {}).get(gid) or {}
    if any(t - float(r.get("depuis") or t) >= ABANDON_FIGER_H * 3600 and not r.get("abandon")
           for r in attente.values()):
        return True
    # des pages figées déjà calculées que Discord a refusées : les réécrire
    # ne coûte aucun relevé, on n'attend pas deux heures avec une page qui
    # se dit encore « mis à jour »
    if any(r.get("pages") for r in attente.values()):
        return True
    if _pause_pour(gid):
        return False
    return _subs_du(gid, (d.get("subs") or {}).get(gid) or {}, t)


def embed_bonus(cl: Dict[str, Any], jour: dt.date,
                gid: Optional[str] = None) -> Dict[str, Any]:
    """Le bonus du jour : les trois premiers de la JOURNÉE, et ce qu'ils gagnent.

    Propriétaire, 25/10/2026, devant le bonus d'une autre agence : « il faut
    vraiment que ce soit comme ça » — le titre, les trois lignes, la consigne
    pour réclamer, rien d'autre. Ni « Journée du … · N comptes suivis », ni
    « personne n'a encore de sub », ni les ⚠️ / ℹ️ du relevé (le staff lit
    les VA derrière chaque numéro au bouton 👀). La journée reste lisible :
    l'horodatage de l'embed, à côté du pied. Anonyme : « VA n ».

    Une place à 0 sub reste vide (« — ») : « VA 1 — 0 subs → 5.00$ » se
    réclamerait, et le message n'explique plus un jour sans sub.

    Depuis le 25/10/2026, un minimum (minimum_jour) : une place en dessous
    reste affichée, « → pas de prime (min. 40) », et une ligne le dit. Le
    barème et le minimum sont ceux du JOUR du bonus : un bonus d'avant,
    réécrit, garde 7,50 / 5 / 3,50 $ et pas de minimum. Threads compte des
    clics, rangés comme sa quinzaine : « US : n · GBL : n », le US (US + UK +
    Canada) range et fait le minimum."""
    clics = _unite(gid) == "clics"
    primes = PRIMES_JOUR if jour >= DEBUT_BAREME_JOUR else PRIMES_JOUR_AVANT
    mini = minimum_jour(gid, jour)

    def us(x: Dict[str, Any]) -> int:
        return int(x.get("clics_subs", x.get("clics")) or 0) if clics else int(x.get("clics") or 0)
    lignes = list(cl["lignes"])
    if clics:
        lignes.sort(key=lambda x: (-us(x), -int(x.get("gbl") or 0), str(x.get("va"))))
    c = []
    for i in range(3):
        x = lignes[i] if i < len(lignes) else None
        if not (x and us(x)):
            c.append(f'{MEDAILLES[i]} **—** → **{primes[i]:.2f}$**')
            continue
        chiffre = (f'US : **{us(x)}** · GBL : **{int(x.get("gbl") or 0)}**' if clics
                   else f'**{us(x)} subs**')
        prime = (f'**{primes[i]:.2f}$**' if us(x) >= mini
                 else f'pas de prime (min. {mini}{" US" if clics else ""})')
        c.append(f'{MEDAILLES[i]} **{x["va"]}** — {chiffre} → {prime}')
    if mini:
        c += ["", f'Minimum {mini} {"clics US" if clics else "subs"} dans la journée pour toucher la prime.']
    if MINUTEUR and jour == _aujourdhui():
        # le jour en cours seulement : un bonus d'hier (complété le matin,
        # réécrit) ne bouge plus
        c += ([] if mini else [""]) + [ligne_minuteur(_minutes_bonus())]
    c += ["", "——————————",
          _reclamer_prime(_profil(gid), "🎁 **Pour recevoir ton bonus :**",
                          "ton rang du jour (top 1, 2 ou 3)")]
    return {"title": f'💸 Bonus {"clics" if clics else "subs"} du jour',
            "color": 0x22C55E,
            "description": "\n".join(c)[:4096],
            "footer": {"text": "Un seul prix par personne · payé à la main après vérification"},
            # midi du jour, à Paris : Discord l'affiche à côté du pied (« 25/10/2026 »)
            "timestamp": dt.datetime(jour.year, jour.month, jour.day, 10, 0).strftime("%Y-%m-%dT%H:%M:%SZ")}


@_exclusif                      # il écrit lui aussi dans podium.json
def rafraichir_bonus(gid: str, jour: Optional[dt.date] = None) -> str:
    """Met à jour (ou crée) le bonus du jour. Un message NEUF par journée."""
    gid = str(gid)
    if subs_seulement(gid) or podium_seulement(gid):
        print(f"[podium] {gid} : pas de bonus du jour sur ce serveur", flush=True)
        return ""
    j = jour or _aujourdhui()
    d = _etat()
    vivants = d.setdefault("bonus", {})
    garde = vivants.get(gid) or {}
    salon = _salon(gid, _config().get("salon_bonus") or _profil(gid).get("salon_bonus")
                   or SALON_BONUS)
    if not salon:
        print(f"[podium] salon {SALON_BONUS} introuvable sur {gid}", flush=True)
        return ""
    if jour is None:
        _bonus_veille(gid, d, salon, j)
    cl = classement(j, j, gid=gid, mesure=_mesure_podium(gid))
    if not cl["lignes"] and not cl["illisibles"]:
        print("[podium] aucun relevé, bonus du jour laissé tel quel", flush=True)
        return str(garde.get("message") or "")
    corps = {"embeds": [embed_bonus(cl, j, gid)], **_rangee_yeux_message(gid)}
    # le message ne les dit plus (25/10/2026) : 👀 Pseudos les lit ici
    sans = list(cl.get("illisibles") or [])

    mid = str(garde.get("message") or "")
    if mid and garde.get("jour") == j.isoformat():
        code, rep = _api("PATCH", f"/channels/{salon}/messages/{mid}", json=corps)
        if code == 200:
            garde["vu"] = time.time()
            garde["sans_releve"] = sans
            vivants[gid] = garde
            _ecrire(d)
            return mid
        print(f"[podium] édition bonus refusée (HTTP {code}), nouveau message", flush=True)
    code, rep = _api("POST", f"/channels/{salon}/messages", json=corps)
    if code != 200 or not rep.get("id"):
        print(f"[podium] envoi bonus refusé (HTTP {code}) {str(rep)[:160]}", flush=True)
        return ""
    if mid and str(garde.get("jour") or "") < j.isoformat() and (
            _source(gid) in MESURES_MYPULS or gid == THREADS_ID):
        # le bonus d'hier, à compléter demain matin (voir _bonus_veille) —
        # Threads aussi : ses clics de la dernière heure manquaient pareil
        d.setdefault("bonus_veille", {})[gid] = {"jour": str(garde["jour"]), "message": mid}
    vivants[gid] = {"jour": j.isoformat(), "message": str(rep["id"]), "vu": time.time(),
                    "sans_releve": sans}
    _ecrire(d)
    print(f'[podium] bonus du jour {j} : {len(cl["lignes"])} comptes', flush=True)
    return str(rep["id"])


def _bonus_veille(gid: str, d: Dict[str, Any], salon: str, j: dt.date) -> None:
    """Le bonus d'HIER, complété le matin. Payé au rang du jour, il gardait
    sinon les chiffres du dernier palier de MyPuls avant minuit, sans les
    dernières heures de la journée. Réédité (Discord ne notifie pas une
    édition) jusqu'à RATTRAPAGE_MYPULS_H, puis laissé tel quel."""
    v = (d.get("bonus_veille") or {}).get(gid) or {}
    if not v:
        return
    try:
        jv = dt.date.fromisoformat(str(v.get("jour")))
    except ValueError:
        jv = None
    if jv is None or (j - jv).days != 1 or _maintenant().hour >= RATTRAPAGE_MYPULS_H:
        d["bonus_veille"].pop(gid, None)
        _ecrire(d)
        return
    clv = classement(jv, jv, gid=gid, mesure=_mesure_podium(gid))
    if not clv["lignes"]:
        return
    code, _rep = _api("PATCH", f'/channels/{salon}/messages/{v["message"]}',
                      json={"embeds": [embed_bonus(clv, jv, gid)], **_rangee_yeux_message(gid)})
    if code == 200:
        print(f"[podium] bonus du {jv} complété : {len(clv['lignes'])} comptes", flush=True)
    elif not _passager(code, _rep):
        d["bonus_veille"].pop(gid, None)      # supprimé à la main : on n'insiste pas
        _ecrire(d)


def a_rafraichir_bonus(gid: str, maintenant: Optional[float] = None) -> bool:
    if podium_seulement(gid) or _pause_pour(gid) or not _profil(gid).get("bonus", True):
        return False
    garde = (_etat().get("bonus") or {}).get(str(gid)) or {}
    if garde.get("jour") != _aujourdhui().isoformat():
        return True
    return a_refaire(garde.get("vu"), _minutes_bonus(), maintenant)


def _nom_nu(nom) -> str:
    """Le nom du salon sans la décoration posée devant à la main.

    La MÊME normalisation que cogs/outils et cogs/welcome (nom_sans_decor) :
    deux façons de lire un nom de salon, c'est un salon reconnu d'un côté et
    pas de l'autre. Importée ici plutôt que recopiée, et seulement à l'appel —
    un relevé doit pouvoir tourner sans discord.py.
    """
    try:
        from cogs.welcome import nom_sans_decor
        nu = nom_sans_decor(nom)
    except Exception:                                        # noqa: BLE001
        nu = str(nom or "").strip().lower()
    return nu.lstrip("-_ ")


def _salon(gid: str, voulu: str = "") -> str:
    code, rep = _api("GET", f"/guilds/{gid}/channels")
    if code != 200 or not isinstance(rep, list):
        return ""
    voulu = voulu or _config().get("salon") or _profil(gid).get("salon_podium") or SALON_PODIUM
    for x in rep:
        if x.get("name") == voulu:
            return str(x["id"])
    # LE PROPRIETAIRE REDECORE SES SALONS A LA MAIN. « ⬇️・all-download » avait
    # deja fait disparaitre les copies de telechargement sans un mot (journal du
    # 26/09) ; un « ─│🏁┤-podium » repeint en thème Mario aurait fait pareil au
    # podium. On retombe donc sur le nom NU, comme le reste du dépôt.
    cible = _nom_nu(voulu)
    # un salon texte (ou d'annonces) seulement : une catégorie « SUBS » se lit
    # « subs » elle aussi, et un message posté dans une catégorie n'arrive nulle part
    trouves = [x for x in rep if _nom_nu(x.get("name")) == cible
               and x.get("type", 0) in (0, 5)] if cible else []
    if len(trouves) == 1:
        print(f"[podium] {gid} : salon « {voulu} » retrouvé sous le nom "
              f"« {trouves[0].get('name')} » (même nom nu)", flush=True)
        return str(trouves[0]["id"])
    if len(trouves) > 1:
        # choisir au hasard, ce serait poster le podium dans le mauvais salon
        print(f"[podium] {gid} : {len(trouves)} salons se lisent « {cible} » ("
              + ", ".join(str(x.get("name")) for x in trouves)
              + ") — aucun choisi, il faut en renommer un", flush=True)
    return ""


def _nom_salon_subs(gid: Optional[str]) -> str:
    """Le nom voulu du salon du classement subs : podium_config d'abord (il
    vaut pour tous les serveurs, comme avant), puis le profil, puis le nom
    d'origine."""
    return str(_config().get("salon_subs") or _profil(gid).get("salon_subs") or SALON_SUBS)


def _salon_subs(gid: str) -> str:
    """Le salon du classement de la quinzaine.

    Le nom voulu d'abord, exact puis nu (_salon). En dernier recours, LE salon
    texte dont le nom finit par « subs » : le propriétaire redécore ses salons
    à la main (« ─│📊┤-subs » est devenu « ─│👤┤-subs » sur Twitter), et un
    nom changé ne doit pas faire disparaître le classement sans un mot. Jamais
    « ─│🏆┤-paliers-subs », son voisin : un classement posté dans le salon des
    paliers serait lu comme un barème. Plusieurs candidats : aucun, et dit.
    """
    voulu = _nom_salon_subs(gid)
    trouve = _salon(gid, voulu)
    if trouve:
        return trouve
    code, rep = _api("GET", f"/guilds/{gid}/channels")
    if code != 200 or not isinstance(rep, list):
        return ""
    # texte (0) ou annonces (5) : une catégorie « SUBS » n'est pas un salon
    cands = [x for x in rep if isinstance(x, dict) and x.get("type", 0) in (0, 5)
             and re.search(r"(?:^|-)subs$", _nom_nu(x.get("name")))
             and "paliers" not in _nom_nu(x.get("name"))]
    if len(cands) > 1:
        nus = [x for x in cands if _nom_nu(x.get("name")) == "subs"]
        if len(nus) == 1:
            cands = nus
    if len(cands) == 1:
        print(f"[podium] {gid} : salon « {voulu} » introuvable, classement subs posté dans "
              f"« {cands[0].get('name')} » (seul salon en « -subs », hors paliers)", flush=True)
        return str(cands[0]["id"])
    if cands:
        print(f"[podium] {gid} : salon « {voulu} » introuvable et {len(cands)} salons en "
              "« -subs » (" + ", ".join(str(x.get("name")) for x in cands)
              + ") — aucun choisi, il faut en renommer un", flush=True)
    return ""


# ─── la semaine finie : figée sur place ──────────────────────────────────
MENTION_PODIUM = "@everyone 🏆 Podium subs de la semaine !"


def _mention_podium(gid: Optional[str]) -> str:
    """La mention du lundi, avec le mot du serveur (« clics » sur Threads)."""
    return MENTION_PODIUM.replace(" subs ", f" {_unite(gid)} ")


def _serveur_connu(d: Dict[str, Any], gid: str) -> bool:
    """Le serveur a déjà un podium derrière lui (message vivant, podium posté
    ou semaine figée). Un serveur tout neuf n'a pas de podium à attendre."""
    return bool((d.get("vivants") or {}).get(gid)
                or (d.get("figes") or {}).get(gid)
                or any(str(k).startswith(f"{gid}:") for k in (d.get("postes") or {})))


def _attente_podium(d: Dict[str, Any], gid: str, jour: Optional[dt.date] = None) -> bool:
    """Vrai le lundi tant que le podium de la semaine finie n'est pas parti.

    Pendant ce temps, la semaine neuve n'a pas de message : posté à 00h10,
    il passerait AU-DESSUS du podium de 09h dans le salon, et les semaines ne
    se liraient plus dans l'ordre. Le mardi, la semaine neuve part quoi qu'il
    arrive (le message de la semaine finie est alors figé sans podium).
    Une date passée à la main (rattrapage) n'attend rien : on ne sait pas
    l'heure qu'il « est » ce jour-là.
    """
    auj = _aujourdhui()
    j = jour or auj
    if j != auj or j.weekday() != 0:
        return False
    if (d.get("postes") or {}).get(f"{gid}:{semaine_passee(j)[0].isoformat()}"):
        return False
    return _serveur_connu(d, gid)


def _semaine_terminee(gid: str, d: Dict[str, Any], salon: str, garde: Dict[str, Any]) -> None:
    """Le lundi avant le podium, le message de la semaine finie le DIT.

    Une seule fois, sur les chiffres de la semaine entière (lundi → dimanche) :
    le dernier passage du dimanche datait d'une ou deux heures. Ensuite, plus
    aucun appel à GetMySocial jusqu'au podium — le drapeau `termine` y veille.
    """
    lundi = dt.date.fromisoformat(str(garde["semaine"]))
    dimanche = lundi + dt.timedelta(days=6)
    cl: Optional[Dict[str, Any]] = classement(lundi, dimanche, gid=gid, mesure=_mesure_podium(gid))
    avert = ""
    if cl["lignes"]:
        garde["dernier"] = _instantane(cl, dimanche)
    else:
        # un classement vide remplacerait des chiffres corrects par rien
        snap = garde.get("dernier") or {}
        cl = snap if snap.get("lignes") else None
        avert = _avert_dernier_releve(snap, "la semaine", gid) if cl else ""
    if cl is None:
        # rien à montrer : le message garde ses chiffres, le podium de 09h le figera
        print(f"[podium] semaine {lundi} terminée sur {gid} : aucun relevé, message laissé "
              "tel quel jusqu'au podium", flush=True)
    else:
        code, _rep = _api("PATCH", f"/channels/{salon}/messages/{garde['message']}",
                          json={"embeds": [embed_podium(cl, lundi, dimanche, gid=gid,
                                                        termine=True, avertissement=avert,
                                                        us=_us_pour(gid, lundi, dimanche, cl))],
                                # la semaine est finie : plus de bouton 🔄
                                **_boutons(gid, False)})
        if code != 200:
            # une seule tentative : le podium de 09h repasse de toute façon
            # sur ce message (ou en poste un neuf s'il a disparu)
            print(f"[podium] semaine {lundi} : message {garde['message']} inéditable "
                  f"(HTTP {code}), le podium s'en chargera", flush=True)
        else:
            print(f"[podium] semaine {lundi} → {dimanche} terminée sur {gid}, "
                  f"podium à {_heure_podium()}h", flush=True)
    garde["termine"] = True
    garde["vu"] = time.time()
    d.setdefault("vivants", {})[gid] = garde
    _ecrire(d)


def _figer_semaine(gid: str, d: Dict[str, Any], salon: str, garde: Dict[str, Any]) -> bool:
    """Fige le message d'une semaine finie dont le podium n'est jamais parti.

    Le podium a raté tout le lundi (GetMySocial muet), ou le bot était éteint :
    sans ça, le message restait « SEMAINE EN COURS — Rien n'est joué » pour
    toujours, au-dessus de la semaine suivante. Ni @everyone ni primes ici :
    ils n'appartiennent qu'au podium du lundi.

    Rend False si Discord est en panne passagère ou l'accès au salon retiré
    (403 50001/50013) : le message vivant est gardé, et le tour suivant
    réessaie sans redemander les chiffres (l'embed attend dans l'état). Rend
    False aussi pendant une pause de GetMySocial sans relevé de la semaine
    entière : figer des chiffres partiels pour toujours serait pire qu'attendre.
    """
    lundi = dt.date.fromisoformat(str(garde["semaine"]))
    dimanche = lundi + dt.timedelta(days=6)
    mid = str(garde.get("message") or "")
    embed = garde.get("embed_final")
    complet = bool(garde.get("embed_complet"))
    if not embed:
        snap = garde.get("dernier") or {}
        avert = ""
        if _pause_pour(gid):
            # quota épuisé : on fige sur le relevé « terminée » du lundi, qui
            # compte déjà la semaine entière. Sans lui, on attend la fin de la
            # pause plutôt que de figer pour toujours des chiffres partiels.
            if not _couvre(snap, dimanche):
                print(f"[podium] semaine {lundi} : GetMySocial en pause et pas de relevé de la "
                      "semaine entière, figée à la fin de la pause", flush=True)
                return False
            cl = snap
            complet = not snap.get("illisibles")
        else:
            cl = classement(lundi, dimanche, gid=gid, mesure=_mesure_podium(gid))
            complet = bool(cl["lignes"]) and not cl["illisibles"]
            if not cl["lignes"]:
                if snap.get("lignes"):
                    cl = snap
                    couvre = _couvre(snap, dimanche)
                    avert = "" if couvre else _avert_dernier_releve(snap, "la semaine", gid)
                    complet = couvre and not snap.get("illisibles")
                else:
                    cl = {"lignes": [], "illisibles": list(cl.get("illisibles") or []),
                          "frais": bool(cl.get("frais", True))}
                    avert = f"⚠️ _{_service(gid)} n'a rendu aucun chiffre pour cette semaine._"
        us = _us_pour(gid, lundi, dimanche, cl)
        if _us_manquants(us):
            complet = False            # le message le dit : des VA US y manquent
        # figé pour toujours : les têtes du thème relues juste avant
        tetes = _tetes_sures(gid)
        embed = embed_podium(cl, lundi, dimanche, gid=gid, avertissement=avert, us=us, tetes=tetes)
    code, _rep = _api("PATCH", f"/channels/{salon}/messages/{mid}",
                      json={"embeds": [embed], **_boutons(gid, False)})
    if code != 200 and _passager(code, _rep):
        garde["embed_final"] = embed
        garde["embed_complet"] = complet
        d.setdefault("vivants", {})[gid] = garde
        _ecrire(d)
        print(f"[podium] semaine {lundi} : Discord indisponible ou salon inaccessible "
              f"(HTTP {code}), message figé au prochain tour", flush=True)
        return False
    if code != 200:
        print(f"[podium] semaine {lundi} : message {mid} inéditable (HTTP {code}, supprimé "
              "à la main ?) — rien à figer", flush=True)
    d.setdefault("figes", {}).setdefault(gid, {})[lundi.isoformat()] = {
        "message": mid, "fin": dimanche.isoformat(), "mode": "sans_podium",
        "edite": code == 200, "complet": complet,
        "le": _maintenant().isoformat(timespec="minutes")}
    print(f"[podium] semaine {lundi} → {dimanche} figée sans podium sur {gid} "
          f'({"chiffres complets" if complet else "chiffres partiels"})', flush=True)
    return True


def _mentionner(gid: str, salon: str, mid: str, reponse: bool = True) -> Tuple[str, str]:
    """La mention @everyone du podium. Rend (id du message, reste à faire).

    Une édition ne notifie personne : la mention part à côté, en RÉPONSE au
    message figé, pour qu'un clic y mène. Mais répondre exige « Lire
    l'historique des messages » dans le salon (Discord 160002), ce que l'ancien
    podium, posté d'un bloc avec @everyone, ne demandait pas : un refus de ce
    genre (4xx) repart tout de suite en mention simple, avec le lien du
    podium. Discord en panne (429, 5xx) n'a rien créé : « reste à faire »
    dit sous quelle forme réessayer au tour suivant. Un délai dépassé (code
    0) a pu passer quand même : pas de second essai, un @everyone en double
    dérangerait tout le serveur.
    """
    base = {"content": _mention_podium(gid), "allowed_mentions": {"parse": ["everyone"]}}
    if reponse:
        code, rep = _api("POST", f"/channels/{salon}/messages", json=dict(
            base, message_reference={"message_id": mid, "fail_if_not_exists": False}))
        if code == 200 and isinstance(rep, dict) and rep.get("id"):
            return str(rep["id"]), ""
        print(f"[podium] mention @everyone en réponse refusée (HTTP {code}) {str(rep)[:140]}",
              flush=True)
        if code <= 0:
            return "", ""
        if code == 429 or code >= 500:
            return "", "reponse"
    lien = f"https://discord.com/channels/{gid}/{salon}/{mid}"
    code, rep = _api("POST", f"/channels/{salon}/messages",
                     json=dict(base, content=f"{_mention_podium(gid)}\n➡️ {lien}"))
    if code == 200 and isinstance(rep, dict) and rep.get("id"):
        return str(rep["id"]), ""
    print(f"[podium] mention @everyone simple refusée (HTTP {code}) {str(rep)[:140]}", flush=True)
    return "", ("simple" if code == 429 or code >= 500 else "")


def _payer(gid: str, debut: dt.date, fin: dt.date, cl: Dict[str, Any],
           us: Optional[Dict[str, Any]]) -> None:
    """Les primes de la semaine, annoncées chacune dans le salon du gagnant.

    Le podium public reste anonyme ; le nom, le montant et l'adresse ne se
    disent que dans le salon privé du gagnant, son manager mentionné.
    Mêlé (Va IG) : suivi_va reçoit la liste affichée, pour annoncer à chaque
    VA FR le montant de son VRAI rang (2e derrière un VA US : 5$, pas 10$).
    """
    paye = _classement_paye(gid, cl, us)
    pf = _profil(gid)
    rang_tw = {x["va"]: i for i, x in enumerate((us or {}).get("lignes") or [])}
    doubles = []
    for x in paye["lignes"][:len(PRIMES)]:
        if not x.get("prime") or x.get("marche", pf["marche"]) == pf["marche"]:
            continue
        r = rang_tw.get(x["va"])
        tw = (f'aussi {r + 1}{"er" if r == 0 else "e"} du classement Twitter, memes subs : '
              f"prime Twitter {PRIMES[r]:.2f}$" if r is not None and r < len(PRIMES)
              else "hors du podium Twitter")
        doubles.append(f'{x["va"]} : {x["prime"]:.2f}$ ({tw})')
    if doubles:
        # Un VA US n'a pas de ticket sur Va IG (suivi_va le range dans
        # « inconnus »), et il est TOUJOURS aussi primé sur Twitter pour les
        # mêmes subs : le tri mêlé garde l'ordre de Twitter, les VA US du top 3
        # d'ici sont les premiers de là-bas. Ce journal disait « a payer A LA
        # MAIN … personne n'est prevenu » : suivi à la lettre, il faisait payer
        # deux fois les mêmes subs, quand les deux podiums disent « un seul prix
        # par personne ». Le choix revient au propriétaire.
        print(f"[podium] {gid} {debut} : prime(s) Va IG a des VA US, A TRANCHER : "
              + ", ".join(doubles) + ' -- "un seul prix par personne" : la prime Va IG en plus '
              "du prix Twitter, ou a personne ? Au proprietaire. Aucun ticket sur Va IG : rien "
              "n'y est annonce.", flush=True)
    try:
        import suivi_va
        b = suivi_va.annoncer_primes(gid, paye, debut, fin)
        if any(b.values()):
            print(f"[podium] primes annoncees : {b}", flush=True)
    except Exception as e:
        print(f"[podium] annonce des primes : {type(e).__name__}: {e}", flush=True)


def _entites_va_ig() -> Dict[str, Dict[str, Any]]:
    """Les VA de Va IG pour la quinzaine de Threads : {« amelia:3 » : {ids,
    pseudo, nom « Amelia VA 3 », model}} d'après leurs fiches (liens_fr,
    data/liens_va_fr.json). Un lien coupé (rôle retiré) ou un VA parti de Va
    IG (cogs.welcome.partis_fr) n'y est pas."""
    import liens_fr
    partis = _partis_va_ig()
    out: Dict[str, Dict[str, Any]] = {}
    for cle, f in sorted((liens_fr._etat().get("liens") or {}).items()):
        if (not isinstance(f, dict) or ":" not in cle or f.get("actif") is False
                or cle.split(":", 1)[0] in partis):
            continue
        model = cle.split(":", 1)[1]
        n, lid = f.get("numero"), str(f.get("link_id") or "")
        if model not in liens_fr.MODELS or not str(n or "").isdigit() or not lid:
            continue
        e = out.setdefault(f"{model}:{int(n)}", {
            "ids": [], "pseudo": str(f.get("pseudo") or ""), "model": model,
            "nom": f'{liens_fr.MODELS[model]["nom"]} VA {int(n)}'})
        if lid not in e["ids"]:
            e["ids"].append(lid)
    return out


def _liens_equipe(equipe: str, etiquette: str) -> Tuple[List[Dict[str, Any]], bool]:
    """(liens, frais) d'UN espace GetMySocial, comme liens_bruts pour un serveur
    (repli sur le cache s'il ne répond pas, et c'est dit)."""
    try:
        import gms
        with _etiquette(etiquette):
            r = _liste_equipe(equipe)
        liens = r.get("links") or r.get("data") or []
        if r.get("ok") is not False and liens:
            return [l for l in liens if isinstance(l, dict) and l.get("id")], True
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] liste {equipe} : {type(e).__name__}: {e}", flush=True)
    liens = _lire(LIENS_CACHE, {}).get(equipe) or []
    print(f"[podium] espace {equipe} : repli sur le cache ({len(liens)} lien(s))", flush=True)
    return [l for l in liens if isinstance(l, dict) and l.get("id")], False


def _liens_twitter(etiquette: str) -> Tuple[List[Dict[str, Any]], bool]:
    """(liens, frais) des VA de Twitter dans ses DEUX espaces : JESSY LE RETOUR
    (les anciens, au nom Infloww) et EMY TWITTER (ceux de « Créer son lien »
    depuis le 15/10, « Twitter VA 31 @pseudo »). Propriétaire, 21/10/2026 :
    « ajoute aussi Emy Twitter »."""
    tout: List[Dict[str, Any]] = []
    vus: set = set()
    frais = True
    for equipe in EQUIPES_VA:
        liens, ok = _liens_equipe(equipe, etiquette)
        frais = frais and ok
        for l in liens:
            if l["id"] not in vus:
                vus.add(l["id"])
                tout.append(l)
    return tout, frais


_JESSYE_ECARTES_DITS: set = set()


def _entites_jessye(liens: List[Dict[str, Any]]) -> Dict[int, List[str]]:
    """{numéro de VA de Twitter : ids de ses liens} pour les liens de ses deux
    espaces (_liens_twitter), rattachés par leur tracking au registre de Twitter (« VA 3 -
    Roucham 1 ( normal ) » → emy.brw/c42 → VA 12), comme le podium de
    Twitter. Un lien sans tracking connu, ou dont les trackings disent deux
    VA, n'est pas compté ; c'est dit au journal, une fois par liste. Un lien
    dont le tracking attend encore son numéro compte aux comptes internes si
    tous ses numéros possibles en sont (_internes_en_attente)."""
    reg = _lire_registre()
    regs = reg.get("trackings") or {}
    attente = _internes_en_attente(reg)
    out: Dict[int, List[str]] = {}
    ecartes: List[str] = []
    for l in liens:
        ts = trackings_du_lien(l)
        nums = {int(regs[t]["numero"]) for t in ts
                if isinstance(regs.get(t), dict) and str(regs[t].get("numero") or "").isdigit()}
        if not nums:
            # 27/10/2026 : les liens de JESSY LE RETOUR passés sur Jessye
            # sortaient de Threads 142 pour toute la période, clics d'avant
            # compris, le temps que leur tracking prenne son numéro
            nums = {attente[t] for t in ts if t in attente}
        if len(nums) != 1:
            ecartes.append(f'{_nom_du_lien(l)} ({"aucun VA" if not nums else "VA " + "/".join(map(str, sorted(nums)))})')
            continue
        out.setdefault(nums.pop(), []).append(str(l["id"]))
    dit = "|".join(sorted(ecartes))
    if ecartes and dit not in _JESSYE_ECARTES_DITS:
        _JESSYE_ECARTES_DITS.add(dit)
        print(f"[podium] {len(ecartes)} lien(s) des VA de Twitter (JESSY LE RETOUR, EMY TWITTER) "
              f"sans VA au registre, pas comptés : {', '.join(sorted(ecartes)[:8])}", flush=True)
    return out


#: Propriétaire, 10/11/2026 : « les Twitter y a que Twitter, les IG y a que
#: IG, et Threads y a que Threads ». Les VA de Va IG (« Threads VA 0nn »,
#: entrés le 21/10/2026 : « threads = ig pour le moment c'est meta ») quittent
#: la quinzaine de Threads, et ne sont plus relevés : autant d'appels
#: GetMySocial en moins. La clé « quinzaine_va_ig » reste au profil : 👀
#: Pseudos nomme encore leurs lignes sur les quinzaines figées avant
#: (_noms_libelles). POUR LES REMETTRE : True.
VA_IG_SUR_THREADS = False


def _jessye_sur_threads() -> bool:
    """La quinzaine de Threads a-t-elle encore des lignes tirées des liens de
    Twitter (JESSY LE RETOUR, EMY TWITTER) ? Ses VA Discord
    (VA_TWITTER_SUR_THREADS) ou ses comptes internes (INTERNES_SUR). Sans
    elles, ces listes ne sont même pas lues : le 10/11/2026, la quinzaine les
    relisait encore pour n'en rien garder."""
    return VA_TWITTER_SUR_THREADS or _internes_sur(THREADS_ID)


def _quinzaine_us_gbl(debut: dt.date, fin: dt.date, gid: str,
                      etiquette: str) -> Dict[str, Any]:
    """La quinzaine de Threads (clés « pays_subs », « quinzaine_va_ig »,
    « us_gbl ») : ses VA (classement(), « Threads n ») et ceux de Va IG
    (« Threads VA 023 », _libelle_va_ig), à leurs clics uniques vers la destination
    (gms_bouton). « clics » : US + UK + Canada, ce qui classe ; « gbl » :
    tous pays. La forme de classement()."""
    pf = _profil(gid)
    d0, d1 = debut.isoformat(), fin.isoformat()
    pays_q = tuple(pf.get("pays_subs") or pf["pays"])
    cl = classement(debut, fin, gid=gid, mesure=pf.get("mesure_subs"), etiquette=etiquette)
    lignes = [dict(x, clics=int(x.get("clics_subs", x["clics"]))) for x in cl.get("lignes") or []]
    illisibles = list(cl.get("illisibles") or [])
    frais = bool(cl.get("frais", True))
    n_ig = 0
    if pf.get("quinzaine_va_ig") and VA_IG_SUR_THREADS:
        ig = _entites_va_ig()
        table = numeros_instagram(set(ig))
        # un lien direct de Va IG se compte à ses visites, comme ceux de Threads
        liens_ig, frais_ig = liens_bruts(VA_IG_ID, etiquette)
        directs = _directs(liens_ig)
        frais = frais and frais_ig
        for k, e in sorted(ig.items(), key=lambda kv: table.get(kv[0], 0)):
            if k not in table:
                continue
            va = _libelle_va_ig(table[k])
            n_ig += 1
            try:
                total, pays = _releve_liens(gid, e["ids"], d0, d1, "gms_bouton", etiquette, directs)
            except Exception:                                # noqa: BLE001
                total, pays = None, None
            if pays is None:
                illisibles.append(va)
            else:
                lignes.append({"va": va, "numero": int(table[k]),
                               "clics": sum(int(pays.get(p) or 0) for p in pays_q),
                               "gbl": int(total if total is not None
                                          else sum(int(v or 0) for v in pays.values())),
                               "liens": len(e["ids"]), "spam": False, "model": e["model"],
                               "cle_ig": k})
            time.sleep(0.3)
    if pf.get("quinzaine_jessye") and _jessye_sur_threads():
        liens_j, frais_j = _liens_twitter(etiquette)
        frais = frais and frais_j
        directs_j = _directs(liens_j)
        # un VA parti de Twitter n'y est pas non plus (_sans_partis de Twitter)
        partis_tw = {k for k, jour in _partis(TWITTER_ID).items() if jour <= fin.isoformat()}
        for n, ids in sorted(_entites_jessye(liens_j).items()):
            if f"VA {n}" in partis_tw:
                continue
            va = _libelle_va_jessye(n)
            n_ig += 1
            try:
                total, pays = _releve_liens(gid, ids, d0, d1, "gms_bouton", etiquette, directs_j)
            except Exception:                                # noqa: BLE001
                total, pays = None, None
            if pays is None:
                illisibles.append(va)
            else:
                lignes.append({"va": va, "numero": n,
                               "clics": sum(int(pays.get(p) or 0) for p in pays_q),
                               "gbl": int(total if total is not None
                                          else sum(int(v or 0) for v in pays.values())),
                               "liens": len(ids), "spam": False, "model": "",
                               "jessye": n, "ids": ids})
            time.sleep(0.3)
    lignes.sort(key=lambda x: (-x["clics"], -int(x.get("gbl") or 0), x["va"]))
    out = dict(cl, lignes=lignes, illisibles=sorted(illisibles), frais=frais,
               entites=int(cl.get("entites") or 0) + n_ig)
    if pf.get("alltime_clics"):
        _alltime_clics(gid, out, etiquette)
    return out


#: L'all-time de la quinzaine de Threads (clics tous pays), relevé une
#: fois par jour : un appel GetMySocial par VA depuis toujours ne vaut pas
#: d'être refait à chaque heure, comme alltime() pour les autres serveurs.
def _fichier_alltime_quinzaine() -> Path:
    return DATA_DIR / "podium_alltime_threads_quinzaine.json"


def _alltime_clics(gid: str, cl: Dict[str, Any], etiquette: str) -> None:
    """« at_clics » sur chaque ligne de la quinzaine de Threads (clé
    « alltime_clics ») : ses clics tous pays depuis la création de son lien,
    jamais plus petits que la période (c181d7b : « 43 all-time pour 66
    clics »). Propriétaire, 21/10/2026 : « 🌐 all-time click » ; les abonnés,
    eux, ne s'affichent pas ici (« mets pas les subs, uniquement dans leur
    ticket perso quand il tape Mes stats »)."""
    auj = _aujourdhui().isoformat()
    cache = _lire(_fichier_alltime_quinzaine(), {})
    neuf = cache.get("jour") != auj
    totaux: Dict[str, Any] = {} if neuf else dict(cache.get("totaux") or {})
    lus: Dict[str, Any] = {}

    def listes() -> Dict[str, Any]:
        # les listes de liens, lues seulement si un all-time manque
        if not lus:
            liens, _f = liens_bruts(gid, etiquette)
            directs = _directs(liens)
            if VA_IG_SUR_THREADS:
                directs |= _directs(liens_bruts(VA_IG_ID, etiquette)[0])
            if _profil(gid).get("quinzaine_jessye") and _jessye_sur_threads():
                directs |= _directs(_liens_twitter(etiquette)[0])
            lus.update(ents=entites_liens_va(liens), directs=directs)
        return lus
    ig_ids = {k: e["ids"] for k, e in _entites_va_ig().items()} if VA_IG_SUR_THREADS else {}
    change = False
    for x in cl.get("lignes") or []:
        at = totaux.get(str(x["va"]))
        if isinstance(at, dict):
            at = at.get("clics")          # le format du 21/10 midi : {subs, clics}
        if str(x["va"]) not in totaux:
            ids = (x.get("ids") or (ig_ids.get(x["cle_ig"]) if x.get("cle_ig") else
                   (listes()["ents"].get(str(int(x.get("numero") or -1))) or {}).get("ids"))) or []
            at = None
            if ids:
                try:
                    tot, _p = _releve_liens(gid, ids, ALLTIME_DEPUIS, auj, "gms_bouton",
                                            etiquette, listes()["directs"])
                    at = int(tot) if tot is not None else None
                except Exception:                            # noqa: BLE001
                    at = None
                time.sleep(0.3)
            totaux[str(x["va"])] = at
            change = True
        x["at_clics"] = None if at is None else max(int(at), int(x.get("gbl") or 0))
    if change:
        safe_json.write_text(_fichier_alltime_quinzaine(),
                             json.dumps({"jour": auj, "totaux": totaux}, ensure_ascii=False,
                                        indent=1, sort_keys=True))


ELITE_IG_ID = "1578356194911715410"


def clics_du_va(gid: str, uid: str, periodes: List[Tuple[dt.date, dt.date]],
                pays: Optional[Iterable[str]] = None) -> Optional[List[Optional[Tuple[int, int]]]]:
    """« 📈 Mes stats » : (US, GBL) des clics uniques des liens de ce VA, pour
    chaque période, comptés comme sa ligne de la quinzaine (gms_bouton,
    « pays_subs » : US + UK + CA ; GBL : tous pays). Ses liens : ceux de son
    numéro dans l'espace du serveur (entites_liens_va), coupés compris — leurs
    clics d'avant comptent. None s'il n'a pas de lien ; un None dans la liste
    pour une période que GetMySocial n'a pas rendue (jamais un faux zéro)."""
    import liens_va
    pf = _profil(gid)
    n = liens_va.lien_de(str(gid), str(uid)).get("numero")
    if not str(n or "").isdigit():
        return None
    if str(gid) == ELITE_IG_ID:
        # ELITE INSTAGRAM (05/12/2026) : SON lien, celui de sa fiche, et rien
        # d'autre. Ce serveur n'a pas de profil ici (aucun classement n'y est
        # posté) : _profil rend celui de Twitter, et sans cette branche le VA
        # d'élite n recevait les clics du « Twitter VA n » -- la table des
        # numéros est commune. Son lien est une page : rien à dire « direct ».
        liens, ids = [], []
    elif _source(gid) == "tracking":
        # Twitter : ses liens, anciens (JESSY LE RETOUR, nom Infloww sans
        # « @ ») comme récents, rattachés à son numéro par leur tracking
        liens, _frais = _liens_twitter(ETIQUETTE_QUINZAINE)
        ids = list(_entites_jessye(liens).get(int(n)) or [])
    elif str(gid) == AGENCY_IG_ID:
        # Agency : SON lien, celui de sa fiche (ajouté plus bas) ; la liste de
        # l'espace ne sert qu'à savoir qu'il est direct
        liens, _frais = liens_bruts(gid, ETIQUETTE_QUINZAINE)
        ids = []
    else:
        liens, _frais = liens_bruts(gid, ETIQUETTE_QUINZAINE)
        ids = list((entites_liens_va(liens).get(str(int(n))) or {}).get("ids") or [])
    lid = str(liens_va.lien_de(str(gid), str(uid)).get("link_id") or "")
    if lid and lid not in ids:
        ids.append(lid)
    try:
        # ses pages (pages_va) : leurs visites sont les siennes aussi
        import pages_va
        ids += [x for x in pages_va.liens_des_pages(gid, uid) if x not in ids]
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] pages de {uid} illisibles pour ses stats : {type(e).__name__}: {e}", flush=True)
    # ses pages preess.me (OpenScale, TRUST INSTAGRAM et ELITE depuis le
    # 11/12/2026) : propriétaire, 15/12, « les gars ne voient pas les clics
    # [...] prends les clics du press ». Ses clics GetMySocial d'avant restent
    # comptés : les deux s'additionnent, chaque passage n'est que d'un côté.
    try:
        import liens_preess
        preess = liens_preess.liens(gid, uid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] pages preess de {uid} illisibles : {type(e).__name__}: {e}", flush=True)
        preess = []
    if not ids and not preess:
        return None
    # `pays` : la page de stats compte les pays qui gardent le tracking du VA
    # (stats_va._pays_comptes) ; sans lui, les pays du classement — ceux de la
    # paie aux clics de Threads, à ne pas élargir
    pays_q = tuple(pays) if pays else tuple(pf.get("pays_subs") or pf["pays"])
    ops: Optional[List[Tuple[int, int]]] = [(0, 0)] * len(periodes)
    if preess:
        import clics_openscale
        # fichier absent : None, jamais ses seuls clics GetMySocial pour le tout
        ops = clics_openscale.clics(preess, periodes, pays_q)
    directs = _directs(liens)
    out: List[Optional[Tuple[int, int]]] = []
    for i, (d0, d1) in enumerate(periodes):
        if ops is None:
            out.append(None)
            continue
        if not ids:
            out.append(ops[i])
            continue
        try:
            total, pays = _releve_liens(gid, ids, d0.isoformat(), d1.isoformat(), "gms_bouton",
                                        ETIQUETTE_QUINZAINE, directs)
        except Exception:                                    # noqa: BLE001
            total, pays = None, None
        out.append(None if pays is None else
                   (sum(int(pays.get(p) or 0) for p in pays_q) + ops[i][0],
                    int(total if total is not None else sum(int(v or 0) for v in pays.values()))
                    + ops[i][1]))
    return out


def _classement_quinzaine(debut: dt.date, fin: dt.date, gid: str) -> Dict[str, Any]:
    """Le classement de la quinzaine de ce serveur, vivant comme figé : sa
    mesure (« mesure_subs »), et pour Threads ses VA et ceux de Va IG en US /
    GBL (_quinzaine_us_gbl). La quinzaine ne paie rien : elle cède la réserve
    de la paie au podium (étiquette « quinzaine » sur un serveur vitrine)."""
    pf = _profil(gid)
    etiq = ETIQUETTE_QUINZAINE if pf.get("vitrine") else "podium"
    if pf.get("us_gbl"):
        return _quinzaine_us_gbl(debut, fin, str(gid), etiq)
    return classement(debut, fin, gid=gid, mesure=pf.get("mesure_subs"), etiquette=etiq)


def _plafonds_illisibles(cl: Dict[str, Any], debut: dt.date,
                         fin: dt.date) -> Optional[Dict[str, int]]:
    """{« VA n » : le plus de clics qu'il a pu faire sur la période} pour chaque
    VA de Twitter sans relevé, ou None si l'un d'eux n'a pas de plafond sûr.

    Le plafond additionne, pour chaque tracking du VA ou disputé avec lui
    (registre : son numéro ou « doute » ; trackings en attente qui le nomment)
    et vivant pendant la période : les clics que MyPuls en a rendus
    (cl["par_tracking"]), et sinon les visites GetMySocial, tous pays, des
    liens de ce tracking — un clic de tracking passe par l'un d'eux. VA 11 et
    VA 21 sont sur des trackings du compte de Jessye, que MyPuls ne voit plus :
    sans ce plafond, leur semaine restait illisible à vie, et les primes de
    Twitter avec (semaines du 05/10 et du 12/10, audit du 20/10/2026)."""
    reg = _lire_registre()
    lus = cl.get("par_tracking") or {}
    d0, d1 = debut.isoformat(), fin.isoformat()
    out: Dict[str, int] = {}
    for va in cl.get("illisibles") or []:
        m = re.search(r"(\d+)\s*$", str(va))
        if not m:
            return None
        n = int(m.group(1))
        borne, ids = 0, set()
        vivants = [(t, e) for t, e in reg["trackings"].items()
                   if (int(e.get("numero") or -1) == n
                       or n in [int(x) for x in e.get("doute") or []])
                   and str(e.get("premier") or "") <= d1
                   and (e.get("actif") or str(e.get("vu") or "") >= d0)]
        vivants += [(t, a) for t, a in reg["attente"].items()
                    if n in [int(x) for x in a.get("numeros") or []]
                    and str(a.get("premier") or "") <= d1]
        if not vivants:
            return None
        for t, e in vivants:
            if t in lus:
                borne += int(lus[t])
            elif e.get("ids"):
                ids.update(str(i) for i in e["ids"])
            else:
                return None                       # ni lu, ni lien : rien ne le borne
        if ids:
            if _pause_gms():
                return None
            try:
                import gms
                total, _pays = gms.analytics_for_links(sorted(ids), d0, d1)
            except Exception as e:                           # noqa: BLE001
                print(f"[podium] plafond de {va} illisible : {type(e).__name__}: {e}", flush=True)
                return None
            if total is None:
                return None
            borne += int(total)
        out[str(va)] = borne
    return out


def _primes_retenues(gid: str, d: Dict[str, Any], debut: dt.date, fin: dt.date,
                     fg: Dict[str, Any], mid: str) -> None:
    """Les annonces privées d'un podium mêlé parti sans tous ses VA US.

    Appelé à chaque tour du lundi, le podium déjà posté. Le relevé US est relu
    au plus toutes les deux heures (_releve_us) ; tant qu'un VA y manque, rien
    ne bouge. Complet : le podium est réédité sur place, sur le relevé FR de
    9h et ce relevé US (une édition ne notifie personne, pas de second
    @everyone), puis les primes sont annoncées sur cette liste-là. Jamais
    complet de la journée : rien n'est annoncé, le podium dit « à confirmer
    avant de payer », et le journal de 9h l'a dit — mieux qu'un montant faux
    promis en privé.
    """
    snap = (fg.get("primes_attente") or {}).get("cl") or {}
    note = ""
    if _source(gid) in MESURES_MYPULS:
        # Twitter : ses propres VA manquaient (pas de VA US mêlés ici). Le
        # relevé de la semaine est refait, au plus une fois l'heure. Agency
        # pareil, sans plafond : ses VA sont comptés en abonnés, et le
        # plafond se lit au registre de Twitter (_plafonds_illisibles)
        t = time.time()
        if 0 <= t - float(fg.get("essai_tw") or 0) < 3600:
            return
        fg["essai_tw"] = t
        cl2 = classement(debut, fin, gid=gid, mesure=_mesure_podium(gid))
        if not cl2["lignes"]:
            _ecrire(d)
            return
        if cl2["illisibles"]:
            # libérées quand aucun VA sans relevé ne peut entrer dans le top 3
            # (propriétaire, 21/10/2026 : « garder le pool US », libérer dès
            # que c'est sûr) : son plafond sous le 3e, strictement
            plafonds = (_plafonds_illisibles(cl2, debut, fin)
                        if _source(gid) == "tracking" else None)
            seuil = (int(cl2["lignes"][len(PRIMES) - 1]["clics"])
                     if len(cl2["lignes"]) >= len(PRIMES) else 0)
            if plafonds is None or not seuil or max(plafonds.values()) >= seuil:
                print(f"[podium] {gid} {debut} : primes toujours retenues -- sans relevé "
                      f"{cl2['illisibles']}, plafonds {plafonds if plafonds is not None else 'illisibles'}"
                      f", 3e à {seuil}", flush=True)
                _ecrire(d)
                return
            fg["primes_liberees"] = {"le": _maintenant().isoformat(timespec="minutes"),
                                     "seuil": seuil, "plafonds": plafonds}
            note = ("✅ _Primes confirmées le " + _maintenant().strftime("%d/%m") + " : sans relevé, "
                    + ", ".join(f"{va} ({p} au plus)" for va, p in sorted(plafonds.items()))
                    + f" ne pouvai{'en' if len(plafonds) > 1 else ''}t pas atteindre le 3e "
                    f"({seuil} clics)._")
        snap, us = _instantane(cl2, fin), None
    else:
        us = _releve_us(debut, fin)
        if not snap.get("lignes") or us is None or _us_manquants(us):
            return
    salon = _salon(gid)
    if not salon:
        return
    # le podium figé est réécrit : ses têtes relues juste avant, comme à 9h
    tetes = _tetes_sures(gid)
    code, rep = _api("PATCH", f"/channels/{salon}/messages/{mid}",
                     json={"embeds": [embed_podium(snap, debut, fin, gid=gid, us=us, tetes=tetes,
                                                   avertissement=note)],
                           **_boutons(gid, False)})
    if code != 200 and _passager(code, rep):
        print(f"[podium] {gid} {debut} : podium a corriger, Discord indisponible (HTTP {code}) -- "
              "nouvel essai au prochain tour", flush=True)
        return
    if code != 200:
        print(f"[podium] {gid} {debut} : podium {mid} ineditable (HTTP {code}, supprime a la "
              "main ?) -- primes annoncees sur le releve complet quand meme", flush=True)
    print(f"[podium] {gid} {debut} : releve {'des VA de Twitter' if us is None else 'US'} "
          "complet -- podium corrige sur place, primes annoncees", flush=True)
    # annoncer AVANT d'oublier l'attente : un arrêt entre les deux refait le
    # tour suivant, et suivi_va ne redit jamais une prime déjà dite
    _payer(gid, debut, fin, snap, us)
    fg.pop("primes_attente", None)
    fg["complet"] = code == 200 and not snap.get("illisibles")
    fg["corrige"] = _maintenant().isoformat(timespec="minutes")
    _ecrire(d)


#: entre deux relances des primes retenues (propriétaire, 21/10/2026 : un
#: essai chaque jour, plus seulement le lundi de la semaine suivante)
RELANCE_PRIMES_S = 86400


def relancer_primes_retenues(gid: str) -> None:
    """Les primes de TOUTE semaine figée sans tous ses relevés (« primes_attente
    »), retentées une fois par jour. Avant, seul le podium du lundi relançait
    celles de la semaine passée : la semaine du 05/10 n'avait plus personne
    pour la relancer, et celle du 12/10 attendait un lundi qui ne la regardait
    plus. Appelé par rafraichir, AVANT qu'il ne lise l'état."""
    gid = str(gid)
    d = _etat()
    vus = d.setdefault("primes_relance", {})
    if time.time() - float(vus.get(gid) or 0) < RELANCE_PRIMES_S:
        return
    vus[gid] = time.time()
    _ecrire(d)
    postes = d.get("postes") or {}
    for debut_s, fg in sorted(((d.get("figes") or {}).get(gid) or {}).items()):
        mid = postes.get(f"{gid}:{debut_s}")
        if not (isinstance(fg, dict) and fg.get("primes_attente") and mid and fg.get("fin")):
            continue
        try:
            _primes_retenues(gid, d, dt.date.fromisoformat(debut_s),
                             dt.date.fromisoformat(str(fg["fin"])), fg, str(mid))
        except Exception as e:                               # noqa: BLE001
            print(f"[podium] {gid} {debut_s} : primes retenues : {type(e).__name__}: {e}",
                  flush=True)


@_exclusif
def poster_podium(gid: str, jour: Optional[dt.date] = None,
                  mentionner: bool = True, forcer: bool = False) -> str:
    """Le podium de la semaine passée. Une fois.

    Il ne poste pas un message de plus : il FIGE sur place celui de la
    semaine (chiffres du lundi au dimanche, « il ne bougera plus »), puis
    mentionne tout le monde en RÉPONSE à ce message. Avant, chaque semaine
    laissait un « SEMAINE EN COURS » orphelin aux chiffres périmés, et un
    podium posté à part, mélangé au message de la semaine suivante.
    Le message a disparu (supprimé à la main) : le podium est posté à neuf.
    `forcer` : refait le podium sur le même message s'il existe.
    """
    gid = str(gid)
    if subs_seulement(gid):
        # Threads : le classement de la quinzaine seulement (voir l'en-tête)
        print(f"[podium] {gid} : pas de podium de la semaine sur ce serveur", flush=True)
        return ""
    # avant tout rendu, y compris la correction des primes retenues plus bas
    _assurer_emojis(gid)
    debut, fin = semaine_passee(jour)
    d = _etat()
    postes = d.setdefault("postes", {})
    cle = f"{gid}:{debut.isoformat()}"
    if postes.get(cle) and not forcer:
        fg = ((d.get("figes") or {}).get(gid) or {}).get(debut.isoformat()) or {}
        if mentionner and fg.get("ping_a_refaire") and not fg.get("ping"):
            # le podium est figé, mais Discord avait refusé la mention en
            # passant : elle seule repart (aucun relevé), tant que c'est lundi
            salon = _salon(gid)
            if salon:
                ping, reste = _mentionner(gid, salon, str(postes[cle]),
                                          reponse=fg["ping_a_refaire"] != "simple")
                fg["ping"] = ping
                if reste:
                    fg["ping_a_refaire"] = reste
                else:
                    fg.pop("ping_a_refaire", None)
                _ecrire(d)
                if ping:
                    print(f"[podium] {debut} : mention @everyone partie au nouvel essai", flush=True)
        if fg.get("primes_attente"):
            # les annonces privées attendent le relevé US complet (voir plus
            # bas) : tant que c'est lundi, chaque tour regarde s'il l'est
            _primes_retenues(gid, d, debut, fin, fg, str(postes[cle]))
        return str(postes[cle])
    salon = _salon(gid)
    if not salon:
        print(f"[podium] salon {SALON_PODIUM} introuvable sur {gid}", flush=True)
        return ""
    cl = classement(debut, fin, gid=gid, mesure=_mesure_podium(gid))
    if not cl["lignes"]:
        # GetMySocial muet un lundi matin : sans cela on publiait un podium VIDE
        # avec @everyone, et la semaine etait marquee comme faite POUR TOUJOURS.
        # On ne note rien : le tour suivant, dans dix minutes, reessaiera.
        print(f'[podium] {debut} → {fin} : aucun releve payable '
              f'({cl["entites"]} entites, {len(cl["illisibles"])} illisible(s)) — '
              "rien poste, nouvel essai au prochain tour", flush=True)
        return ""
    # sur Va IG, les VA US sont classés à côté des VA FR, et les primes vont
    # aux trois premiers de l'ensemble (suivi_va, plus bas, reçoit la liste
    # mêlée). Un relevé FR vide est déjà reparti plus haut : jamais un podium
    # de VA US seuls, que personne sur Va IG ne pourrait réclamer.
    us = _us_pour(gid, debut, fin, cl)
    if _mele(gid) and us is None:
        # Sans relevé US, ce podium ne sait pas qui sont ses trois premiers.
        # Avant, il partait avec les seuls VA FR, payait leurs trois premiers
        # (un VA FR 2e derrière un VA US apprenait « 1e — 10$ ») et se figeait
        # ainsi pour toujours. Même règle qu'un relevé FR raté : rien posté,
        # nouvel essai au prochain tour ; le mardi, la semaine se fige sans
        # podium ni prime (_figer_semaine), comme sans relevé FR.
        print(f"[podium] {gid} {debut} : releve US indisponible -- podium retenu (ses primes vont "
              "aux 3 premiers de toute l'agence, VA US compris), nouvel essai au prochain tour",
              flush=True)
        return ""
    # Ce podium ne bougera plus : ses têtes sont relues juste avant (la pose
    # du jour a pu précéder une suppression à la main, voir _tetes_sures)
    tetes = _tetes_sures(gid)
    embed = embed_podium(cl, debut, fin, gid=gid, us=us, tetes=tetes)

    vivants = d.setdefault("vivants", {})
    vivant = vivants.get(gid) or {}
    fige = ((d.get("figes") or {}).get(gid) or {}).get(debut.isoformat()) or {}
    if forcer and postes.get(cle):
        cible = str(postes[cle])
    elif vivant.get("semaine") == debut.isoformat() and vivant.get("message"):
        cible = str(vivant["message"])
    else:
        cible = str(fige.get("message") or "")

    mid, mode, ping, reste = "", "podium", "", ""
    if cible:
        # figé : le bouton 🔄 du message vivant s'en va
        code, _rep = _api("PATCH", f"/channels/{salon}/messages/{cible}",
                          json={"embeds": [embed], **_boutons(gid, False)})
        if code == 200:
            mid = cible
        elif _passager(code, _rep):
            print(f"[podium] {debut} : Discord indisponible ou salon inaccessible (HTTP {code}), "
                  "nouvel essai au prochain tour", flush=True)
            return ""
        else:
            print(f"[podium] message de la semaine {cible} inéditable (HTTP {code}) : "
                  "podium posté à neuf", flush=True)
    if mid:
        if mentionner:
            ping, reste = _mentionner(gid, salon, mid)
            if not ping:
                print(f"[podium] {debut} : le podium est figé sans mention"
                      + (" — nouvel essai au prochain tour" if reste else ""), flush=True)
    else:
        corps: Dict[str, Any] = {"embeds": [embed], **_boutons(gid, False)}
        if mentionner:
            corps["content"] = _mention_podium(gid)
            corps["allowed_mentions"] = {"parse": ["everyone"]}
        code, rep = _api("POST", f"/channels/{salon}/messages", json=corps)
        if code != 200 or not rep.get("id"):
            print(f"[podium] envoi refusé (HTTP {code}) {str(rep)[:160]}", flush=True)
            return ""
        mid, mode = str(rep["id"]), "reposte"
    postes[cle] = mid
    d.setdefault("figes", {}).setdefault(gid, {})[debut.isoformat()] = {
        "message": mid, "fin": fin.isoformat(), "mode": mode, "ping": ping,
        # complet : rien ne manque au message, VA US affichés compris
        "complet": not cl["illisibles"] and not _us_manquants(us),
        "le": _maintenant().isoformat(timespec="minutes")}
    if reste:
        d["figes"][gid][debut.isoformat()]["ping_a_refaire"] = reste
    manque_us = _us_manquants(us)
    # Twitter sur les trackings : un VA sans relevé y dure (tracking que MyPuls
    # ne rend pas encore, lien partagé à corriger) et a pu être dans le top 3.
    # Les annonces privées attendent un relevé complet, relu toutes les heures
    # ce lundi (_primes_retenues) ; le podium dit déjà « à confirmer ».
    manque_tw = list(cl["illisibles"]) if _source(gid) in MESURES_MYPULS else []
    if manque_tw and not manque_us:
        d["figes"][gid][debut.isoformat()]["primes_attente"] = {"cl": _instantane(cl, fin)}
        d["figes"][gid][debut.isoformat()]["essai_tw"] = time.time()
        print(f'[podium] {gid} {debut} : {len(manque_tw)} VA sans relevé '
              f'({", ".join(manque_tw[:8])}) -- annonces privees des primes RETENUES, relevé '
              "refait toutes les heures ce lundi ; des qu'il est complet, le podium est "
              "corrige sur place et les primes annoncees.", flush=True)
    elif manque_us:
        # Un VA US sans relevé a pu être dans le top 3 : les rangs payés
        # peuvent encore bouger. Le podium le dit (« à confirmer avant de
        # payer »), mais suivi_va, lui, promettait tout de suite en privé : un
        # VA FR 1er ici, 2e une fois le VA US relu, apprenait « 1e — 10$ » pour
        # une place à 5$, et le podium, posté une fois, ne revenait jamais
        # dessus. Le relevé FR est gardé ; _primes_retenues corrige le podium
        # et annonce dès que le relevé US est complet.
        d["figes"][gid][debut.isoformat()]["primes_attente"] = {"cl": _instantane(cl, fin)}
        print(f'[podium] {gid} {debut} : releve US incomplet ({", ".join(manque_us)}) -- annonces '
              "privees des primes RETENUES : un absent peut changer les rangs payes. Relu toutes "
              "les 2 h ce lundi ; des qu'il est complet, le podium est corrige sur place et les "
              "primes annoncees.", flush=True)
    else:
        _payer(gid, debut, fin, cl, us)
    # Le message vivant de la semaine ecoulee est devenu le podium : il n'est
    # plus vivant. Celui de la semaine neuve part juste apres (rafraichir, meme
    # tour de boucle), en dessous du podium.
    if vivant.get("semaine") == debut.isoformat():
        vivants.pop(gid, None)
    _ecrire(d)
    print(f'[podium] {debut} → {fin} figée dans {gid} ({mode}) : {len(cl["lignes"])} entités, '
          f'{len(cl["illisibles"])} illisible(s), liste {"fraîche" if cl["frais"] else "du cache"}',
          flush=True)
    return mid


@_exclusif
def rafraichir(gid: str, jour: Optional[dt.date] = None) -> str:
    """Met à jour (ou crée) le message VIVANT de la semaine en cours.

    Le message est RÉÉDITÉ, jamais reposté : un classement qui s'empile vingt
    fois par jour noierait le salon, et Discord ne notifie pas une édition —
    personne n'est dérangé pour trois clics de plus.

    Une semaine nouvelle veut un message neuf, mais pas avant que l'ancien
    soit fini : le lundi, il dit « semaine terminée » en attendant le podium
    (qui le fige), et la semaine neuve ne part qu'après le podium. Si le
    podium n'est jamais venu, l'ancien est figé ici, sans mention.
    """
    gid = str(gid)
    if subs_seulement(gid):
        print(f"[podium] {gid} : pas de message de la semaine sur ce serveur", flush=True)
        return ""
    # avant de lire l'état : elle l'écrit elle-même
    relancer_primes_retenues(gid)
    debut, fin = semaine_en_cours(jour)
    d = _etat()
    vivants = d.setdefault("vivants", {})
    garde = vivants.get(gid) or {}
    salon = _salon(gid)
    if not salon:
        print(f"[podium] salon {SALON_PODIUM} introuvable sur {gid}", flush=True)
        return ""
    # avant tout rendu : la semaine vivante, « terminée » et le gel du mardi
    _assurer_emojis(gid)

    ancienne = str(garde.get("semaine") or "")
    if garde.get("message") and ancienne and ancienne < debut.isoformat():
        if (ancienne == (debut - dt.timedelta(days=7)).isoformat()
                and _attente_podium(d, gid, jour)):
            if not garde.get("termine"):
                _semaine_terminee(gid, d, salon, garde)
            return str(garde["message"])
        # mardi (ou plus tard) sans podium : on ne laisse JAMAIS un « en cours »
        # derrière soi
        if not _figer_semaine(gid, d, salon, garde):
            return ""
        vivants.pop(gid, None)
        garde = {}
        _ecrire(d)
    if not garde.get("message") and _attente_podium(d, gid, jour):
        print(f"[podium] {gid} : semaine du {debut} retenue jusqu'au podium "
              "de la semaine passée", flush=True)
        return ""
    if _pause_pour(gid):
        # on n'est passé que pour figer la semaine finie sur ses chiffres
        # gardés : la semaine neuve attend GetMySocial pour avoir les siens
        print(f"[podium] {gid} : GetMySocial en pause, semaine du {debut} lancée à son retour",
              flush=True)
        return ""

    cl = classement(debut, fin, gid=gid, mesure=_mesure_podium(gid))
    if not cl["lignes"] and not cl["illisibles"]:
        # aucun relevé du tout : on ne remplace pas un classement correct par du vide
        print("[podium] aucun relevé, message vivant laissé tel quel", flush=True)
        return str(garde.get("message") or "")
    corps = {"embeds": [embed_podium(cl, debut, fin, en_cours=True, gid=gid,
                                     us=_us_pour(gid, debut, fin, cl))],
             **_boutons(gid, True)}

    mid = str(garde.get("message") or "")
    if mid and garde.get("semaine") == debut.isoformat():
        code, rep = _api("PATCH", f"/channels/{salon}/messages/{mid}", json=corps)
        if code == 200 or _passager(code, rep):
            if code != 200:
                # Discord en panne passagère (ou l'accès au salon retiré) : le
                # message est toujours là. En poster un autre laissait celui-ci
                # « SEMAINE EN COURS » pour toujours, jamais figé, à côté du
                # neuf. Le passage compte quand même (pas un relevé toutes les
                # 10 min) : réessai à l'heure suivante, sur le même message.
                print(f"[podium] édition du message vivant {mid} refusée (HTTP {code}), "
                      "nouvel essai au prochain passage", flush=True)
            garde["vu"] = time.time()
            garde["dernier"] = _instantane(cl, fin)
            # même sur une panne passagère : le passage compte (pas un relevé
            # GetMySocial toutes les 10 min pour un Discord en panne)
            garde["format"] = _format_affiche(gid)
            vivants[gid] = garde
            _ecrire(d)
            return mid
        # le message a été supprimé à la main : on en refait un plutôt que de
        # rester muet jusqu'à la semaine prochaine
        print(f"[podium] édition refusée (HTTP {code}), nouveau message", flush=True)

    code, rep = _api("POST", f"/channels/{salon}/messages", json=corps)
    if code != 200 or not rep.get("id"):
        print(f"[podium] envoi refusé (HTTP {code}) {str(rep)[:160]}", flush=True)
        return ""
    vivants[gid] = {"semaine": debut.isoformat(), "message": str(rep["id"]), "vu": time.time(),
                    "dernier": _instantane(cl, fin), "format": _format_affiche(gid)}
    _ecrire(d)
    print(f'[podium] message vivant {debut} → {fin} : {len(cl["lignes"])} entités', flush=True)
    return str(rep["id"])


def _figeable_sans_gms(d: Dict[str, Any], gid: str, garde: Dict[str, Any]) -> bool:
    """La semaine finie peut-elle être figée maintenant, sans GetMySocial ?

    Oui si la porte du lundi est ouverte et qu'on a déjà ses chiffres entiers :
    le relevé « terminée » du lundi, ou l'embed final qui attendait un Discord
    revenu. Sans ça, une pause du quota (jusqu'à 24 h) laissait le message
    dire « le podium officiel arrive ce lundi à 9h » le mardi, et la semaine
    neuve attendait avec lui.
    """
    sem = str(garde.get("semaine") or "")
    courante = semaine_en_cours()[0]
    if not garde.get("message") or not sem or sem >= courante.isoformat():
        return False
    if sem == (courante - dt.timedelta(days=7)).isoformat() and _attente_podium(d, gid):
        return False
    try:
        dimanche = dt.date.fromisoformat(sem) + dt.timedelta(days=6)
    except Exception:
        return False
    return bool(garde.get("embed_final")) or _couvre(garde.get("dernier") or {}, dimanche)


def a_rafraichir(gid: str, maintenant: Optional[float] = None) -> bool:
    """Vrai quand le message vivant a passé l'âge, ou n'existe pas encore."""
    gid = str(gid)
    if subs_seulement(gid):
        return False
    if _pause_pour(gid):
        d = _etat()
        return _figeable_sans_gms(d, gid, (d.get("vivants") or {}).get(gid) or {})
    d = _etat()
    garde = (d.get("vivants") or {}).get(gid) or {}
    if garde.get("semaine") != semaine_en_cours()[0].isoformat():
        if _attente_podium(d, gid):
            # lundi, podium pas encore parti : la semaine neuve attend. Reste
            # seulement à dire « terminée » (une fois) ou à figer un message
            # plus vieux encore ; tout autre passage serait un appel
            # GetMySocial pour rien.
            if not garde.get("message"):
                return False
            passee = semaine_passee()[0].isoformat()
            ancienne = str(garde.get("semaine") or "")
            return ancienne < passee or (ancienne == passee and not garde.get("termine"))
        return True
    if garde.get("message") and garde.get("format") != _format_affiche(gid):
        return True                     # presentation changee : refaire tout de suite
    minutes = int(_profil(gid).get("minutes") or _config().get("minutes") or MINUTES_LIVE)
    return a_refaire(garde.get("vu"), minutes, maintenant)


def _minutes_podium(gid: Optional[str]) -> int:
    return int(_profil(gid).get("minutes") or _config().get("minutes") or MINUTES_LIVE)


def _minutes_bonus() -> int:
    return int(_config().get("minutes_bonus") or _config().get("minutes") or MINUTES_LIVE)


def _etiquette(nom: str):
    """L'etiquette d'appel GetMySocial (gms.api_tag), qui garde au podium sa
    reserve quand le budget du jour baisse (gms.PRIORITES).

    NE DOIT JAMAIS FAIRE TOMBER UN RELEVE : les suites de tests remplacent
    `gms` par un faux module sans api_tag, et une etiquette de comptabilite
    n'a pas a decider si le podium sort ou non. Sans elle, l'appel part quand
    meme -- il est seulement compte comme « autres ».
    """
    import contextlib
    try:
        import gms
        return gms.api_tag(nom)
    except Exception:                                        # noqa: BLE001
        return contextlib.nullcontext()


def _quota_dit() -> str:
    """« quota GetMySocial épuisée, reprise vers 07h28 », ou "" si ce n'est pas elle.

    Vingt-trois noms alignés ne disent pas POURQUOI ils manquent : le
    propriétaire a lu cette liste comme une panne du classement, alors que la
    quota JOURNALIÈRE du compte — commune aux quatre clés, elles appartiennent
    toutes au même compte — était simplement à zéro. La raison vaut mieux que
    la liste. Rend "" dès qu'on ne sait pas : on ne remplace jamais les noms
    par une explication qu'on n'a pas.
    """
    try:
        import gms
        e = gms.etat_quota() or {}
    except Exception:                                        # noqa: BLE001
        return ""
    if not int(e.get("pause_s") or 0):
        return ""
    h = str(e.get("reprise") or "").replace(":", "h")
    return ("quota GetMySocial épuisée pour aujourd'hui"
            + (f", reprise vers {h}" if h else "")
            + " — leurs chiffres reviennent seuls")


def _pause_gms() -> bool:
    """GetMySocial nous a dit de nous calmer : on saute ce tour.

    Sans ça, le rafraîchissement tapait dans un quota déjà épuisé et volait
    les appels du tableau de bord, qui sert de vraies pages à de vraies gens.
    """
    try:
        import gms
        return int(gms.pause_restante() or 0) > 0
    except Exception:
        return False


def a_poster(maintenant: Optional[dt.datetime] = None) -> bool:
    """Vrai un lundi, passé l'heure de publication."""
    n = maintenant or _maintenant()
    return n.weekday() == 0 and n.hour >= _heure_podium()


# ─── le bouton « 🔄 Mettre à jour » ──────────────────────────────────────
# Deux minutes entre deux clics sur un même serveur : un relevé, c'est un
# appel GetMySocial par VA, et le quota est partagé avec le tableau de bord.
# En mémoire : un redémarrage le remet à zéro, sans conséquence.
ATTENTE_MAJ_S = 120
_DERNIER_CLIC: Dict[str, float] = {}


def _noms_registre() -> Dict[int, str]:
    """{numéro : qui c'est} d'après le registre des trackings : le nom gardé
    pour chacun (« Tsiry », le nom Infloww ; « abdoul_9684 », le pseudo des
    liens « Twitter VA n @pseudo »). Ses trackings actifs d'abord ; un VA
    sans tracking actif garde le nom de ses anciens."""
    actifs: Dict[int, List[str]] = {}
    anciens: Dict[int, List[str]] = {}
    for _t, e in sorted(_lire_registre()["trackings"].items()):
        nom = str(e.get("cle") or e.get("nom") or "").strip()
        if not nom:
            continue
        noms = (actifs if e.get("actif") else anciens).setdefault(int(e["numero"]), [])
        if nom not in noms:
            noms.append(nom)
    return {n: " / ".join(actifs.get(n) or anciens.get(n) or [])
            for n in set(actifs) | set(anciens)}


def _ligne_affichee(libelle: str) -> "re.Pattern[str]":
    """Une ligne de classement telle qu'une page l'affiche : « 🥇 **VA 41** —
    **367** subs · 🌐 395 all-time », « 4. Threads 92 — 9 clics », et sur la
    quinzaine de Threads depuis le 21/10/2026 « 🥇 **Threads 92** — US : **54**
    · GBL : **71** », « 5. Threads VA 023 — US : 2 · GBL : 40 » (un VA de Va
    IG ; « Instagram VA n » puis « Threads 01 » l'ont précédé, le 21/10)."""
    return re.compile(rf"((?:{re.escape(libelle)} VA|{re.escape(libelle)}|Instagram VA) \d+)\*{{0,2}} — "
                      r"(?:US : )?\*{0,2}(\d+)\*{0,2}(?: (?:subs|clics)\b| · GBL)")


def _qui(va: str, noms: Dict[Any, str]) -> str:
    """La personne d'un libellé (« VA 41 », « Threads 23 »), « ? » sinon."""
    if any(isinstance(k, str) for k in noms):
        # au libellé entier : « Threads 23 » d'un VA de Threads et
        # « Threads VA 023 » d'un VA de Va IG ne sont jamais confondus
        # (quinzaine de Threads, _noms_libelles)
        return noms.get(va) or "?"
    m = re.search(r"\d+", va)
    return (noms.get(int(m.group())) if m else None) or "?"


def _bloc_pseudos(titre: str, lignes: List[Tuple[str, int]], sans: List[str], unite: str,
                  noms: Dict[Any, str]) -> str:
    """Un classement, la personne devant chaque « VA n ». Les VA à zéro sur
    une seule ligne : soixante VA, une ligne chacun, ne tenaient pas dans un
    message (tickets_discord._suite coupe à 1900)."""
    def qui(va: str) -> str:
        return _qui(va, noms)
    out = [titre]
    med = ["🥇", "🥈", "🥉"]
    zeros = []
    for i, (va, n) in enumerate(lignes):
        if not n:
            zeros.append(f"{va} {qui(va)}")
            continue
        rang = med[i] if i < 3 else f"{i + 1}."
        out.append(f"{rang} {va} · **{qui(va)}** · {n} {unite}")
    if zeros:
        out.append(f"\n**0 {unite}** : " + " · ".join(zeros))
    if sans:
        out.append("**Sans relevé** : " + " · ".join(f"{v} {qui(v)}" for v in sans))
    txt = "\n".join(out)
    return txt if len(txt) <= 1900 else txt[:1895] + "\n…"


def _noms_va(gid: str) -> Dict[int, str]:
    """{numéro : qui c'est} pour ce serveur. Threads (numéro dans le nom du
    lien, « numeros_liens ») : le pseudo de la fiche liens_va du VA, celui
    de « Threads VA 87 @drick_engel ». Twitter : le registre des trackings."""
    if not _profil(gid).get("numeros_liens"):
        return _noms_registre()
    import liens_va
    out: Dict[int, str] = {}
    for cle, f in sorted((liens_va._etat().get("liens") or {}).items()):
        if not cle.startswith(f"{gid}:") or not isinstance(f, dict):
            continue
        try:
            n = int(f.get("numero"))
        except (TypeError, ValueError):
            continue
        nom = str(f.get("pseudo") or "").strip()
        if nom and nom not in (out.get(n) or "").split(" / "):
            out[n] = f"{out[n]} / {nom}" if out.get(n) else nom
    return out


def _noms_libelles(gid: str) -> Dict[Any, str]:
    """Les noms de « 👀 Pseudos ». Threads, dont la quinzaine mêle les VA de
    Va IG (« quinzaine_va_ig ») : au libellé entier, « Threads 61 » →
    pseudo, « Threads VA 023 » → « pseudo (Amelia VA 44 · Va IG) ». Ailleurs :
    _noms_va, au numéro."""
    if str(gid) == AGENCY_IG_ID:
        # Agency : au libellé entier, ses VA et les trois lignes de Youl4b
        import subs_va
        return subs_va.noms_agency()
    if _source_subs(gid) == "abonnes":
        # Va IG : « Instagram VA n » → le pseudo et la model (numéro de
        # data/numeros_va_instagram.json). Un VA parti depuis reste nommé :
        # une quinzaine figée le montre encore. Sans ça, le registre de
        # Twitter (_noms_va) nommait au hasard d'un numéro commun.
        import subs_va
        table, marque = numeros_instagram(), str(_profil(gid).get("marque") or "Instagram")
        return {f"{marque} VA {table[k]}": f'{e["pseudo"] or "?"} ({e["nom"]})'
                for k, e in sorted(subs_va.entites_va_ig().items()) if k in table}
    noms = _noms_va(gid)
    pf = _profil(gid)
    if not pf.get("quinzaine_va_ig"):
        return noms
    lib = str(pf.get("libelle") or "VA")
    out: Dict[Any, str] = {f"{lib} {n}": p for n, p in noms.items()}
    ig = _entites_va_ig()
    table = numeros_instagram(set(ig))
    for k, e in ig.items():
        if k in table:
            out[_libelle_va_ig(table[k])] = f'{e["pseudo"] or "?"} ({e["nom"]} · Va IG)'
    if pf.get("quinzaine_jessye"):
        for n, nom in _noms_registre().items():
            out[_libelle_va_jessye(n)] = f"{nom or '?'} (VA {n} · Twitter)"
    return out


def _texte_pseudos_releve(gid: str, jour: Optional[dt.date] = None) -> str:
    """« 👀 Pseudos » sur Twitter et Threads, la quinzaine en cours : le
    classement que le salon affiche (son dernier relevé, gardé dans l'état :
    les mêmes chiffres, aucun appel MyPuls ni GetMySocial) avec, devant
    chaque numéro, la personne (_noms_va)."""
    j = jour or _aujourdhui()
    debut, fin = saison_en_cours(j)
    rec = (_etat().get("subs") or {}).get(str(gid)) or {}
    snap = rec.get("dernier") or {}
    if rec.get("saison") != debut.isoformat() or not snap.get("lignes"):
        return ("ℹ️ Quinzaine en cours : pas encore de classement, réessaie après "
                "le prochain relevé.")
    return _bloc_pseudos(
        f"👀 **Pseudos — quinzaine en cours, du {debut.strftime('%d/%m')} au "
        f"{fin.strftime('%d/%m')}** (visible par toi seul)",
        [(str(x["va"]), int(x.get("clics") or 0)) for x in snap["lignes"]],
        list(snap.get("illisibles") or []), _unite(gid), _noms_libelles(gid))


def _quinzaine_affichee(gid: str, saison: str) -> Tuple[List[Tuple[str, int]], List[str], str, str]:
    """(lignes [(« VA n », nombre)], sans relevé, unité, souci) d'une quinzaine
    passée, relues sur ses pages Discord : figée, l'état ne garde plus son
    classement, et ses pages sont ce que les VA ont lu. L'unité vient de
    l'en-tête (« Abonnés … » depuis le 19/10/2026, des clics avant)."""
    d = _etat()
    rec = (((d.get("subs_figes") or {}).get(gid) or {}).get(saison)
           or ((d.get("subs_a_figer") or {}).get(gid) or {}).get(saison) or {})
    ids = [str(x) for x in (rec.get("messages") or []) if x]
    if not ids:
        return [], [], "subs", "aucune page gardée pour cette quinzaine"
    salon = _salon_subs(gid)
    if not salon:
        return [], [], "subs", "salon du classement introuvable"
    textes, soucis = [], []
    for k, mid in enumerate(ids):
        code, m = _api("GET", f"/channels/{salon}/messages/{mid}")
        emb = (m.get("embeds") or [None])[0] if code == 200 and isinstance(m, dict) else None
        if not isinstance(emb, dict):
            soucis.append(f"page {k + 1} introuvable sur Discord (HTTP {code})"
                          if code == 404 else f"page {k + 1} illisible (HTTP {code})")
            continue
        textes.append(str(emb.get("description") or ""))
    txt = "\n".join(textes)
    lib = str(_profil(gid).get("libelle") or "VA")
    lignes = [(va, int(n)) for va, n in _ligne_affichee(lib).findall(txt)]
    sans: List[str] = []
    for ligne in txt.splitlines():
        if "Relevé indisponible" in ligne or "Sans relevé" in ligne:
            sans += [v for v in re.findall(rf"(?:{re.escape(lib)} VA|{re.escape(lib)}|Instagram VA) \d+",
                                           ligne)
                     if v not in sans]
    if textes and not lignes:
        soucis.append("aucune ligne de classement reconnue sur ses pages")
    return lignes, sans, ("subs" if "Abonnés **" in txt else "clics"), " ; ".join(soucis)


# Propriétaire, 04/11/2026 : la « Période précédente » (16→31/10) de Mes stats
# était « pas lisible » pour tout VA qui avait Seren, ses subs de cette
# quinzaine partis avec MyPuls ; il a choisi « période précédente figée » :
# le chiffre de la quinzaine figée, tel que ses pages Discord l'affichent
# (ce que les VA ont lu, et ce qui a été payé). Relu au plus une fois par
# heure (un appel Discord par page).
_FIGEES_LUES: Dict[Tuple[str, str], Tuple[float, Dict[str, int]]] = {}
FIGEES_S = 3600
FIGEES_RATEES_S = 600


def subs_fige_du_va(gid: Any, saison: str, numero: Any) -> Optional[int]:
    """Les subs du VA `numero` sur la quinzaine figée qui commence le
    `saison`, lus sur ses pages ; None si elle n'est pas figée, si ses pages
    ne parlent pas en abonnés, ou si le VA n'y est pas (page perdue, « sans
    relevé » : jamais un zéro)."""
    gid, saison = str(gid or ""), str(saison or "")
    if not str(numero or "").isdigit():
        return None
    rec = (((_etat().get("subs_figes") or {}).get(gid) or {}).get(saison))
    if not isinstance(rec, dict) or not rec.get("messages"):
        return None
    t = time.time()
    deja = _FIGEES_LUES.get((gid, saison))
    if not deja or not 0 <= t - deja[0] < (FIGEES_S if deja[1] else FIGEES_RATEES_S):
        try:
            lignes, sans, unite, souci = _quinzaine_affichee(gid, saison)
        except Exception as e:                               # noqa: BLE001
            lignes, sans, unite, souci = [], [], "", f"{type(e).__name__}: {e}"
        table = {va: int(n) for va, n in lignes if va not in sans} if unite == "subs" else {}
        if souci:
            print(f"[podium] quinzaine figée {saison} de {gid} relue pour Mes stats : {souci}", flush=True)
        deja = (t, table)
        _FIGEES_LUES[(gid, saison)] = deja
    lib = str(_profil(gid).get("libelle") or "VA")
    return deja[1].get(f"VA {int(numero)}" if lib == "VA" else f"{lib} {int(numero)}")


def _texte_pseudos_avant(gid: str, jour: Optional[dt.date] = None) -> str:
    """La quinzaine d'avant, telle que ses pages l'affichent, pseudos compris.
    Propriétaire, 19/10/2026 : « pour cette période et même celle d'avant »."""
    debut, _fin = saison_en_cours(jour or _aujourdhui())
    p_deb, p_fin = saison_en_cours(debut - dt.timedelta(days=1))
    lignes, sans, unite, souci = _quinzaine_affichee(gid, p_deb.isoformat())
    if not lignes:
        return f"ℹ️ Quinzaine d'avant : {souci or 'rien à montrer'}."
    txt = _bloc_pseudos(
        f"👀 **Quinzaine d'avant, du {p_deb.strftime('%d/%m')} au {p_fin.strftime('%d/%m')}** "
        f"— telle qu'affichée" + (" (en clics)" if unite == "clics" else ""),
        lignes, sans, unite, _noms_au(gid, p_fin, saison=p_deb.isoformat())[0])
    return txt if not souci else (txt + f"\n⚠️ _{souci}_")[:1900]


def textes_pseudos(gid: str, jour: Optional[dt.date] = None) -> List[str]:
    """Les messages privés de « 👀 Pseudos » : la quinzaine en cours, et sur
    Twitter et Threads la quinzaine d'avant en second message."""
    out = [texte_pseudos(gid, jour)]
    if _source_subs(gid) != "abonnes":
        out.append(_texte_pseudos_avant(gid, jour))
    return out


def _prive_en_plus(jeton: str, texte: str, p: Dict[str, Any]) -> None:
    """Un message privé de plus sous la même interaction (le premier complète
    la réponse différée : tickets_discord._suite)."""
    import tickets_discord as tk
    from verif_discord import app_de_reponse
    tk._api("POST", f"/webhooks/{app_de_reponse(p)}/{jeton}",
            json={"content": texte[:1900], "flags": 64, "allowed_mentions": {"parse": []}})


def texte_pseudos(gid: str, jour: Optional[dt.date] = None) -> str:
    """Le classement de la quinzaine, pseudos compris — pour le staff, en privé.
    Propriétaire, 15/10/2026 : « eux ils voient pas les pseudos, même moi si »
    (un texte grisé, un spoiler, se dévoile pour TOUT le monde dans Discord).
    Twitter et Threads : _texte_pseudos_releve. Va IG (abonnés OF + MYM) :
    son classement relu ici, subs_va."""
    if _source_subs(gid) != "abonnes":
        return _texte_pseudos_releve(gid, jour)
    import subs_va
    j = jour or _aujourdhui()
    debut, fin = saison_en_cours(j)
    lignes = subs_va.pseudos_va_ig(debut, min(j, fin))
    unite = _unite(gid)
    out = [f"👀 **Pseudos** — quinzaine du {debut.strftime('%d/%m')} au {fin.strftime('%d/%m')} "
           f"(visible par toi seul)"]
    med = ["🥇", "🥈", "🥉"]
    for i, x in enumerate(lignes):
        rang = med[i] if i < 3 and x["subs"] is not None else f"{i + 1}."
        val = f'{x["subs"]} {unite}' if x["subs"] is not None else "pas lisible"
        out.append(f'{rang} Instagram VA {x["instagram"] or "?"} — **{x["pseudo"] or "?"}** '
                   f'({x["nom"]}) — {val}')
    txt = "\n".join(out)
    return txt if len(txt) <= 1990 else txt[:1985] + "\n…"


def _voir_pseudos(p: Dict[str, Any]) -> Dict[str, Any]:
    """« 👀 Pseudos » : BOSS seulement (_refus_pseudos), réponse privée et
    différée (MyPuls)."""
    gid = str(p.get("guild_id") or "")
    refus = _refus_pseudos(p)
    if refus:
        return _ephemere(refus)
    if not (SERVEURS.get(gid) or {}).get("bouton_pseudos"):
        return _ephemere("ℹ️ Pas de pseudos à montrer sur ce serveur.")
    import tickets_discord as tk
    jeton = str(p.get("token") or "")

    def travail():
        try:
            import verif_discord as vd
            # les pages de la quinzaine d'avant se relisent avec le bot du serveur
            with vd.sur_serveur(gid):
                txts = textes_pseudos(gid)
        except Exception as e:                               # noqa: BLE001
            print(f"[podium] pseudos {gid} : {type(e).__name__}: {e}", flush=True)
            txts = ["⚠️ Classement illisible pour le moment, réessaie dans un instant."]
        tk._suite(jeton, txts[0], p)
        for t in txts[1:]:
            try:
                _prive_en_plus(jeton, t, p)
            except Exception as e:                           # noqa: BLE001
                print(f"[podium] pseudos {gid}, second message : {type(e).__name__}: {e}",
                      flush=True)
    _en_fond(travail)
    return tk._differer()


def _voir_pseudos_message(p: Dict[str, Any]) -> Dict[str, Any]:
    """« 👀 Pseudos » sous un bonus du jour, un podium de la semaine ou une
    page de quinzaine finie : staff seulement, en privé. Les VA du message
    cliqué (ses lignes, ses « sans relevé »), la personne devant chaque
    numéro — tout de suite. BOSS seulement (_refus_pseudos)."""
    gid = str(p.get("guild_id") or "")
    refus = _refus_pseudos(p)
    if refus:
        return _ephemere(refus)
    emb = ((p.get("message") or {}).get("embeds") or [None])[0]
    if not isinstance(emb, dict):
        return _ephemere("ℹ️ Rien à montrer sur ce message.")
    # les places payées seulement (propriétaire, 25/10/2026) : une place sous
    # le minimum du bonus (« pas de prime ») n'est à vérifier pour personne
    txt = "\n".join(l for l in str(emb.get("description") or "").splitlines()
                    if "pas de prime" not in l)
    lib = str(_profil(gid).get("libelle") or "VA")
    lignes = [(va, int(n)) for va, n in _ligne_affichee(lib).findall(txt)]
    sans: List[str] = []
    for ligne in txt.splitlines():
        if "Sans relevé" in ligne or "Relevé indisponible" in ligne:
            sans += [v for v in re.findall(rf"(?:{re.escape(lib)} VA|{re.escape(lib)}|Instagram VA) \d+",
                                           ligne) if v not in sans]
    # le bonus du jour et le podium court ne disent plus leurs « sans relevé »
    # (25/10/2026) : l'état les garde pour le staff
    mid = str((p.get("message") or {}).get("id") or "")
    if mid:
        d = _etat()
        for rec, cle in (((d.get("bonus") or {}).get(gid), "sans_releve"),
                         ((d.get("vivants") or {}).get(gid), None)):
            if isinstance(rec, dict) and str(rec.get("message") or "") == mid:
                vus = rec.get(cle) if cle else (rec.get("dernier") or {}).get("illisibles")
                sans += [str(v) for v in vus or [] if str(v) not in sans]
    if not lignes and not sans:
        return _ephemere("ℹ️ Personne au classement sur ce message.")
    titre = f"👀 **Pseudos — {str(emb.get('title') or 'classement').strip()}** (visible par toi seul)"
    # une page de quinzaine dit sa période : les noms de CETTE période (gardés
    # au gel, sinon relus sans le sens neuf de VA 41), pas ceux d'aujourd'hui
    per = re.search(r"Période \*\*\d\d/\d\d → (\d\d)/(\d\d)/(\d{4})\*\*", txt)
    fin = dt.date(int(per.group(3)), int(per.group(2)), int(per.group(1))) if per else None
    noms, gardes = (_noms_au(gid, fin, mid=mid) if fin and fin < _aujourdhui()
                    else (_noms_libelles(gid), True))
    texte = _bloc_pseudos(titre, lignes, sans, "subs" if " subs" in txt else _unite(gid), noms)
    if not gardes:
        note = ("\nℹ️ _Noms relus aujourd'hui : cette période a été figée avant qu'ils "
                "soient gardés. Aucun numéro n'a changé de personne depuis."
                + (" « ? » : aucun nom retrouvé pour ce numéro, rien n'est deviné._"
                   if any(_qui(va, noms) == "?" for va, _n in lignes) or
                   any(_qui(va, noms) == "?" for va in sans) else "_"))
        # la note ne doit pas être coupée par les 2000 caractères de Discord
        # (la quinzaine de Va IG, 39 VA avec leur model, les atteint)
        if len(texte) + len(note) > 2000:
            texte = texte[:2000 - len(note) - 2] + "\n…"
        texte += note
    return _ephemere(texte)


def _ephemere(texte: str) -> Dict[str, Any]:
    return {"type": 4, "data": {"content": texte[:2000], "flags": 64,
                                "allowed_mentions": {"parse": []}}}


def _en_fond(f) -> None:
    # le fil de verif_discord, comme /annonce : les tests le remplacent par un
    # appel direct. Le serveur du clic, lui, est reposé par _maj_en_fond.
    from verif_discord import _EN_FOND
    _EN_FOND(f)


def _staff(p: Dict[str, Any]) -> bool:
    """La même règle que /annonce (annonces_discord._manager) : administrateur,
    gestion des rôles, ou rôle manager du serveur."""
    import verif_discord as vd
    cfg = vd.serveur(str(p.get("guild_id") or ""))
    membre = p.get("member") or {}
    try:
        if cfg is not None:
            return vd._est_manager(membre, cfg)
        return bool(vd._permissions(membre) & 0x8)
    except Exception:
        return False


#: « 👀 Pseudos » : le rôle BOSS seulement (propriétaire, 04/11/2026 : « il faut
#: qu'il y ait uniquement les personnes avec le rôle boss qui ont le droit de
#: voir les pseudos »). Avant : tout le staff (_staff), managers et helpers
#: compris. Le rôle est reconnu à son nom exact sur chaque serveur (les quatre
#: serveurs à 👀 ont un « BOSS », vérifié le 04/11) ; ni l'administrateur ni
#: le propriétaire du serveur sans ce rôle. 🔄 Mettre à jour garde _staff.
ROLE_PSEUDOS = "BOSS"
ROLES_BOSS_S = 600
_ROLES_BOSS: Dict[str, Tuple[float, set]] = {}
TEXTE_PSEUDOS_REFUS = "🔒 Réservé aux BOSS."
TEXTE_PSEUDOS_ILLISIBLE = "⚠️ Rôles illisibles pour le moment, réessaie dans un instant."


def _roles_boss(gid: str) -> Optional[set]:
    """Les ids des rôles « BOSS » de ce serveur, gardés 10 min (le clic n'a que
    3 s) ; la dernière lecture si Discord ne répond pas ; None sans aucune."""
    gid = str(gid)
    c = _ROLES_BOSS.get(gid)
    if c and time.time() - c[0] < ROLES_BOSS_S:
        return c[1]
    try:
        import verif_discord as vd
        code, rep = vd.api("GET", f"/guilds/{gid}/roles", gid=gid)
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] rôles de {gid} illisibles : {type(e).__name__}: {e}", flush=True)
        return c[1] if c else None
    if code != 200 or not isinstance(rep, list):
        print(f"[podium] rôles de {gid} illisibles (HTTP {code})", flush=True)
        return c[1] if c else None
    ids = {str(r.get("id")) for r in rep
           if isinstance(r, dict) and str(r.get("name") or "").strip().upper() == ROLE_PSEUDOS}
    _ROLES_BOSS[gid] = (time.time(), ids)
    return ids


def _refus_pseudos(p: Dict[str, Any]) -> str:
    """"" si le cliqueur a le rôle BOSS de ce serveur, sinon le refus à dire
    (en privé). Rôles illisibles : refusé, jamais ouvert par défaut."""
    gid = str((p or {}).get("guild_id") or "")
    roles = {str(r) for r in (((p or {}).get("member") or {}).get("roles") or [])}
    boss = _roles_boss(gid) if gid else None
    if boss is None:
        return TEXTE_PSEUDOS_ILLISIBLE
    return "" if boss & roles else TEXTE_PSEUDOS_REFUS


def _maj_en_fond(gid: str, suivi: Optional[Dict[str, bool]] = None) -> None:
    """Le travail d'un clic, après la réponse à Discord : la semaine, puis la
    quinzaine, hors rythme. Leurs règles de gel décident encore de tout (le
    lundi avant le podium, la semaine neuve attend, clic ou pas). Le verrou,
    pris par traiter, est rendu ici quoi qu'il arrive."""
    if suivi is not None:
        suivi["parti"] = True          # désormais, c'est ici que le verrou se rend
    jeton = _TIENT.set(True)
    try:
        import verif_discord as vd
        with vd.sur_serveur(gid):
            for nom, f in (("message de la semaine", lambda: rafraichir(gid)),
                           ("classement de la quinzaine", lambda: rafraichir_subs(gid, forcer=True))):
                try:
                    f()
                except Exception as e:
                    # la quinzaine passe quand même si la semaine a échoué
                    print(f"[podium] {gid} bouton 🔄 : {nom} : {type(e).__name__}: {e}", flush=True)
        print(f"[podium] {gid} : mise à jour à la main (bouton 🔄) terminée", flush=True)
    except Exception as e:
        print(f"[podium] {gid} bouton 🔄 : {type(e).__name__}: {e}", flush=True)
    finally:
        _TIENT.reset(jeton)
        _VERROU.release()


def traiter(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Le clic sur « 🔄 Mettre à jour ». None si ce n'est pas ce bouton :
    l'appelant (web_upload, /discord/interactions) passe au module suivant.

    Toujours une réponse éphémère, tout de suite (3 s au plus pour Discord) ;
    le relevé, lui, prend une minute et part en fond."""
    p = p or {}
    if p.get("type") == 3 and str((p.get("data") or {}).get("custom_id") or "") == BOUTON_PSEUDOS:
        return _voir_pseudos(p)
    if p.get("type") == 3 and str((p.get("data") or {}).get("custom_id") or "") == BOUTON_PSEUDOS_MSG:
        return _voir_pseudos_message(p)
    if p.get("type") != 3 or str((p.get("data") or {}).get("custom_id") or "") != BOUTON_MAJ:
        return None
    gid = str(p.get("guild_id") or "")
    if not _staff(p):
        return _ephemere("🔒 Réservé au staff.")
    if not (SERVEURS.get(gid) or {}).get("bouton_maj"):
        # un bouton resté d'avant sur un serveur qui n'en veut plus : rien à
        # lancer, et rien de faux à promettre
        return _ephemere("ℹ️ Ce classement se met à jour tout seul, plusieurs fois par jour.")
    if not _VERROU.acquire(blocking=False):
        return _ephemere("⏳ Mise à jour déjà en cours.")
    suivi = {"parti": False}
    try:
        t = time.time()
        dernier = _DERNIER_CLIC.get(gid)
        if dernier is not None and 0 <= t - dernier < ATTENTE_MAJ_S:
            return _ephemere("⏳ Déjà mis à jour il y a moins de 2 minutes.")
        if _pause_gms():
            return _ephemere("⏸️ GetMySocial est en pause : le podium et le classement se "
                             "mettront à jour au prochain passage.")
        uid = str(((p.get("member") or {}).get("user") or {}).get("id") or "")
        print(f"[podium] {gid} : bouton 🔄 par {uid or '?'}, mise à jour lancée", flush=True)
        _DERNIER_CLIC[gid] = t
        try:
            _en_fond(lambda: _maj_en_fond(gid, suivi))
        except Exception as e:
            print(f"[podium] {gid} bouton 🔄 : lancement impossible : {type(e).__name__}: {e}",
                  flush=True)
            if not suivi["parti"]:
                _DERNIER_CLIC.pop(gid, None)
                return _ephemere("❌ Mise à jour impossible pour le moment : réessaie dans un instant.")
        else:
            # le fil est lancé : c'est LUI qui rendra le verrou, même s'il n'a
            # pas encore commencé. Le rendre ici aussi laisserait la boucle
            # entrer pendant le travail du clic, et poster en double.
            suivi["parti"] = True
        return _ephemere("🔄 Mise à jour lancée : le podium et le classement changent dans une minute.")
    finally:
        # aucun travail lancé (refus, ou fil qui n'a pas pu partir) : personne
        # d'autre ne rendrait le verrou, et le podium resterait bloqué pour de bon
        if not suivi["parti"]:
            _VERROU.release()


# ─── VA 41 : les comptes internes, une seule ligne ───────────────────────
# Propriétaire, 25/10/2026, devant le bonus de Twitter du 24/10 : « mets tous
# les mecs de JESSY LE RETOUR pour le VA 41, il prend tout », « tu prends un
# VA pour Twitter, idem pour Threads, c'est lui qui est le VA 41 », puis
# « tous les comptes internes » ; « les subs pour Twitter et pour Instagram,
# et pour Threads les clics ». Un compte interne : un numéro du registre des
# trackings qui n'est pas un VA Discord — aucun de ses trackings dans une
# fiche liens_va (Twitter, Threads, Agency), aucun de ses liens en « Twitter
# VA n @pseudo ». Au 25/10 : 59 numéros (Eddy c35, le VA 41 d'origine,
# « VA 3 - Roucham ( normal / spam ) », « (Carter) », Jerry, Tiger, Robot…),
# 25 VA Discord. Pas une liste de prénoms : un compte interne neuf rejoint
# VA 41 tout seul, un VA qui crée son lien en sort.
#  - Twitter : ces lignes réunies en « VA 41 » (bonus, semaine, quinzaine ;
#    plus au bonus du jour depuis le 12/11/2026, INTERNES_HORS_BONUS, ni à
#    la semaine et à la quinzaine qui commencent le 16/11/2026 ou après,
#    INTERNES_HORS_DEPUIS) ;
#  - Agency : les abonnés des mêmes trackings, au bonus et à la semaine (sa
#    quinzaine les compte déjà, dans les trois lignes YouLab : les y ajouter
#    serait les compter deux fois) ;
#  - Threads : leurs clics (US + UK à la semaine, US · GBL au bonus), et à la
#    quinzaine, à la place des « Threads VA 1nn » qui en viennent.
# Sur Agency et Threads, un autre numéro, au format du serveur (propriétaire :
# « pour Instagram aussi tu mets un autre numéro de VA, et pour Threads
# aussi ») : « Instagram VA 141 », « Threads 142 », réservés (NUMEROS_RESERVES).
# VA 41 prend sa place au classement, mais personne ne se paie à son nom
# (« interne » : suivi_va.annoncer_primes le saute). « 👀 Pseudos » :
# « comptes internes (N comptes) » et leurs noms, au staff, en privé.
VA_INTERNE = 41
VA_INTERNE_AGENCY = 141
VA_INTERNE_THREADS = 142
assert {VA_INTERNE_AGENCY, VA_INTERNE_THREADS} <= NUMEROS_RESERVES
#: POUR REVENIR AUX COMPTES INTERNES CHACUN SUR SA LIGNE : False. Les suites
#: qui vérifient le calcul VA par VA (registre sans fiches liens_va : tout y
#: serait interne) le coupent aussi.
INTERNES_REUNIS = True
#: Les serveurs qui ont la ligne des comptes internes. Propriétaire, 10/11/2026 :
#: « remove dans les serveurs TRUST les trucs des autres serveurs », « les
#: Twitter y a que Twitter, les IG y a que IG, et Threads y a que Threads ».
#: Les comptes internes sont le registre de Twitter (liens JESSY LE RETOUR) :
#: VA 41 y reste. « Instagram VA 141 » (Agency : bonus et semaine) et
#: « Threads 142 » (Threads : bonus, semaine et quinzaine) n'ont plus de ligne.
#: Ils prenaient la 🥇 sans être payés (prime_semaine_due) : les VA de ces
#: deux serveurs touchaient la prime du rang d'en dessous. Les pages déjà
#: figées les gardent, et 👀 Pseudos les nomme encore (_noms_libelles).
#: POUR LES REMETTRE : {TWITTER_ID, AGENCY_IG_ID, THREADS_ID}.
#: Twitter retiré de l'ensemble : ses comptes internes n'ont plus AUCUNE
#: ligne, ni réunie (VA 41) ni chacun la sienne (_sans_internes) — ce n'est
#: pas INTERNES_REUNIS = False, qui les remet un par un (59 numéros le 25/10).
INTERNES_SUR = {TWITTER_ID}
#: Les serveurs dont le BONUS DU JOUR n'a plus les comptes internes, même
#: s'ils gardent leur ligne à la semaine et à la quinzaine (INTERNES_SUR).
#: Propriétaire, 12/11/2026, devant le bonus du 11/11 de TRUST TWITTER
#: (« 🥉 VA 41 — 60 subs → 2.00$ ») : « ici y a encore le va 41 tu peux le
#: remove stp », « je crois c des va pas de twitter ». VA 41 y prenait une
#: place que personne ne touche : ce jour-là, VA 95 (43 subs, au-dessus du
#: minimum) est resté 4e, sans la 🥉 à 2 $. Les VA remontent d'un rang.
#: POUR REVENIR (VA 41 au bonus de Twitter) : set().
INTERNES_HORS_BONUS = {TWITTER_ID}
#: … à partir du bonus de ce jour. Un bonus d'avant, déjà posté, garde sa
#: ligne VA 41 : jusqu'à midi, _bonus_veille réédite celui de la veille, et
#: un message posté ne se réécrit qu'avec l'accord du propriétaire (règle du
#: 25/10/2026). Reculer cette date réécrit donc la veille au passage suivant.
INTERNES_HORS_BONUS_DEPUIS = dt.date(2026, 11, 12)
#: … et la semaine et la quinzaine : {serveur: le premier jour des périodes
#: sans comptes internes}. Propriétaire, 12/11/2026, à qui la question était
#: posée chiffres en main (semaine du 09/11 : VA 41 1er à 310 subs, VA 96
#: 2e à 5 $ au lieu de 10 $) : « change rien que les nouveau stp », et pour
#: le bonus du 11/11 déjà posté : « Non, le laisser ». Une période qui
#: COMMENCE ce jour-là ou après n'a plus les comptes internes (semaine et
#: quinzaine du 16/11, les premières neuves) ; celles en cours ce 12/11
#: (semaine du 09/11, quinzaine du 01/11) gardent VA 41 jusqu'à leur gel, et
#: une période d'avant relue plus tard (« Période précédente ») aussi.
#: POUR REVENIR (VA 41 sur les périodes neuves de Twitter) : {}.
INTERNES_HORS_DEPUIS: Dict[str, dt.date] = {TWITTER_ID: dt.date(2026, 11, 16)}


def _periode_sans_internes(gid: Optional[str], debut: dt.date) -> bool:
    """La période qui commence le `debut` est-elle de celles où ce serveur
    n'a plus ses comptes internes (INTERNES_HORS_DEPUIS) ?"""
    depuis = INTERNES_HORS_DEPUIS.get(str(gid or ""))
    return depuis is not None and debut >= depuis


def _internes_sur(gid: Optional[str]) -> bool:
    """Les comptes internes ont-ils leur place sur ce serveur (INTERNES_SUR) ?
    Sans regroupement (INTERNES_REUNIS False), il n'y a pas de comptes
    internes : chacun est un VA comme les autres, comme avant le 25/10/2026."""
    return not INTERNES_REUNIS or str(gid or "") in INTERNES_SUR


def _hors_bonus(gid: Optional[str], jour: dt.date) -> bool:
    """Ce relevé est-il un bonus du jour d'où les comptes internes sont sortis
    (INTERNES_HORS_BONUS) ? Le bonus se relève sous _BONUS_EN_COURS
    (rafraichir_bonus, le bonus de la veille compris)."""
    return (bool(_BONUS_EN_COURS.get()) and str(gid or "") in INTERNES_HORS_BONUS
            and jour >= INTERNES_HORS_BONUS_DEPUIS)


_LIEN_VA_DISCORD = re.compile(r"^\s*(?:Twitter|Threads|Instagram) VA \d+ @", re.IGNORECASE)
#: le relevé de Twitter réuni, gardé un quart d'heure : Agency reprend sa
#: ligne VA 41 sans relire MyPuls ni les listes GetMySocial
TW_INTERNES_S = 900
#: GetMySocial refuse plus de 20 liens par appel (get_top_countries, 400) :
#: les 58 liens internes de Threads, le 25/10, sont relevés par lots
LOT_GMS = 20
_TW_INTERNES: Dict[Tuple[str, str, bool], Tuple[float, Dict[str, Any]]] = {}
_INTERNES_DITS: set = set()
_EN_QUINZAINE_THREADS: "contextvars.ContextVar[bool]" = contextvars.ContextVar(
    "podium_quinzaine_threads", default=False)
#: Agency relit Twitter pour SA ligne interne (_avec_internes_agency) : il lui
#: faut le relevé réuni, même là où Twitter n'affiche plus VA 41
_LIGNE_INTERNE_VOULUE: "contextvars.ContextVar[bool]" = contextvars.ContextVar(
    "podium_ligne_interne_voulue", default=False)


def numeros_internes(reg: Optional[Dict[str, Any]] = None) -> set:
    """Les numéros du registre des trackings qui ne sont pas des VA Discord."""
    reg = reg if reg is not None else _lire_registre()
    import liens_va as lv
    leurs, discord = set(), set()
    for cle, f in (lv._etat().get("liens") or {}).items():
        if not isinstance(f, dict):
            continue
        for url in (f.get("tracking"), (f.get("variante") or {}).get("tracking")):
            if tracking_de(url):
                leurs.add(tracking_de(url))
        if str(cle).startswith(f"{TWITTER_ID}:") and str(f.get("numero") or "").isdigit():
            discord.add(int(f["numero"]))
    tous = set()
    for t, e in (reg.get("trackings") or {}).items():
        if not isinstance(e, dict) or not str(e.get("numero") or "").isdigit():
            continue
        n = int(e["numero"])
        tous.add(n)
        if t in leurs or any(_LIEN_VA_DISCORD.match(str(x)) for x in e.get("liens") or []):
            discord.add(n)
    return tous - discord


def numero_interne(gid: Optional[str]) -> int:
    g = str(gid or "")
    return {THREADS_ID: VA_INTERNE_THREADS, AGENCY_IG_ID: VA_INTERNE_AGENCY}.get(g, VA_INTERNE)


def libelle_interne(gid: Optional[str]) -> str:
    g = str(gid or "")
    if g == THREADS_ID:
        return f'{_profil(g).get("libelle") or "Threads"} {VA_INTERNE_THREADS}'
    if g == AGENCY_IG_ID:
        import subs_va
        return subs_va.libelle_agency(VA_INTERNE_AGENCY)
    return f"VA {VA_INTERNE}"


def texte_internes() -> str:
    """Ce que « 👀 Pseudos » dit de VA 41 : les comptes réunis, par leur nom au
    registre (ceux qui ont un tracking en service)."""
    reg = _lire_registre()
    actifs = {int(e["numero"]) for e in (reg.get("trackings") or {}).values()
              if isinstance(e, dict) and e.get("actif") and str(e.get("numero") or "").isdigit()}
    actifs |= set(_internes_en_attente(reg).values())     # comptés eux aussi
    noms = _noms_registre()
    qui = [noms.get(n) or f"VA {n}" for n in sorted(numeros_internes(reg) & actifs)]
    return f"comptes internes ({len(qui)} comptes) : " + ", ".join(qui)


def _dire_internes(gid: str, n: int, sans: List[str]) -> None:
    dit = f"{gid}|{n}|{','.join(sorted(sans))}"
    if dit in _INTERNES_DITS:
        return
    _INTERNES_DITS.add(dit)
    print(f"[podium] {gid} : {n} compte(s) interne(s) réuni(s) en {libelle_interne(gid)}"
          + (f", sans relevé (pas comptés) : {', '.join(sorted(sans))}" if sans else ""),
          flush=True)


def _reunir(cl: Dict[str, Any], gid: str, libs: Dict[str, int], tri) -> Dict[str, Any]:
    """Les lignes de `libs` (libellé → numéro du registre) réunies en une
    seule, libelle_interne(gid), à sa place (`tri` : la clé de tri de ce
    classement, les autres lignes gardent leur ordre). Un compte interne sans
    relevé n'est pas compté, et c'est dit ; tous sans relevé : VA 41 aussi."""
    if not isinstance(cl, dict):
        return cl
    lignes = list(cl.get("lignes") or [])
    dedans = [x for x in lignes if str(x.get("va")) in libs]
    sans = [str(v) for v in cl.get("illisibles") or [] if str(v) in libs]
    if not dedans and not sans:
        return cl
    cible = libelle_interne(gid)
    reste = [x for x in lignes if str(x.get("va")) not in libs]
    illis = [v for v in cl.get("illisibles") or [] if str(v) not in libs]
    if dedans:
        f: Dict[str, Any] = {"va": cible, "numero": numero_interne(gid),
                             "clics": sum(int(x.get("clics") or 0) for x in dedans),
                             "liens": sum(int(x.get("liens") or 0) for x in dedans),
                             "spam": False, "model": "", "interne": True,
                             "comptes": len(dedans) + len(sans),
                             # « partiel » : Infloww muet, sa part Jessye manque (_avec_jessye)
                             "sans_releve": sorted(sans + [str(x["va"]) for x in dedans
                                                           if x.get("partiel")])}
        for k in ("clics_subs", "gbl"):
            if any(k in x for x in dedans):
                f[k] = sum(int(x.get(k) or 0) for x in dedans)
        if any("at_clics" in x for x in dedans):
            # un all-time manquant : rien plutôt qu'un total trop petit
            f["at_clics"] = (None if any(x.get("at_clics") is None for x in dedans)
                             else sum(int(x["at_clics"]) for x in dedans))
        if any(x.get("ids") for x in dedans):
            f["ids"] = sorted({str(i) for x in dedans for i in x.get("ids") or []})
        reste.append(f)
        reste.sort(key=tri)
    elif cible not in illis:
        illis.append(cible)
    _dire_internes(gid, len(dedans), sans)
    return dict(cl, lignes=reste, illisibles=sorted(illis))


def _sans_internes(cl: Dict[str, Any], gid: str, libs: Dict[str, int],
                   quoi: str) -> Dict[str, Any]:
    """Le classement sans les lignes de `libs` (les comptes internes) : ni
    réunies, ni chacune à sa place, ni « sans relevé » à leur nom — le staff
    lirait « VA 27 » sous 👀 sans savoir que ce n'est pas un VA. Les autres
    lignes gardent leur ordre et remontent d'autant. Jamais écartés en
    silence : comptés et dits au journal, une fois par total."""
    if not isinstance(cl, dict):
        return cl
    lignes = [x for x in cl.get("lignes") or [] if str(x.get("va")) not in libs]
    illis = [v for v in cl.get("illisibles") or [] if str(v) not in libs]
    n = len(cl.get("lignes") or []) - len(lignes)
    m = len(cl.get("illisibles") or []) - len(illis)
    if not n and not m:
        return cl
    dit = f"hors|{gid}|{quoi}|{n}|{m}"
    if dit not in _INTERNES_DITS:
        _INTERNES_DITS.add(dit)
        print(f"[podium] {gid} : {n + m} compte(s) interne(s) hors {quoi} "
              f"({n} avec relevé, {m} sans) : ni {libelle_interne(gid)}, ni chacun sa ligne",
              flush=True)
    return dict(cl, lignes=lignes, illisibles=illis)


def _tri_tracking(x: Dict[str, Any]):
    return (-int(x.get("clics") or 0), str(x.get("model") or ""), int(x.get("numero") or 0))


def _avec_internes_agency(cl: Dict[str, Any], debut: dt.date, fin: dt.date,
                          etiquette: str) -> Dict[str, Any]:
    """Agency, bonus et semaine : « Instagram VA 141 », les abonnés des comptes
    internes, tels que Twitter vient de les compter."""
    import subs_va
    k = (debut.isoformat(), fin.isoformat(), bool(_BONUS_EN_COURS.get()))
    deja = _TW_INTERNES.get(k)
    if deja and 0 <= time.time() - deja[0] < TW_INTERNES_S:
        tw = deja[1]
    else:
        jeton = _LIGNE_INTERNE_VOULUE.set(True)
        try:
            tw = classement(debut, fin, gid=TWITTER_ID, mesure="tracking_abonnes",
                            etiquette=etiquette)
        finally:
            _LIGNE_INTERNE_VOULUE.reset(jeton)
    lib = libelle_interne(AGENCY_IG_ID)
    x = next((x for x in tw.get("lignes") or [] if x.get("interne")), None)
    lignes = [y for y in cl.get("lignes") or [] if str(y.get("va")) != lib]
    illis = [v for v in cl.get("illisibles") or [] if str(v) != lib]
    if x is not None:
        lignes.append({"va": lib, "numero": VA_INTERNE_AGENCY, "clics": int(x["clics"]),
                       "liens": int(x.get("liens") or 0), "spam": False, "model": "",
                       "interne": True, "comptes": x.get("comptes"),
                       "sans_releve": list(x.get("sans_releve") or [])})
        lignes.sort(key=lambda y: (-int(y.get("clics") or 0), str(y.get("va"))))
    elif tw.get("erreur") or f"VA {VA_INTERNE}" in (tw.get("illisibles") or []):
        illis.append(lib)
    return dict(cl, lignes=lignes, illisibles=sorted(illis),
                entites=int(cl.get("entites") or 0) + (x is not None))


def _avec_internes_threads(cl: Dict[str, Any], debut: dt.date, fin: dt.date,
                           etiquette: str) -> Dict[str, Any]:
    """Threads, la semaine et le bonus : « Threads 142 », les clics uniques de
    tous les liens des comptes internes, par lots de LOT_GMS. Un lot sans
    réponse : la ligne entière sans relevé, jamais un total partiel."""
    pf = _profil(THREADS_ID)
    liens_j, frais_j = _liens_twitter(etiquette)
    internes = numeros_internes()
    ents = {n: ids for n, ids in _entites_jessye(liens_j).items() if n in internes}
    ids = sorted({str(i) for l in ents.values() for i in l})
    if not ids:
        return cl
    lib = libelle_interne(THREADS_ID)
    lignes = [y for y in cl.get("lignes") or [] if str(y.get("va")) != lib]
    illis = [v for v in cl.get("illisibles") or [] if str(v) != lib]
    directs = _directs(liens_j)
    total, pays = 0, {}
    for i in range(0, len(ids), LOT_GMS):
        try:
            t, p = _releve_liens(THREADS_ID, ids[i:i + LOT_GMS], debut.isoformat(),
                                 fin.isoformat(), "gms_bouton", etiquette, directs)
        except Exception:                                    # noqa: BLE001
            t, p = None, None
        if p is None:
            total, pays = None, None
            break
        total = None if t is None or total is None else total + int(t)
        for code, n in p.items():
            pays[code] = int(pays.get(code) or 0) + int(n or 0)
    if pays is None:
        illis.append(lib)
    else:
        lignes.append({"va": lib, "numero": VA_INTERNE_THREADS, "clics": _clics(pays, pf),
                       "clics_subs": sum(int(pays.get(p) or 0)
                                         for p in (pf.get("pays_subs") or pf["pays"])),
                       "gbl": int(total if total is not None
                                  else sum(int(v or 0) for v in pays.values())),
                       "liens": len(ids), "spam": False, "model": "", "interne": True,
                       "ids": ids, "comptes": len(ents),
                       "sans_releve": []})
        lignes.sort(key=_tri_tracking)
    _dire_internes(THREADS_ID, len(ents), [])
    return dict(cl, lignes=lignes, illisibles=sorted(illis),
                frais=bool(cl.get("frais", True)) and frais_j,
                entites=int(cl.get("entites") or 0) + 1)


_classement_sans_internes = classement


def classement(debut: dt.date, fin: dt.date, pause: float = 0.3,   # noqa: F811
               gid: Optional[str] = None, mesure: Optional[str] = None,
               etiquette: str = "podium") -> Dict[str, Any]:
    """Le classement du serveur, ses comptes internes en une ligne (VA 41) —
    ou sans eux, là où Twitter ne les montre plus (INTERNES_SUR,
    INTERNES_HORS_BONUS, INTERNES_HORS_DEPUIS)."""
    cl = _classement_sans_internes(debut, fin, pause=pause, gid=gid, mesure=mesure,
                                   etiquette=etiquette)
    g, src = str(gid or ""), _source(gid, mesure)
    if not INTERNES_REUNIS:
        return cl
    sortis = ""
    try:
        if g == TWITTER_ID and src in ("tracking", "tracking_abonnes"):
            if not _LIGNE_INTERNE_VOULUE.get():
                sortis = ("du classement" if g not in INTERNES_SUR
                          else f"des périodes du {INTERNES_HORS_DEPUIS[g]:%d/%m} et après"
                          if _periode_sans_internes(g, debut)
                          else "du bonus du jour" if _hors_bonus(g, debut) else "")
            libs = {f"VA {n}": n for n in numeros_internes()}
            if sortis:
                # avant _avec_jessye : leur part Jessye n'est pas lue chez
                # Infloww pour des lignes qui ne paraîtront pas
                return _sans_internes(cl, g, libs, sortis)
            if src == "tracking_abonnes":
                cl = _avec_jessye(cl, debut, fin)       # voir INTERNES_JESSYE
            out = _reunir(cl, g, libs, _tri_tracking)
            if src == "tracking_abonnes":
                _TW_INTERNES[(debut.isoformat(), fin.isoformat(), bool(_BONUS_EN_COURS.get()))] = (
                    time.time(), out)
            return out
        if (g == AGENCY_IG_ID and g in INTERNES_SUR and src == "agency_abonnes"
                and (cl.get("lignes") or cl.get("illisibles"))):
            return _avec_internes_agency(cl, debut, fin, etiquette)
        if (g == THREADS_ID and g in INTERNES_SUR and src == "gms_bouton"
                and not _EN_QUINZAINE_THREADS.get()
                and (cl.get("lignes") or cl.get("illisibles"))):
            return _avec_internes_threads(cl, debut, fin, etiquette)
    except Exception as e:                                   # noqa: BLE001
        if sortis:
            # on ne sait plus qui est interne : aucun relevé (le message reste
            # tel quel, repris au passage suivant) plutôt que des comptes
            # internes chacun sur sa ligne, à une place qui se réclame
            print(f"[podium] {g} : comptes internes illisibles ({type(e).__name__}: {e}), "
                  f"aucun relevé plutôt que de les laisser dans le classement", flush=True)
            return dict(cl, lignes=[], illisibles=[],
                        erreur=f"comptes internes illisibles ({type(e).__name__})")
        # le classement d'avant plutôt que rien : les comptes internes y
        # restent chacun sur sa ligne, et c'est dit
        print(f"[podium] {g} : comptes internes non réunis ({type(e).__name__}: {e})", flush=True)
    return cl


# Propriétaire, 25/10/2026, devant la quinzaine de Threads : « sur Threads je
# vois les mecs de Twitter, ils ne doivent pas être là ». Les VA Discord de
# Twitter (« Threads VA 1nn », leurs liens de JESSY LE RETOUR / EMY TWITTER)
# en sortent ; restent les VA de Threads, ceux de Va IG et la ligne des comptes
# internes (Threads 142) — ces deux-là sortis à leur tour le 10/11/2026
# (VA_IG_SUR_THREADS, INTERNES_SUR). Ils ne sont plus relevés du tout : autant
# d'appels GetMySocial en moins. POUR LES REMETTRE : True.
VA_TWITTER_SUR_THREADS = False

_entites_jessye_toutes = _entites_jessye


def _entites_jessye(liens: List[Dict[str, Any]]) -> Dict[int, List[str]]:   # noqa: F811
    ents = _entites_jessye_toutes(liens)
    avec_internes = _internes_sur(THREADS_ID)
    if _EN_QUINZAINE_THREADS.get() and not (VA_TWITTER_SUR_THREADS and avec_internes):
        # la quinzaine de Threads : les comptes internes s'il les a
        # (INTERNES_SUR), les VA Discord de Twitter s'il les a
        internes = numeros_internes()
        return {n: ids for n, ids in ents.items()
                if (avec_internes if n in internes else VA_TWITTER_SUR_THREADS)}
    return ents


_quinzaine_sans_internes = _quinzaine_us_gbl


def _quinzaine_us_gbl(debut: dt.date, fin: dt.date, gid: str,   # noqa: F811
                      etiquette: str) -> Dict[str, Any]:
    """La quinzaine de Threads, les « Threads VA 1nn » des comptes internes en
    une ligne (Threads 142). Les VA de Threads y sont relevés par
    classement() : pas de ligne interne de la semaine en plus."""
    jeton = _EN_QUINZAINE_THREADS.set(True)
    try:
        cl = _quinzaine_sans_internes(debut, fin, gid, etiquette)
    finally:
        _EN_QUINZAINE_THREADS.reset(jeton)
    if str(gid) != THREADS_ID:
        return cl
    if not VA_TWITTER_SUR_THREADS:
        # une ligne de Twitter qui resterait (relevé gardé d'avant) : pas affichée
        internes = ({_libelle_va_jessye(n) for n in numeros_internes()}
                    if _internes_sur(THREADS_ID) else set())
        cl = dict(cl, lignes=[x for x in cl.get("lignes") or []
                              if "jessye" not in x or str(x.get("va")) in internes],
                  illisibles=[v for v in cl.get("illisibles") or []
                              if not re.fullmatch(r"Threads VA 1\d{2,}", str(v)) or str(v) in internes])
    if not INTERNES_REUNIS or THREADS_ID not in INTERNES_SUR:
        return cl
    try:
        return _reunir(cl, str(gid), {_libelle_va_jessye(n): n for n in numeros_internes()},
                       lambda x: (-int(x.get("clics") or 0), -int(x.get("gbl") or 0), str(x["va"])))
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] {gid} : comptes internes non réunis ({type(e).__name__}: {e})", flush=True)
        return cl


_noms_libelles_sans_internes = _noms_libelles


def _noms_libelles(gid: str) -> Dict[Any, str]:   # noqa: F811
    noms = _noms_libelles_sans_internes(gid)
    g = str(gid or "")
    if g not in (TWITTER_ID, THREADS_ID, AGENCY_IG_ID) or not INTERNES_REUNIS:
        return noms
    try:
        out = dict(noms)
        # au libellé si ce serveur nomme au libellé (Threads, Agency), au
        # numéro sinon (Twitter, _bloc_pseudos)
        cle: Any = (libelle_interne(g) if any(isinstance(k, str) for k in out) or g != TWITTER_ID
                    else VA_INTERNE)
        out[cle] = texte_internes()
        return out
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] pseudos {g} : comptes internes : {type(e).__name__}: {e}", flush=True)
        return noms


#: Depuis le 25/10/2026 (ac387d8), « VA 41 » est la ligne des comptes
#: internes ; avant, c'était Eddy, le VA 41 d'origine. « Instagram VA 141 » et
#: « Threads 142 » n'existaient pas.
INTERNES_DEPUIS = dt.date(2026, 10, 25)


def _noms_au(gid: str, fin: Optional[dt.date], saison: str = "",
             mid: str = "") -> Tuple[Dict[Any, str], bool]:
    """(noms de « 👀 Pseudos », gardés) pour une période finie le `fin`.

    Propriétaire, 01/11/2026 : « je dois tout pouvoir check », le pseudo tel
    qu'il était sur la période. Gardés au gel (_noms_des_pages) : ceux-là,
    tels quels. Sinon relus aujourd'hui (gardés False) : un numéro n'a jamais
    changé de personne (relu le 01/11/2026 : aucun numéro de liens_va ni de
    liens_va_fr partagé par deux comptes, aucun numéro de podium_numeros
    changé depuis le 06/10), sauf VA 41 (INTERNES_DEPUIS). Twitter : un numéro
    sans tracking au registre (VA parti avant lui) prend ses noms de
    podium_numeros.json, qui le lui a donné pour toujours."""
    d = _etat()
    for cle in ("subs_figes", "subs_a_figer"):
        for s, rec in sorted(((d.get(cle) or {}).get(str(gid)) or {}).items()):
            if not isinstance(rec, dict) or not rec.get("noms"):
                continue
            if s == saison or (mid and mid in [str(x) for x in rec.get("messages") or []]):
                return dict(rec["noms"]), True
    if fin is not None and fin < INTERNES_DEPUIS:
        noms = dict(_noms_libelles_sans_internes(gid))
    else:
        noms = dict(_noms_libelles(gid))
    if str(gid) == TWITTER_ID and not any(isinstance(k, str) for k in noms):
        anciens: Dict[int, List[str]] = {}
        for c, n in sorted(numeros([], attribuer=False).items()):
            if int(n) not in noms:
                anciens.setdefault(int(n), []).append(c)
        noms.update({n: " / ".join(cs) for n, cs in anciens.items()})
    return noms, False


def _noms_des_pages(gid: str, pages: List[Dict[str, Any]], fin: dt.date) -> Dict[str, str]:
    """{libellé : personne} des VA de ces pages, au gel (voir _noms_au)."""
    txt = "\n".join(str((p or {}).get("description") or "") for p in pages)
    lib = str(_profil(gid).get("libelle") or "VA")
    vus = {va for va, _n in _ligne_affichee(lib).findall(txt)}
    vus |= set(re.findall(rf"(?:{re.escape(lib)} VA|{re.escape(lib)}|Instagram VA) \d+", txt))
    noms, _gardes = _noms_au(gid, fin)
    out = {va: _qui(va, noms) for va in sorted(vus)}
    return {va: n for va, n in out.items() if n != "?"}


# ─── le bonus du jour : les abonnés d'Emy lus chez Infloww ───────────────
# Propriétaire, 25/10/2026 : « Oui, Infloww pour Emy ». MyPuls range des
# abonnés sur un jour plus tardif et ne publie que par paliers (Eddy c35 :
# 147 et 194 les 23 et 24/10 chez MyPuls, 87 et 122 chez Infloww à leur
# vraie heure, cumuls égaux ; à 02h18 le 25/10, 15 abonnés du jour chez
# Infloww pour 4 chez MyPuls). Infloww date chaque abonné (/v1/linkfans).
# Le BONUS DU JOUR seulement : sur une semaine ou une quinzaine, les deux se
# rejoignent. Seren (seren.vale) n'est pas chez Infloww : MyPuls. Infloww
# muet : MyPuls, et c'est dit au journal. POUR REVENIR : INFLOWW_BONUS = False.
INFLOWW_BONUS = True
CREATRICE_INFLOWW = "emy.brw"
#: la liste des fans d'un lien est relue quand son compteur d'abonnés bouge,
#: ou au plus tard après ça
INFLOWW_FANS_S = 1800
_INFLOWW_FANS: Dict[str, Tuple[float, int, Dict[str, int]]] = {}
_INFLOWW_DITS: set = set()
#: une créatrice qu'Infloww n'a pas rendue n'est pas relue avant ça : un trou
#: réseau coûte ~94 s par appel (3 essais de 30 s), et chaque passage horaire
#: la demande 3 ou 4 fois (semaine, quinzaine, Agency, bonus)
INFLOWW_MUET_S = 600
_INFLOWW_MUET: Dict[str, float] = {}
_BONUS_EN_COURS: "contextvars.ContextVar[bool]" = contextvars.ContextVar(
    "podium_bonus_en_cours", default=False)


def _dire_infloww(cle: str, texte: str) -> None:
    if cle not in _INFLOWW_DITS:
        _INFLOWW_DITS.add(cle)
        print(f"[podium] {texte}", flush=True)


def _abonnes_par_jour_infloww(iw, cid: str, lien_id: str, plancher_ms: int = 0) -> Dict[str, int]:
    """{jour de Paris : abonnés} d'un lien de suivi Infloww. TOUTES les pages de
    /v1/linkfans : ses lignes ne sont pas rangées par date (s'arrêter aux
    vieilles donnait 57 abonnés à c35 le 24/10 au lieu de 122). Les lignes en
    double (même id) comptent une fois ; le curseur, comme infloww.fans_lien.
    Les lignes datées de `plancher_ms` ou avant ne comptent pas (subs_infloww :
    la création du lien), et c'est dit au journal."""
    from zoneinfo import ZoneInfo
    paris = ZoneInfo("Europe/Paris")
    lignes: Dict[str, Dict[str, Any]] = {}
    cur: Optional[str] = None
    for _ in range(int(getattr(iw, "PAGES_FANS_MAX", 150))):
        p = {"creatorId": cid, "platformCode": iw.PLATEFORME, "linkType": "TRACKING",
             "linkId": lien_id, "limit": 100}
        if cur is not None:
            p["cursor"] = cur
        d = iw._get("/v1/linkfans", p)
        lot = iw._liste(d)
        for y in lot:
            lignes[str(y.get("id"))] = y
        if not (isinstance(d, dict) and d.get("hasMore")) or not lot:
            break
        ids = [int(i) for i in (str(y.get("id") or "") for y in lot) if i.isdigit()]
        suivant = str(min(ids) + 1) if ids else None
        if suivant == cur and ids:
            suivant = str(min(ids))
        if suivant is None or suivant == cur:
            raise RuntimeError(f"lien {lien_id} : pages de fans qui n'avancent plus")
        cur = suivant
    else:
        raise RuntimeError(f"lien {lien_id} : plus de pages de fans que le garde-fou")
    out: Dict[str, int] = {}
    ecartes = 0
    for y in lignes.values():
        ms = int(y.get("subscribedTime") or 0)
        if ms and ms <= plancher_ms:
            ecartes += 1
        elif ms:
            j = dt.datetime.fromtimestamp(ms / 1000, paris).date().isoformat()
            out[j] = out.get(j, 0) + 1
    if ecartes:
        _dire_infloww(f"creation:{lien_id}:{ecartes}",
                      f"lien Infloww {lien_id} : {ecartes} abonné(s) datés de sa création, "
                      "avant que GetMySocial ne l'envoie, pas comptés")
    return out


def subs_infloww(jour: str, trackings: set, au: Optional[str] = None,
                 creatrice: str = CREATRICE_INFLOWW, pause: bool = True,
                 infos: Optional[Dict[str, Dict[str, Any]]] = None,
                 vise: str = "") -> Optional[Dict[str, int]]:
    """{« emy.brw/cNN » : abonnés du jour} chez Infloww, pour ceux de
    `trackings` qu'Infloww connaît ; None s'il ne répond pas. Avec `au` et
    `creatrice` : du `jour` au `au` compris, chez elle (les trackings Jessye
    des comptes internes, voir INTERNES_JESSYE).

    `pause` faux : un échec ne met pas la créatrice au repos (_INFLOWW_MUET).
    La page /infloww/liens?c=emy lit les mêmes trackings Jessye ; sans ça, une
    erreur de la page coupait la part Jessye de VA 41 / 141 / 142 au
    classement horaire suivant (10 min de pause, ligne « partiel »). Une
    pause posée par le podium est respectée quand même.
    `infos` : rempli de la fiche Infloww (clics, abonnés, revenu, nom) de
    chaque tracking connu -- les pages retirées de MyPuls (_retirees) : un
    seul endroit du podium lit Infloww.
    `vise` : l'identifiant Infloww de la créatrice, quand deux portent ce
    pseudo (infloww._choisir) ; alors ni repli sur un ancien pseudo, ni autre
    compte (page JESSY LE RETOUR, nouvelle Emy, 09/11/2026).
    """
    au = au or jour
    if time.time() < _INFLOWW_MUET.get(creatrice, 0):
        return None                          # muet il y a peu : dit au journal à ce moment-là
    try:
        import infloww as iw
        c = iw.creatrice(creatrice, vise) if vise else iw.creatrice(creatrice)
        for ancien, voulu in PSEUDOS_RENOMMES.items():
            if not c and not vise and voulu == creatrice:
                c = iw.creatrice(ancien)     # Emy renommée emy.brww chez OnlyFans (03/11)
        if not c:
            raise RuntimeError(f"créatrice {creatrice} inconnue d'Infloww")
        cid = str(c["id"])
        liens = {str(l.get("code")): l for l in iw.liens(cid, "TRACKING")["liens"]}
        out: Dict[str, int] = {}
        for t in sorted(trackings):
            l = liens.get(t.rsplit("/c", 1)[-1])
            if not l:
                continue                     # inconnu d'Infloww : MyPuls pour lui
            if infos is not None:
                infos[t] = dict(l)
            if not int(l.get("abonnes") or 0):
                out[t] = 0                   # aucun abonné : rien à lire jour par jour
                continue
            g = _INFLOWW_FANS.get(str(l["id"]))
            if not (g and g[1] == int(l.get("abonnes") or 0) and time.time() - g[0] < INFLOWW_FANS_S):
                # Jessye, 27/10 : 5 « abonnés » de c135 et 1 de c144 datés à la
                # seconde de la création du lien, 50 min avant que GetMySocial
                # n'y envoie personne (les vrais arrivent vers 16h41). Le bonus
                # d'Emy garde sa règle : ses liens ont des semaines.
                plancher = (int(l.get("cree_ms") or 0) + 60_000
                            if creatrice != CREATRICE_INFLOWW and l.get("cree_ms") else 0)
                g = (time.time(), int(l.get("abonnes") or 0),
                     _abonnes_par_jour_infloww(iw, cid, str(l["id"]), plancher))
                _INFLOWW_FANS[str(l["id"])] = g
            out[t] = sum(int(n) for j, n in g[2].items() if jour <= j <= au)
        return out
    except Exception as e:                                   # noqa: BLE001
        if creatrice != CREATRICE_INFLOWW:
            if pause:
                _INFLOWW_MUET[creatrice] = time.time() + INFLOWW_MUET_S
            _dire_infloww(f"muet:{creatrice}:{jour}:{au}:{type(e).__name__}",
                          f"Infloww muet pour {creatrice} du {jour} au {au} "
                          f"({type(e).__name__}: {str(e)[:120]})")
            return None
        _dire_infloww(f"muet:{jour}:{type(e).__name__}",
                      f"Infloww muet pour le bonus du {jour} ({type(e).__name__}: {str(e)[:120]}) : "
                      "les abonnés d'Emy restent ceux de MyPuls")
        return None


# ─── Emy et Seren retirées de MyPuls (03/11/2026) ─────────────────────────
# Propriétaire, 03/11/2026 vers minuit : « j'ai déjà remove Emy et Seren de
# MyPuls », « y a plus que Lia ». MyPuls ne rend plus AUCUN de leurs
# trackings, pour aucune période, et la règle « une lecture ratée n'est
# jamais un zéro » mettait « sans relevé » tout VA qui en portait un : Agency
# VA 63, 92, 100, 108, 110, 112 le soir même, 21 VA Twitter par leur ancien
# tracking Emy, 19 comptes internes de VA 41. Ses choix, le 04/11 :
#  - Emy : « lire Emy chez Infloww » (« Emy finito ») : les abonnés par jour
#    de ses liens de suivi, comme le bonus (subs_infloww) ;
#  - Seren, absente d'Infloww : « remets-les » : les abonnés relevés le 03/11
#    à 23h17 (Paris) sur la quinzaine du 01/11, RELEVE_SEREN. Pas datés au
#    jour : ils comptent pour une période qui couvre tout le 01→03/11 (la
#    quinzaine, depuis toujours), ni pour la semaine du 02/11 ni pour un
#    bonus. Seren avant le 01/11 est perdue avec MyPuls.
# Les trackings de ces pages (registre du podium, fiches des liens) sont
# remis dans chaque lecture MyPuls d'après RETIREES_DEPUIS, sous leur nom
# MyPuls (subs_va._a_lui et _suivre_trackings le lisent). Infloww ne date
# pas les clics ni le revenu : sur une période, 0 ; depuis toujours, ses
# cumuls. Infloww muet : les trackings Emy restent absents, leur VA « sans
# relevé » (une panne n'est pas un zéro). MyPuls qui les rendrait de nouveau
# (créatrice remise) fait foi.
RETIREES_DEPUIS = "2026-11-03"
PAGES_RETIREES_INFLOWW = {"emy.brw": CREATRICE_INFLOWW}
PAGES_RETIREES_RELEVE = {"seren.vale"}
RELEVE_SEREN = {"du": "2026-11-01", "au": "2026-11-03", "subs": {
    # TRUST TWITTER, VA 74, 84, 91, 95, 96, 97, 98, 124, 144, 146, 148
    "seren.vale/c201": 1, "seren.vale/c212": 2, "seren.vale/c218": 3, "seren.vale/c224": 10,
    "seren.vale/c226": 9, "seren.vale/c225": 6, "seren.vale/c227": 2, "seren.vale/c228": 4,
    "seren.vale/c242": 2, "seren.vale/c244": 1, "seren.vale/c246": 1,
    # TRUST INSTAGRAM, VA 92
    "seren.vale/c241": 7}}
_RETIREES_LUES: Dict[Tuple[str, str], Tuple[float, Dict[str, Dict[str, Any]]]] = {}
_RETIREES_DIT: Dict[str, str] = {}
# page -> fin de la pause : Infloww muet coûte jusqu'à ~94 s par appel
# (INFLOWW_MUET_S), et toute lecture MyPuls de tous les serveurs passe ici
_RETIREES_MUETTES: Dict[str, float] = {}


def page_retiree(t: Any) -> bool:
    """Ce tracking (« emy.brw/c35 ») est-il d'une page retirée de MyPuls ?"""
    p = pseudo_of(str(t or "").split("/", 1)[0])
    return p in PAGES_RETIREES_INFLOWW or p in PAGES_RETIREES_RELEVE


def _trackings_retires() -> Dict[str, str]:
    """{tracking d'une page retirée : son nom MyPuls} : ceux du registre du
    podium (leur nom gardé), puis ceux des fiches des liens, nommés comme à
    leur création (« Instagram VA 92 @fiable0010 », liens_va.poser_variante)
    -- sans nom, subs_va les prendrait pour des trackings communs."""
    out: Dict[str, str] = {}
    for t, e in (_lire_registre().get("trackings") or {}).items():
        if isinstance(e, dict) and page_retiree(t):
            out[t] = str(e.get("nom") or "")
    try:
        import liens_va
        plats: Dict[str, str] = {}
        for cle, f in (liens_va._etat().get("liens") or {}).items():
            if not isinstance(f, dict):
                continue
            gid = str(cle).split(":", 1)[0]
            if gid not in plats:
                try:
                    plats[gid] = str(liens_va.espace(gid).get("plateforme") or "")
                except Exception:                            # noqa: BLE001
                    plats[gid] = ""
            plat = plats[gid]
            nom = (f'{plat} VA {f.get("numero")} @{f.get("pseudo")}'[:60]
                   if plat and f.get("numero") and f.get("pseudo") else "")
            for u in liens_va.trackings_de_fiche(f):
                t = tracking_de(u)
                if t and page_retiree(t) and not out.get(t):
                    out[t] = nom
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] pages retirées de MyPuls : fiches des liens illisibles "
              f"({type(e).__name__}: {e})", flush=True)
    for t in RELEVE_SEREN["subs"]:
        out.setdefault(t, "")
    return out


def _retirees(du: str, au: str) -> Dict[str, Dict[str, Any]]:
    """Les trackings des pages retirées de MyPuls, à la forme de
    _lire_mypuls, pour [du, au]. Emy absente si Infloww ne répond pas."""
    t0 = time.time()
    deja = _RETIREES_LUES.get((du, au))
    if deja and 0 <= t0 - deja[0] < MP_CACHE_S:
        return deja[1]
    noms = _trackings_retires()
    toujours = du <= ALLTIME_DEPUIS
    out: Dict[str, Dict[str, Any]] = {}
    s = RELEVE_SEREN
    couvre = du <= s["du"] and au >= s["au"]
    releve = [t for t in noms if pseudo_of(t.split("/", 1)[0]) in PAGES_RETIREES_RELEVE]
    for t in releve:
        if du < s["du"] and not toujours:
            # une période qui commence avant le relevé (16→31/10 relue le
            # 04/11, « Période précédente ») : ses subs Seren d'avant le 01/11
            # sont perdus avec MyPuls, pas nuls -- absente, « pas lisible »,
            # plutôt qu'un total plus bas que ce qui a été payé
            continue
        n = int(s["subs"].get(t, 0))
        out[t] = {"visites": 0, "total": 0, "subs": n if couvre else 0,
                  "subs_total": n if au >= s["au"] else 0, "nom": noms[t], "net": 0,
                  "retiree": "releve"}
    inconnus: List[str] = []
    muet = False
    for page, creatrice in PAGES_RETIREES_INFLOWW.items():
        emy = {t for t in noms if pseudo_of(t.split("/", 1)[0]) == page}
        if not emy:
            continue
        if time.time() < _RETIREES_MUETTES.get(page, 0):
            muet = True                      # muet il y a peu : pas de nouvel essai
            continue
        infos: Dict[str, Dict[str, Any]] = {}
        per = subs_infloww(du, emy, au, creatrice=creatrice, infos=infos)
        tot = subs_infloww(ALLTIME_DEPUIS, emy, au, creatrice=creatrice) if per is not None else None
        if per is None or tot is None:
            muet = True                      # dit par subs_infloww
            _RETIREES_MUETTES[page] = time.time() + INFLOWW_MUET_S
            _dire_infloww(f"retiree:muet:{page}:{du}:{au}",
                          f"{page} retirée de MyPuls et Infloww muet du {du} au {au} : "
                          "ses trackings restent sans relevé")
            continue
        for t in sorted(emy):
            l = infos.get(t)
            if l is None:
                inconnus.append(t)
                l = {}
            out[t] = {"visites": int(l.get("clics") or 0) if toujours else 0,
                      "total": int(l.get("clics") or 0),
                      "subs": int(per.get(t, 0)), "subs_total": int(tot.get(t, 0)),
                      "nom": noms[t] or str(l.get("nom") or ""),
                      # infloww._lien_norm : déjà en centimes, comme _lire_mypuls
                      "net": int(l.get("net") or 0) if toujours else 0,
                      "retiree": "infloww"}
    if not muet:
        for k in [k for k, (q, _o) in _RETIREES_LUES.items() if not 0 <= t0 - q < MP_CACHE_S]:
            del _RETIREES_LUES[k]
        _RETIREES_LUES[(du, au)] = (t0, out)
    jour = _aujourdhui().isoformat()
    dit = (f"{sum(1 for v in out.values() if v['retiree'] == 'infloww')} Emy chez Infloww"
           f"{f' (dont {len(inconnus)} inconnus d Infloww, comptés 0 : {inconnus[:5]})' if inconnus else ''}, "
           f"{len(releve)} Seren au relevé du 03/11")
    if _RETIREES_DIT.get(jour) != dit:
        _RETIREES_DIT.clear()
        _RETIREES_DIT[jour] = dit
        print(f"[podium] Emy et Seren retirées de MyPuls : {dit}", flush=True)
    return out


_lire_mypuls_sans_retirees = _lire_mypuls


def _lire_mypuls(du: str, au: str, forcer: bool = False   # noqa: F811
                 ) -> Tuple[Optional[Dict[str, Dict[str, Any]]], str]:
    vus, raison = _lire_mypuls_sans_retirees(du, au, forcer)
    if vus is None or _aujourdhui().isoformat() < RETIREES_DEPUIS:
        return vus, raison
    ajout = _retirees(du, au)
    if not ajout:
        return vus, raison
    out = dict(vus)                   # le cache de MyPuls reste intact
    for t, v in ajout.items():
        out.setdefault(t, dict(v))
    return out, raison


_lire_mypuls_seul = _lire_mypuls


def _lire_mypuls(du: str, au: str, forcer: bool = False   # noqa: F811
                 ) -> Tuple[Optional[Dict[str, Dict[str, Any]]], str]:
    vus, raison = _lire_mypuls_seul(du, au, forcer)
    if vus is None or du != au or not INFLOWW_BONUS or not _BONUS_EN_COURS.get():
        return vus, raison
    # les trackings d'Emy du registre qui comptent ce jour-là
    regs = _lire_registre().get("trackings") or {}
    emy = {t for t, e in regs.items() if t.startswith(CREATRICE_INFLOWW + "/") and t in vus
           and isinstance(e, dict) and (e.get("actif") or str(e.get("vu") or "") >= du)}
    inf = subs_infloww(du, emy)
    if inf is None:
        return vus, raison
    out = {t: dict(v) for t, v in vus.items()}      # le cache de MyPuls reste intact
    for t, n in inf.items():
        out[t]["subs"] = n
    _dire_infloww(f"ok:{du}:{len(inf)}", f"bonus du {du} : abonnés d'Emy lus chez Infloww "
                  f"({len(inf)} tracking(s) sur {len(emy)}), le reste chez MyPuls")
    return out, raison


#: Le temps d'un lot de la page TRUST (stats_trust : ~300 VA lus d'affilée par
#: un seul fil), une liste MyPuls rendue est gardée par CE fil, le temps que le
#: lot donne. Mesuré le 19/12/2026 : la lecture « depuis toujours » demande
#: neuf listes (le jour, depuis 2024, sept quinzaines), ~6 s chacune avec le
#: relevé Infloww d'Emy ; le lot dure plus que MP_CACHE_S, et les neuf étaient
#: relues en cours de route — près d'une minute de plus sur deux. Hors d'un
#: lot, rien ne change : le podium et la paie gardent leurs 90 s.
_MP_DU_FIL = threading.local()


@contextlib.contextmanager
def mypuls_du_lot(memo: Dict[Tuple[str, str], Tuple[float, Any]], garde_s: float,
                  verrou: Optional[Any] = None):
    """Dans ce bloc, _lire_mypuls garde ses listes `garde_s` secondes dans
    `memo` (à l'appelant : le garder d'un lot à l'autre). `verrou` : quand
    plusieurs fils lisent le même lot avec le même `memo`, leur verrou commun
    -- une liste absente n'est alors demandée à MyPuls que par un seul fil,
    les autres attendent la sienne au lieu de la relire chacun."""
    avant = getattr(_MP_DU_FIL, "memo", None)
    _MP_DU_FIL.memo = (memo, float(garde_s), verrou)
    try:
        yield
    finally:
        _MP_DU_FIL.memo = avant


_lire_mypuls_sans_lot = _lire_mypuls


def _lire_mypuls(du: str, au: str, forcer: bool = False   # noqa: F811
                 ) -> Tuple[Optional[Dict[str, Dict[str, Any]]], str]:
    m = getattr(_MP_DU_FIL, "memo", None)
    if m is None or forcer or _BONUS_EN_COURS.get():
        return _lire_mypuls_sans_lot(du, au, forcer)
    memo, garde, verrou = m
    deja = memo.get((du, au))
    if deja and 0 <= time.time() - deja[0] < garde:
        return deja[1], ""
    with (verrou if verrou is not None else contextlib.nullcontext()):
        return _lire_mypuls_du_lot(memo, garde, du, au)


def _lire_mypuls_du_lot(memo: Dict[Tuple[str, str], Tuple[float, Any]], garde: float,
                        du: str, au: str) -> Tuple[Optional[Dict[str, Dict[str, Any]]], str]:
    t0 = time.time()
    deja = memo.get((du, au))            # un autre fil vient peut-être de la lire
    if deja and 0 <= t0 - deja[0] < garde:
        return deja[1], ""
    vus, raison = _lire_mypuls_sans_lot(du, au, False)
    # jamais gardée : une panne, ni une liste rendue pendant qu'Infloww est
    # muet (_retirees ne garde pas la sienne non plus) — les trackings d'Emy y
    # manquent, et ils manqueraient à tout le lot au lieu d'un seul VA
    entiere = _aujourdhui().isoformat() < RETIREES_DEPUIS or (du, au) in _RETIREES_LUES
    if vus is not None and entiere:
        for k in [k for k, (t, _v) in memo.items() if not 0 <= t0 - t < garde]:
            memo.pop(k, None)
        memo[(du, au)] = (t0, vus)
    return vus, raison


_rafraichir_bonus_mypuls = rafraichir_bonus


def rafraichir_bonus(gid: str, jour: Optional[dt.date] = None) -> str:   # noqa: F811
    jeton = _BONUS_EN_COURS.set(True)
    try:
        return _rafraichir_bonus_mypuls(gid, jour)
    finally:
        _BONUS_EN_COURS.reset(jeton)


# ─── comptes internes : leurs trackings Jessye, lus chez Infloww ─────────
# Le 27/10/2026 vers 16h40, 31 liens de JESSY LE RETOUR sont passés de leurs
# trackings Emy (emy.brw/c17…c111) aux trackings Jessye (jessyewdiference/
# c132…c158). MyPuls ne voit plus Jessye depuis le 11/10 ; Infloww, si. Le
# relevé de 17h a mis ces 25 trackings « en attente » et les 27 numéros qu'ils
# citent « sans relevé » : VA 41 est passé de 398 subs (bonus du 26/10) à 3 le
# 27, 0 le 28, la semaine à 13, et Instagram VA 141 avec lui ; Threads 142
# perdait ces liens sur toute la période. Propriétaire, 28/10 : « il faut bien
# additionner de chez Jesse plus de chez Emy », « c'est toujours les mêmes
# personnes au même lien ». Pour les comptes internes seulement (les VA
# Discord n'ont pas de tracking Jessye), chaque tracking compté UNE fois, à
# sa source : Emy, Lia, Seren chez MyPuls (Emy chez Infloww pendant le bonus
# du jour, enveloppe de _lire_mypuls), Jessye chez Infloww. Un tracking en
# attente dont tous les numéros possibles sont internes compte tout de suite
# (c133 : VA 27 ou 137 ; c136 : 43 ou 58 — la ligne réunie est la même). Le
# registre et les liens ne sont pas touchés. Infloww muet : la part MyPuls
# reste comptée, ces comptes passent « sans relevé » dans la ligne et c'est
# dit au journal. POUR REVENIR : INTERNES_JESSYE = False.
INTERNES_JESSYE = True
CREATRICE_JESSYE = "jessyewdiference"


def _internes_en_attente(reg: Dict[str, Any], internes: Optional[set] = None) -> Dict[str, int]:
    """{tracking en attente au registre : numéro sous lequel le compter} quand
    TOUS ses numéros possibles sont des comptes internes : le plus petit. Un VA
    Discord parmi eux : rien, il reste sans relevé (_va_en_doute)."""
    if not (INTERNES_JESSYE and INTERNES_REUNIS):
        return {}
    internes = numeros_internes(reg) if internes is None else internes
    out: Dict[str, int] = {}
    for t, a in (reg.get("attente") or {}).items():
        if not t.startswith(CREATRICE_JESSYE + "/"):
            continue                        # Emy, Lia, Seren : MyPuls les numérote seul, en 2 jours
        nums = {int(x) for x in a.get("numeros") or [] if str(x).isdigit()}
        if nums and nums <= internes and t not in (reg.get("trackings") or {}):
            out[t] = min(nums)
    return out


def _avec_jessye(cl: Dict[str, Any], debut: dt.date, fin: dt.date) -> Dict[str, Any]:
    """Twitter, en abonnés, avant _reunir : les lignes « VA n » des comptes
    internes qui ont un tracking Jessye (au registre ou en attente), refaites
    avec ses abonnés lus chez Infloww. Leur part MyPuls est celle que le
    classement vient de lire (par_tracking) : aucun appel MyPuls de plus.
    Sans par_tracking (un classement qui ne sort pas de _classement_tracking),
    rien n'est refait : sa part MyPuls ne se connaîtrait pas."""
    if (not INTERNES_JESSYE or not isinstance(cl, dict) or cl.get("erreur")
            or "par_tracking" not in cl):
        return cl
    try:
        d0, d1 = debut.isoformat(), fin.isoformat()
        reg = _lire_registre()
        internes = numeros_internes(reg)
        jessye = CREATRICE_JESSYE + "/"
        # les trackings vivants sur la période, comme _classement_tracking
        par_n: Dict[int, List[Tuple[str, str]]] = {}
        for t, e in reg["trackings"].items():
            if str(e.get("numero") or "").isdigit() and int(e["numero"]) in internes:
                fin_t = d1 if e.get("actif") else min(d1, str(e.get("vu") or ""))
                if fin_t >= d0:
                    par_n.setdefault(int(e["numero"]), []).append((t, fin_t))
        pris = {t: n for t, n in _internes_en_attente(reg, internes).items()
                if t.startswith(jessye) and str(reg["attente"][t].get("premier") or "") <= d1}
        for t, n in pris.items():
            par_n.setdefault(n, []).append((t, d1))
        a_lire: Dict[str, set] = {}
        for t, fin_t in (x for ts in par_n.values() for x in ts):
            if t.startswith(jessye):
                a_lire.setdefault(fin_t, set()).add(t)
        if not a_lire:
            return cl
        jes: Optional[Dict[str, int]] = {}
        for fin_t, ts in sorted(a_lire.items()):
            r = subs_infloww(d0, ts, au=fin_t, creatrice=CREATRICE_JESSYE)
            if r is None:
                jes = None
                break
            jes.update(r)
        # restent sans relevé : un tracking en doute, ou en attente sans être
        # pris ici (la règle de _classement_tracking et de _va_en_doute)
        bloques, _ = _va_en_doute({"trackings": reg["trackings"], "attente": {}}, d0, d1)
        for t, a in reg["attente"].items():
            if t not in pris and str(a.get("premier") or "") <= d1:
                bloques.update(int(x) for x in a.get("numeros") or [] if str(x).isdigit())
        lus, zeros = cl.get("par_tracking") or {}, set(cl.get("introuvables") or [])
        illis = set(cl.get("illisibles") or [])
        lignes = {str(x.get("va")): x for x in cl.get("lignes") or []}
        liberes = set(par_n) | {int(x) for t in pris for x in reg["attente"][t].get("numeros") or []
                                if str(x).isdigit()}
        partiels: List[str] = []
        inconnus: List[str] = []
        for n in sorted(liberes - bloques):
            va, ts = f"VA {n}", par_n.get(n, [])
            if va not in illis and (va not in lignes or not any(t.startswith(jessye) for t, _ in ts)):
                continue                    # inconnu du classement, ou sans Jessye et déjà lu
            total, partiel = 0, False
            for t, _f in ts:
                if not t.startswith(jessye):
                    if t not in lus and t not in zeros:
                        break               # MyPuls ne l'a pas rendu : sans relevé, comme avant
                    total += int(lus.get(t) or 0)
                elif jes is None:
                    partiel = True          # sa part MyPuls seule, et c'est dit
                else:
                    total += int(jes.get(t) or 0)
                    if t not in jes:
                        inconnus.append(t)
            else:
                illis.discard(va)
                if ts:
                    lignes[va] = dict(lignes.get(va) or {"va": va, "numero": n, "spam": False,
                                                         "model": ""},
                                      clics=total, liens=len(ts), partiel=partiel)
                if partiel:
                    partiels.append(va)
        if jes is not None:
            _dire_infloww(f"jessye:{d0}:{d1}:{len(jes)}",
                          f"comptes internes du {d0} au {d1} : {len(jes)} tracking(s) Jessye lus "
                          f"chez Infloww ({sum(jes.values())} abonnés), dans {libelle_interne(TWITTER_ID)}")
        if partiels:
            _dire_infloww(f"jessye-muet:{d0}:{d1}:{','.join(partiels)}",
                          f"comptes internes du {d0} au {d1} : Infloww muet, la part Jessye de "
                          f"{', '.join(partiels)} manque à {libelle_interne(TWITTER_ID)} "
                          "(leur part MyPuls y est)")
        if inconnus:
            _dire_infloww(f"jessye-inconnus:{','.join(sorted(inconnus))}",
                          f"{len(inconnus)} tracking(s) Jessye des comptes internes inconnus "
                          f"d'Infloww, comptés zéro : {', '.join(sorted(inconnus)[:8])}")
        return dict(cl, lignes=sorted(lignes.values(), key=_tri_tracking),
                    illisibles=sorted(illis))
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] comptes internes : part Jessye non comptée ({type(e).__name__}: {e})",
              flush=True)
        return cl


# ─── Hors classement : les pilotes (06/11/2026) ───────────────────────────
# Le propriétaire essaie la page modifiable des VA (pages_va) sur son propre
# lien Twitter : « hors classement ». Ses subs de test ne prennent jamais la
# place ni la prime d'un vrai VA — sorti du bonus, de la semaine et de la
# quinzaine comme un VA parti (_sans_partis), sans que son lien soit coupé.
HORS_CLASSEMENT: Dict[str, set] = {TWITTER_ID: {"479005370438778891"}}
#: Une période finie avant le pilote le garde (comme un VA parti).
DEBUT_PILOTE = "2026-11-06"
_partis_sans_pilotes = _partis


def _partis(gid: Optional[str]) -> Dict[str, str]:   # noqa: F811
    out = _partis_sans_pilotes(gid)
    g = str(gid or "")
    if not HORS_CLASSEMENT.get(g):
        return out
    try:
        import liens_va as lv
        lib = str(_profil(gid).get("libelle") or "VA")
        for uid in HORS_CLASSEMENT[g]:
            n = lv.lien_de(g, uid).get("numero")
            if n:
                out.setdefault(f"{lib} {int(n)}", DEBUT_PILOTE)
    except Exception as e:                                   # noqa: BLE001
        print(f"[podium] hors classement illisibles : {type(e).__name__}: {e}", flush=True)
    return out
