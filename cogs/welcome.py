"""Welcome flow: auto-message on member join with 'Continuer' button.
Click → creates VA channel + assigns random identity + sends intro with payment info + 'Commencer' button.
Click → posts step 1 of onboarding.
"""
import os
import json
import asyncio
import functools
import logging
import random
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Union
import discord
from discord import app_commands
from discord.ext import commands, tasks
import safe_json

log = logging.getLogger("vabot.welcome")

BOT_DIR = Path(__file__).parent.parent.resolve()
ENV_FILE = BOT_DIR / ".env"
DATA_DIR = Path("data")
IDENTITIES_DIR = DATA_DIR / "identities"
USERS_FILE = DATA_DIR / "users.json"
WHITELIST_FILE = DATA_DIR / "whitelist.json"
WELCOME_CONFIG_FILE = DATA_DIR / "welcome_config.json"

# /ticketsall : serveurs où un run est déjà en cours (anti double-clic / double-run).
_TICKETSALL_RUNNING = set()


def _write_env_var(key: str, value: str) -> bool:
    """Ecrit/remplace une variable dans .env. Retourne True si OK."""
    try:
        if ENV_FILE.exists():
            lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
        else:
            lines = []
        found = False
        new_lines = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith(f"{key}=") or stripped.startswith(f"{key} ="):
                new_lines.append(f"{key}={value}")
                found = True
            else:
                new_lines.append(line)
        if not found:
            new_lines.append(f"{key}={value}")
        content = "\n".join(new_lines).rstrip("\n") + "\n"
        ENV_FILE.write_text(content, encoding="utf-8")
        try:
            os.chmod(ENV_FILE, 0o600)
        except Exception:
            pass
        return True
    except Exception as e:
        log.error(f"Erreur ecriture .env: {e}")
        return False


def _schedule_exit(delay_sec: float = 3.0):
    """Exit process apres delay -> systemd auto-restart."""
    def _do_exit():
        time.sleep(delay_sec)
        log.warning("Exit demande -> systemd va relancer le bot")
        os._exit(0)
    threading.Thread(target=_do_exit, daemon=True).start()
PENDING_DELETIONS_FILE = DATA_DIR / "pending_deletions.json"
INTRO_IMAGES_DIR = DATA_DIR / "intro_images"  # photos attachees a l'intro paiement

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def list_intro_images():
    """Retourne la liste triee des fichiers image du dossier intro_images."""
    if not INTRO_IMAGES_DIR.exists():
        return []
    return sorted(
        p for p in INTRO_IMAGES_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS
    )


def build_intro_files():
    """Construit la liste de discord.File pour les photos d'intro (max 10)."""
    return [discord.File(str(p)) for p in list_intro_images()[:10]]

DEFAULT_WELCOME_CONFIG = {
    "welcome_channel_id": None,
    "cleanup_days_after_leave": 7,
    "hide_all_channels_from_va": True,  # cache tous les salons aux VAs sauf leur ticket
    "extra_visible_channel_ids": [],  # exceptions: salons que les VAs peuvent voir
    "assignment_mode": "round_robin",  # "round_robin" ou "random"
    "rotation_pool": [],  # identites restantes dans le tour actuel
    "auto_create_ticket_on_join": True,  # True = ticket cree direct, False = passe par bouton "Continuer"
    "welcome_public_message": (
        "👋 **Bienvenue dans l'agence {mention} !**\n\n"
        "Tu es là parce que tu vas bosser avec nous comme VA. "
        "Pour démarrer, clique sur **Continuer** ci-dessous : ton salon perso sera créé "
        "automatiquement et on commencera l'onboarding ensemble.\n\n"
        "↓"
    ),
    "ticket_intro_message": (
        "🎫 **Bienvenue {mention} !**\n\n"
        "Voici comment fonctionne le **paiement** dans l'agence :\n\n"
        "💰 **PAIEMENT PRINCIPAL** *(clics FR, payés tous les 1 et 16 du mois)*\n"
        "• 0 à 50 clics/jour → **0,05 $** par clic\n"
        "• 51 à 100 clics/jour → **0,06 $** par clic\n"
        "• Plus de 100 clics/jour → **0,07 $** par clic\n\n"
        "**Exemples :**\n"
        "• 50 clics/jour → **2,50 $/jour**\n"
        "• 100 clics/jour → **6 $/jour**\n"
        "• 200 clics/jour → **14 $/jour**\n"
        "• 500 clics/jour → **35 $/jour**\n"
        "• 1 000 clics/jour → **70 $/jour**\n\n"
        "🎁 **BONUS CLICS** *(comptés sur chaque période 1→15 / 16→fin du mois)*\n"
        "• 500 clics → **+20 $**\n"
        "• 1 000 clics → **+30 $**\n"
        "• 2 000 clics → **+50 $**\n"
        "*Au-delà de 2 000 clics : +20 $ tous les 1 000 clics supplémentaires, sans limite.*\n\n"
        "📈 **BONUS ABONNÉS**\n"
        "• 600 abonnés gagnés → **+15 $**\n"
        "• 2 000 abonnés → **+20 $**\n"
        "• 5 000 abonnés → **+30 $**\n"
        "*Et plus de bonus à chaque palier supérieur.*\n\n"
        "🤝 **PRIME D'ÉQUIPE** : **+10 $/semaine** au VA qui aide le plus dans le groupe — "
        "le plus impliqué, celui qui anime le **général**.\n\n"
        "Les primes dépendent des **performances réelles** du compte : publications, reels, "
        "activité, croissance et engagement. Plus le compte performe grâce à ton travail, "
        "plus tu débloques de récompenses.\n\n"
        "**En résumé :**\n"
        "✅ Tu es payé pour chaque clic généré\n"
        "✅ Tu débloques des bonus grâce aux performances\n"
        "✅ Plus les chiffres montent, plus les primes augmentent\n\n"
        "Clique sur **🎬 Commencer l'onboarding** ci-dessous quand tu es prêt.\n\n"
        "↓"
    ),
    # Version de la config: incrementer pour forcer la mise a jour d'un message
    # cote VPS au prochain demarrage du bot (migration automatique).
    "config_version": 3,
}


def load_welcome_config():
    if not WELCOME_CONFIG_FILE.exists():
        save_welcome_config(DEFAULT_WELCOME_CONFIG)
        return dict(DEFAULT_WELCOME_CONFIG)
    try:
        cfg = json.loads(WELCOME_CONFIG_FILE.read_text(encoding="utf-8"))
        # Migration: si la config sauvegardee a une version plus ancienne,
        # on force la reecriture des champs "message" pour appliquer les nouveaux
        # textes par defaut. Apres migration on bump la version.
        current_version = cfg.get("config_version", 1)
        target_version = DEFAULT_WELCOME_CONFIG.get("config_version", 1)
        if current_version < target_version:
            cfg["ticket_intro_message"] = DEFAULT_WELCOME_CONFIG["ticket_intro_message"]
            cfg["welcome_public_message"] = DEFAULT_WELCOME_CONFIG["welcome_public_message"]
            cfg["config_version"] = target_version
            save_welcome_config(cfg)
            log.info(f"welcome_config migre de v{current_version} -> v{target_version}")
        merged = dict(DEFAULT_WELCOME_CONFIG)
        merged.update(cfg)
        return merged
    except Exception:
        return dict(DEFAULT_WELCOME_CONFIG)


def save_welcome_config(cfg):
    WELCOME_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    safe_json.write_text(WELCOME_CONFIG_FILE, json.dumps(cfg, indent=2, ensure_ascii=False))


class FichierIllisible(dict):
    """Ce que rend la lecture d'un fichier qui existe mais ne se lit pas. Vide
    pour qui affiche ; refuse a l'ecriture. Avec un {} ordinaire, le premier VA
    qui enregistrait son paiement remplacait les 202 fiches par la sienne."""


def lire_fiches(chemin):
    """Le dictionnaire de `chemin` : {} s'il n'existe pas, FichierIllisible
    s'il existe mais ne se lit pas (droits, JSON abime, disque)."""
    try:
        d = json.loads(chemin.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError(f"{type(d).__name__} au lieu d'un dictionnaire")
        return d
    except FileNotFoundError:
        return {}
    except Exception as e:                                   # noqa: BLE001
        _signaler_une_fois(("illisible", str(chemin)), logging.ERROR,
                           "%s ILLISIBLE (%s: %s) : aucune ecriture tant que dure la panne",
                           chemin.name, type(e).__name__, e)
        return FichierIllisible()


def refus_illisible(chemin, donnees) -> bool:
    """Vrai (et dit au journal) si `donnees` vient d'une lecture ratee."""
    if not isinstance(donnees, FichierIllisible):
        return False
    log.error("%s : ecriture REFUSEE, le fichier n'a pas pu etre lu juste avant ; "
              "l'ecraser perdrait toutes ses fiches", chemin.name)
    return True


def load_users():
    return lire_fiches(USERS_FILE)


def save_users(users) -> bool:
    if refus_illisible(USERS_FILE, users):
        return False
    USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    return safe_json.write_text(USERS_FILE, json.dumps(users, indent=2, ensure_ascii=False))


def load_pending():
    return lire_fiches(PENDING_DELETIONS_FILE)


def save_pending(pending) -> bool:
    if refus_illisible(PENDING_DELETIONS_FILE, pending):
        return False
    PENDING_DELETIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    return safe_json.write_text(PENDING_DELETIONS_FILE,
                                json.dumps(pending, indent=2, ensure_ascii=False))


def archiver_fiche(uid, fiche) -> bool:
    """Garde la fiche d'un VA parti (identite, paiement, comptes) avant de la
    retirer de users.json : elle n'avait aucune corbeille."""
    chemin = USERS_FILE.with_name("fiches_retirees.json")
    archives = lire_fiches(chemin)
    if refus_illisible(chemin, archives):
        return False
    archives.setdefault(str(uid), []).append({"retiree": int(time.time()), "fiche": fiche})
    return safe_json.write(chemin, archives)


#: Ce qui a deja ete dit une fois dans ce processus (fiche ignoree par
#: auto_sort, salon general que personne ne reclame) : le meme avertissement
#: toutes les 10 min noyait le journal (389 « général-va » en 3 jours).
_DEJA_SIGNALE = set()


def _signaler_une_fois(cle, niveau, msg, *args) -> None:
    if cle not in _DEJA_SIGNALE:
        _DEJA_SIGNALE.add(cle)
        log.log(niveau, msg, *args)


def _fiches_a_ranger(bot, users) -> dict:
    """Les fiches dont auto_sort range le ticket : sans les VA partis. 3usg,
    suppression de son ticket planifiee, faisait 144 « roles indisponibles …
    NotFound » par jour (on_member_remove l'avait vu partir, pas auto_sort).
    Un membre absent du serveur de son ticket, sans suppression planifiee
    (parti pendant un redemarrage), est signale une fois, puis ignore."""
    pending = load_pending() or {}
    garde = {}
    for uid, data in (users or {}).items():
        if str(uid) in pending:
            e = pending.get(str(uid)) or {}
            _signaler_une_fois(("parti", str(uid)), logging.INFO,
                               "auto_sort : fiche %s ignoree, VA parti (%s)", uid,
                               "salon garde" if e.get("garder") else
                               f"suppression du ticket le {str(e.get('delete_at', '?'))[:16]}")
            continue
        cid = data.get("channel_id") if isinstance(data, dict) else None
        ch = bot.get_channel(int(cid)) if (bot is not None and str(cid or "").isdigit()) else None
        g = getattr(ch, "guild", None)
        if g is not None and str(uid).isdigit() and g.get_member(int(uid)) is None:
            _signaler_une_fois(("absent", str(uid)), logging.WARNING,
                               "auto_sort : fiche %s ignoree, membre absent de %s (ticket %s, "
                               "aucune suppression planifiee)", uid, g.name, getattr(ch, "name", "?"))
            continue
        garde[uid] = data
    return garde


# ─── Le VA parti de Va IG ─────────────────────────────────────────────────
# Proprietaire, 21/10/2026 : « Oui, garder le salon ». Sur Va IG, le salon
# d'un VA parti n'est plus supprime 7 jours apres : sa fiche est marquee
# « parti » (comme les tickets Twitter / Threads, tickets_discord.marquer_parti),
# le salon reste tel quel et un message le dit. Son entree de
# pending_deletions.json reste, sans date (« garder ») : liens_fr.couper_partis
# y lit les partis de Va IG pour couper leur lien -- desactive, jamais
# supprime, rendu s'il revient avec son role de model.

def partis_fr() -> dict:
    """{uid : heure ou son depart a ete constate} des VA partis de Va IG."""
    return {str(u): float(e.get("parti") or 0) for u, e in (load_pending() or {}).items()
            if isinstance(e, dict) and e.get("garder")}


async def marquer_parti_fr(guild, uid, nom, channel_id) -> bool:
    """Le VA a quitte Va IG : fiche marquee, entree gardee pour couper son
    lien, ticket prevenu (sans mention). Rien n'est supprime. Faux s'il
    etait deja marque."""
    uid = str(uid)
    pending = load_pending()
    if refus_illisible(PENDING_DELETIONS_FILE, pending):
        return False      # non note : le ticket recevrait le message chaque heure
    if (pending.get(uid) or {}).get("garder"):
        return False
    quand = int(time.time())
    pending[uid] = {"channel_id": int(channel_id), "guild_id": guild.id,
                    "user_name": str(nom or uid), "parti": quand, "garder": True}
    save_pending(pending)
    users = load_users()
    if isinstance(users.get(uid), dict):
        users[uid]["parti"] = {"quand": quand}
        users[uid].pop("revenu", None)
        save_users(users)
    ch = guild.get_channel(int(channel_id))
    if ch is not None:
        try:
            await ch.send(f"👋 <@{uid}> a quitté le serveur (constaté le **{time.strftime('%d/%m/%Y')}**).\n"
                          "🚫 Son lien est désactivé, pas supprimé : il est réactivable s'il revient.\n"
                          "Ce salon reste tel quel. Il ne compte plus dans les classements.",
                          allowed_mentions=discord.AllowedMentions.none())
        except Exception as e:                               # noqa: BLE001
            log.warning("depart de %s : message non poste dans son ticket (%s)", uid, type(e).__name__)
    log.info("VA %s (%s) parti de %s : salon %s garde, fiche marquee", uid, nom, guild.name, channel_id)
    return True


async def marquer_revenu_fr(guild, member) -> bool:
    """Revenu sur Va IG : la marque « parti » tombe ; son lien revient en
    service avec son role de model (liens_fr.aligner). Faux s'il n'etait pas
    marque parti."""
    uid = str(member.id)
    pending = load_pending() or {}
    e = pending.get(uid)
    if not (isinstance(e, dict) and e.get("garder")):
        return False
    pending.pop(uid, None)
    save_pending(pending)
    users = load_users()
    if isinstance(users.get(uid), dict):
        users[uid].pop("parti", None)
        users[uid]["revenu"] = int(time.time())
        save_users(users)
    ch = guild.get_channel(int(e.get("channel_id") or 0))
    if ch is not None:
        try:
            await ch.send(f"👋 <@{uid}> est de retour sur le serveur. Son lien revient en service "
                          "avec son rôle de model.", allowed_mentions=discord.AllowedMentions.none())
        except Exception as x:                               # noqa: BLE001
            log.warning("retour de %s : message non poste dans son ticket (%s)", uid, type(x).__name__)
    log.info("VA %s revenu sur %s", uid, guild.name)
    return True


async def suivre_departs_fr(bot, guild) -> list:
    """Les VA de Va IG partis sans que on_member_remove le voie (bot arrete,
    ou 3usg, dont l'entree a ete retiree a la main le 21/10/2026) : absents du
    cache, confirmes par Discord (10007 Unknown Member), marques partis. Rend
    les uid marques."""
    deja = partis_fr()
    marques = []
    for uid, f in list((load_users() or {}).items()):
        if not (str(uid).isdigit() and isinstance(f, dict) and f.get("channel_id")):
            continue
        if uid in deja or guild.get_channel(int(f["channel_id"])) is None:
            continue
        if guild.get_member(int(uid)) is not None:
            continue
        try:
            await guild.fetch_member(int(uid))
            continue                  # le cache n'etait pas a jour : il est la
        except discord.NotFound as e:
            if getattr(e, "code", 0) != 10007:
                continue
        except Exception as e:                               # noqa: BLE001
            log.warning("depart de %s non verifie (%s)", uid, type(e).__name__)
            continue
        # son pseudo : liens_fr.aligner retrouve par lui un lien hors registre
        nom = f.get("discord_username")
        if not nom and bot is not None:
            try:
                nom = (bot.get_user(int(uid)) or await bot.fetch_user(int(uid))).name
            except Exception:                                # noqa: BLE001
                nom = None
        if await marquer_parti_fr(guild, uid, nom or uid, f["channel_id"]):
            marques.append(uid)
    return marques


IDENTITIES_CONFIG_FILE = DATA_DIR / "identities_config.json"


def load_identities_config():
    if not IDENTITIES_CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(IDENTITIES_CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_identities_config(cfg):
    IDENTITIES_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    safe_json.write_text(IDENTITIES_CONFIG_FILE, json.dumps(cfg, indent=2, ensure_ascii=False))


def is_identity_active(name):
    cfg = load_identities_config()
    entry = cfg.get(name)
    if isinstance(entry, dict):
        # EN PAUSE (identite_pause, reglee dans le Vault) : hors rotation ET
        # hors des grilles Jailbreak, qui passent toutes par ici.
        if entry.get("pause"):
            return False
        return entry.get("enabled", True)
    return True  # par defaut actif


# Bibliothèque 2 du site : espace 100 % séparé. Ses identités portent ce
# préfixe technique et NE DOIVENT JAMAIS remonter dans Discord (menus, rotation
# des VAs, Jailbreak, salons d'identité).
V2_PREFIX = "v2_"


#: Dernier avertissement « filtre des reserves indisponible ». list_identities
#: est appelee a chaque clic et a chaque autocompletion : sans ce frein, un
#: module casse noierait le journal sous la meme ligne.
_REPLI_RESERVES = {"quand": 0.0}


def list_identities(avec_reserves=False):
    """Toutes les identités existantes (active ou non), SAUF celles de la
    Bibliothèque 2 du site (préfixe v2_) qui n'existent que sur le site.

    SANS LES RESERVES, sauf avec_reserves=True (25/09/2026). Une réserve est
    du contenu partagé par plusieurs models (type_identite.RESERVE) : elle ne
    s'assigne jamais à un VA et n'a pas sa place dans la grille des models.
    Le filtre vit ICI, et pas dans chaque appelant, parce que cette liste est
    la base de toutes les autres côté bot -- grille US, rotation, repli du
    ticket, /setidentite, menus FR, cogs/admin. Posé ailleurs, un seul chemin
    oublié suffisait à donner « blonde » à un VA.

    On filtre sur est_reserve, JAMAIS sur la nature « modèle » : le 12/09 un
    filtre sur la nature a vidé quinze des vingt-deux entrées du menu (voir
    list_active_identities). Une « identité » reste donc dans la liste.

    Repli OUVERT si type_identite ne répond pas, comme est_une_model : la
    liste part sans filtre et le journal le dit. Une réserve de trop dans un
    menu se voit et se corrige ; un bot qui ne propose plus aucune model
    parce qu'un fichier est illisible, non.
    """
    if not IDENTITIES_DIR.exists():
        return []
    noms = sorted(p.name for p in IDENTITIES_DIR.iterdir()
                  if p.is_dir() and not p.name.lower().startswith(V2_PREFIX))
    if avec_reserves:
        return noms
    try:
        import type_identite as _ti
        return _ti.sans_reserves(noms)
    except Exception as e:
        if time.time() - _REPLI_RESERVES["quand"] > 600:
            _REPLI_RESERVES["quand"] = time.time()
            log.warning("list_identities : filtre des reserves indisponible "
                        "(%s: %s) -- liste NON filtree, une reserve peut "
                        "apparaitre dans les menus et la rotation.",
                        type(e).__name__, e)
        return noms


def reserves_hors_liste():
    """Les réserves que list_identities() retire, pour le DIRE à l'écran
    (/identitystatus, /listidentites) au lieu de les faire disparaître.
    Vide si le filtre est en repli : rien n'a alors été retiré."""
    gardees = set(list_identities())
    return [n for n in list_identities(avec_reserves=True) if n not in gardees]


# Identités réservées à Jailbreak : JAMAIS assignées aux VAs Discord (pas de
# salon général, gérées dans le système Jailbreak). La liste est celle du site
# et du Drive : type_identite.JAILBREAK_SEULEMENT.
import type_identite as _type_jb
JAILBREAK_ONLY_IDENTITIES = set(_type_jb.JAILBREAK_SEULEMENT)


def est_une_model(nom) -> bool:
    """Cette entrée est-elle une CRÉATRICE, ou un simple dossier de montage ?

    ELLE NE FILTRE PLUS RIEN DANS CE MODULE, et ce n'est pas un oubli : le
    12/09/2026 le propriétaire a tranché « identité, modèle, c'est la même »,
    donc ni la rotation des VA ni les menus ne la consultent. On la garde
    parce que la distinction, elle, existe toujours côté site (le périmètre
    de Social Analytics s'appuie dessus). Avant de la rebrancher ici : c'est
    le panneau de tri en masse qui écrit « identité » pour tout ce qui n'est
    pas coché, donc sa valeur ne veut PAS dire que quelqu'un l'a décidée.

    Le repli est VRAI, comme is_identity_active juste au-dessus : si le module
    manque ou si le fichier est illisible, on se comporte exactement comme
    avant. Un menu de trop est sans conséquence ; un VA privé de son identité
    parce qu'un fichier n'a pas pu être lu, non.
    """
    try:
        import type_identite as _ti
        return _ti.est_modele(nom)
    except Exception:
        return True


def list_active_identities():
    """Seulement les identités activées (utilisées pour les NOUVELLES assignations).

    Exclut les identités jailbreak-only (jamais assignées aux VAs Discord).

    LA NATURE NE FILTRE PLUS, et c'est un retour en arrière assumé. Elle avait
    été ajoutée ici le 11/09/2026 pour écarter de la rotation les dossiers
    ouverts pour produire des vidéos. Le lendemain, le propriétaire a tranché :
    « identité, modèle, c'est la même ». Et le panneau de tri en masse range en
    « identité » tout ce qui n'est pas coché — une seule sauvegarde a suffi à
    en démoter quinze sur vingt-deux, sans que rien ne le dise. Ce filtre-là
    retirait donc de la rotation des créatrices bien réelles.

    Ne filtre QUE la rotation : un VA déjà rattaché à une identité garde son
    salon et ses accès, ils ne se relisent pas dans cette liste.
    """
    jb = {x.lower() for x in JAILBREAK_ONLY_IDENTITIES}
    return [n for n in list_identities()
            if is_identity_active(n) and n.strip().lower() not in jb]


def pick_next_identity():
    """Pick the next identity based on assignment_mode (round_robin par defaut).
    N'utilise que les identités actives (enabled).
    """
    cfg = load_welcome_config()
    identities = list_active_identities()
    if not identities:
        return None
    mode = cfg.get("assignment_mode", "round_robin")
    if mode == "random":
        return random.choice(identities)
    # Round robin
    pool = cfg.get("rotation_pool", [])
    # Filtrer le pool pour ne garder que les identites actives
    pool = [p for p in pool if p in identities]
    # Si pool vide ou trop petit, recharger avec toutes les identites actives melangees
    if not pool:
        pool = list(identities)
        random.shuffle(pool)
    picked = pool.pop(0)
    cfg["rotation_pool"] = pool
    save_welcome_config(cfg)
    return picked


def _verif_porte(guild):
    """La config de verification du serveur (verif_discord) s'il exige ✅
    Verifie AVANT le ticket (« porte », Va IG depuis le 03/10/2026), sinon None.

    Sur un tel serveur, l'arrivee ne cree plus rien : un ticket et ses droits
    de membre ouvriraient des salons a quelqu'un qui ne s'est pas verifie, et
    l'isolation lui cacherait jusqu'au salon de verification."""
    try:
        import verif_discord as vd
        c = vd.serveur(str(getattr(guild, "id", "") or "")) if getattr(guild, "id", None) else None
    except Exception as e:                                   # noqa: BLE001
        log.warning(f"verification illisible pour {getattr(guild, 'name', '?')} : {e}")
        return None
    return c if c and c.get("porte") and c.get("role_verifie") else None


def models_du_membre(member) -> list:
    """Les models d'un VA d'apres ses ROLES, sur le serveur FR. Proprietaire,
    03/10/2026 : « un role par model », « s'il y a plusieurs roles c'est qu'il
    y a plusieurs models ».

    Un role compte s'il porte le nom d'une categorie du serveur : les
    categories de tickets portent le nom de leur model (find_identity_category)
    -- creer la categorie et le role d'une nouvelle model suffit. Ordre : la
    position du role, du plus haut au plus bas (la premiere est la model
    principale). [] hors serveur FR, ou sans role de model."""
    guild = getattr(member, "guild", None)
    try:
        from cogs.outils import serveur_outils
        if not serveur_outils(guild):
            return []
    except Exception:                                        # noqa: BLE001
        return []
    cats = {str(getattr(c, "name", "")).strip().lower()
            for c in (getattr(guild, "categories", None) or [])}
    roles = [r for r in (getattr(member, "roles", None) or [])
             if str(getattr(r, "name", "")).strip().lower() in cats]
    roles.sort(key=lambda r: -int(getattr(r, "position", 0) or 0))
    out = []
    for r in roles:
        n = str(r.name).strip().lower()
        if n not in out:
            out.append(n)
    return out


def models_tous_serveurs(bot, member) -> list:
    """Les models qui gardent EN SERVICE les liens FR d'un VA de Va IG : ses
    roles sur Va IG (models_du_membre), puis ceux qu'il porte sur les
    serveurs ou le role d'une model s'ecrit dans le pseudo (You FR,
    pseudo_model), avec leur regle a eux.

    Proprietaire, 10/11/2026 : les VA de You FR y travaillent d'autres
    models que sur Va IG (fenoainir : Alicia sur Va IG, Amelia sur You FR).
    Leurs liens Amelia, Emma et Lola, crees a sa demande, etaient coupes
    dans la minute (« role amelia retire ») : seul Va IG etait lu. Un lien
    reste en service si le role est porte sur l'un d'eux. Ne fait qu'AJOUTER
    des models : rien n'est coupe de plus qu'avant."""
    out = list(models_du_membre(member))
    try:
        import pseudo_model as pm
        for g in list(getattr(bot, "guilds", None) or []):
            if g is getattr(member, "guild", None) or not pm.serveur(g):
                continue
            autre = g.get_member(int(getattr(member, "id", 0) or 0))
            if autre is None:
                continue
            for m in pm.models_du_membre(autre, pm.models_du_serveur(g)):
                if m not in out:
                    out.append(m)
    except Exception as e:                                   # noqa: BLE001
        # sans les autres serveurs, la regle d'avant : les roles de Va IG
        log.warning(f"liens FR : roles des autres serveurs illisibles ({type(e).__name__}: {e})")
    return out


def _serveur_fr(guild) -> bool:
    try:
        from cogs.outils import serveur_outils
        return serveur_outils(guild)
    except Exception:                                        # noqa: BLE001
        return False


def identites_du_membre(member, identite=None) -> list:
    """Ses models par les roles ; sans role de model, l'identite de sa fiche.

    Sur le serveur FR, les ROLES font foi : un VA a qui on retire tous ses
    roles n'a plus aucune model -- plus les salons, plus de menu -- sa fiche
    attend qu'on lui en redonne un (proprietaire, 03/10/2026)."""
    if _serveur_fr(getattr(member, "guild", None)):
        return models_du_membre(member)
    return [str(identite).strip().lower()] if identite else []


def models_du_serveur(guild) -> list:
    """Les models du serveur FR : un role ET une categorie du meme nom. []
    ailleurs."""
    if not _serveur_fr(guild):
        return []
    cats = {str(getattr(c, "name", "")).strip().lower()
            for c in (getattr(guild, "categories", None) or [])}
    return sorted({str(r.name).strip().lower() for r in (getattr(guild, "roles", None) or [])
                   if str(r.name).strip().lower() in cats})


def identite_pour_serveur(guild, identite):
    """Sur le serveur FR, une des models du serveur et RIEN d'autre.

    Six VA y sont arrives avec des identites US (themikkiangel, ellieann…) :
    sans categorie ni role, leurs tickets restaient en vrac en haut du
    serveur (constate le 03/10/2026). Une identite hors liste est remplacee
    par la model qui a le moins de VA (au hasard entre les ex aequo).
    Ailleurs, rien ne change."""
    models = models_du_serveur(guild)
    if not models:
        return identite
    if str(identite or "").strip().lower() in models:
        return str(identite).strip().lower()
    charge = {m: 0 for m in models}
    for e in (load_users() or {}).values():
        i = str((e or {}).get("identity") or "").strip().lower() if isinstance(e, dict) else ""
        if i in charge:
            charge[i] += 1
    moins = min(charge.values())
    choix = random.choice([m for m, n in charge.items() if n == moins])
    log.warning(f"[ticket] {getattr(guild, 'name', '?')} : identite « {identite} » hors "
                f"des models du serveur -> {choix}")
    return choix


def role_du_model(guild, identite):
    """Le role d'une model (meme nom que sa categorie), ou None."""
    n = str(identite or "").strip().lower()
    if not n or find_identity_category(guild, n) is None:
        return None
    return discord.utils.find(lambda r: str(r.name).strip().lower() == n,
                              getattr(guild, "roles", None) or [])


#: POLE IG FR/US : un arrivant ne voit RIEN tant que le proprietaire ne lui a
#: pas donne le role d'une model (15/12/2026 : « tant que je lui ai pas mis un
#: role d'une modele », « meme s'il a les trucs crees »). Les salons communs
#: sont fermes a @everyone et ouverts a ces roles par Discord ; reste son salon
#: perso, ouvert a LUI par le ticket -- une autorisation de membre bat tout
#: refus de role, d'ou ce reglage salon par salon. Ces serveurs n'ont pas de
#: categorie par model : models_du_membre y rend toujours [], d'ou les noms.
#: Nouvelle model sur ce serveur : ajouter son role ici.
SANS_MODEL_RIEN_VOIR = {
    1569560463887442022: {"amelia", "emma", "sarah", "julia", "lola", "alicia", "lia"},
}


async def salon_perso_suit_role_model(guild, member) -> None:
    """Ouvre le salon perso du VA s'il a un role de model, le cache sinon
    (serveurs de SANS_MODEL_RIEN_VOIR seulement). Rien sans fiche ni salon."""
    noms = SANS_MODEL_RIEN_VOIR.get(getattr(guild, "id", None))
    if not noms or getattr(member, "bot", False):
        return
    e = load_users().get(str(member.id))
    if not isinstance(e, dict) or not e.get("channel_id"):
        return
    ch = guild.get_channel(int(e["channel_id"]))
    if ch is None:
        return
    voit = any(str(r.name).strip().lower() in noms for r in getattr(member, "roles", []))
    ow = ch.overwrites_for(member)
    if ow.view_channel is voit:
        return
    ow.view_channel = voit
    await ch.set_permissions(
        member, overwrite=ow,
        reason="Role de model pose : salon ouvert" if voit else "Pas de role de model : salon cache")
    log.info(f"salon perso de {member.id} {'ouvert' if voit else 'cache'} (role de model)")


def _verif_config(guild):
    """La config de verification du serveur, porte ouverte ou non ; None si
    le serveur n'en a pas."""
    try:
        import verif_discord as vd
        gid = str(getattr(guild, "id", "") or "")
        return vd.SERVEURS_EXTRA.get(gid) if gid else None
    except Exception:                                        # noqa: BLE001
        return None


def _a_le_role(member, rid) -> bool:
    return any(str(getattr(r, "id", "")) == str(rid) for r in (getattr(member, "roles", None) or []))


def find_identity_category(guild, identity):
    """Trouve la categorie portant le nom de l'identite (case-insensitive)."""
    target = identity.lower().strip()
    for cat in guild.categories:
        if cat.name.lower().strip() == target:
            return cat
    return None


# Salons par identité : chaque identité a plusieurs salons réservés à SES VAs
# (general-X = discussion, banger-X = bangers, exemple-compte-X = exemples).
# Tous suivent le même modèle d'accès (visibles uniquement par les VAs de X + staff).
PER_IDENTITY_PREFIXES = ("general-", "banger-", "exemple-compte-")


def _identity_of_channel(ch_name):
    """Suffixe d'identité si le salon est un salon par-identité
    (general-/banger-/exemple-compte-), sinon None.

    Robuste aux préfixes emoji/séparateurs DANS le nom du salon
    (ex: '💥・banger-amelia', '📸-exemple-compte-lola') : on cherche le
    préfixe n'importe où, pas seulement au début. Accents ignorés.
    """
    import re as _re
    norm = (ch_name or "").lower().replace("é", "e").replace("è", "e")
    for p in PER_IDENTITY_PREFIXES:
        idx = norm.find(p)
        if idx != -1:
            m = _re.match(r"[a-z0-9]+", norm[idx + len(p):])
            if m:
                return m.group(0)
    return None


def _salon_archive(ch) -> bool:
    """Un salon range dans une categorie d'archives (« 🗄️ Archives salons »,
    « 🗄️ Archives tickets »...). Va IG, 03/10/2026 : les general-<model> et
    exemple-compte-<model> y ont ete archives, caches aux VA ; l'entretien des
    10 minutes, qui les reconnait a leur nom, leur redonnait l'acces."""
    cat = getattr(ch, "category", None)
    return cat is not None and "archives" in str(getattr(cat, "name", "")).lower()


#: Ce qu'un salon banger refuse a tout le monde (bots exceptes).
SANS_ECRIRE = dict(send_messages=False, send_messages_in_threads=False,
                   create_public_threads=False, create_private_threads=False,
                   attach_files=False)


def salon_banger(nom) -> bool:
    """« 💥・banger », « 💣・all-banger », « 💥・banger-<model> » et
    « 💥・all-banger-<model> » : des vitrines, seul le bot y poste.

    Le proprietaire, 13/10/2026 : « faut que personne puisse ecrire ». Sur Va
    IG le role de la model refusait deja l'ecriture, mais chaque VA recevait
    « voir + ecrire » a SON nom (sync_general_channel_access, l'entretien des
    10 minutes) : un droit au nom du membre passe devant celui du role. Sur
    Youl4b, aucun reglage : @everyone y ecrivait."""
    import re as _re
    return bool(_re.match(r"(all-)?banger(-[a-z0-9]+)?$", nom_sans_decor(nom)))


def droits_va_salon(ch) -> dict:
    """Les droits d'un VA sur un salon de son identite : il ecrit dans
    general-/exemple-compte-, il ne fait que lire dans les bangers."""
    if salon_banger(getattr(ch, "name", "")):
        return dict(view_channel=True, read_message_history=True, **SANS_ECRIRE)
    return dict(view_channel=True, send_messages=True,
                read_message_history=True, attach_files=True)


async def verrouiller_bangers(guild) -> dict:
    """Ferme l'ecriture des salons banger du serveur (hors archives).

    @everyone, chaque role et chaque membre perdent le droit d'ecrire ; leur
    droit de voir ne bouge pas. Restent libres : le bot lui-meme (il poste les
    bangers ; son droit est pose noir sur blanc, au cas ou il perdrait un jour
    son role admin), les autres bots et les roles d'integration (un bot). Les
    administrateurs du serveur passent outre, Discord ne permet pas mieux.

    UNE modification par salon (edit(overwrites=...)), pas une par membre :
    sur Va IG, environ 30 VA par salon avaient « ecrire » a leur nom, soit
    420 appels au premier passage. Un salon deja ferme ne coute rien."""
    bilan = {"salons": 0, "corriges": 0, "droits": 0, "rates": []}
    moi = getattr(guild, "me", None)
    for ch in getattr(guild, "text_channels", None) or []:
        if not salon_banger(ch.name) or _salon_archive(ch):
            continue
        bilan["salons"] += 1
        avant = dict(ch.overwrites)
        apres = dict(avant)
        cibles = list(avant)
        if guild.default_role not in avant:
            cibles.append(guild.default_role)
        n = 0
        for cible in cibles:
            if cible == moi or getattr(cible, "bot", False):
                continue
            if getattr(cible, "managed", False):
                continue                 # role d'integration : un bot
            ow = avant.get(cible) or discord.PermissionOverwrite()
            if not any(getattr(ow, k) is not False for k in SANS_ECRIRE):
                continue
            ow = discord.PermissionOverwrite(**dict(ow))
            for k, v in SANS_ECRIRE.items():
                setattr(ow, k, v)
            apres[cible] = ow
            n += 1
        if moi is not None:
            ow = avant.get(moi) or discord.PermissionOverwrite()
            voulu = dict(view_channel=True, send_messages=True, attach_files=True,
                         embed_links=True, read_message_history=True)
            if any(getattr(ow, k) is not True for k in voulu):
                ow = discord.PermissionOverwrite(**dict(ow))
                for k, v in voulu.items():
                    setattr(ow, k, v)
                apres[moi] = ow
                n += 1
        if not n:
            continue
        try:
            await ch.edit(overwrites=apres, reason="Banger : personne n'y ecrit")
            bilan["corriges"] += 1
            bilan["droits"] += n
        except Exception as e:                               # noqa: BLE001
            bilan["rates"].append(f"{ch.name}: {type(e).__name__}")
    if bilan["corriges"] or bilan["rates"]:
        log.info("bangers : %d salon(s) fermes a l'ecriture (%d droit(s)), %d echec(s) %s",
                 bilan["corriges"], bilan["droits"], len(bilan["rates"]), bilan["rates"][:5])
    return bilan


def find_identity_channels(guild, identity):
    """Tous les salons par-identité (general/banger/exemple-compte) d'une identité."""
    target = (identity or "").strip().lower()
    if not target:
        return []
    return [ch for ch in getattr(guild, "text_channels", [])
            if _identity_of_channel(ch.name) == target and not _salon_archive(ch)]


def find_general_channel_for_identity(guild, identity):
    """Trouve le salon general-<identity> (case-insensitive, ignore accents)."""
    target = (identity or "").strip().lower()
    if not target:
        return None
    for ch in guild.text_channels:
        norm = ch.name.lower().replace("é", "e").replace("è", "e")
        if not norm.startswith("general-") or _salon_archive(ch):
            continue
        suffix = norm[len("general-"):].strip()
        if suffix == target:
            return ch
    return None


async def sync_general_channel_access(guild, member, identity):
    """Aligne l'acces du VA aux salons par-identite (general-/banger-/exemple-
    compte-X) sur son identite ACTUELLE.

    - Son identite -> view=True (uniquement si pas deja le cas : economise des
      appels API / rate-limit).
    - Une AUTRE identite avec un acces qui traine (grant d'une ancienne
      identite) -> deny EXPLICITE (view=False). Le deny explicite est plus fort
      que de simplement retirer l'overwrite : il neutralise aussi un acces qui
      viendrait d'un role / d'une categorie. C'est ce qui corrige le cas "VA
      emma qui voit encore general-amelia" apres un changement d'identite.
    - identity vide/None (reset, /resetva) -> retire l'overwrite specifique du
      membre sur TOUS les salons par-identite.

    Best-effort (ignore les erreurs). Retourne (granted, revoked) pour le report.

    Serveur au marche unique (You US, You FR, marche_unique) : rien. Les
    salons de model y sont a tous, aucun droit n'y est pose au nom d'un VA.
    """
    if marche_unique(guild):
        return 0, 0
    # Une identite, ou plusieurs : un VA a plusieurs models (roles du serveur
    # FR) voit les salons de CHACUNE, et ceux d'aucune autre.
    if isinstance(identity, str) or identity is None:
        idents = {(identity or "").strip().lower()} - {""}
    else:
        idents = {str(i).strip().lower() for i in identity} - {""}
    ident_lc = ",".join(sorted(idents))
    granted = 0
    revoked = 0
    for ch in guild.text_channels:
        suffix = _identity_of_channel(ch.name)  # general-/banger-/exemple-compte-
        if suffix is None or _salon_archive(ch):
            continue
        try:
            cur = ch.overwrites_for(member)
            if idents and suffix in idents:
                # Son identite -> acces garanti (skip si deja accorde) ; en
                # lecture seule dans les bangers (salon_banger). Un droit
                # d'ecrire qui y traine est retire par verrouiller_bangers.
                if cur.view_channel is not True:
                    await ch.set_permissions(
                        member,
                        **droits_va_salon(ch),
                        reason=f"VA assignee a {suffix} - acces salons identite",
                    )
                    granted += 1
            elif not ident_lc:
                # Reset complet : retire l'overwrite specifique du membre
                if cur.view_channel is not None:
                    await ch.set_permissions(
                        member, overwrite=None, reason="VA reset")
                    revoked += 1
            else:
                # Pas son identite : il ne doit PAS voir ce salon. Si un acces
                # traine (ancienne identite / role) -> deny explicite.
                if cur.view_channel is True:
                    await ch.set_permissions(
                        member, view_channel=False,
                        reason=f"VA n'est pas {suffix} - retire acces salon identite")
                    revoked += 1
        except Exception:
            pass
    return granted, revoked


async def create_va_channel(guild, member, identity):
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        member: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True, attach_files=True
        ),
        guild.me: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, manage_messages=True, attach_files=True
        ),
    }
    base_name = f"va-{member.name}".lower().replace(" ", "-")[:90]
    # Catégorie : si le serveur a une catégorie d'accueil dédiée (ex: "Equipe 1"),
    # on y met TOUS les nouveaux VAs. Sinon, catégorie par identité (comportement
    # historique du serveur principal).
    category = None
    try:
        import guild_features as gf
        _cid = gf.get_va_category_id(guild)
        if _cid:
            _c = guild.get_channel(_cid)
            if isinstance(_c, discord.CategoryChannel):
                category = _c
    except Exception:
        category = None
    if category is None:
        category = find_identity_category(guild, identity)
    try:
        return await guild.create_text_channel(
            name=base_name, overwrites=overwrites, category=category
        )
    except discord.Forbidden:
        return None
    except discord.HTTPException:
        # Catégorie pleine (limite Discord 50 salons) ou autre -> on crée sans catégorie
        try:
            return await guild.create_text_channel(name=base_name, overwrites=overwrites)
        except Exception:
            return None


def _gere_par_role(ch, guild) -> bool:
    """Un salon dont la vue se decide par ROLE : @everyone refuse, un role
    l'accorde (salons de model, d'accueil... du serveur FR, 03/10/2026). Un
    refus au nom du VA y passerait AVANT son role -- un overwrite de membre
    l'emporte -- et le VA de Julia ne verrait plus le salon Julia."""
    try:
        ow = ch.overwrites
        ev = ow.get(guild.default_role)
        if ev is None or ev.view_channel is not False:
            return False
        return any(isinstance(t, discord.Role) and t != guild.default_role
                   and o.view_channel is True for t, o in ow.items())
    except Exception:                                        # noqa: BLE001
        return False


def est_encadrant(member) -> bool:
    """Bot, proprietaire, admin ou porteur d'un role Manager / BOSS : jamais
    isole comme un VA. vectorofm, 🛡️ Manager de Va IG ET VA d'Alicia, avait
    perdu heure-de-post, modele-a-suivre et les vocaux (audit du 20/10/2026)."""
    if getattr(member, "bot", False):
        return True
    guild = getattr(member, "guild", None)
    if guild is not None and getattr(guild, "owner_id", None) == getattr(member, "id", None):
        return True
    try:
        gp = member.guild_permissions
        if gp.administrator or gp.manage_guild or gp.manage_channels:
            return True
    except Exception:                                        # noqa: BLE001
        pass
    return any(k in nom_sans_decor(getattr(r, "name", ""))
               for r in (getattr(member, "roles", None) or []) for k in ("manager", "boss"))


async def debloquer_pour_les_va(salon, raison) -> int:
    """Retire les refus de vue poses au nom des membres (isolation) : /showsalon
    et l'entretien des salons de Va IG (cogs/outils). Un vocal : voir ET
    rejoindre. Rend le nombre de membres debloques."""
    is_voice = isinstance(salon, (discord.VoiceChannel, discord.StageChannel))
    fixed = 0
    for target, ow in list(salon.overwrites.items()):
        if isinstance(target, discord.Member) and ow.view_channel is False:
            try:
                if is_voice:
                    await salon.set_permissions(target, view_channel=True, connect=True, reason=raison)
                else:
                    await salon.set_permissions(target, view_channel=True, reason=raison)
                fixed += 1
            except Exception:                                # noqa: BLE001
                pass
    return fixed


async def _isolate_va_and_grant(guild, member, identity, ticket_channel_id):
    """Isole un VA (anonymat) ET lui (re)donne ses accès.

    Cache TOUS les salons sauf : son ticket + ses salons d'identité
    (general/banger/exemple-compte-X) + les salons extra_visible (warm-up...).
    Puis GRANT explicitement l'accès aux salons extra_visible (sinon ils
    restent invisibles si @everyone est en deny). Idempotent : sûr à rappeler
    à chaque rejoin. Best-effort, ignore les erreurs."""
    cfg = load_welcome_config()
    if not cfg.get("hide_all_channels_from_va", True):
        return
    extra_visible = set(cfg.get("extra_visible_channel_ids", []))
    skip_ids = {ticket_channel_id, *extra_visible}
    for ch in find_identity_channels(guild, identity):
        skip_ids.add(ch.id)
    # le staff n'est pas cache : il recoit seulement les salons d'aide
    for ch in ([] if est_encadrant(member) else guild.channels):
        if ch.id in skip_ids or isinstance(ch, discord.CategoryChannel):
            continue
        if _gere_par_role(ch, guild):
            continue          # son role decide ; un refus a son nom l'ecraserait
        try:
            await ch.set_permissions(member, view_channel=False,
                                     reason="VA isolation - anonymat")
        except Exception:
            pass
    # Grant explicite des salons d'aide (extra_visible) : warm-up, commande-va...
    for cid in extra_visible:
        ech = guild.get_channel(cid)
        if ech and not isinstance(ech, discord.CategoryChannel):
            try:
                await ech.set_permissions(member, view_channel=True,
                                          reason="VA - salon d'aide visible")
            except Exception:
                pass


async def _push_content_menu(bot, channel, identity, member):
    """Poste le menu contenu (boutons reel/story/...) dans le salon d'un VA, en le @pingant.
    Reutilise le helper du UserCog pour rester coherent avec le menu quotidien."""
    if not bot or not channel or not identity:
        return
    try:
        user_cog = bot.get_cog("UserCog")
        if user_cog and hasattr(user_cog, "_post_menu"):
            await user_cog._post_menu(channel, identity, mention_user_id=getattr(member, "id", None))
    except Exception as e:
        log.warning(f"_push_content_menu: {e}")
        return
    # Serveur FR : la ligne epinglee seule, sans avis (lignes_suivent_roles).
    # Un VA sans role encore (ticket neuf) : son role, pose juste apres par
    # donner_role_model, la fera epingler (_apres_roles_models).
    guild = getattr(channel, "guild", None)
    if _serveur_fr(guild):
        try:
            frais = guild.get_member(getattr(member, "id", 0)) or member
            await lignes_suivent_roles(guild, frais, channel, bot, garder_sans_role=True)
        except Exception as e:                               # noqa: BLE001
            log.warning(f"_push_content_menu : ligne non epinglee ({e})")


# ---- Tickets des serveurs US (Youl4b, YouCham) : un dossier par membre ----
# Pas de parcours VA (identité, onboarding, isolation, users.json) : juste
# @pseudo-menu (lecture seule, menu Jailbreak US épinglé en permanence),
# @pseudo-content (le contenu généré arrive là) et @pseudo-numero-mail,
# privés, dans la catégorie TAFF. L'ordre du tuple = ordre de création
# (menu juste au-dessus de content).
#: Six salons par VA. "download" ajoute le 27/08 : le menu de
#: telechargement Instagram y vit en permanence, comme le menu Jailbreak
#: vit dans -menu. "spoofer" ajoute le 27/09 (cogs/spoofer.py),
#: "generateur-de-lien" le 06/10 (cogs/generateur_lien.py).
#:
#: /ticketsall construit son expression a partir de US_TICKET_SUFFIXES : il
#: l'avait ecrite en dur, et un suffixe oublie y comptait chaque salon comme
#: « manquant », ne supprimait jamais un orphelin ni sa categorie.
async def _ensure_dl_panel(bot, ch):
    """Pose le menu de telechargement dans un salon -download. Idempotent.

    La vue vit dans le cog Telechargement : ce fichier ne connait donc ni
    Instagram ni les cookies, il se contente de poser le panneau. Si le cog
    n'est pas charge, on ne fait rien plutot que d'echouer -- le reste du
    provisionnement d'un VA n'a pas a s'arreter pour ca.
    """
    if bot is None or ch is None:
        return
    if salon_de_service(getattr(ch, "name", "")):
        # all-download n'est pas un salon de VA : y poser les panneaux
        # commencerait par vider les messages du bot, donc l'archive.
        print(f"[dl] {getattr(ch, 'name', '?')} est un salon de service : pas de panneaux")
        return
    cog = bot.get_cog("Telechargement")
    if cog is None:
        return
    # Deux panneaux : le compte, puis les options. C'est le cog qui sait les
    # composer -- ce fichier ne connait ni Instagram ni les cookies.
    #
    # poser_panneaux RETIRE d'abord les anciens panneaux du bot : un message
    # Discord est fige, donc une evolution du menu laisserait sinon un panneau
    # perime a cote du neuf, et personne ne saurait lequel fait foi.
    try:
        from cogs.telechargement import poser_panneaux
        await poser_panneaux(cog, ch)
    except Exception as e:
        print(f"[dl] panneaux non poses dans {getattr(ch, 'name', '?')} : {e}")


async def _ensure_gdl_panel(bot, ch):
    """Le panneau du generateur de lien dans un salon -generateur-de-lien
    (cogs/generateur_lien.py). Un salon deja a jour n'est pas touche. Cog
    absent : DIT, pas tu."""
    if bot is None or ch is None or salon_de_service(getattr(ch, "name", "")):
        return
    cog = bot.get_cog("GenerateurLien")
    if cog is None:
        log.warning(f"[gdl] cog absent : pas de panneau dans {getattr(ch, 'name', '?')}")
        return
    try:
        await cog.assurer_panneau(ch)
    except Exception as e:
        print(f"[gdl] panneau non pose dans {getattr(ch, 'name', '?')} : {e}")


async def _ensure_spoof_panel(bot, ch):
    """Le panneau du spoofer dans un salon -spoofer (cogs/spoofer.py). Un
    salon deja a jour n'est pas touche. Cog absent : DIT, pas tu."""
    if bot is None or ch is None or salon_de_service(getattr(ch, "name", "")):
        return
    cog = bot.get_cog("Spoofer")
    if cog is None:
        log.warning(f"[spoofer] cog absent : pas de panneau dans {getattr(ch, 'name', '?')}")
        return
    try:
        await cog.assurer_panneau(ch)
    except Exception as e:
        print(f"[spoofer] panneau non pose dans {getattr(ch, 'name', '?')} : {e}")


#: L ORDRE DE CE TUPLE EST L ORDRE DES SALONS dans la categorie du VA :
#: le reconciliateur les repositionne dans cet ordre exact.
#:
#: "generateur-de-lien" ajoute le 06/10 (cogs/generateur_lien.py : un lien
#: GetMySocial par identite). EN DERNIER expres : Discord cree un salon en
#: fin de dossier, donc les ~35 dossiers existants le recoivent sans qu'un
#: seul salon soit deplace ; place plus haut, _us_ranger aurait repositionne
#: les six salons de chaque dossier. Jamais entre -menu et -spoofer :
#: cogs/spoofer._bien_range veut -spoofer juste apres -menu.
US_TICKET_SUFFIXES = ("menu", "spoofer", "download", "numero-mail", "content",
                      "generateur-de-lien")

#: Salons ou le VA ne fait que CLIQUER (les composants marchent sans le droit
#: d'ecrire) : le bot y pose son panneau et ses messages, rien d'autre ne
#: doit les recouvrir.
US_LECTURE_SEULE = ("menu", "generateur-de-lien", "lien")

#: Le salon du « 📋 Ton menu » de TRUST (lien, page, stats, paiement), en
#: tete du dossier sur les serveurs de guild_features.SALON_LIEN. HORS de
#: US_TICKET_SUFFIXES : Youl4b et les autres n'en ont pas, et /ticketsall,
#: le site et le generateur de lien lisent cette liste-la.
SUFFIXE_LIEN = "lien"

#: Le salon perso d'un VA sur un serveur aux OUTILS COMMUNS (YouCham,
#: guild_features.OUTILS_COMMUNS) : le -content seul. Menu, spoofer, download
#: et numéro y sont des salons communs (outils_communs.py).
SUFFIXES_OUTILS_COMMUNS = ("content",)


def suffixes_us(guild) -> tuple:
    """Les salons qu'un VA doit avoir sur ce serveur US : le dossier complet
    (US_TICKET_SUFFIXES) sur Youl4b, le -content seul sur un serveur aux
    outils communs. /ticketsall et completer_dossiers_us la lisent : sans elle,
    ils recreaient sur YouCham les quatre salons d'outils de chaque VA."""
    try:
        import guild_features as _gf
        if _gf.outils_communs(guild):
            return SUFFIXES_OUTILS_COMMUNS
    except Exception as e:                                   # noqa: BLE001
        log.warning("suffixes_us : serveur illisible (%s: %s), dossier complet",
                    type(e).__name__, e)
    return US_TICKET_SUFFIXES


def gdl_ouvert(base) -> bool:
    """Le salon -generateur-de-lien a-t-il sa place dans ce dossier ? La regle
    vit dans liens_identite_us.dossier_ouvert (mise en service par etapes).
    Module absent ou en panne : NON, et dit -- un salon ouvert par erreur
    dans les ~35 dossiers se voit, un salon pas encore ouvert non."""
    try:
        import liens_identite_us as _liu
        return bool(_liu.dossier_ouvert(base))
    except Exception as e:
        print(f"[gdl] ouverture du salon dans {base} inconnue : {type(e).__name__}: {e}", flush=True)
        return False


def _salon_voulu(base, suffix) -> bool:
    """Ce salon doit-il exister dans le dossier `base` ? Tous les suffixes
    oui, sauf -generateur-de-lien tant qu'il n'est pas ouvert a ce dossier."""
    return suffix != "generateur-de-lien" or gdl_ouvert(base)


#: Noms gardes en memoire par _us_norm et nom_sans_decor. Le recap des numeros
#: relit le nom de TOUS les salons de TOUS les serveurs a chaque tour : ce
#: calcul, refait pour rien, etait dans pres d'une centaine des 197 gels du
#: recap releves fin 12/2026. Le resultat ne depend que du nom ; un salon renomme
#: est un autre nom.
NOMS_EN_MEMOIRE = 16384


@functools.lru_cache(maxsize=NOMS_EN_MEMOIRE)
def _us_norm(nm):
    """Normalise un nom de salon pour comparaison : minuscules, NFKC, TOUS les
    tirets sosies unicode ramenés au '-' ASCII, caractères invisibles retirés.
    Sans ça, un salon créé À LA MAIN avec un tiret spécial (‑ – — etc., fréquent
    depuis iPhone) ressemble au nôtre à l'écran mais ne matche jamais par == ,
    et le bot recrée un doublon à chaque run."""
    import re as _re
    import unicodedata as _ud
    nm = _ud.normalize("NFKC", (nm or "")).strip().lower()
    nm = _re.sub(r"[​‌‍﻿]", "", nm)          # zéro-largeur
    nm = _re.sub(r"[‐‑‒–—―−]", "-", nm)  # tirets
    nm = nm.replace(".", "")             # Discord strippe les points des salons
    # homoglyphes cyrilliques/grecs (un « а » russe est INVISIBLE à l'œil)
    nm = nm.translate(_US_CONFUSABLES)
    return nm


#: Salons de SERVICE du serveur US : ils finissent comme un ticket sans en
#: être un. « all-download » reçoit la copie de chaque téléchargement des VA
#: (demande du propriétaire, 26/09/2026 : « c'est surtout pour stocker les
#: vidéos de mon côté »). Son nom finit par « -download » : /ticketsall le
#: prenait pour le salon d'un VA parti et l'aurait SUPPRIMÉ avec toute
#: l'archive, et poser_panneaux y aurait vidé les messages du bot. Tout salon
#: « all-… » est réservé de la même façon.
PREFIXES_SALONS_SERVICE = ("all-",)


@functools.lru_cache(maxsize=NOMS_EN_MEMOIRE)
def nom_sans_decor(nom) -> str:
    """Le nom normalise, sans ce qu'on ajoute DEVANT a la main (emoji, « ・ »).

    LA cle de tous les salons et dossiers de VA (create_us_tickets,
    completer_dossiers_us, /ticketsall, cogs/spoofer) : deux normalisations
    faisaient doubler par l'entretien un « 🎭・bob-spoofer » renomme a la
    main, puis supprimer l'un des deux par /ticketsall.

    Le proprietaire a renomme « all-download » en « ⬇️・all-download » : plus
    rien ne le reconnaissait. Les copies des telechargements ne partaient plus
    (« aucun salon all-download », journal du 26/09), /ticketsall l'aurait pris
    pour le salon d'un VA parti -- et supprime avec l'archive."""
    import re as _re
    return _re.sub(r"^[^a-z0-9_-]+", "", _us_norm(nom))


def salon_de_service(nom) -> bool:
    """Vrai pour un salon de service (« all-download »…), jamais un ticket."""
    return nom_sans_decor(nom).startswith(PREFIXES_SALONS_SERVICE)


_US_CONFUSABLES = str.maketrans({
    "а": "a", "е": "e", "о": "o", "с": "c", "р": "p", "х": "x", "у": "y",
    "і": "i", "ѕ": "s", "ј": "j", "ԁ": "d", "ь": "b", "к": "k", "м": "m",
    "т": "t", "н": "h", "в": "b",
    "α": "a", "ο": "o", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ρ": "p",
    "τ": "t", "υ": "u", "β": "b",
})


def _us_base(member):
    """Base des salons/dossiers d'un membre = son username Discord sanitisé.
    ⚠️ PAS de point dans la base : Discord SUPPRIME les points des noms de
    salons ('laboule.8-menu' devient 'laboule8-menu') -> avec un point, le bot
    ne retrouvait jamais le salon créé et le recréait en boucle (cause RÉELLE
    de la saga laboule8). ⚠️ Si le membre CHANGE de pseudo, la base change :
    ses anciens salons deviennent des orphelins (nettoyés par /ticketsall)."""
    import re as _re
    return _re.sub(r"[^a-z0-9_-]", "", (member.name or "").lower()) or f"user{member.id % 100000}"


def _us_ticket_name(member, suffix):
    return f"{_us_base(member)}-{suffix}"


async def _us_member_category(guild, member):
    """Dossier (catégorie) personnel du membre — créé au besoin. Visible par
    LUI seul (+ staff/admin), ses 3 salons vivent dedans."""
    base = _us_base(member)
    cat = discord.utils.find(
        lambda c: nom_sans_decor(c.name) == base, guild.categories)
    if cat is None:
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(view_channel=True),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True,
                manage_channels=True, manage_messages=True),
        }
        cat = await guild.create_category(
            base, overwrites=overwrites, reason="Dossier tickets US du membre")
    return cat


# --------------------------------------------------------------------------
# Roles de marche : @Jailbreak FR / @Jailbreak US, poses d'apres le marche de
# l'IDENTITE du VA (data/identity_market.json, le meme drapeau que le site).
# « hoist » : Discord regroupe alors les membres par role dans la liste de
# droite — c'est tout l'interet, voir qui bosse sur quoi d'un coup d'oeil.
ROLES_MARCHE = {"fr": "Jailbreak FR", "us": "Jailbreak US"}
#: Les serveurs SANS role Jailbreak, et leur marche. Va IG (proprietaire,
#: 13/10/2026 : « y a des mecs avec un role jailbreak, faut leur remove ») :
#: 151 VA l'avaient, pose a chaque ticket. Le menu ne s'y ouvre plus par le
#: role (cogs/user._jb_can_use : ses models), et le marche d'un VA est celui
#: du serveur (cogs/user.marche_du_membre) : sans ca, un VA sans role passait
#: en menu US.
SANS_ROLE_JAILBREAK = {1505418484052394004: "fr"}
# You US et You FR (10/11/2026) : un marche pour tout le serveur, lu dans
# guild_features.MARCHE_SERVEUR -- leurs ids ne sont pas recopies ici. Meme
# regle que Va IG : aucun role Jailbreak a poser, le menu suit le serveur.
try:
    import guild_features as _gf_marches
    SANS_ROLE_JAILBREAK.update(
        {int(_g): _m for _g, _m in _gf_marches.MARCHE_SERVEUR.items()})
except Exception as _e:                                      # noqa: BLE001
    # Dit, pas tu : sans cette table, You FR recevrait le menu US.
    log.error("marches par serveur illisibles (%s: %s) : You FR et You US "
              "retombent sur le marche des roles", type(_e).__name__, _e)
NOMS_ROLES_JAILBREAK = ("jailbreak", "jailbreak fr", "jailbreak us")


def marche_unique(guild) -> bool:
    """Un serveur ou tout le monde travaille le meme marche (You US, You FR :
    guild_features.MARCHE_SERVEUR). Personne n'y a UNE model a lui : aucun
    salon n'y est reserve aux VA d'une identite."""
    try:
        import guild_features as _gf
        return _gf.marche_serveur(guild) is not None
    except Exception:                                        # noqa: BLE001
        return False


async def _role_marche(guild, marche):
    nom = ROLES_MARCHE[marche]
    r = discord.utils.find(
        lambda x: (x.name or "").strip().lower() == nom.lower(), guild.roles)
    if r is not None:
        return r
    try:
        return await guild.create_role(
            name=nom, hoist=True,
            colour=(discord.Color.blurple() if marche == "fr"
                    else discord.Color.red()),
            reason="Marche des VA (identite FR / US)")
    except Exception as e:
        log.warning(f"_role_marche {nom}: {e}")
        return None


async def appliquer_roles_marche(guild, membre=None):
    """Aligne les roles de marche sur l'identite de chaque VA.

    `membre` : ne traiter que celui-la (a l'assignation d'une identite).
    Retourne (poses, retires, sans_identite)."""
    if guild is None or getattr(guild, "id", None) in SANS_ROLE_JAILBREAK:
        # pas de role de marche ici : ni pose, ni creation du role
        return (0, 0, 0)
    try:
        import marche as mk
    except Exception:
        return (0, 0, 0)
    users = load_users()
    roles = {}
    for m in ("fr", "us"):
        roles[m] = await _role_marche(guild, m)
    if not any(roles.values()):
        return (0, 0, 0)
    poses = retires = sans = 0
    cibles = [membre] if membre is not None else None
    if cibles is None:
        cibles = []
        for uid in users:
            try:
                m = guild.get_member(int(uid))
            except Exception:
                m = None
            if m is not None:
                cibles.append(m)
    for m in cibles:
        rec = users.get(str(m.id))
        ident = (rec.get("identity") if isinstance(rec, dict) else rec) or ""
        if not ident:
            sans += 1
            continue
        bon = mk.de(ident)
        garder, jeter = roles.get(bon), roles.get("us" if bon == "fr" else "fr")
        try:
            if garder is not None and garder not in m.roles:
                await m.add_roles(garder, reason=f"identite {ident} -> {bon.upper()}")
                poses += 1
            if jeter is not None and jeter in m.roles:
                await m.remove_roles(jeter, reason="changement de marche")
                retires += 1
        except Exception as e:
            log.warning(f"roles marche {m}: {e}")
        await asyncio.sleep(0.4)          # on menage l'API
    return (poses, retires, sans)


async def retirer_roles_jailbreak(guild) -> dict:
    """Retire les roles Jailbreak a tous ceux qui les ont, sur un serveur de
    SANS_ROLE_JAILBREAK. Les roles eux-memes restent (rien n'est supprime) ;
    un role remis a la main repart au passage suivant. Bots epargnes."""
    bilan = {"retires": 0, "rates": []}
    if getattr(guild, "id", None) not in SANS_ROLE_JAILBREAK:
        return bilan
    for m in list(getattr(guild, "members", None) or []):
        if getattr(m, "bot", False):
            continue
        jb = [r for r in getattr(m, "roles", []) or []
              if (getattr(r, "name", "") or "").strip().lower() in NOMS_ROLES_JAILBREAK]
        if not jb:
            continue
        try:
            await m.remove_roles(*jb, reason="Plus de role Jailbreak sur ce serveur")
            bilan["retires"] += 1
        except Exception as e:                               # noqa: BLE001
            bilan["rates"].append(f"{m.id}: {type(e).__name__}")
        await asyncio.sleep(0.4)          # on menage l'API
    if bilan["retires"] or bilan["rates"]:
        log.info("roles Jailbreak retires sur %s : %d membre(s), %d echec(s) %s",
                 guild.id, bilan["retires"], len(bilan["rates"]), bilan["rates"][:5])
    return bilan


def _proprio_du_salon(channel):
    """La personne a qui appartient ce salon prive : celle qui a une
    autorisation nominative dessus (les salons -menu sont prives)."""
    try:
        for cible, _perm in (channel.overwrites or {}).items():
            if isinstance(cible, discord.Member) and not cible.bot:
                return cible
    except Exception:
        pass
    return None


def marche_du_salon(channel) -> str:
    """Le marche des models a servir dans un salon -menu : « fr » ou « us ».

    Celui du PROPRIETAIRE du salon : chaque -menu appartient a une seule
    personne, on peut donc lui servir SES models (role Jailbreak FR/US).
    Repli sur le marche du SERVEUR, pas sur « us » en dur : depuis que la
    commande marche aussi sur le serveur principal, un salon dont le
    proprietaire n'est pas retrouve recevait la liste des models US.

    UNE regle pour tous : _ensure_us_menu (qui pose le menu), maj_menu_marche
    (qui le redessine) et la conversion d'un ancien menu au clic
    (cogs/user.py). maj_menu_marche avait sa propre variante, repliee sur
    « us » : le meme salon FR sans proprietaire recevait des models FR a la
    pose et US au rafraichissement.

    SALONS -menu SEULEMENT. Ailleurs (un #jailbreak partage), la premiere
    autorisation nominative n'est pas un proprietaire : un manager sans role
    de marche y faisait passer le menu du serveur FR en models US. La
    conversion au clic ne l'appelle donc que pour un -menu
    (_jb_marche_ancien_menu)."""
    try:
        import guild_features as _gf
        marche = "us" if _gf.is_us_guild(channel.guild) else "fr"
    except Exception:
        marche = "us"
    try:
        from cogs.user import marche_du_membre
        proprio = _proprio_du_salon(channel)
        if proprio is not None:
            marche = marche_du_membre(proprio)
    except Exception:
        pass
    return marche


def _kw_menu_models(emb, view) -> dict:
    """Les arguments d'envoi du menu des models. Depuis les « menus de 10 »
    (format V2), jailbreak_us_menu(_async) rend (None, vue) : le texte est
    dans la vue, et un V2 n'admet ni embed ni texte a cote. Un embed rendu
    (ancien format, bancs d'essai) part comme avant."""
    return {"view": view} if emb is None else {"embed": emb, "view": view}


async def _ensure_us_menu(bot, channel, etat=None, modele=None):
    """Poste (et épingle) le menu Jailbreak US dans un salon -content s'il n'y est
    pas déjà (détection via les messages épinglés du bot). Idempotent.

    `etat` (dict, facultatif) recoit etat["general"] : True si le ✨ General
    est en place, False s'il n'a pas pu etre pose, None si on n'y a pas
    touche. Le retour, lui, reste un booleen : l'appelant le teste tel quel
    (numeros, /resetmenus), un tuple serait toujours « vrai ».

    UNE MODEL TOUJOURS CHOISIE (26/09/2026) : ce qui est pose ou repose
    montre la model du salon -- la derniere choisie, lue dans le panneau
    AVANT qu'il soit supprime, sinon la premiere du menu
    (cogs/user.py _jb_modele_du_salon) -- au lieu de « 🔢 5 » seul ; le menu
    l'affiche choisie sur le serveur US (hors US, il garde son intitule :
    _jb_menu_garde_choix). Un salon deja en place dont le panneau attend encore
    (« _ ») est rempli (_jb_salon_remplir). `modele` : (model, quantite,
    source) deja lus par l'appelant -- reset_us_menu les lit avant de
    purger le salon, ou il n'y aurait plus rien a lire.

    Les notifications « … a epingle un message » du salon sont retirees en
    fin de passage (_jb_notifs_epingle_retirer)."""
    if isinstance(etat, dict):
        etat["general"] = None
    if bot is None or channel is None:
        return False
    try:
        ucog = bot.get_cog("UserCog")
        if ucog is None or not hasattr(ucog, "jailbreak_us_menu"):
            return False
        try:
            pins = await channel.pins()
        except Exception:
            pins = []
        # Les TROIS messages doivent rester dans l'ordre : menu (choix de la
        # model), PUIS panneau d'actions, PUIS « ✨ General ». Si le panneau
        # est plus ancien que le menu (menu reposte apres coup), l'ordre est
        # inverse a l'ecran -> on repart de zero pour les deux, et le General
        # suit (voir _a_refaire).
        _menu = _panneau = _general = None
        from cogs.user import _est_panneau_actions, _est_general, _est_menu_models
        _moi = getattr(bot.user, "id", 0)
        for p in pins:
            if p.author.id != _moi:
                continue
            # Le panneau d'actions AVANT le test des embeds : en V2 il n'en a
            # plus (il se reconnait a ses custom_id, ou a la ligne-marque des
            # panneaux deja postes). L'ignorer ici, c'est ne jamais le voir :
            # le General n'etait plus repose, et un salon dans le desordre
            # n'etait plus remis dans l'ordre.
            if _est_panneau_actions(p):
                if _panneau is None:
                    _panneau = p
                continue
            # Le General non plus n'a plus d'embed en V2 : reconnu sous TOUS
            # ses formats (custom_id jbg:, ou sa marque -- jamais son titre),
            # et AVANT le titre du menu -- l'ancien menu est reconnu a
            # « Jailbreak » dans son titre ; si un jour le titre d'un ancien
            # General contenait ce mot, il serait pris pour le menu et le
            # vrai menu ne serait plus jamais repose.
            if _est_general(p, _moi):
                if _general is None:
                    _general = p
                continue
            # Le menu des models, dans TOUS ses formats : l'ancien (embed au
            # titre « … Jailbreak … ») et le V2 « menus de 10 », sans embed
            # ni texte, reconnu a ses custom_id (ou a la ligne-marque de ceux
            # deja postes). Tester le seul embed, c'etait ne plus voir le
            # menu V2 : un second serait pose a chaque passage.
            if _est_menu_models(p, _moi) and _menu is None:
                _menu = p
        from cogs.user import (_jb_modele_du_salon, _jb_salon_remplir,
                               _jb_notifs_epingle_retirer, _jb_epingler)
        # Marche du PROPRIETAIRE du salon, sinon du serveur (marche_du_salon).
        marche = marche_du_salon(channel)
        if _menu is not None and (_panneau is None or _panneau.id > _menu.id):
            # Deja en place, dans le bon ordre. C'est le cas de TOUS les
            # salons existants : sans cet appel, aucun ne recevrait jamais le
            # General. Sans panneau, rien a faire ici : le premier clic sur
            # une model recree le panneau puis repose le General dessous.
            if _panneau is not None:
                _g = await _ensure_us_general(bot, channel, apres=_panneau,
                                              epingles=pins)
                if isinstance(etat, dict):
                    etat["general"] = _g
                # Un panneau qui attend encore (« _ »), ou sur une model qui
                # n'est plus proposee : sur la model du salon, avec le
                # General et le menu. Panneau deja sur une model proposee :
                # seul un General en attente le rejoint ; aucun appel sinon.
                await _jb_salon_remplir(bot, channel, pins, marche, menu=_menu)
            await _jb_notifs_epingle_retirer(channel, quoi="_ensure_us_menu")
            return True
        # La model du salon, lue AVANT de supprimer quoi que ce soit : le
        # panneau a refaire la porte encore.
        if modele is None:
            modele = _jb_modele_du_salon(channel, pins, marche, _moi)
        _model, _qty = modele[0], modele[1]
        # Deux cas a reprendre : ordre inverse, OU menu absent alors qu'un
        # panneau existe (le menu se poserait APRES -> inverse a l'ecran).
        _a_refaire = [m for m in
                      ((_menu, _panneau) if (_menu is not None and _panneau is not None
                                             and _panneau.id < _menu.id)
                       else ((_panneau,) if _menu is None and _panneau is not None else ()))
                      if m is not None]
        # Arrive ici, le menu est TOUJOURS reposte : un General deja present
        # se retrouverait au-dessus de lui. On le refait donc avec le reste.
        if _general is not None:
            _a_refaire.append(_general)
        if _a_refaire:
            for _m in _a_refaire:
                try:
                    await _m.delete()
                except Exception:
                    pass
            # Les ids memorises pointent sur des messages qu'on vient de
            # supprimer : un clic les chercherait en vain (un appel reseau
            # perdu dans les 3 s de Discord). Un seul point d'oubli pour les
            # deux fichiers, dans cogs/user.py.
            try:
                from cogs.user import _jb_panneaux_oublier
                _jb_panneaux_oublier(channel.id)
            except Exception as e:
                log.warning("_ensure_us_menu %s : ids des panneaux non oublies "
                            "(%s: %s)", getattr(channel, "name", "?"),
                            type(e).__name__, e)
        # PP des models dans les menus (emojis serveur, créés une seule fois)
        # Le menu n'affiche la model du salon que sur le serveur US, ou le
        # panneau epingle suit les clics (_jb_menu_garde_choix) : ailleurs
        # un choix ouvre un panneau ephemere, et une model affichee ne
        # pourrait plus etre re-choisie.
        from cogs.user import _jb_menu_garde_choix
        _choisie = (None if _model == "_" or not _jb_menu_garde_choix(channel)
                    else _model)
        try:
            emb, view = await ucog.jailbreak_us_menu_async(channel.guild, marche,
                                                           choisie=_choisie)
        except Exception as e:
            log.warning("_ensure_us_menu %s : menu sans PP creees (%s: %s)",
                        getattr(channel, "name", "?"), type(e).__name__, e)
            # Le repli garde les PP deja presentes et la phrase d'acces
            # du serveur : il a besoin du serveur.
            emb, view = ucog.jailbreak_us_menu(marche, guild=channel.guild,
                                               choisie=_choisie)
        msg = await channel.send(**_kw_menu_models(emb, view))
        try:
            await _jb_epingler(msg, channel, "menu des models")
        except Exception:
            pass
        await _ensure_us_panel(bot, channel, modele=(_model, _qty))
        # Le General se pose SOUS le panneau d'actions : on lui donne l'id
        # que _ensure_us_panel vient de memoriser (panneau retrouve ou cree).
        try:
            from cogs.user import _jb_panel_ids
            _id_panneau = _jb_panel_ids().get(str(channel.id))
        except Exception:
            _id_panneau = None
        _g = await _ensure_us_general(bot, channel, apres=_id_panneau,
                                      model=_model)
        if isinstance(etat, dict):
            etat["general"] = _g
        await _jb_notifs_epingle_retirer(channel, quoi="_ensure_us_menu")
        return True
    except Exception as e:
        log.warning(f"_ensure_us_menu: {e}")
        return False


async def maj_menu_marche(bot, channel, marche=None):
    """Remplace le contenu du message de menu deja epingle par celui du
    marche demande. On EDITE : reposter laisserait deux menus dans le salon.

    Le menu est reconnu dans ses DEUX formats (_est_menu_models) ; un ancien
    menu (embed) passe en « menus de 10 » par cette edition, avec le repli
    d'un nouveau menu -- et l'ordre du salon remis -- si Discord refuse
    (_jb_menu_models_editer).

    UNE MODEL TOUJOURS CHOISIE (26/09/2026) : le menu redessine affiche la
    model du salon (la derniere choisie encore proposee, sinon la premiere,
    _jb_modele_du_salon) -- serveur US seulement, _jb_menu_garde_choix ; un panneau qui attend encore (« _ ») ou qui
    montre une model plus proposee -- en pause, passee a l'autre marche,
    supprimee -- passe sur elle, avec le General (_jb_salon_remplir). Sans
    panneau, le menu n'affiche rien de choisi : il n'y a rien a montrer
    dessous. Les notifications « … a epingle un message » sont retirees."""
    if bot is None or channel is None:
        return False
    try:
        ucog = bot.get_cog("UserCog")
        if ucog is None:
            return False
        if marche is None:
            marche = marche_du_salon(channel)
        from cogs.user import (_est_menu_models, _est_panneau_actions,
                               _jb_menu_models_editer, _jb_modele_du_salon,
                               _jb_salon_remplir, _jb_notifs_epingle_retirer,
                               _jb_epingler, _jb_menu_garde_choix)
        _moi = getattr(bot.user, "id", 0)
        # Les epingles d'ABORD : la model a afficher se lit dans le panneau.
        epingles = await channel.pins()
        _a_panneau = any(_est_panneau_actions(p, _moi) for p in epingles)
        # Hors serveur US, le menu garde son intitule (_jb_menu_garde_choix) :
        # sans ca, chaque rafraichissement le remettait sur la model du
        # panneau epingle, que les clics la-bas ne changent pas.
        _model = (_jb_modele_du_salon(channel, epingles, marche, _moi)[0]
                  if _a_panneau and _jb_menu_garde_choix(channel) else "_")
        _choisie = None if _model == "_" else _model
        try:
            emb, view = await ucog.jailbreak_us_menu_async(channel.guild, marche,
                                                           choisie=_choisie)
        except Exception as e:
            log.warning("maj_menu_marche %s : menu sans PP creees (%s: %s)",
                        getattr(channel, "name", "?"), type(e).__name__, e)
            # Le repli garde les PP deja presentes et la phrase d'acces
            # du serveur : il a besoin du serveur.
            emb, view = ucog.jailbreak_us_menu(marche, guild=channel.guild,
                                               choisie=_choisie)
        for m in epingles:
            if not _est_menu_models(m, _moi):
                continue
            if emb is not None:
                await m.edit(embed=emb, view=view)
                return True
            etat = await _jb_menu_models_editer(bot, channel, m, view)
            if etat == "edite":
                # Menu edite sur place : le panneau et le General suivent
                # s'ils attendaient encore. « repose » : le repli a deja
                # repose le panneau sur la model du salon.
                await _jb_salon_remplir(bot, channel, epingles, marche)
            if etat != "absent":
                await _jb_notifs_epingle_retirer(channel, quoi="maj_menu_marche")
                return True
            break                              # supprime entre-temps : on repose
        # Pas de menu. Un panneau d'actions en place : le menu posé maintenant
        # arriverait SOUS lui -- _ensure_us_menu repose les trois dans
        # l'ordre. Sinon, comme avant : le menu seul.
        if _a_panneau:
            return await _ensure_us_menu(bot, channel)
        msg = await channel.send(**_kw_menu_models(emb, view))
        try:
            await _jb_epingler(msg, channel, "menu des models")
        except Exception:
            pass
        await _jb_notifs_epingle_retirer(channel, quoi="maj_menu_marche")
        return True
    except Exception as e:
        log.warning(f"maj_menu_marche: {e}")
        return False


#: Repos entre deux editions de menu. Discord repond 429 bien avant qu on
#: ait fini un parc de plusieurs dizaines de salons.
PAUSE_ENTRE_SALONS_S = 1.2


async def rafraichir_menus_jailbreak(bot, raison=""):
    """Repasse sur TOUS les menus Jailbreak epingles et les redessine.

    Un message Discord ne se redessine pas tout seul : le libelle d un bouton
    est cuit au moment de l envoi. Cocher une pastille sur le site ne changeait
    donc rien aux menus deja poses — il fallait relancer /resetmenus a la main
    apres chaque coche, et on l oubliait.

    On EDITE le message epingle (maj_menu_marche), on ne repose pas : reposter
    laisserait deux menus dans le salon et ferait remonter le message tout en
    bas, loin des epingles.

    Le marche de chaque salon est celui de son PROPRIETAIRE, decide par
    maj_menu_marche : un salon FR garde ses models FR, ce passage ne doit
    surtout pas uniformiser tout le monde sur US.

    Une pause entre deux salons : sur le serveur US il y a un -menu par VA,
    donc quelques dizaines d editions a la suite. Sans elle, Discord repond
    429 et la moitie du parc garde ses vieux libelles sans un mot. Elle est
    reglable pour que le banc d essai n ait pas a attendre une minute.
    """
    if bot is None:
        return {"salons": 0, "faits": 0, "rates": 0}
    faits = rates = vus = 0
    for guild in list(getattr(bot, "guilds", []) or []):
        for ch in list(getattr(guild, "text_channels", []) or []):
            if not str(getattr(ch, "name", "")).endswith("-menu"):
                continue
            vus += 1
            try:
                if await maj_menu_marche(bot, ch):
                    faits += 1
                else:
                    rates += 1
            except Exception as e:
                rates += 1
                log.warning(f"rafraichir_menus_jailbreak {ch.name}: {e}")
            await asyncio.sleep(PAUSE_ENTRE_SALONS_S)
    log.info("menus Jailbreak redessines (%s) : %d/%d salon(s), %d echec(s)",
             raison or "sans raison donnee", faits, vus, rates)
    return {"salons": vus, "faits": faits, "rates": rates}


#: Un seul rafraichissement en vol, et pas un par coche. Le proprietaire coche
#: quatre pastilles sur six models d affilee : sans ce garde-fou, ce sont six
#: passages complets sur tout le parc qui se marchent dessus. Le dernier appel
#: gagne, et il part apres un court repos — le temps que la salve se termine.
_REFRESH = {"tache": None, "quand": 0.0}
DELAI_REGROUPEMENT_S = 8.0


def demander_rafraichissement(bot, raison="", delai=None):
    """Programme UN redessinage des menus, en regroupant les demandes proches.

    Appelee depuis le site, donc depuis un autre thread : elle ne fait que
    poser la tache sur la boucle du bot et rend la main tout de suite. Le site
    ne doit jamais attendre Discord pour repondre a un clic.
    """
    if bot is None:
        return False
    boucle = getattr(bot, "loop", None)
    if boucle is None or not boucle.is_running():
        return False
    attente = DELAI_REGROUPEMENT_S if delai is None else float(delai)

    async def _plus_tard():
        try:
            await asyncio.sleep(attente)
            await rafraichir_menus_jailbreak(bot, raison=raison)
        except asyncio.CancelledError:
            pass                      # une demande plus recente a pris la main
        except Exception as e:
            log.warning(f"demander_rafraichissement: {e}")

    def _poser():
        ancienne = _REFRESH.get("tache")
        if ancienne is not None and not ancienne.done():
            ancienne.cancel()
        _REFRESH["tache"] = boucle.create_task(_plus_tard())

    try:
        boucle.call_soon_threadsafe(_poser)
        return True
    except Exception as e:
        log.warning(f"demander_rafraichissement (pose): {e}")
        return False


async def _ensure_us_panel(bot, channel, modele=None):
    """Second message PERMANENT : le panneau d'actions, qui suit la model
    choisie dans le menu du dessus. Les deux restent affiches en
    permanence — avant, le panneau etait ephemere et disparaissait.

    Pose, il montre la model du salon (26/09/2026) : `modele` = (model,
    quantite) donnes par l'appelant, sinon lus dans les epingles
    (_jb_modele_du_salon : la derniere choisie encore proposee, sinon la
    premiere du menu). « _ » (la quantite seule) ne reste que pour un menu
    sans aucune model."""
    if bot is None or channel is None:
        return False
    try:
        from cogs.user import (_jb_panel, _jb_panel_set, _est_panneau_actions,
                               _jb_modele_du_salon, _jb_panneau_noter_pose,
                               _jb_epingler)
        _moi = getattr(bot.user, "id", 0)
        epingles = []
        try:
            epingles = await channel.pins()
            for m in epingles:
                # Les deux formats : un ancien panneau (embed) reste celui du
                # salon jusqu'a ce qu'un clic le convertisse en V2 ; en
                # reposer un second ici laisserait deux panneaux.
                if _est_panneau_actions(m, _moi):
                    _jb_panel_set(channel.id, m.id)
                    return True                   # deja en place
        except Exception as e:
            log.warning("_ensure_us_panel %s : epingles illisibles (%s: %s)",
                        getattr(channel, "name", "?"), type(e).__name__, e)
        if modele is None:
            modele = _jb_modele_du_salon(channel, epingles, moi=_moi)
        _model, _qty = modele[0], modele[1]
        # Format « Components V2 » : une vue, sans embed ni texte a cote.
        view = _jb_panel(bot.get_cog("UserCog"), _model, _qty,
                         guild=getattr(channel, "guild", None))
        msg = await channel.send(view=view)
        _jb_panel_set(channel.id, msg.id)
        # Ce que le panneau montre : un sous-menu d'une autre model sera
        # refuse, comme apres un clic (serveur US seulement, ou le panneau
        # epingle suit les clics).
        _jb_panneau_noter_pose(channel, _model, _qty)
        try:
            await _jb_epingler(msg, channel, "panneau US")
        except Exception:
            pass
        return True
    except Exception as e:
        log.warning(f"_ensure_us_panel: {e}")
        return False


# (FOOTER_GENERAL a disparu : ce fichier recopiait la marque du ✨ General
#  et la cherchait dans le seul pied d'embed. Le General V2 n'a plus d'embed :
#  la copie ne le voyait plus. Le reperage vit en un seul endroit,
#  cogs/user.py _est_general, qui connait les deux formats.)


def _id_message(x):
    """L'id d'un message, qu'on recoive le message, son id, ou rien."""
    if x is None:
        return None
    try:
        return int(getattr(x, "id", x))
    except (TypeError, ValueError):
        return None


async def _ensure_us_general(bot, channel, apres=None, epingles=None,
                             creer_emojis=True, model=None):
    """Troisieme message PERMANENT : « ✨ General », sous le panneau d'actions.

    Il sert le contenu des RESERVES liees a la model choisie (voir
    type_identite). Pose ici sur la model du salon (26/09/2026) : `model`
    donnee par l'appelant, sinon lue dans les epingles (_jb_modele_du_salon
    -- celle du panneau d'actions en premier) ; l'etat d'attente (« _ », la
    quantite seule) ne reste que pour un menu sans aucune model. Un clic sur
    une model le met ensuite a jour (cogs/user.py, _jb_general_maj).

    `creer_emojis` : c'est ICI, a la pose, que la photo de chaque reserve
    devient un emoji du serveur (ensure_reserve_emojis) -- l'en-tete
    « <photo> Brune » du General la lit au clic, sans rien creer. False
    depuis un chemin de clic : un televersement ne tient pas dans ses 3 s.

    `apres` : le message, ou son id, SOUS lequel il doit s'afficher -- le
    panneau d'actions. Un General plus ancien que lui s'afficherait au-dessus
    du panneau : on le supprime et on le repose. `epingles` evite de relire
    les epingles quand l'appelant vient de le faire.

    Les doublons sont supprimes aussi : chacun garde les boutons de SA
    derniere model, et un clic dessus servirait la brute d'une autre que
    celle affichee dans le panneau.

    SERVEUR US SEULEMENT (decision du proprietaire) : ailleurs, un clic sur
    une model ouvre un panneau ephemere et ne mettrait jamais ce message a
    jour -- il resterait fige a « choisis une model ».
    """
    if bot is None or channel is None:
        return False
    _nom = getattr(channel, "name", "?")
    try:
        import guild_features as _gf
        _us = _gf.is_us_guild(channel.guild)
    except Exception as e:
        # Dans le doute on ne pose rien : un General pose a tort est un
        # message mort, alors que son absence se repare par /resetmenus.
        log.warning("_ensure_us_general %s : serveur non reconnu (%s: %s), "
                    "General non pose", _nom, type(e).__name__, e)
        return False
    if not _us:
        log.info("_ensure_us_general %s : pas le serveur US, pas de General",
                 _nom)
        return False
    try:
        # Le bot PRINCIPAL seulement : un bouton n'est servi que par
        # l'application qui a poste le message. Sur le bot admin (qui fait
        # /resetpanels), UserCog n'existe pas.
        ucog = bot.get_cog("UserCog")
        if ucog is None:
            return False
        from cogs.user import (_jb_general, _jb_general_set, _jb_general_ids,
                               _est_general as _est_general_us,
                               ensure_reserve_emojis, _jb_modele_du_salon,
                               _jb_epingler)
        if creer_emojis:
            try:
                await ensure_reserve_emojis(channel.guild)
            except Exception as e:
                # Sans icone, l'en-tete garde le nom : le General marche.
                log.warning("_ensure_us_general %s : emojis des reserves non "
                            "poses (%s: %s)", _nom, type(e).__name__, e)
        _moi = getattr(bot.user, "id", 0)
        _seuil = _id_message(apres)
        if epingles is None:
            try:
                epingles = await channel.pins()
            except Exception as e:
                log.warning("_ensure_us_general %s : epingles illisibles "
                            "(%s: %s)", _nom, type(e).__name__, e)
                epingles = []

        def _est_general(m):
            # Les DEUX formats (ancien embed, V2) : un General V2 rate ici en
            # faisait poser un second a cote du premier.
            return _est_general_us(m, _moi)

        generaux = {m.id: m for m in epingles if _est_general(m)}
        # Un General dont l'epinglage a echoue (plafond de 50 epingles) n'est
        # pas dans la liste, mais son id est memorise : sans ce detour on en
        # poserait un second, et l'ancien garderait ses boutons actifs.
        _memo = _id_message(_jb_general_ids().get(str(channel.id)))
        if _memo and _memo not in generaux:
            try:
                _m = await channel.fetch_message(_memo)
                if _est_general(_m):
                    generaux[_m.id] = _m
            except Exception:
                pass                           # supprime entre-temps
        garde = None
        for _id in sorted(generaux, reverse=True):   # le plus recent d'abord
            if _seuil is None or _id > _seuil:
                garde = generaux[_id]
                break
        a_jeter = [m for i, m in generaux.items() if m is not garde]
        for m in a_jeter:
            try:
                await m.delete()
            except Exception as e:
                log.warning("_ensure_us_general %s : ancien General %s non "
                            "supprime (%s: %s)", _nom, m.id,
                            type(e).__name__, e)
        if a_jeter:
            log.info("_ensure_us_general %s : %d General retire(s) (au-dessus "
                     "du panneau d'actions, ou en double)", _nom, len(a_jeter))
        if garde is not None:
            _jb_general_set(channel.id, garde.id)
            return True                        # deja en place, au bon endroit
        # Format « Components V2 » : une vue, sans embed ni texte a cote,
        # sur la model du salon. Les epingles lues plus haut portent le
        # panneau d'actions : c'est sa model qui compte.
        if model is None:
            model = _jb_modele_du_salon(channel, epingles, moi=_moi)[0]
        vue = _jb_general(ucog, model or "_", guild=channel.guild)
        msg = await channel.send(view=vue)
        _jb_general_set(channel.id, msg.id)
        try:
            await _jb_epingler(msg, channel, "General")
        except Exception as e:
            log.warning("_ensure_us_general %s : General pose mais non "
                        "epingle (%s: %s)", _nom, type(e).__name__, e)
        return True
    except Exception as e:
        log.warning("_ensure_us_general %s : %s: %s", _nom,
                    type(e).__name__, e)
        return False


async def reset_us_menu(bot, channel, etat=None):
    """Repart de zero dans un salon -menu : on vide, puis on repose les trois
    messages permanents (menu, panneau d'actions, General sur le serveur US).
    Utile quand le salon s'est encombre de contenu. `etat` : voir
    _ensure_us_menu (etat["general"] dit si le General a ete pose)."""
    if channel is None:
        return False
    # On n'efface QUE ce que le bot a poste. Avant, la purge prenait tout —
    # d'ou le bridage de la commande au serveur US : sur le serveur
    # principal, elle aurait emporte des conversations.
    _moi = getattr(getattr(bot, "user", None), "id", 0)
    # La DERNIERE model choisie se lit dans le panneau : AVANT la purge, qui
    # l'emporte (26/09/2026 : le salon remis a neuf garde sa model au lieu
    # de repartir sur « 🔢 5 » seul).
    modele = None
    try:
        from cogs.user import _jb_modele_du_salon
        modele = _jb_modele_du_salon(channel, await channel.pins(),
                                     marche_du_salon(channel), _moi)
    except Exception as e:
        log.warning("reset_us_menu %s : model du salon non lue avant la purge "
                    "(%s: %s) -- la premiere du menu", getattr(channel, "name", "?"),
                    type(e).__name__, e)
    try:
        await channel.purge(limit=200,
                            check=lambda m: m.author.id == _moi)
    except Exception as e:
        log.warning(f"reset_us_menu purge: {e}")
    # Les messages memorises viennent d'etre purges : on oublie leurs ids
    # (panneau d'actions ET General), par la fonction de cogs/user.py qui
    # connait les deux fichiers -- plus de chemin ecrit en dur ici.
    try:
        from cogs.user import _jb_panneaux_oublier
        _jb_panneaux_oublier(channel.id)
    except Exception as e:
        log.warning("reset_us_menu %s : ids des panneaux non oublies (%s: %s)",
                    getattr(channel, "name", "?"), type(e).__name__, e)
    return await _ensure_us_menu(bot, channel, etat=etat, modele=modele)


async def _ensure_num_panel(bot, channel):
    """Garantit LE panneau « Numéro Instagram » d'un salon -numero-mail.
    Idempotent, jamais de doublon.

    Depuis le 27/09/2026, c'est UN message Components V2 (cogs/numeros.py,
    poser_panneau) : le panneau deja la -- enregistre, ou retrouve a son
    format, l'ancien embed « Numéros & Mails » comme le V2 a ses custom_id
    « numgen: » (est_panneau_numero, le reperage unique) -- est mis a jour
    SUR PLACE, et un panneau a l'ancien format est CONVERTI, le numero en
    cours garde. Avant, seul le titre d'embed etait cherche : un panneau V2,
    qui n'en a pas, n'aurait jamais ete reconnu, et chaque passage en aurait
    pose un de plus. Plus d'epingle : le proprietaire deteste la notice
    « a epingle un message »."""
    if bot is None or channel is None:
        return False
    try:
        from cogs.numeros import poser_panneau
        ncog = bot.get_cog("NumerosCog")
        if ncog is None:
            # Ce bot n'a pas le module : on passe la main au bot ADMIN, qui
            # tourne dans le meme processus (meme boucle asyncio). Avant, le
            # panneau d'un nouveau VA n'etait simplement jamais pose.
            adm = _bot_admin()
            acog = adm.get_cog("NumerosCog") if adm is not None else None
            if acog is not None:
                # Un salon cree avant que le bot admin ne soit dans les droits
                # d'un ticket : on le lui ouvre d'abord, sinon « Missing Access ».
                etat = await ouvrir_au_bot_admin(channel)
                ach = adm.get_channel(getattr(channel, "id", 0))
                if ach is None or etat == "ouvert":
                    try:
                        ach = await adm.fetch_channel(channel.id)
                    except Exception as e:                  # noqa: BLE001
                        log.warning(
                            "panneau numero non pose dans #%s : le bot admin ne voit "
                            "pas le salon (%s) — bouton « Donner l'acces au bot "
                            "admin » du site, puis /panelnumeroall",
                            getattr(channel, "name", "?"), type(e).__name__)
                        return False
                return await poser_panneau(adm, ach, acog)
            # Ce bot cree les salons mais n a plus le module des numeros : il a
            # demenage sur le bot admin pour liberer des places de commandes.
            # Le panneau etait donc simplement SAUTE — chaque nouveau ticket
            # repartait avec un salon -numero-mail vide, sans que rien ne le
            # dise. C est un des « ca ne marche plus » les plus couteux : il
            # n y a aucune trace a chercher.
            log.warning(
                "panneau numero non pose dans #%s : ce bot n a pas NumerosCog "
                "(il vit sur le bot admin) — lance /panelnumeroall depuis lui",
                getattr(channel, "name", "?"))
            return False
        return await poser_panneau(bot, channel, ncog)
    except Exception as e:
        log.warning("_ensure_num_panel #%s : %s: %s",
                    getattr(channel, "name", "?"), type(e).__name__, e)
        return False


def _bot_admin():
    """Le bot ADMIN (Akinator), qui tourne dans le meme processus que ce bot.

    C'est lui qui porte le module des numeros depuis qu'il a fallu liberer des
    places de commandes sur le principal. None s'il ne tourne pas."""
    import sys as _sys
    return getattr(_sys.modules.get("web_upload"), "_BOT_ADMIN_REF", None)


def _membre_bot_admin(guild):
    """Le bot admin en tant que MEMBRE de ce serveur, ou None."""
    adm = _bot_admin()
    uid = getattr(getattr(adm, "user", None), "id", None)
    return guild.get_member(uid) if (guild is not None and uid) else None


#: Les categories d'archives des tickets (reset_tickets) : 50 salons au plus
#: par categorie, Discord refuse au-dela.
ARCHIVES = "🗄️ Archives tickets"


async def _categorie_archives(guild):
    """Une categorie d'archives avec de la place, creee au besoin : cachee a
    @everyone, donc aux VA ; le staff (admin) la voit."""
    for cat in guild.categories:
        if nom_sans_decor(cat.name).startswith("archives tickets") and len(cat.channels) < 50:
            return cat
    n = sum(1 for c in guild.categories if nom_sans_decor(c.name).startswith("archives tickets"))
    return await guild.create_category(
        ARCHIVES + (f" {n + 1}" if n else ""),
        overwrites={guild.default_role: discord.PermissionOverwrite(view_channel=False)},
        reason="Reset des tickets : archives")


async def lignes_suivent_roles(guild, membre, ch, bot, garder_sans_role=False) -> dict:
    """Serveur FR : les lignes de menu du ticket = les models du VA (ses
    roles), une par model, EPINGLEES, sans l'avis « … a epingle un message ».
    Proprietaire, 03/10/2026 : apres le nettoyage, un ticket avec le seul menu
    epingle.

    Sans ca, Priscah passee d'Alicia a Amelia (role) gardait sa ligne
    « Identite : alicia » epinglee a cote de la nouvelle, qui, elle, ne
    l'etait pas. Ne touche qu'aux messages DU BOT : lignes de menu (reperees
    par leur marque « menu-contenu-va » et leur identite) et avis
    d'epinglage ; jamais un contenu, jamais un message d'un membre.

    `garder_sans_role` : un VA sans aucun role de model garde ses lignes
    (passage de rattrapage : un role pas encore relu ne doit rien vider).
    Rend {"retirees", "doublons", "posees", "epinglees", "avis"}."""
    from cogs.user import _MENU_VA_PIED, _jb_epingler, _menu_a_poster, _menu_va_lire, _textes_v2
    bilan = {"retirees": [], "doublons": 0, "posees": [], "epinglees": 0, "avis": 0}
    moi = getattr(getattr(guild, "me", None), "id", None)
    if ch is None or membre is None or moi is None:
        return bilan
    models = models_du_membre(membre)
    if not models and garder_sans_role:
        return bilan
    lignes, avis, vus = {}, [], set()

    async def _messages():
        # Les epingles d'abord : une ligne epinglee plus haut que les 100
        # derniers messages n'etait pas vue, une autre etait posee et
        # epinglee a chaque passage (6 tickets de Va IG avec 2 a 4 lignes de
        # la meme model, 20/10/2026).
        async for m in ch.pins(limit=None):
            yield m
        async for m in ch.history(limit=100):                # du plus recent au plus ancien
            yield m

    async for m in _messages():
        if m.id in vus:
            continue
        vus.add(m.id)
        if getattr(getattr(m, "author", None), "id", None) != moi:
            continue
        if m.type == discord.MessageType.pins_add:
            avis.append(m)
            continue
        if not any(_MENU_VA_PIED in t for t in _textes_v2(m)):
            continue
        ident = str((_menu_va_lire(m) or (None, None))[0] or "").strip().lower()
        if ident:
            lignes.setdefault(ident, []).append(m)
    gardees = {}
    for ident, ms in lignes.items():
        if ident not in models:
            for m in ms:
                await m.delete()
            bilan["retirees"].append(ident)
            continue
        # la deja epinglee (pas d'epinglage ni d'avis de plus), sinon la plus recente
        garde = next((m for m in ms if getattr(m, "pinned", False)), ms[0])
        gardees[ident] = garde
        for m in ms:
            if m is not garde:
                await m.delete()
                bilan["doublons"] += 1
    ucog = bot.get_cog("UserCog") if bot is not None else None
    for ident in models:
        if ident in gardees or ucog is None:
            continue
        vue = _menu_a_poster(ucog, ident, guild, va=membre.id)
        if not vue.a_des_elements():
            continue
        gardees[ident] = await ch.send(view=vue)
        bilan["posees"].append(ident)
    for m in gardees.values():
        if not getattr(m, "pinned", False):
            # le point de passage des epinglages (garde-fou des tests) ; hors
            # salon -menu US il laisse l'avis, retire juste apres
            await _jb_epingler(m, ch, "ligne de menu FR")
            bilan["epinglees"] += 1
    if bilan["epinglees"]:
        # l'avis d'un epinglage tout neuf n'est pas encore dans `avis`
        await asyncio.sleep(1)
        async for m in ch.history(limit=6):
            if m.type == discord.MessageType.pins_add and m.id not in {a.id for a in avis}:
                avis.append(m)
    for m in avis:
        try:
            await m.delete()
            bilan["avis"] += 1
        except discord.NotFound:
            pass
    if bilan["retirees"] or bilan["doublons"] or bilan["posees"] or bilan["epinglees"]:
        log.info(f"lignes de menu de {membre.id} ({ch.name}) : {bilan}")
    return bilan


#: Passage unique de Welcome.lignes_rattrapage (une cle par demande).
#: 2026-10-21 : relu par les epingles, il retire les lignes en double de 6
#: tickets (simule avant : aucune ligne posee ni retiree ailleurs).
LIGNES_DEMANDE = "2026-10-21"
LIGNES_FAIT = Path(__file__).resolve().parent.parent / "data" / "lignes_roles_fr.json"
#: Trace de Welcome.lignes_redessin : {"version": cogs.user.LIGNE_DISPOSITION
#: appliquee, "faits": [uid...] (reprise apres un redemarrage), "fin": ts}.
#: Son propre fichier : lignes_rattrapage reecrit LIGNES_FAIT en entier, il
#: aurait efface la progression ecrite entre-temps.
LIGNES_REDESSIN_FAIT = Path(__file__).resolve().parent.parent / "data" / "lignes_disposition_fr.json"


class _DejaArchive(Exception):
    """Reprise d'un reset : ce ticket est deja dans les archives."""


def _nom_archive(nom) -> str:
    import re as _re
    m = _re.search(r"(?:^|[^a-z0-9])va-([a-z0-9_.]+)$", nom_sans_decor(nom))
    return ("ancien-" + (m.group(1) if m else nom_sans_decor(nom).lstrip("-")))[:100]


async def reset_tickets(guild, bot, signaler=None, depuis=None) -> dict:
    """Repart a zero (proprietaire, 03/10/2026 : « reset tous les tickets, a
    partir de zero, avec le message d'onboarding ») SANS RIEN SUPPRIMER.

    Pour chaque VA du serveur : son ticket est renomme « archive-… » et range
    dans une categorie d'archives, cachee aux VA (ses droits se calent sur la
    categorie) ; sa fiche perd le salon -- et garde tout le reste (model,
    paiement, comptes Insta) ; setup_va_ticket lui cree un ticket neuf, avec
    le message d'onboarding et son menu.

    Un ticket qui n'a pas pu etre archive n'est PAS remplace : le VA en
    aurait deux. Rend le bilan ; `signaler(texte)` (async) recoit la
    progression.

    `depuis` (horodatage du debut) : REPRISE d'un reset coupe par un
    redemarrage -- chaque push en redemarre le bot, et un reset dure une
    dizaine de minutes. Un ticket cree depuis est deja neuf : garde. Un ticket
    deja archive (coupure entre l'archivage et le ticket neuf) : le VA recoit
    son ticket neuf sans second archivage."""
    bilan = {"faits": 0, "archives_ratees": [], "tickets_rates": [], "absents": 0,
             "deja_neufs": 0}
    cibles = []
    for uid, e in (load_users() or {}).items():
        if not isinstance(e, dict):
            continue
        m = guild.get_member(int(uid)) if str(uid).isdigit() else None
        if depuis and not e.get("channel_id") and e.get("ancien_ticket") \
                and guild.get_channel(int(e["ancien_ticket"])) is not None:
            if m is not None and not m.bot:
                cibles.append((m, None))      # archive faite, ticket neuf jamais cree
            continue
        if not e.get("channel_id"):
            continue
        ancien = guild.get_channel(int(e["channel_id"]))
        if ancien is None:
            continue                          # fiche d'un autre serveur
        if m is None or m.bot:
            bilan["absents"] += 1
            continue
        if depuis and getattr(ancien, "created_at", None) is not None \
                and ancien.created_at.timestamp() >= depuis and not _salon_archive(ancien):
            bilan["deja_neufs"] += 1
            continue
        cibles.append((m, ancien))
    if signaler:
        await signaler(f"🔄 Reset de {len(cibles)} ticket(s)…")
    for i, (m, ancien) in enumerate(cibles, 1):
        try:
            if ancien is None or _salon_archive(ancien):
                raise _DejaArchive
            arch = await _categorie_archives(guild)
            # « ancien-<pseudo> », SANS « va- » : vaactivity, vasort et le recap
            # des clics reperent les tickets par « va-<pseudo> » en fin de nom
            # -- « archive-va-x » aurait continue d'etre traite comme un ticket
            await ancien.edit(name=_nom_archive(ancien.name),
                              category=arch, sync_permissions=True,
                              reason="Reset des tickets : archive")
        except _DejaArchive:
            pass
        except Exception as x:                               # noqa: BLE001
            bilan["archives_ratees"].append(f"{ancien.name} ({type(x).__name__})")
            log.warning(f"reset : {ancien.name} non archive ({x}) -- ticket garde")
            continue
        users = load_users()
        fiche = users.get(str(m.id))
        if isinstance(fiche, dict) and ancien is not None:
            fiche["ancien_ticket"] = ancien.id
            fiche["channel_id"] = None
            save_users(users)
        try:
            ch, err = await setup_va_ticket(guild, m, bot=bot, isoler=False)
            if err:
                raise RuntimeError(err)
            bilan["faits"] += 1
        except Exception as x:                               # noqa: BLE001
            bilan["tickets_rates"].append(f"{m.name} ({x})")
            log.error(f"reset : ticket neuf de {m.name} rate : {x}")
        if signaler and i % 20 == 0:
            await signaler(f"🔄 {i}/{len(cibles)}…")
        await asyncio.sleep(1.5)
    log.info(f"reset des tickets de {guild.name} : {bilan}")
    return bilan


def _bot_principal():
    """Le bot PRINCIPAL (celui qui cree les salons des VA), ou None."""
    import sys as _sys
    return getattr(_sys.modules.get("web_upload"), "_BOT_REF", None)


#: Ce que le bot admin doit pouvoir faire dans un -numero-mail : voir, ecrire,
#: relire, retirer ses anciens messages, joindre l'icone du panneau. Les memes
#: que dans _us_droits_ticket, pour un salon neuf.
_DROITS_BOT_ADMIN = dict(view_channel=True, send_messages=True,
                         read_message_history=True, manage_messages=True,
                         attach_files=True, embed_links=True)


async def ouvrir_au_bot_admin(channel) -> str:
    """Garantit au bot ADMIN ses droits dans ce salon, vu par le PRINCIPAL.

    Rend « deja » s'il les avait, « ouvert » si la regle vient d'etre posee,
    « » si c'est impossible (raison au journal).

    C'est le PRINCIPAL qui pose la regle : il est dans le salon (il l'a cree),
    le bot admin n'y est pas et ne peut pas s'y inviter lui-meme. Sans ca, un
    salon cree avant que _us_droits_ticket ne pense au bot admin restait vide
    a vie : #carter_izac-numero-mail (27/09), « Missing Access » au journal,
    et /panelnumeroall ne le voyait meme pas. Le proprietaire, lui, voyait un
    bot « deja admin » : son role ne lui ouvre pas les salons prives."""
    if isinstance(channel, int):
        principal = _bot_principal()
        channel = principal.get_channel(channel) if principal is not None else None
    guild = getattr(channel, "guild", None)
    if guild is None:
        return ""
    adm = _membre_bot_admin(guild)
    if adm is None:
        uid = getattr(getattr(_bot_admin(), "user", None), "id", None)
        if uid:
            try:
                adm = await guild.fetch_member(uid)
            except Exception as e:                          # noqa: BLE001
                log.warning("bot admin introuvable sur %s (%s) : #%s reste ferme",
                            getattr(guild, "name", "?"), type(e).__name__,
                            getattr(channel, "name", "?"))
                return ""
    if adm is None:
        return ""
    if adm == guild.me:
        return "deja"
    perms = channel.permissions_for(adm)
    if all(getattr(perms, k, False) for k in _DROITS_BOT_ADMIN):
        return "deja"
    regle = channel.overwrites_for(adm)
    regle.update(**_DROITS_BOT_ADMIN)
    try:
        await channel.set_permissions(adm, overwrite=regle,
                                      reason="Acces du bot admin au panneau des numeros")
    except Exception as e:                                  # noqa: BLE001
        log.warning("#%s : acces du bot admin impossible a poser (%s: %s)",
                    getattr(channel, "name", "?"), type(e).__name__, e)
        return ""
    log.info("#%s : acces donne au bot admin", getattr(channel, "name", "?"))
    return "ouvert"


def salons_numero(guild) -> list:
    """Les -numero-mail de VA de ce serveur, vus par le bot qui le demande."""
    return [c for c in (getattr(guild, "text_channels", None) or [])
            if nom_sans_decor(c.name).endswith("-numero-mail")
            and not salon_de_service(c.name)]


async def ouvrir_numeros_au_bot_admin(principal, guild_id=None) -> dict:
    """Ouvre au bot admin TOUS les -numero-mail que le principal voit, et pose
    le panneau dans ceux qu'on vient d'ouvrir.

    Le bot admin ne peut pas le faire seul : un salon prive n'arrive meme pas
    jusqu'a lui (/panelnumeroall en comptait 26 sur 37). Un salon deja ouvert
    ne coute rien : ni ecriture, ni panneau repose.
    Rend {"salons": [ids], "ouverts": [noms], "poses": n, "rates": [noms]}."""
    bilan = {"salons": [], "ouverts": [], "poses": 0, "rates": []}
    if principal is None or _bot_admin() is None:
        return bilan
    for g in list(getattr(principal, "guilds", None) or []):
        if guild_id and g.id != guild_id:
            continue
        # Un serveur ou le bot admin n'est pas (THREADS) : rien a lui ouvrir,
        # et une recherche du membre par salon remplirait le journal.
        if _membre_bot_admin(g) is None:
            continue
        for ch in salons_numero(g):
            bilan["salons"].append(ch.id)
            etat = await ouvrir_au_bot_admin(ch)
            if not etat:
                bilan["rates"].append(ch.name)
            elif etat == "ouvert":
                bilan["ouverts"].append(ch.name)
                # le temps que Discord applique la regle avant d'y ecrire
                await asyncio.sleep(1.5)
                if await _ensure_num_panel(principal, ch):
                    bilan["poses"] += 1
    if bilan["ouverts"] or bilan["rates"]:
        log.info("numeros : %d salon(s) ouverts au bot admin (%s), %d panneau(x) "
                 "poses, %d echec(s) %s", len(bilan["ouverts"]),
                 ", ".join(bilan["ouverts"][:10]), bilan["poses"],
                 len(bilan["rates"]), bilan["rates"][:5])
    return bilan


def _us_droits_ticket(guild, membres, suffix) -> dict:
    """Les droits d'un salon de VA : prive, le(s) VA voi(en)t tout, ecrivent
    et joignent partout sauf dans -menu et -generateur-de-lien
    (US_LECTURE_SEULE : lecture seule). Un seul endroit
    pour la creation d'un dossier et pour le rattrapage des dossiers
    existants (completer_dossiers_us)."""
    # -menu et -generateur-de-lien : lecture seule, rien n'y est écrit
    writable = suffix not in US_LECTURE_SEULE
    ow = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    for m in membres:
        ow[m] = discord.PermissionOverwrite(
            view_channel=True, send_messages=writable,
            read_message_history=True, attach_files=writable)
    ow[guild.me] = discord.PermissionOverwrite(
        view_channel=True, send_messages=True, manage_channels=True,
        manage_messages=True)
    # LE BOT ADMIN AUSSI (27/09/2026). Il porte le panneau des numeros ; sans
    # cette regle il ne voyait meme pas le salon d'un VA arrive apres le
    # dernier clic sur « Donner l'acces au bot admin » : carter_izac avait un
    # -numero-mail vide, et /panelnumeroall comptait 26 salons au lieu de 27.
    # Memes droits que ce bouton (voir, ecrire, historique, messages), plus
    # joindre un fichier : le panneau porte son icone en piece jointe.
    adm = _membre_bot_admin(guild)
    if adm is not None and adm != guild.me:
        ow[adm] = discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True,
            manage_messages=True, attach_files=True, embed_links=True)
    return ow


async def _us_ranger(cat, in_cat):
    """Dossier + ordre : move() (endpoint bulk, fiable) SEULEMENT si necessaire.
    `in_cat` : les salons du dossier, dans l'ordre de US_TICKET_SUFFIXES."""
    ok_cat = all(c.category_id == cat.id for c in in_cat)
    ok_order = all(in_cat[i].position <= in_cat[i + 1].position
                   for i in range(len(in_cat) - 1))
    if in_cat and not (ok_cat and ok_order):
        for idx, ch in enumerate(in_cat):
            try:
                await ch.move(beginning=True, offset=idx, category=cat,
                              reason="rangement dossier US")
            except Exception as e:
                print(f"[dossiers-us] #{getattr(ch, 'name', '?')} non range : "
                      f"{type(e).__name__}: {e}", flush=True)
            await asyncio.sleep(0.4)


async def completer_dossiers_us(guild, suffixes=("spoofer",)) -> dict:
    """Ajoute aux dossiers de VA EXISTANTS les salons qui leur manquent, en
    partant du DOSSIER, pas du pseudo.

    Le chemin normal (create_us_tickets) cherche le dossier au pseudo
    ACTUEL : un VA qui a change de pseudo (x0btc, dont le dossier s'appelle
    encore 4vbtc ; harivolaa_20561, dossier harivolaa) n'avait pas de
    -spoofer (27/09). On part donc du salon <base>-content, range dans une
    categorie, et de SES droits : ses VA sont les membres humains du serveur
    qui y voient. Un VA parti n'est plus un membre (Discord le rend en
    simple identifiant) : son dossier est saute, et compte. Idempotent.
    Rend {"crees": [...], "sans_va": [...], "erreurs": [...]}.

    Serveur aux outils communs (YouCham) : seuls les suffixes de
    suffixes_us -- le -content --, que ce rattrapage ne cree jamais. Sans ce
    filtre, l'entretien du spoofer y aurait ajoute un -spoofer a chaque VA."""
    bilan = {"crees": [], "sans_va": [], "erreurs": []}
    _voulus = suffixes_us(guild)
    suffixes = tuple(s for s in suffixes if s in _voulus)
    if not suffixes:
        return bilan
    noms = {nom_sans_decor(c.name) for c in guild.text_channels}
    for content in list(guild.text_channels):
        nn = nom_sans_decor(content.name)
        if not nn.endswith("-content") or salon_de_service(content.name):
            continue
        cat = getattr(content, "category", None)
        if cat is None:
            continue
        base = nn[: -len("-content")]
        manquants = [s for s in suffixes
                     if f"{base}-{s}" not in noms and _salon_voulu(base, s)]
        if not manquants:
            continue
        vas = [t for t, ow in (getattr(content, "overwrites", None) or {}).items()
               if getattr(t, "bot", None) is False and getattr(ow, "view_channel", None)]
        if not vas:
            bilan["sans_va"].append(base)
            continue
        for s in manquants:
            nom = f"{base}-{s}"
            try:
                await guild.create_text_channel(
                    nom, category=cat, overwrites=_us_droits_ticket(guild, vas, s),
                    reason=f"Dossier US : salon -{s} ajoute")
                noms.add(nom)
                bilan["crees"].append(nom)
            except Exception as e:
                bilan["erreurs"].append(f"{nom}: {type(e).__name__}: {e}"[:200])
        dossier = []
        for s in US_TICKET_SUFFIXES:
            c = discord.utils.find(lambda c, n=f"{base}-{s}": nom_sans_decor(c.name) == n,
                                   guild.text_channels)
            if c is not None:
                dossier.append(c)
        await _us_ranger(cat, dossier)
        await asyncio.sleep(1.0)
    if bilan["crees"] or bilan["erreurs"]:
        print(f"[dossiers-us] salons ajoutes : {bilan['crees']} ; erreurs : "
              f"{bilan['erreurs'][:3]} ; dossiers sans VA present : {len(bilan['sans_va'])}",
              flush=True)
    return bilan


async def _assurer_salon_lien(guild, member, cat, created):
    """Le <pseudo>-lien du dossier : cree s'il manque (lecture seule pour le
    VA, il n'y fait que cliquer), et son menu demande a elite_ig. Rend le
    salon."""
    nom = _us_ticket_name(member, SUFFIXE_LIEN)
    ch = discord.utils.find(lambda c: nom_sans_decor(c.name) == nom, guild.text_channels)
    if ch is None:
        ch = await guild.create_text_channel(
            nom, category=cat, overwrites=_us_droits_ticket(guild, [member], SUFFIXE_LIEN),
            reason="Dossier US : salon -lien (menu du lien, de la page et des stats)")
        created.append(ch)
    try:
        import elite_ig
        # appels REST bloquants (Wario) : hors de la boucle du bot
        asyncio.get_running_loop().run_in_executor(
            None, elite_ig.salon_pret, str(guild.id), str(member.id), str(ch.id), member.name)
    except Exception as e:                                   # noqa: BLE001
        # dit, pas tu : le salon existe mais reste vide jusqu'au tour suivant
        log.warning("salon -lien de %s : menu non demande (%s: %s)",
                    member.name, type(e).__name__, e)
    return ch


async def create_us_tickets(guild, member, bot=None):
    """Garantit l'état cible d'un membre : UN dossier (catégorie) à son pseudo
    contenant ses salons dans l'ordre de US_TICKET_SUFFIXES, le menu
    Jailbreak US épinglé dans -menu (lecture seule). Idempotent.
    Retourne (créés, erreurs).

    Serveur aux outils communs (YouCham) : UN salon <pseudo>-content dans
    « 📁 SALONS PERSO » (outils_communs.salon_perso), aucun dossier, aucun
    panneau -- les outils vivent dans les salons communs de 🧰 OUTILS."""
    created, errors = [], []
    import guild_features as _gf
    if _gf.outils_communs(guild):
        try:
            import outils_communs as _oc
            salon, cree = await _oc.salon_perso(
                guild, member, _us_droits_ticket(guild, [member], "content"))
            if cree:
                created.append(salon)
        except Exception as e:                               # noqa: BLE001
            errors.append(f"{_us_ticket_name(member, 'content')}: {type(e).__name__}: {e}")
        return created, errors
    try:
        cat = await _us_member_category(guild, member)
    except Exception as e:
        return created, [f"dossier {_us_base(member)}: {e}"]
    chans = {}
    for suffix in US_TICKET_SUFFIXES:
        name = _us_ticket_name(member, suffix)
        existing = discord.utils.find(
            lambda c, n=name: nom_sans_decor(c.name) == n, guild.text_channels)
        if existing:
            chans[suffix] = existing
            continue  # déjà là (commande re-lançable sans doublons)
        if not _salon_voulu(_us_base(member), suffix):
            continue  # -generateur-de-lien pas encore ouvert a ce dossier
        overwrites = _us_droits_ticket(guild, [member], suffix)
        try:
            ch = await guild.create_text_channel(
                name, category=cat, overwrites=overwrites,
                reason="Ticket US (menu / content / numero-mail)")
            created.append(ch)
            chans[suffix] = ch
        except Exception as e:
            errors.append(f"{name}: {e}")
    # ELITE INSTAGRAM : le -lien en TETE du dossier, avant le -menu. Range
    # avec les autres : hors de cette liste, _us_ranger remettait le -menu
    # devant lui.
    lien_ch = None
    if _gf.salon_lien(guild):
        try:
            lien_ch = await _assurer_salon_lien(guild, member, cat, created)
        except Exception as e:                               # noqa: BLE001
            errors.append(f"{_us_ticket_name(member, SUFFIXE_LIEN)}: {type(e).__name__}: {e}")
    await _us_ranger(cat, ([lien_ch] if lien_ch is not None else [])
                     + [chans[s] for s in US_TICKET_SUFFIXES if chans.get(s) is not None])
    menu_ch, content_ch = chans.get("menu"), chans.get("content")
    # Le menu Jailbreak US vit dans -menu, en permanence.
    if menu_ch is not None:
        await _ensure_us_menu(bot, menu_ch)
    # Le panneau Numéro & Mail vit dans -numero-mail, en permanence.
    if chans.get("numero-mail") is not None:
        await _ensure_num_panel(bot, chans["numero-mail"])
    # Le menu de telechargement vit dans -download, en permanence.
    if chans.get("download") is not None:
        await _ensure_dl_panel(bot, chans["download"])
    # Le panneau du spoofer vit dans -spoofer, en permanence.
    if chans.get("spoofer") is not None:
        await _ensure_spoof_panel(bot, chans["spoofer"])
    # Le generateur de lien par identite vit dans -generateur-de-lien.
    if chans.get("generateur-de-lien") is not None:
        await _ensure_gdl_panel(bot, chans["generateur-de-lien"])
    # Migration : retirer l'ancien menu épinglé dans -content (version précédente).
    if content_ch is not None and bot is not None:
        try:
            for p in await content_ch.pins():
                if (p.author.id == getattr(bot.user, "id", 0) and p.embeds
                        and "Jailbreak US" in (p.embeds[0].title or "")):
                    try:
                        await p.delete()
                    except Exception:
                        await p.unpin()
        except Exception:
            pass
    return created, errors


#: Qui a deja recu son dossier par le rattrapage, par serveur : {gid: [uid]}.
DOSSIERS_PRESENTS_FILE = DATA_DIR / "dossiers_des_presents.json"
#: Dossiers crees par passage et par serveur : six salons et quatre panneaux
#: chacun, on menage l'API Discord.
DOSSIERS_PRESENTS_PAR_TOUR = 3


def presents_sans_dossier(guild, deja) -> list:
    """Les membres humains de `guild` qui n'ont pas de dossier et n'en ont
    jamais recu par le rattrapage (`deja` : leurs ids, en str). Le dossier se
    reconnait a son -content, comme dans completer_dossiers_us. Un dossier
    supprime a la main n'est pas refait : son membre est dans `deja`."""
    noms = {nom_sans_decor(c.name) for c in guild.text_channels}
    return [m for m in sorted(guild.members, key=lambda m: m.id)
            if not getattr(m, "bot", False)
            and str(m.id) not in deja
            and _us_ticket_name(m, "content") not in noms]


async def dossiers_des_presents(bot) -> dict:
    """Donne son dossier a chaque membre deja la qui n'en a pas, sur les
    serveurs de guild_features.DOSSIERS_DES_PRESENTS. -> {gid: [pseudos]}."""
    import guild_features as _gf
    faits = {}
    registre = safe_json.load_or_prev(DOSSIERS_PRESENTS_FILE) \
        if DOSSIERS_PRESENTS_FILE.exists() else {}
    if not isinstance(registre, dict):
        registre = {}
    for guild in list(bot.guilds):
        gid = str(guild.id)
        if gid not in _gf.DOSSIERS_DES_PRESENTS or not _gf.is_us_guild(guild):
            continue
        deja = set(registre.get(gid) or [])
        # Celui qui a deja son dossier (arrivee, /ticketsall) est note aussi :
        # s'il le supprime plus tard, on ne le lui refait pas.
        noms = {nom_sans_decor(c.name) for c in guild.text_channels}
        vus = {str(m.id) for m in guild.members if not getattr(m, "bot", False)
               and _us_ticket_name(m, "content") in noms}
        for m in presents_sans_dossier(guild, deja)[:DOSSIERS_PRESENTS_PAR_TOUR]:
            crees, erreurs = await create_us_tickets(guild, m, bot=bot)
            if erreurs:
                # pas note : il sera repris au tour suivant
                log.error(f"dossiers des presents : {erreurs} (member={m.id})")
                continue
            vus.add(str(m.id))
            faits.setdefault(gid, []).append(m.name)
            log.info(f"dossiers des presents : {len(crees)} salon(s) crees "
                     f"pour {m.name} sur {guild.name}")
        if vus - deja:
            registre[gid] = sorted(deja | vus)
            safe_json.write(DOSSIERS_PRESENTS_FILE, registre)
        # Le -lien (05/12/2026) : les dossiers faits avant lui en recoivent
        # un, une fois (registre « <gid>:lien »), et ceux qui l'ont sont
        # tenus a jour par elite_ig.
        if _gf.salon_lien(guild):
            cle_l = gid + ":lien"
            deja_l = set(registre.get(cle_l) or [])
            noms = {nom_sans_decor(c.name) for c in guild.text_channels}
            ont = {str(m.id) for m in guild.members if not getattr(m, "bot", False)
                   and _us_ticket_name(m, SUFFIXE_LIEN) in noms}
            sans = [m for m in sorted(guild.members, key=lambda m: m.id)
                    if not getattr(m, "bot", False) and str(m.id) not in (deja_l | ont)
                    and _us_ticket_name(m, "content") in noms]
            for m in sans[:DOSSIERS_PRESENTS_PAR_TOUR]:
                crees, erreurs = await create_us_tickets(guild, m, bot=bot)
                if erreurs:
                    log.error(f"salon -lien des presents : {erreurs} (member={m.id})")
                    continue
                ont.add(str(m.id))
                log.info(f"salon -lien cree pour {m.name} sur {guild.name}")
            if ont - deja_l:
                registre[cle_l] = sorted(deja_l | ont)
                safe_json.write(DOSSIERS_PRESENTS_FILE, registre)
            try:
                import elite_ig
                salons = {}
                for m in guild.members:
                    if getattr(m, "bot", False):
                        continue
                    n = _us_ticket_name(m, SUFFIXE_LIEN)
                    c = discord.utils.find(lambda c, n=n: nom_sans_decor(c.name) == n,
                                           guild.text_channels)
                    if c is not None:
                        salons[str(m.id)] = (str(c.id), m.name)
                await asyncio.get_running_loop().run_in_executor(
                    None, elite_ig.suivre, gid, salons)
            except Exception as e:                           # noqa: BLE001
                log.warning("elite_ig.suivre : %s: %s", type(e).__name__, e)
    return faits


async def setup_va_ticket(guild, member, bot=None, isoler=True):
    """Cree le ticket d'un VA: assignation identite + salon + intro.

    `isoler` faux : pas de passe d'isolation (un refus de vue par salon du
    serveur, ~220 appels) -- reset_tickets s'en passe, ses VA sont deja isoles.

    Retourne (channel, error_message_or_None).
    Reutilise une assignation existante si elle existe.
    Si l'user a deja un salon valide, le renvoie tel quel.
    """
    users = load_users()
    if isinstance(users, FichierIllisible):
        # sa fiche existe peut-etre : sans la lire, on lui ferait un 2e salon
        log.error("setup_va_ticket : %s sans ticket, users.json illisible", member.id)
        return None, "Les fiches des VA sont illisibles pour l'instant. Préviens un admin."
    existing = users.get(str(member.id))

    # Si user a deja un salon valide, le re-utiliser
    if isinstance(existing, dict) and existing.get("channel_id"):
        existing_channel = guild.get_channel(existing["channel_id"])
        if existing_channel:
            try:
                await existing_channel.set_permissions(
                    member,
                    view_channel=True, send_messages=True,
                    read_message_history=True, attach_files=True,
                )
            except Exception:
                pass
            # Re-sync l'acces aux salons d'identite (au cas ou il aurait ete perdu)
            ident_existing = existing.get("identity") if isinstance(existing, dict) else None
            if ident_existing:
                try:
                    await sync_general_channel_access(guild, member, ident_existing)
                except Exception:
                    pass
            # Rejoin : re-applique l'isolation + re-donne les salons d'aide
            # (warm-up...) car Discord efface les overwrites quand on quitte.
            try:
                await _isolate_va_and_grant(guild, member, ident_existing or "", existing_channel.id)
            except Exception:
                pass
            return existing_channel, None
        # Introuvable ICI ≠ supprimé : si le salon vit sur un AUTRE serveur du bot
        # (VA du serveur principal invité sur le serveur US, par ex.), on ne touche
        # PAS à sa fiche — sinon elle serait re-pointée ici et son vrai salon
        # deviendrait orphelin.
        if bot is not None:
            for g in bot.guilds:
                if g.id != guild.id and g.get_channel(existing["channel_id"]):
                    return None, (f"{member.mention} est déjà VA sur **{g.name}** "
                                  "(fiche protégée, aucun ticket créé ici).")
        # Salon supprimé -> on oublie SEULEMENT le channel mort, on conserve le
        # reste de la fiche (moyen de paiement, comptes Insta, identité).
        if isinstance(users.get(str(member.id)), dict):
            users[str(member.id)].pop("channel_id", None)
        save_users(users)

    # Determiner l'identite
    if isinstance(existing, dict) and existing.get("identity"):
        identity = existing["identity"]
    elif isinstance(existing, str):
        identity = existing
    else:
        # Si le serveur a une identité dédiée (ex: jessye pour le marché US),
        # on l'utilise directement (sinon rotation normale du marché français).
        identity = None
        try:
            import guild_features as gf
            identity = gf.get_server_identity(guild)
        except Exception:
            identity = None
        # L'identite dediee du serveur ne passe pas par la rotation, donc pas
        # par le filtre de list_identities : posee avant que l'entree devienne
        # une reserve, elle ferait atterrir CHAQUE nouveau VA sur du contenu
        # partage. On l'ignore, on le dit, et la rotation prend le relais.
        if identity:
            try:
                import type_identite as _ti
                _refus = _ti.refus_assignation(identity)
            except Exception as e:
                _refus = ""            # repli ouvert, comme list_identities
                log.warning("[ticket] controle « reserve » indisponible pour "
                            "« %s » (%s: %s)", identity, type(e).__name__, e)
            if _refus:
                log.warning("[ticket] %s : identite dediee du serveur ignoree "
                            "-- %s Rotation normale.",
                            getattr(guild, "name", "?"), _refus)
                identity = None
        if not identity:
            identity = pick_next_identity()
        if not identity:
            # LE TRI « MODELE / IDENTITE » ORIENTE LA ROTATION, IL NE DOIT
            # JAMAIS L'ASSECHER.
            #
            # pick_next_identity() ne tire que parmi les modeles. Le jour ou
            # le proprietaire range presque tout en « identite » -- et c'est
            # exactement ce que le tri en masse permet de faire en trente
            # secondes -- cette liste devient vide, et un VA qui arrive
            # repart sans salon, sans ticket, sans rien. Un VA pose sur un
            # dossier de montage se corrige en un clic ; un VA qu'on n'a pas
            # accueilli se perd.
            #
            # cogs/admin.py pose deja ce repli (« _pool = list_active_identities()
            # or identities »). On le recopie ici, au seul endroit qui ne
            # pouvait pas rendre les mains vides.
            _jb_only = {x.lower() for x in JAILBREAK_ONLY_IDENTITIES}
            _brut = [n for n in list_identities()
                     if is_identity_active(n) and n.strip().lower() not in _jb_only]
            if _brut:
                identity = _brut[0]
                log.warning("[ticket] aucune model disponible : repli sur "
                            "« %s ». Range au moins une identite en « Modele ».",
                            identity)
        if not identity:
            return None, "Aucune identité disponible. Préviens un admin."

    # Serveur FR : une de ses models, jamais une identite d'ailleurs
    identity = identite_pour_serveur(guild, identity)

    # Creer le salon
    channel = await create_va_channel(guild, member, identity)
    if not channel:
        return None, "Le bot n'a pas la permission de créer un salon."

    # Sauvegarder (FUSION : ne pas écraser paiement / comptes Insta / notes).
    # RELU ici, sans await jusqu'a l'ecriture : la copie du debut date d'avant
    # la creation du salon, la reecrire effacait ce qu'un autre VA venait
    # d'enregistrer pendant ce temps.
    users = load_users()
    _e = users.get(str(member.id))
    _entry = dict(_e) if isinstance(_e, dict) else {}
    _entry.update({"identity": identity, "channel_id": channel.id})
    _entry.setdefault("auto_post", True)
    users[str(member.id)] = _entry
    if not save_users(users):
        # le salon existe deja sur Discord : dire lequel, sinon il reste orphelin
        log.error("setup_va_ticket : salon %s cree pour %s mais PAS note dans sa fiche",
                  channel.id, member.id)
    # role de marche pose des l'assignation, sinon il faudrait y penser
    try:
        await appliquer_roles_marche(guild, member)
    except Exception:
        pass

    # Contenu d'accueil du ticket.
    import guild_features as gf
    if gf.threads_mode(guild) or not gf.enabled(guild, "onboarding"):
        # Serveur Threads (ou onboarding off) : on ne montre RIEN d'autre que le
        # menu (pas d'intro, pas d'images de bonus, pas de bouton onboarding).
        posted = False
        ucog = bot.get_cog("UserCog") if bot else None
        if ucog is not None:
            try:
                posted = await ucog._post_menu(channel, identity, mention_user_id=member.id)
            except Exception as e:
                log.error(f"setup_va_ticket: menu Threads échoué: {e}")
        if not posted:
            # Pas de menu à montrer (fonction contenu bridée, ou envoi raté) :
            # accueil neutre, sans promettre un menu qui n'arrivera pas.
            try:
                await channel.send(f"{member.mention} 👋 Bienvenue !")
            except Exception:
                pass
    else:
        # Flux classique (marché FR) : intro + images + bouton onboarding.
        cfg = load_welcome_config()
        _raw_intro = cfg["ticket_intro_message"].replace("\\n", "\n")
        try:
            intro_text = _raw_intro.format(mention=member.mention)
        except (KeyError, ValueError, IndexError):
            intro_text = _raw_intro.replace("{mention}", member.mention)
        files = build_intro_files()
        try:
            await channel.send(content=intro_text, view=StartOnboardingView(), files=files or None)
        except Exception as e:
            log.error(f"setup_va_ticket: erreur envoi intro: {e}")

    # Isole le VA (cache tout sauf ticket + salons d'identité + salons d'aide)
    # et grant les salons d'aide.
    if isoler:
        await _isolate_va_and_grant(guild, member, identity, channel.id)

    # Donne acces aux salons de l'identite (general/banger/exemple-compte)
    try:
        await sync_general_channel_access(guild, member, identity)
    except Exception as e:
        log.warning(f"setup_va_ticket: sync_general_channel_access erreur: {e}")

    # Pousse le menu contenu (boutons) direct dans son salon, en le @pingant
    await _push_content_menu(bot, channel, identity, member)

    return channel, None


class StartOnboardingView(discord.ui.View):
    """2e bouton : dans le salon perso du VA, démarre l'onboarding."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="🎬 Commencer l'onboarding",
        style=discord.ButtonStyle.success,
        custom_id="va_start_onboarding",
    )
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        import guild_features as gf
        if not gf.enabled(interaction.guild, "onboarding"):
            await interaction.response.send_message("⚠️ Onboarding désactivé sur ce serveur.", ephemeral=True)
            return
        # Verifier que c'est bien le VA proprietaire du salon qui clique
        from cogs.onboarding import step_embed, OnboardingView, send_step_media
        embed = step_embed(0)
        await interaction.response.send_message(
            content=interaction.user.mention, embed=embed, view=OnboardingView()
        )
        try:
            await send_step_media(interaction.channel, 0, bot=interaction.client)
        except Exception:
            pass


class WelcomeContinueView(discord.ui.View):
    """1er bouton : dans le salon welcome public, clic pour creer le ticket."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="✅ Continuer",
        style=discord.ButtonStyle.primary,
        custom_id="welcome_continue",
    )
    async def continue_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        if guild is None:
            await interaction.followup.send("Doit etre utilise dans un serveur.", ephemeral=True)
            return

        channel, error = await setup_va_ticket(guild, interaction.user, bot=interaction.client)
        if error:
            await interaction.followup.send(f"❌ {error}", ephemeral=True)
            return

        # Supprimer le message welcome public maintenant que le VA a son ticket
        try:
            if interaction.message:
                await interaction.message.delete()
        except Exception:
            pass

        await interaction.followup.send(
            f"✅ Ton salon a été créé : {channel.mention}\nRends-toi là-bas pour commencer.",
            ephemeral=True,
        )


class Welcome(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._owner_id = None
        self.check_pending_deletions.start()
        self.auto_sort_channels.start()
        self.auto_secure_general_channels.start()
        self.ouvrir_numeros.start()
        self.rattraper_presents.start()
        # une bascule de liens a la fois, dans l'ordre des evenements : un
        # ticket deplace fait passer _apres_roles_models deux fois (role
        # ajoute, puis l'ancien retire) -- le premier passage, s'il finissait
        # second, remettait en service le lien que le second venait de couper
        self._verrou_liens = asyncio.Lock()
        self._taches_liens = set()
        self.liens_suivent_roles.start()
        self.lignes_rattrapage.start()
        self.lignes_redessin.start()

    def cog_unload(self):
        self.check_pending_deletions.cancel()
        self.auto_sort_channels.cancel()
        self.auto_secure_general_channels.cancel()
        self.ouvrir_numeros.cancel()
        self.rattraper_presents.cancel()
        self.liens_suivent_roles.cancel()
        self.lignes_rattrapage.cancel()
        self.lignes_redessin.cancel()

    async def cog_load(self):
        # Persistent views (survivent au restart)
        self.bot.add_view(WelcomeContinueView())
        self.bot.add_view(StartOnboardingView())

    async def get_owner_id(self):
        if self._owner_id is None:
            app = await self.bot.application_info()
            self._owner_id = app.owner.id
        return self._owner_id

    async def is_admin(self, user_id):
        if user_id == await self.get_owner_id():
            return True
        if WHITELIST_FILE.exists():
            try:
                wl = json.loads(WHITELIST_FILE.read_text(encoding="utf-8"))
                return user_id in wl
            except Exception:
                pass
        return False

    async def require_admin(self, interaction):
        if not await self.is_admin(interaction.user.id):
            msg = "Tu n'es pas autorisé."
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
            return False
        return True

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Quand un nouveau membre rejoint:
        - si auto_create_ticket_on_join=True (defaut): cree direct le ticket
        - sinon: envoie un message dans le salon welcome avec bouton Continuer
        """
        if member.bot:
            return
        # Si l'user avait une suppression planifiee, l'annuler (il est revenu)
        if _serveur_fr(member.guild):
            try:
                await marquer_revenu_fr(member.guild, member)
            except Exception as e:                           # noqa: BLE001
                log.warning(f"on_member_join : retour de {member.id} non note ({type(e).__name__}: {e})")
        pending = load_pending()
        if str(member.id) in pending:
            del pending[str(member.id)]
            save_pending(pending)
            log.info(f"on_member_join: suppression annulee pour {member.id} (revenu sur le serveur)")
        cfg = load_welcome_config()

        # Serveur bridé sans la fonction tickets -> pas de ticket / welcome auto.
        import guild_features as gf
        if not gf.enabled(member.guild, "tickets"):
            return

        # Serveur US (Youl4b, YouCham) : un dossier perso par membre
        # (create_us_tickets), PAS le parcours VA classique. Aucune fiche
        # users.json n'est lue ni écrite : un VA de Youl4b qui rejoint YouCham
        # y a son dossier aussi (le refus « déjà VA sur … » est celui de
        # setup_va_ticket, jamais atteint ici).
        if gf.is_us_guild(member.guild):
            try:
                created, errors = await create_us_tickets(member.guild, member, bot=self.bot)
                if errors:
                    log.error(f"on_member_join US tickets: {errors} (member={member.id})")
                else:
                    log.info(f"on_member_join US: {len(created)} salon(s) crees pour {member.id}")
            except Exception as e:
                log.error(f"on_member_join US tickets exception: {e}")
            return

        vcfg = _verif_config(member.guild)
        if vcfg and not vcfg.get("porte") and vcfg.get("role_verifie"):
            # verification pas encore ouverte : verifie d'office, pour que le
            # jour ou elle s'ouvre, personne de deja la ne perde rien
            role = member.guild.get_role(int(vcfg["role_verifie"]))
            if role is not None and not _a_le_role(member, role.id):
                try:
                    await member.add_roles(role, reason="Verifie d'office (verification pas encore ouverte)")
                except Exception as e:                       # noqa: BLE001
                    log.warning(f"on_member_join : ✅ non pose a {member.id} : {e}")
        porte = _verif_porte(member.guild)
        if porte and not _a_le_role(member, porte["role_verifie"]):
            log.info(f"on_member_join: {member.id} attend la verification "
                     f"(son ticket viendra avec ✅ Verifie)")
            return
        await self._accueillir(member, cfg)

    async def _accueillir(self, member, cfg):
        """Le parcours d'arrivee d'un VA : ticket direct, ou bienvenue avec
        « Continuer ». A l'arrivee -- ou, sur un serveur a verification, quand
        ✅ Verifie est pose (_apres_verification)."""
        # Mode auto-ticket: cree direct le salon, sans passer par le welcome public
        if cfg.get("auto_create_ticket_on_join", True):
            try:
                channel, error = await setup_va_ticket(member.guild, member, bot=self.bot)
                if error:
                    log.error(f"on_member_join auto-ticket: {error} (member={member.id})")
                else:
                    log.info(f"on_member_join: ticket cree automatiquement pour {member.id} -> {channel.id}")
                    e = load_users().get(str(member.id))
                    await self.donner_role_model(
                        member, (e or {}).get("identity") if isinstance(e, dict) else None)
                    # le ticket vient de l'ouvrir au VA (ou de le rouvrir a un
                    # retour) : sans role de model, il ne doit rien voir
                    try:
                        await salon_perso_suit_role_model(member.guild, member)
                    except Exception as x:                   # noqa: BLE001
                        log.warning(f"salon perso de {member.id} : {x}")
            except Exception as e:
                log.error(f"on_member_join auto-ticket exception: {e}")
            return

        # Mode classique: envoyer un message welcome avec bouton Continuer
        channel_id = cfg.get("welcome_channel_id")
        if not channel_id:
            log.warning(f"on_member_join: aucun welcome_channel_id configuré, member={member.id}")
            return
        channel = member.guild.get_channel(channel_id)
        if not channel:
            log.warning(f"on_member_join: welcome_channel_id={channel_id} introuvable")
            return
        # Reset override perso (ancien VA revenu) sinon ils voient pas le message
        try:
            await channel.set_permissions(member, overwrite=None, reason="Reset override au rejoin")
        except Exception:
            pass
        try:
            _raw_pub = cfg["welcome_public_message"].replace("\\n", "\n")
            try:
                text = _raw_pub.format(mention=member.mention)
            except (KeyError, ValueError, IndexError):
                text = _raw_pub.replace("{mention}", member.mention)
            await channel.send(content=text, view=WelcomeContinueView())
        except Exception as e:
            log.error(f"on_member_join: erreur envoi welcome: {e}")

    async def donner_role_model(self, member, identite):
        """Le role de sa model a un VA qui n'en a aucun (ticket neuf, fiche
        faite par /adduser). Pose par le bot : _apres_roles_models ne lui
        reposte pas un menu que le ticket vient de recevoir."""
        if not identite or models_du_membre(member):
            return False
        role = role_du_model(member.guild, identite)
        if role is None:
            return False
        if not hasattr(self, "_roles_auto"):
            self._roles_auto = set()
        self._roles_auto.add(member.id)
        try:
            await member.add_roles(role, reason=f"Model {identite} (fiche du VA)")
            return True
        except Exception as e:                               # noqa: BLE001
            self._roles_auto.discard(member.id)
            log.warning(f"role {identite} non pose a {member.id} : {e}")
            return False

    async def _apres_roles_models(self, before, after):
        """Les roles de model ont change (serveur FR) : la fiche suit.

        - La model principale (fiche users.json, celle du contenu sans menu
          precis) devient la premiere des roles si elle n'en fait plus partie ;
          le ticket passe dans sa categorie.
        - Les salons des models : toutes celles des roles, aucune autre.
        - Les lignes de menu du ticket suivent les roles : une par model,
          epinglees, celle d'une model perdue retiree (lignes_suivent_roles).
        Rien sans fiche (pas encore de ticket). Quand tous les roles partent,
        la fiche garde sa model : un role rendu repose sa ligne."""
        if getattr(after, "bot", False):
            return
        avant, apres = models_du_membre(before), models_du_membre(after)
        if avant == apres:
            return
        # Le lien GetMySocial de chaque model suit le role (liens_fr.aligner),
        # A COTE : une generation de lien tient le meme verrou pendant tout son
        # reseau, la fiche et les salons n'ont pas a l'attendre. Avant tout
        # return : un VA sans plus aucun role, ou dont le role est pose par le
        # bot, est concerne aussi.
        t = asyncio.create_task(self._liens_suivent(after.guild, [after.id]))
        self._taches_liens.add(t)
        t.add_done_callback(self._taches_liens.discard)
        if not apres:
            # plus aucune model : plus ses salons ni ses lignes de menu ; sa
            # fiche attend un role (un role rendu repose la ligne)
            await sync_general_channel_access(after.guild, after, [])
            log.info(f"models : {after.id} n'a plus de role de model (salons retires)")
            e0 = load_users().get(str(after.id))
            ch0 = after.guild.get_channel(int((e0 or {}).get("channel_id") or 0)) \
                if isinstance(e0, dict) else None
            if ch0 is not None and not (getattr(self, "_roles_auto", set()) & {after.id}):
                try:
                    await lignes_suivent_roles(after.guild, after, ch0, self.bot)
                except Exception as x:                       # noqa: BLE001
                    log.warning(f"lignes de menu de {after.id} non alignees : {x}")
            return
        auto = after.id in getattr(self, "_roles_auto", set())
        getattr(self, "_roles_auto", set()).discard(after.id)
        users = load_users()
        e = users.get(str(after.id))
        if not isinstance(e, dict):
            return
        ch = after.guild.get_channel(int(e.get("channel_id") or 0))
        ident = str(e.get("identity") or "").strip().lower()
        if ident not in apres:
            e["identity"] = apres[0]
            save_users(users)
            log.info(f"models : {after.id} passe de {ident or '-'} a {apres[0]} (roles {apres})")
            cat = find_identity_category(after.guild, apres[0])
            if ch is not None and cat is not None and getattr(ch, "category", None) != cat:
                try:
                    await ch.edit(category=cat, sync_permissions=False,
                                  reason=f"Model {apres[0]} (role)")
                except Exception as x:                       # noqa: BLE001
                    log.warning(f"ticket de {after.id} non deplace vers {apres[0]} : {x}")
        await sync_general_channel_access(after.guild, after, apres)
        if ch is None:
            return
        # Une ligne par model gagnee, celle d'une model perdue retiree, toutes
        # epinglees sans avis (lignes_suivent_roles). Role pose par le bot a la
        # creation du ticket (`auto`) : sa ligne est deja la, elle est
        # seulement epinglee.
        try:
            await lignes_suivent_roles(after.guild, after, ch, self.bot)
        except Exception as x:                               # noqa: BLE001
            log.warning(f"lignes de menu de {after.id} non alignees : {x}")

    async def _apres_verification(self, before, after):
        """✅ Verifie vient d'etre pose (par Luigi, cogs verif_discord) sur un
        serveur a verification : le parcours d'arrivee demarre maintenant.

        Rien pour qui a DEJA son ticket sur ce serveur : la pose en masse de ✅
        aux membres deja la (03/10/2026) ne devait pas refaire 155 tickets ni
        re-isoler tout le monde. Rien non plus pour le staff et les bots."""
        if getattr(after, "bot", False):
            return
        porte = _verif_porte(after.guild)
        if not porte:
            # Porte FERMÉE (Va IG) : l'arrivée crée le ticket et pose ✅ d'office.
            # Mais un ✅ posé À LA MAIN plus tard, sur quelqu'un SANS ticket
            # (arrivé pendant une panne, ticket perdu), ne donnait rien.
            # Propriétaire, 13/10/2026 : « quand je mets quelqu'un en vérifié ça
            # doit lui ouvrir un ticket », « pour IG ça envoie à une des models
            # aléatoire » (setup_va_ticket -> identite_pour_serveur : la model
            # qui a le moins de VA, au hasard entre les ex æquo). Pas dans les
            # dix minutes qui suivent l'arrivée : c'est alors la pose d'office,
            # et _accueillir crée déjà le ticket — deux tickets sinon. Les
            # serveurs à tickets_discord (Twitter, Threads) ont le leur.
            vcfg = _verif_config(after.guild)
            try:
                import tickets_discord as _tk
                a_part = str(after.guild.id) in _tk.SERVEURS_TICKETS
            except Exception:                                # noqa: BLE001
                a_part = True
            arrive = getattr(after, "joined_at", None)
            if (not vcfg or not vcfg.get("role_verifie") or a_part
                    or (arrive is not None
                        and datetime.now(timezone.utc) - arrive < timedelta(minutes=10))):
                return
            porte = vcfg
        rid = porte["role_verifie"]
        if _a_le_role(before, rid) or not _a_le_role(after, rid):
            return
        e = load_users().get(str(after.id))
        cid = int((e or {}).get("channel_id") or 0) if isinstance(e, dict) else 0
        if cid and after.guild.get_channel(cid) is not None:
            return
        try:
            from cogs.user import _is_staff_member
            if _is_staff_member(after):
                return
        except Exception:                                    # noqa: BLE001
            pass
        log.info(f"verification : {after.id} verifie, parcours d'arrivee")
        await self._accueillir(after, load_welcome_config())

    @commands.Cog.listener()
    async def on_interaction(self, interaction):
        """Un clic d'un VA sur un bouton du bot principal (menu, contenu, lien,
        outils…) compte pour son activite. Le cog vaactivity tourne sur le bot
        ADMIN, et Discord n'envoie un clic QU'AU bot qui a poste le bouton :
        depuis ce passage, aucune demande de contenu n'etait comptee et les
        tickets de Va IG restaient 🔴 (constate le 03/10/2026, proprietaire :
        « s'il demande des photos, c'est qu'il est actif »)."""
        try:
            if getattr(interaction.user, "bot", True):
                return
            try:
                # Threads : la pastille 🔴 du salon (tickets_discord.noter_activite)
                import tickets_discord as _tk_act
                _tk_act.noter_activite(str(interaction.guild_id or ""), str(interaction.user.id))
            except Exception:                                # noqa: BLE001
                pass
            adm = _bot_admin()
            if adm is None or adm is self.bot:               # meme bot : il compte deja
                return
            cog = adm.get_cog("VAActivity")
            if cog is not None:
                cog._record(interaction.user.id)
        except Exception as e:                               # noqa: BLE001
            log.debug(f"activite (clic) non comptee : {e}")

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before, after):
        try:
            await self._ticket_change_de_categorie(before, after)
        except Exception as e:                               # noqa: BLE001
            log.error(f"ticket deplace ({getattr(after, 'name', '?')}) : {e}")

    async def _ticket_change_de_categorie(self, before, after):
        """Un ticket deplace A LA MAIN dans la categorie d'une autre model
        (serveur FR) : le VA passe a cette model. Proprietaire, 03/10/2026 :
        « si je change de categorie, ca change la model ».

        Sans ca, auto_sort_channels le remettait dans la categorie de sa fiche
        dix minutes plus tard. La fiche change d'abord (auto_sort la suit),
        puis les roles : le nouveau est AJOUTE avant que l'ancien parte --
        _apres_roles_models poste alors son menu et ouvre ses salons, et un VA
        a plusieurs models garde les autres. Les deplacements du bot lui-meme
        (vers la categorie de sa fiche, vers les archives) ne changent rien."""
        guild = getattr(after, "guild", None)
        if not _serveur_fr(guild) or not isinstance(after, discord.TextChannel):
            return
        if getattr(before, "category_id", None) == getattr(after, "category_id", None):
            return
        cat = getattr(after, "category", None)
        model = str(getattr(cat, "name", "") or "").strip().lower()
        if not model or model not in models_du_serveur(guild):
            return
        users = load_users()
        uid = next((u for u, e in users.items() if isinstance(e, dict)
                    and int(e.get("channel_id") or 0) == after.id), None)
        if uid is None:
            return
        fiche = users[uid]
        ancienne = str(fiche.get("identity") or "").strip().lower()
        if ancienne == model:
            return
        fiche["identity"] = model
        save_users(users)
        log.info(f"models : ticket de {uid} deplace dans {model} (etait {ancienne or '-'})")
        membre = guild.get_member(int(uid)) if str(uid).isdigit() else None
        if membre is None:
            return
        nouveau = role_du_model(guild, model)
        vieux = role_du_model(guild, ancienne) if ancienne else None
        if nouveau is not None and nouveau not in membre.roles:
            await membre.add_roles(nouveau, reason=f"Ticket deplace dans {model}")
        if vieux is not None and vieux in membre.roles:
            await membre.remove_roles(vieux, reason=f"Ticket deplace hors de {ancienne}")

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        """Donner @Jailbreak FR doit changer le menu TOUT DE SUITE — sans
        avoir a lancer /resetmenus derriere."""
        try:
            await self._apres_verification(before, after)
        except Exception as e:                               # noqa: BLE001
            log.error(f"apres verification de {getattr(after, 'id', '?')} : {e}")
        try:
            await self._apres_roles_models(before, after)
        except Exception as e:                               # noqa: BLE001
            log.error(f"roles de model de {getattr(after, 'id', '?')} : {e}")
        if before.roles != after.roles:
            try:
                await salon_perso_suit_role_model(after.guild, after)
            except Exception as e:                           # noqa: BLE001
                log.warning(f"salon perso de {getattr(after, 'id', '?')} : {e}")
        try:
            if before.roles == after.roles:
                return
            import guild_features as gf
            if not gf.is_us_guild(after.guild):
                return
            from cogs.user import marche_du_membre
            avant, apres = marche_du_membre(before), marche_du_membre(after)
            if avant == apres:
                return
            cible = _us_ticket_name(after, "menu")
            salon = discord.utils.find(
                lambda c, n=cible: nom_sans_decor(c.name) == n, after.guild.text_channels)
            if salon is None:
                return
            await maj_menu_marche(self.bot, salon, apres)
            log.info(f"[marche] menu de {after} passe en {apres.upper()}")
        except Exception as e:
            log.warning(f"on_member_update menu marche: {e}")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        """Quand un membre quitte, planifier la suppression de son salon dans N jours."""
        if member.bot:
            return
        users = load_users()
        data = users.get(str(member.id))
        if not isinstance(data, dict) or not data.get("channel_id"):
            return
        # Multi-serveurs : ne planifier QUE si le salon de la fiche appartient au
        # serveur QUITTÉ. Sinon (VA du serveur principal qui quitte le serveur US,
        # par ex.), la purge à J+7 effacerait toute sa fiche (identité, paiement,
        # comptes) alors que son salon vit ailleurs.
        if not member.guild.get_channel(data["channel_id"]):
            log.info(f"on_member_remove: {member.id} quitte {member.guild.id} mais son salon "
                     "est sur un autre serveur -> pas de suppression planifiee")
            return
        if _serveur_fr(member.guild):
            # Va IG : le salon reste, la fiche est marquee « parti »
            await marquer_parti_fr(member.guild, member.id, member.name, data["channel_id"])
            return
        cfg = load_welcome_config()
        days = cfg.get("cleanup_days_after_leave", 7)
        delete_at = datetime.now(timezone.utc) + timedelta(days=days)
        pending = load_pending()
        pending[str(member.id)] = {
            "channel_id": data["channel_id"],
            "guild_id": member.guild.id,
            "delete_at": delete_at.isoformat(),
            "user_name": str(member),
        }
        if save_pending(pending) is False:
            return            # refus deja dit au journal
        log.info(f"on_member_remove: suppression de {data['channel_id']} planifiee pour {member.id} a {delete_at.isoformat()}")

    @tasks.loop(hours=1)
    async def check_pending_deletions(self):
        """Verifie chaque heure les suppressions a effectuer. Va IG : aucune,
        les departs y sont marques (suivre_departs_fr), le salon reste."""
        for guild in list(self.bot.guilds):
            if _serveur_fr(guild):
                try:
                    marques = await suivre_departs_fr(self.bot, guild)
                    if marques:
                        log.info(f"departs constates sur {guild.name} : {marques}")
                except Exception as e:                       # noqa: BLE001
                    log.warning(f"departs de {guild.name} : {type(e).__name__}: {e}")
        pending = load_pending()
        if not pending:
            return
        now = datetime.now(timezone.utc)
        to_remove = []
        for user_id, data in list(pending.items()):
            if isinstance(data, dict) and data.get("garder"):
                continue      # VA parti de Va IG : salon et fiche gardes
            try:
                delete_at = datetime.fromisoformat(data["delete_at"])
            except Exception:
                to_remove.append(user_id)
                continue
            if delete_at > now:
                continue
            # Annulee pendant une suppression precedente de ce meme tour ?
            if load_pending().get(user_id) != data:
                continue
            # Suppression
            guild = self.bot.get_guild(data.get("guild_id"))
            if guild and getattr(guild, "unavailable", False):
                continue      # serveur en panne : ses membres sont inconnus, au prochain tour
            if guild and guild.get_member(int(user_id)) is not None:
                # revenu pendant un redemarrage : on_member_join ne l'a pas vu
                log.warning(f"suppression annulee pour {user_id} : il est sur {guild.name}")
                to_remove.append(user_id)
                continue
            if guild:
                channel = guild.get_channel(data.get("channel_id"))
                if channel:
                    try:
                        await channel.delete(reason="Auto-cleanup : VA a quitte le serveur depuis trop longtemps")
                        log.info(f"Salon {channel.id} supprime (VA {user_id} parti)")
                    except Exception as e:
                        log.error(f"Erreur suppression salon {data.get('channel_id')}: {e}")
            # Nettoyer users.json — SAUF si la fiche a été re-pointée sur un AUTRE
            # salon entre-temps (VA recréé ailleurs, ex: /ticketsall serveur US) :
            # dans ce cas on garde la fiche, on retire juste l'entrée pending.
            users = load_users()
            u = users.get(user_id)
            repointe = (isinstance(u, dict) and u.get("channel_id")
                        and u.get("channel_id") != data.get("channel_id"))
            if isinstance(users, FichierIllisible):
                log.error(f"fiche de {user_id} non retiree : users.json illisible, au prochain tour")
                continue
            if user_id in users and not repointe:
                if not archiver_fiche(user_id, users[user_id]):
                    log.error(f"fiche de {user_id} gardee : archive impossible, au prochain tour")
                    continue
                del users[user_id]
                if not save_users(users):
                    continue      # refus deja dit au journal, au prochain tour
            to_remove.append(user_id)
        if to_remove:
            # relu : la copie du debut date d'avant les suppressions de salons,
            # elle remettait un depart annule entre-temps
            frais = load_pending()
            for uid in to_remove:
                if frais.get(uid) == pending.get(uid):
                    frais.pop(uid, None)
            save_pending(frais)

    @check_pending_deletions.before_loop
    async def before_check_deletions(self):
        await self.bot.wait_until_ready()

    async def _liens_suivent(self, guild, uids=None):
        """Les liens FR des VA `uids` (tous les membres si None) suivent leurs
        roles de model : coupes ou remis en service (liens_fr.aligner), puis
        leur ligne de menu redessinee. Les roles sont relus AU MOMENT de
        basculer, pas ceux de l'evenement : le dernier etat gagne toujours."""
        if not _serveur_fr(guild):
            return
        async with self._verrou_liens:
            if uids is None:
                gens = [m for m in guild.members if not m.bot]
            else:
                gens = [m for m in (guild.get_member(int(u)) for u in uids) if m is not None]
            # Va IG ET You FR : un lien reste en service si l'un des deux
            # porte le role de sa model (models_tous_serveurs)
            membres = [(m.id, m.name, models_tous_serveurs(self.bot, m)) for m in gens]
            if not membres:
                return
            try:
                import liens_fr
                faits = await asyncio.to_thread(liens_fr.aligner, membres, uids is None)
            except Exception as e:                           # noqa: BLE001
                log.warning(f"liens FR : roles non suivis ({type(e).__name__}: {e})")
                return
        for f in faits:
            if not f.get("ok"):
                log.warning(f"liens FR : {f.get('nom')} non {'remis' if f.get('actif') else 'coupe'} "
                            f"({f.get('erreur')}) -- reessaye dans 30 min")
                continue
            try:
                from cogs.user import rafraichir_lien_des_menus
                await rafraichir_lien_des_menus(self.bot, f["uid"], f["model"])
            except Exception as e:                           # noqa: BLE001
                log.warning(f"liens FR : menu de {f.get('uid')} non redessine ({e})")

    @tasks.loop(minutes=30)
    async def liens_suivent_roles(self):
        """Toutes les 30 min, et au demarrage : rattrape ce qu'on_member_update
        n'a pas vu (role change pendant un redemarrage, coupure refusee par le
        quota GetMySocial)."""
        for guild in list(self.bot.guilds):
            try:
                await self._liens_suivent(guild)
            except Exception as e:                           # noqa: BLE001
                log.warning(f"liens FR ({getattr(guild, 'name', '?')}) : {type(e).__name__}: {e}")

    @liens_suivent_roles.before_loop
    async def _avant_liens_suivent_roles(self):
        await self.bot.wait_until_ready()

    @tasks.loop(hours=24)
    async def lignes_rattrapage(self):
        """UNE fois (trace LIGNES_FAIT) : chaque ticket du serveur FR passe par
        lignes_suivent_roles. Les roles changes entre le nettoyage des tickets
        (03/10/2026, 14 h 26) et ce correctif avaient laisse la ligne de
        l'ancienne model (Priscah : « alicia » a cote d'« amelia »). Un VA sans
        aucun role garde ses lignes : un role pas encore relu ne vide rien."""
        fait = safe_json.load(LIGNES_FAIT, default={}) or {}
        if fait.get(LIGNES_DEMANDE):
            return
        for guild in list(self.bot.guilds):
            if not _serveur_fr(guild):
                continue
            n = {"tickets": 0, "changes": 0, "rates": 0}
            for uid, e in list((load_users() or {}).items()):
                if not isinstance(e, dict) or not str(uid).isdigit():
                    continue
                ch = guild.get_channel(int(e.get("channel_id") or 0))
                membre = guild.get_member(int(uid))
                if ch is None or membre is None:
                    continue
                n["tickets"] += 1
                try:
                    b = await lignes_suivent_roles(guild, membre, ch, self.bot,
                                                   garder_sans_role=True)
                    if b["retirees"] or b["doublons"] or b["posees"] or b["epinglees"]:
                        n["changes"] += 1
                except Exception as x:                       # noqa: BLE001
                    n["rates"] += 1
                    log.warning(f"rattrapage des lignes : {ch.name} : {type(x).__name__}: {x}")
                await asyncio.sleep(1)
            log.info(f"rattrapage des lignes de menu ({guild.name}) : {n}")
        fait[LIGNES_DEMANDE] = int(time.time())
        safe_json.write(LIGNES_FAIT, fait, indent=1)

    @lignes_rattrapage.before_loop
    async def _avant_lignes_rattrapage(self):
        await self.bot.wait_until_ready()

    @tasks.loop(hours=24)
    async def lignes_redessin(self):
        """UNE fois par disposition (cogs.user.LIGNE_DISPOSITION) : les lignes
        de menu deja postees dans les tickets du serveur FR sont redessinees
        SUR PLACE -- une edition, sans repost, sans epinglage, sans
        notification. Sans ca, le Download retire le 05/10/2026 restait sur
        ~160 lignes epinglees. Reprend ou il s'etait arrete (trace ecrite
        apres chaque ticket) ; une seconde entre deux editions."""
        from cogs.user import LIGNE_DISPOSITION, rafraichir_lien_des_menus
        trace = safe_json.load(LIGNES_REDESSIN_FAIT, default={}) or {}
        if trace.get("version") != LIGNE_DISPOSITION:
            # nouvelle disposition : tout est a refaire, et la trace le dit
            # tout de suite (sinon elle montrait encore l'ancienne « finie »)
            trace = {"version": LIGNE_DISPOSITION, "faits": []}
            safe_json.write(LIGNES_REDESSIN_FAIT, trace, indent=1)
        if trace.get("fin"):
            return
        if self.bot.get_cog("UserCog") is None:
            # sans lui rien ne se redessine : ne pas marquer la passe faite
            log.warning("redessin des lignes de menu : UserCog absent, reessaye demain")
            return
        if not any(_serveur_fr(g) and not getattr(g, "unavailable", False)
                   for g in (getattr(self.bot, "guilds", None) or ())):
            # Serveur FR indisponible au demarrage (panne Discord partielle :
            # on_ready part sans lui) : aucun de ses salons n'est en cache, la
            # passe ne trouvait aucun ticket et se marquait FINIE -- les ~160
            # lignes gardaient leur Download jusqu'a la disposition suivante.
            log.warning("redessin des lignes de menu : serveur FR indisponible, reessaye demain")
            return
        faits = {str(u) for u in (trace.get("faits") or [])}
        n = {"tickets": 0, "lignes": 0, "rates": 0, "absents": 0, "deja": len(faits)}
        for uid, e in list((load_users() or {}).items()):
            if not isinstance(e, dict) or not str(uid).isdigit() or str(uid) in faits:
                continue
            ch = self.bot.get_channel(int(e.get("channel_id") or 0))
            if ch is None:
                # salon supprime (VA parti) ou d'un serveur absent : compte,
                # pas ecarte sans trace -- on ne sait pas de quel serveur il est
                n["absents"] += 1
                continue
            if not _serveur_fr(getattr(ch, "guild", None)):
                continue
            n["tickets"] += 1
            avant = n["rates"]
            try:
                n["lignes"] += await rafraichir_lien_des_menus(
                    self.bot, int(uid), None, pause=1.0, bilan=n)
            except Exception as x:                           # noqa: BLE001
                n["rates"] += 1
                log.warning(f"redessin des lignes : {ch.name} : {type(x).__name__}: {x}")
            # un ticket rate n'est pas marque : il est repris au prochain passage
            if n["rates"] == avant:
                faits.add(str(uid))
                trace["faits"] = sorted(faits)
                safe_json.write(LIGNES_REDESSIN_FAIT, trace, indent=1)
            await asyncio.sleep(1)
        log.info(f"redessin des lignes de menu ({LIGNE_DISPOSITION}) : {n}")
        if n["rates"]:
            return          # pas de « fin » : les rates repassent demain (ou au redemarrage)
        if not n["tickets"] and not n["deja"]:
            # aucun ticket FR trouve, ni maintenant ni avant : cache encore
            # vide plutot que serveur sans ticket -- pas de « fin » sur rien
            # (un passage a vide ne coute qu'une lecture de users.json)
            log.warning(f"redessin des lignes de menu : aucun ticket FR trouve ({n}), reessaye demain")
            return
        trace["fin"] = int(time.time())
        safe_json.write(LIGNES_REDESSIN_FAIT, trace, indent=1)

    @lignes_redessin.before_loop
    async def _avant_lignes_redessin(self):
        await self.bot.wait_until_ready()

    @tasks.loop(minutes=10)
    async def auto_sort_channels(self):
        """Toutes les 10 min, range les salons va-* dans la bonne categorie
        d'identite (si l'admin les a deplaces, ou s'ils ont ete crees sans
        categorie). Silencieux : aucun message envoye, juste les moves."""
        try:
            users = _fiches_a_ranger(self.bot, load_users())
            if not users:
                return
            for guild in self.bot.guilds:
                # Pre-construit la map nom_category_lower -> CategoryChannel
                cat_map = {c.name.lower().strip(): c for c in guild.categories}
                for user_id, data in users.items():
                    ident = data if isinstance(data, str) else (data.get("identity") if isinstance(data, dict) else None)
                    channel_id = data.get("channel_id") if isinstance(data, dict) else None
                    if not ident or not channel_id:
                        continue
                    channel = guild.get_channel(channel_id)
                    if not channel:
                        continue
                    target = ident.lower().strip()
                    category = cat_map.get(target)
                    if not category:
                        continue  # pas de categorie matching, skip silencieusement
                    if channel.category_id == category.id:
                        continue  # deja au bon endroit
                    try:
                        await channel.edit(
                            category=category,
                            reason="Auto-sort : range salon VA dans sa categorie d'identite",
                        )
                        log.info(f"auto_sort: {channel.name} -> {category.name}")
                    except discord.Forbidden:
                        pass  # permission refusee
                    except Exception as e:
                        log.warning(f"auto_sort: erreur {channel.name}: {e}")
        except Exception as e:
            log.error(f"auto_sort_channels erreur globale: {e}")

    @auto_sort_channels.before_loop
    async def before_auto_sort(self):
        await self.bot.wait_until_ready()

    @tasks.loop(minutes=30)
    async def ouvrir_numeros(self):
        """Au demarrage puis toutes les 30 min : chaque -numero-mail est
        ouvert au bot admin, et recoit son panneau s'il ne l'avait pas.

        Le bouton du site faisait la meme chose, a la main : un VA arrive
        apres le dernier clic restait sans panneau (carter_izac, 27/09), et le
        proprietaire ne pouvait pas deviner qu'il fallait recliquer."""
        try:
            await ouvrir_numeros_au_bot_admin(self.bot)
        except Exception as e:                              # noqa: BLE001
            log.warning("ouvrir_numeros : %s: %s", type(e).__name__, e)

    @tasks.loop(minutes=10)
    async def rattraper_presents(self):
        """Au demarrage puis toutes les 10 min : un membre deja la sans
        dossier recoit le sien (ELITE INSTAGRAM). Sans ca, le proprietaire,
        arrive avant le bot, et toute arrivee pendant un redemarrage
        restaient devant un serveur vide."""
        try:
            await dossiers_des_presents(self.bot)
        except Exception as e:                              # noqa: BLE001
            log.warning("rattraper_presents : %s: %s", type(e).__name__, e)

    @rattraper_presents.before_loop
    async def _avant_rattraper_presents(self):
        await self.bot.wait_until_ready()

    @ouvrir_numeros.before_loop
    async def _avant_ouvrir_numeros(self):
        await self.bot.wait_until_ready()
        # Le bot admin demarre a cote : l'attendre un peu, sinon le premier
        # passage (celui qui rattrape les salons existants) ne ferait rien.
        for _ in range(60):
            adm = _bot_admin()
            if adm is not None and adm.is_ready():
                return
            await asyncio.sleep(5)

    @tasks.loop(minutes=10)
    async def auto_secure_general_channels(self):
        """Toutes les 10 min, securise les salons general-<identity> :
        - @everyone view_channel=False (cache par defaut)
        - chaque VA de l'identite X a view_channel=True sur general-X
        - les autres VAs (qui ne sont plus sur cette identite) sont retires.

        Silencieux : pas de message envoye.
        """
        try:
            users = load_users()
            for guild in self.bot.guilds:
                # Serveur au marche unique (You US, You FR) : les
                # 💥・banger-<model> y sont a TOUT le monde. Sans cette
                # sortie, ce tour les cachait a @everyone des leur creation
                # -- aucun membre n'y a de fiche VA pour les lui rouvrir --
                # et un VA de Va IG de passage y recevait un droit a son nom.
                if marche_unique(guild):
                    continue
                # Build identity_lower -> set of Member objects (VAs actifs)
                identity_to_members = {}
                for user_id, data in users.items():
                    ident = data if isinstance(data, str) else (
                        data.get("identity") if isinstance(data, dict) else None
                    )
                    if not ident:
                        continue
                    try:
                        member = guild.get_member(int(user_id))
                    except Exception:
                        member = None
                    if not member:
                        continue
                    # ses models par les roles (serveur FR), sinon sa fiche :
                    # sans ca, la 2e model d'un VA lui etait retiree ici
                    for i in identites_du_membre(member, ident):
                        identity_to_members.setdefault(i, set()).add(member)

                for ch in guild.text_channels:
                    suffix = _identity_of_channel(ch.name)  # general-/banger-/exemple-compte-
                    if suffix is None or _salon_archive(ch):
                        continue          # archive : plus de droits a redonner

                    # 1) @everyone : cache le salon par defaut
                    everyone = guild.default_role
                    if ch.overwrites_for(everyone).view_channel is not False:
                        try:
                            await ch.set_permissions(
                                everyone,
                                view_channel=False,
                                reason="Auto-secure: restreint au identite",
                            )
                        except Exception:
                            pass

                    # 2) Grant view aux VAs de cette identite
                    expected = identity_to_members.get(suffix, set())
                    for member in expected:
                        cur = ch.overwrites_for(member)
                        if cur.view_channel is not True:
                            try:
                                await ch.set_permissions(
                                    member,
                                    **droits_va_salon(ch),
                                    reason=f"Auto-secure: VA assignee a {suffix}",
                                )
                            except Exception:
                                pass

                    # 3) Remove l'overwrite des VAs qui ne sont pas/plus sur cette identite
                    #
                    # UN SALON QUE PERSONNE NE RECLAME NE PURGE RIEN.
                    #
                    # `expected` vide ne veut pas dire « plus aucun VA sur
                    # cette identite » : ca veut surtout dire que le suffixe
                    # du salon ne correspond a aucune fiche. Un salon renomme,
                    # une identite renommee, un champ `identity` vide -- et
                    # cette etape retirait l'acces de TOUS les membres non
                    # staff du salon, en silence, puis le refaisait toutes les
                    # dix minutes. Le cout d'une purge a tort (un VA coupe de
                    # ses salons sans un mot) est sans commune mesure avec
                    # celui d'une purge oubliee (un ancien VA qui voit encore
                    # un salon).
                    if not expected:
                        _signaler_une_fois(("auto-secure", ch.id), logging.WARNING,
                                           "[auto-secure] %s : aucune fiche VA ne "
                                           "reclame « %s » — purge ignoree (signale "
                                           "une fois par demarrage).", ch.name, suffix)
                        continue
                    for target, ow in list(ch.overwrites.items()):
                        if not isinstance(target, discord.Member):
                            continue
                        if target in expected:
                            continue
                        # Garde le bot lui-meme
                        if target == guild.me:
                            continue
                        # Garde le STAFF (boss / admins) : ne JAMAIS leur retirer
                        # l'acces aux generaux, sinon le boss ne voit plus general-X
                        # des identites ou il n'est pas assigne comme VA.
                        try:
                            gp = target.guild_permissions
                            if gp.administrator or gp.manage_guild or gp.manage_channels:
                                continue
                        except Exception:
                            pass
                        if ow.view_channel is not None:
                            try:
                                await ch.set_permissions(
                                    target,
                                    overwrite=None,
                                    reason="Auto-secure: VA pas sur cette identite",
                                )
                            except Exception:
                                pass
        except Exception as e:
            log.error(f"auto_secure_general_channels erreur: {e}")
        # les bangers : personne n'y ecrit (salon_banger), sur chaque serveur,
        # Youl4b compris, ou aucun VA n'a de droit a son nom
        for guild in self.bot.guilds:
            try:
                await verrouiller_bangers(guild)
            except Exception as e:                           # noqa: BLE001
                log.warning("bangers %s : %s: %s", guild.id, type(e).__name__, e)
            # Va IG : plus aucun role Jailbreak (SANS_ROLE_JAILBREAK)
            try:
                await retirer_roles_jailbreak(guild)
            except Exception as e:                           # noqa: BLE001
                log.warning("roles Jailbreak %s : %s: %s", guild.id, type(e).__name__, e)

    @auto_secure_general_channels.before_loop
    async def before_auto_secure(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="setwelcomechannel", description="[ADMIN] Définit le salon où arrivera le welcome auto + configure perms")
    @app_commands.describe(channel="Le salon (laisse vide pour utiliser le salon courant)")
    async def setwelcomechannel(self, interaction: discord.Interaction, channel: discord.TextChannel = None):
        if not await self.require_admin(interaction):
            return
        target = channel or interaction.channel
        cfg = load_welcome_config()
        cfg["welcome_channel_id"] = target.id
        save_welcome_config(cfg)
        perms_msg = ""
        try:
            await target.set_permissions(
                target.guild.default_role,
                view_channel=True,
                read_message_history=True,
                send_messages=False,
                reason="Welcome channel: read-only pour @everyone",
            )
            perms_msg = (
                "\n✅ Permissions @everyone : voit le salon mais ne peut **pas écrire**.\n"
                "💡 Les messages de bienvenue s'auto-suppriment quand un VA clique sur Continuer "
                "→ le salon reste propre, les nouveaux VAs ne voient que leur message."
            )
        except Exception as e:
            perms_msg = f"\n⚠️ Impossible de configurer les permissions : {e}"
        await interaction.response.send_message(
            f"✅ Salon welcome auto : {target.mention}{perms_msg}",
            ephemeral=True,
        )

    @app_commands.command(
        name="autoticket",
        description="[ADMIN] True = ticket cree direct quand un VA rejoint, False = bouton Continuer",
    )
    @app_commands.describe(enabled="True (defaut) = auto, False = mode classique avec bouton")
    async def autoticket(self, interaction: discord.Interaction, enabled: bool):
        if not await self.require_admin(interaction):
            return
        cfg = load_welcome_config()
        cfg["auto_create_ticket_on_join"] = enabled
        save_welcome_config(cfg)
        if enabled:
            msg = (
                "✅ **Auto-ticket activé**\n\n"
                "Quand un VA rejoint, son salon est créé **automatiquement** "
                "sans passer par le salon welcome."
            )
        else:
            msg = (
                "✅ **Auto-ticket désactivé**\n\n"
                "Quand un VA rejoint, il reçoit un message dans le salon welcome "
                "avec le bouton **Continuer** pour créer son ticket."
            )
        await interaction.response.send_message(msg, ephemeral=True)

    @app_commands.command(name="setwelcomemessage", description="[ADMIN] Modifie le message de bienvenue public (\\n pour retour ligne)")
    @app_commands.describe(message="Nouveau message complet du welcome public")
    async def setwelcomemessage(self, interaction: discord.Interaction, message: str):
        if not await self.require_admin(interaction):
            return
        cfg = load_welcome_config()
        cfg["welcome_public_message"] = message
        save_welcome_config(cfg)
        preview = message.replace("\\n", "\n").replace("{mention}", interaction.user.mention)
        await interaction.response.send_message(
            f"✅ Message welcome mis à jour. Preview :\n\n{preview[:1800]}",
            ephemeral=True,
        )

    @app_commands.command(name="setticketintrofile", description="[ADMIN] Modifie le message d'intro du ticket via fichier .txt (pratique pour long texte)")
    @app_commands.describe(file="Fichier .txt avec le texte complet (\\n = retour ligne automatique)")
    async def setticketintrofile(self, interaction: discord.Interaction, file: discord.Attachment):
        if not await self.require_admin(interaction):
            return
        if not file.filename.lower().endswith(".txt"):
            await interaction.response.send_message("Le fichier doit être un .txt", ephemeral=True)
            return
        content = (await file.read()).decode("utf-8", errors="ignore").strip()
        cfg = load_welcome_config()
        cfg["ticket_intro_message"] = content
        save_welcome_config(cfg)
        preview = content.replace("\\n", "\n").replace("{mention}", interaction.user.mention)
        await interaction.response.send_message(
            f"✅ Message ticket mis à jour depuis fichier. Preview :\n\n{preview[:1800]}",
            ephemeral=True,
        )

    @app_commands.command(name="welcomesettings", description="[ADMIN] Voir la config du welcome")
    async def welcomesettings(self, interaction: discord.Interaction):
        if not await self.require_admin(interaction):
            return
        cfg = load_welcome_config()
        channel_id = cfg.get("welcome_channel_id")
        channel = interaction.guild.get_channel(channel_id) if channel_id else None
        text = (
            "⚙️ **Config welcome**\n"
            f"Salon welcome : {channel.mention if channel else '❌ Non configuré'}\n\n"
            "**Message public :**\n"
            f"```\n{cfg.get('welcome_public_message', '')[:500]}\n```\n"
            "**Message ticket (privé) :**\n"
            f"```\n{cfg.get('ticket_intro_message', '')[:500]}\n```"
        )
        await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="cleanupdays", description="[ADMIN] Délai avant suppression auto du salon quand un VA quitte")
    @app_commands.describe(days="Nombre de jours (défaut: 7)")
    async def cleanupdays(self, interaction: discord.Interaction, days: int):
        if not await self.require_admin(interaction):
            return
        if days < 0 or days > 365:
            await interaction.response.send_message("Doit être entre 0 et 365.", ephemeral=True)
            return
        cfg = load_welcome_config()
        cfg["cleanup_days_after_leave"] = days
        save_welcome_config(cfg)
        await interaction.response.send_message(
            f"✅ Suppression auto : **{days} jour(s)** après le départ d'un VA.",
            ephemeral=True,
        )

    @app_commands.command(
        name="showsalon",
        description="[ADMIN] Rendre un salon (texte OU vocal) visible par TOUS les VAs",
    )
    @app_commands.describe(salon="Le salon ou vocal a rendre visible aux VAs (existants + futurs)")
    async def showsalon(
        self,
        interaction: discord.Interaction,
        salon: Union[discord.TextChannel, discord.VoiceChannel, discord.StageChannel],
    ):
        if not await self.require_admin(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        # 1) Ajoute a la liste blanche -> les FUTURS VAs ne seront plus isoles de ce salon
        cfg = load_welcome_config()
        ids = list(cfg.get("extra_visible_channel_ids", []))
        already = salon.id in ids
        caches = list(cfg.get("hidden_from_va_channel_ids", []))
        if not already or salon.id in caches:
            cfg["extra_visible_channel_ids"] = ids + ([] if already else [salon.id])
            cfg["hidden_from_va_channel_ids"] = [i for i in caches if i != salon.id]
            save_welcome_config(cfg)
        # 2) Debloque les VAs EXISTANTS : retire l'overwrite view_channel=False
        #    pose par l'isolation. Pour un VOCAL : on autorise aussi a REJOINDRE
        #    (connect), pas juste a voir.
        is_voice = isinstance(salon, (discord.VoiceChannel, discord.StageChannel))
        fixed = await debloquer_pour_les_va(salon, "showsalon - rendre visible aux VAs")
        kind = "vocal" if is_voice else "salon"
        extra = " (voir + rejoindre)" if is_voice else ""
        await interaction.followup.send(
            f"✅ {salon.mention} ({kind}) est maintenant visible par les VAs.\n"
            f"• Liste blanche : {'déjà présent' if already else 'ajouté'} (futurs VAs ✅)\n"
            f"• {fixed} VA(s) existant(s) débloqué(s){extra}.\n\n"
            f"_Relance la commande pour chaque salon/vocal d'aide à rendre visible._",
            ephemeral=True,
        )

    @app_commands.command(
        name="hidesalon",
        description="[ADMIN] Re-cacher un salon/vocal aux VAs (inverse de /showsalon)",
    )
    @app_commands.describe(salon="Le salon ou vocal a cacher aux VAs (ex: bienvenue, payement)")
    async def hidesalon(
        self,
        interaction: discord.Interaction,
        salon: Union[discord.TextChannel, discord.VoiceChannel, discord.StageChannel],
    ):
        if not await self.require_admin(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        if guild is None:
            await interaction.followup.send("À utiliser dans un serveur.", ephemeral=True)
            return
        # 1) Retire de la liste blanche -> les futurs VAs seront isoles de ce salon
        cfg = load_welcome_config()
        ids = list(cfg.get("extra_visible_channel_ids", []))
        # garde la trace : l'entretien de Va IG (cogs/outils) remettrait sinon
        # dans la liste blanche un salon que tout ✅ Verifie voit par son role
        caches = list(cfg.get("hidden_from_va_channel_ids", []))
        if salon.id in ids or salon.id not in caches:
            cfg["extra_visible_channel_ids"] = [i for i in ids if i != salon.id]
            if salon.id not in caches:
                cfg["hidden_from_va_channel_ids"] = caches + [salon.id]
            save_welcome_config(cfg)
        # 2) Cache pour chaque VA EXISTANT (membre dans users.json). On ne touche
        #    JAMAIS au staff (boss / admins) pour ne pas leur cacher le salon.
        users = load_users()
        hidden = 0
        for uid in list(users.keys()):
            if not str(uid).isdigit():
                continue
            member = guild.get_member(int(uid))
            if member is None:
                continue
            try:
                gp = member.guild_permissions
                if gp.administrator or gp.manage_guild or gp.manage_channels:
                    continue
            except Exception:
                pass
            try:
                await salon.set_permissions(
                    member, view_channel=False,
                    reason="hidesalon - cacher aux VAs",
                )
                hidden += 1
            except Exception:
                pass
        await interaction.followup.send(
            f"✅ {salon.mention} est maintenant **caché** aux VAs.\n"
            f"• Retiré de la liste blanche (futurs VAs isolés ✅)\n"
            f"• {hidden} VA(s) existant(s) recaché(s).\n"
            f"_(le staff garde l'accès)_",
            ephemeral=True,
        )

    @app_commands.command(
        name="cleansalons",
        description="[ADMIN] Enlève les emojis au début des noms des salons d'identité",
    )
    async def cleansalons(self, interaction: discord.Interaction):
        if not await self.require_admin(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        if guild is None:
            await interaction.followup.send("À utiliser dans un serveur.", ephemeral=True)
            return
        import re as _re
        renamed = []
        for ch in guild.text_channels:
            # Seulement les salons par-identité (general/banger/exemple-compte-X)
            if _identity_of_channel(ch.name) is None:
                continue
            # Retire les caractères non-alphanumériques en DÉBUT de nom
            # (emoji, ・, ·, espaces, tirets décoratifs). Garde général-X (accent ok).
            clean = _re.sub(r"^[^0-9A-Za-zÀ-ÿ]+", "", ch.name).strip()
            if clean and clean != ch.name:
                try:
                    old = ch.name
                    await ch.edit(name=clean, reason="cleansalons - retrait emoji")
                    renamed.append(f"{old} → {clean}")
                except Exception as e:
                    renamed.append(f"⚠️ {ch.name} : {e}")
        if not renamed:
            await interaction.followup.send(
                "✅ Rien à nettoyer — les salons d'identité n'ont pas d'emoji au début.",
                ephemeral=True,
            )
            return
        txt = "✅ **Salons nettoyés** :\n" + "\n".join(f"• {r}" for r in renamed)
        await interaction.followup.send(txt[:1990], ephemeral=True)

    @app_commands.command(name="pendingdeletions", description="[ADMIN] Liste les VAs partis dont le salon va être supprimé")
    async def pendingdeletions(self, interaction: discord.Interaction):
        if not await self.require_admin(interaction):
            return
        pending = load_pending()
        if not pending:
            await interaction.response.send_message("Aucune suppression planifiée.", ephemeral=True)
            return
        lines = []
        for uid, data in pending.items():
            if isinstance(data, dict) and data.get("garder"):
                lines.append(f"• `{data.get('user_name', uid)}` (id: {uid}) → parti, **salon gardé**")
                continue
            try:
                delete_at = datetime.fromisoformat(data["delete_at"])
                delta = delete_at - datetime.now(timezone.utc)
                days_left = max(0, delta.days)
                hours_left = max(0, int(delta.total_seconds() / 3600))
            except Exception:
                days_left = "?"
                hours_left = "?"
            name = data.get("user_name", uid)
            lines.append(f"• `{name}` (id: {uid}) → suppression dans **{days_left}j** ({hours_left}h)")
        await interaction.response.send_message(
            f"**Suppressions planifiées** ({len(pending)})\n" + "\n".join(lines[:20]),
            ephemeral=True,
        )

    @app_commands.command(name="canceldeletion", description="[ADMIN] Annule la suppression planifiée pour un VA")
    @app_commands.describe(user="Le VA dont annuler la suppression")
    async def canceldeletion(self, interaction: discord.Interaction, user: discord.User):
        if not await self.require_admin(interaction):
            return
        pending = load_pending()
        # « Aucune suppression planifiée » serait faux : le salon partirait une
        # fois le fichier repare
        non_annulee = (f"⚠️ La liste des départs n'a pas pu être lue ou écrite : la suppression "
                       f"du salon de {user.mention} n'est **pas** annulée. Le détail est au journal du bot.")
        if isinstance(pending, FichierIllisible):
            await interaction.response.send_message(non_annulee, ephemeral=True)
            return
        if str(user.id) not in pending:
            await interaction.response.send_message(
                f"Aucune suppression planifiée pour {user.mention}.", ephemeral=True
            )
            return
        del pending[str(user.id)]
        if not save_pending(pending):
            await interaction.response.send_message(non_annulee, ephemeral=True)
            return
        await interaction.response.send_message(
            f"✅ Suppression annulée pour {user.mention}. Son salon est conservé.",
            ephemeral=True,
        )




    @app_commands.command(name="resetva", description="[ADMIN] Reset complet d'un VA: efface assignation + supprime son salon")
    @app_commands.describe(
        user="Le VA à reset",
        delete_channel="True = supprime aussi son salon (défaut True)"
    )
    async def resetva(self, interaction: discord.Interaction, user: discord.Member, delete_channel: bool = True):
        if not await self.require_admin(interaction):
            return
        users = load_users()
        if isinstance(users, FichierIllisible):
            await interaction.response.send_message(
                "⚠️ Les fiches des VA sont illisibles pour l'instant : rien n'a été touché.",
                ephemeral=True)
            return
        existing = users.get(str(user.id))
        deleted = False
        echec_salon = ""   # la suppression refusee etait avalee : l'admin croyait
                           # le salon parti alors qu'il etait toujours la
        if delete_channel and isinstance(existing, dict) and existing.get("channel_id"):
            channel = interaction.guild.get_channel(existing["channel_id"])
            if channel:
                try:
                    await channel.delete(reason="Reset VA")
                    deleted = True
                except Exception as e:
                    echec_salon = (f"\n⚠️ **Son salon {channel.mention} n'a PAS pu être supprimé** "
                                   f"({type(e).__name__}) — supprime-le à la main, ou donne au bot "
                                   f"la permission **Gérer les salons**.")
        users = load_users()      # relu : le salon vient d'etre supprime (attente Discord)
        users.pop(str(user.id), None)
        fiche_ok = save_users(users) is not False
        # Aussi clear les pending deletions
        pending = load_pending()
        pending.pop(str(user.id), None)
        save_pending(pending)
        # Retire l'acces a TOUS les salons general-*
        try:
            await sync_general_channel_access(interaction.guild, user, "")
        except Exception:
            pass
        msg = (f"✅ {user.mention} reseté complètement." if fiche_ok else
               f"⚠️ La fiche de {user.mention} n'a PAS pu être effacée (fichier illisible).")
        if deleted:
            msg += " Salon supprimé."
        msg += echec_salon
        await interaction.response.send_message(msg, ephemeral=True)


    @app_commands.command(name="assignmentmode", description="[ADMIN] Mode d'attribution: round_robin (équitable) ou random (aléatoire)")
    @app_commands.describe(mode="round_robin (chacune une fois avant repetition) ou random (aleatoire pur)")
    @app_commands.choices(mode=[
        app_commands.Choice(name="round_robin (équitable)", value="round_robin"),
        app_commands.Choice(name="random (aléatoire pur)", value="random"),
    ])
    async def assignmentmode(self, interaction: discord.Interaction, mode: app_commands.Choice[str]):
        if not await self.require_admin(interaction):
            return
        cfg = load_welcome_config()
        cfg["assignment_mode"] = mode.value
        if mode.value == "round_robin":
            # Reset le pool
            cfg["rotation_pool"] = []
        save_welcome_config(cfg)
        if mode.value == "round_robin":
            explanation = "Chaque identité sera attribuée une fois avant qu'aucune ne soit ré-utilisée."
        else:
            explanation = "Tirage aléatoire pur (peut répéter)."
        await interaction.response.send_message(
            f"✅ Mode d'attribution : **{mode.name}**\n{explanation}",
            ephemeral=True,
        )

    @app_commands.command(name="rotationstatus", description="[ADMIN] Voir l'état du round-robin (identités restantes dans le tour)")
    async def rotationstatus(self, interaction: discord.Interaction):
        if not await self.require_admin(interaction):
            return
        cfg = load_welcome_config()
        identities = list_identities()
        pool = cfg.get("rotation_pool", [])
        pool = [p for p in pool if p in identities]
        mode = cfg.get("assignment_mode", "round_robin")
        msg = f"⚙️ **Mode :** `{mode}`\n\n"
        if mode == "round_robin":
            if pool:
                msg += f"**Identités restantes dans ce tour** ({len(pool)}) : `{', '.join(pool)}`"
            else:
                msg += "🔄 Pool vide. Au prochain VA, le tour repart avec toutes les identités."
        else:
            msg += "Mode random pur : pas de tour à suivre."
        await interaction.response.send_message(msg, ephemeral=True)

    @app_commands.command(name="toggleidentity", description="[ADMIN] Active/désactive une identité (donnees preservees)")
    @app_commands.describe(name="Nom de l'identité", enabled="True = active, False = désactivée (skip lors des assignations)")
    async def toggleidentity(self, interaction: discord.Interaction, name: str, enabled: bool):
        if not await self.require_admin(interaction):
            return
        safe = name.lower().strip()
        if safe not in list_identities():
            # Une reserve existe bien, elle est seulement hors rotation :
            # « introuvable » enverrait chercher un dossier qui est la.
            _msg = f"Identité `{safe}` introuvable. Voir /listidentites."
            if safe in reserves_hors_liste():
                try:
                    import type_identite as _ti
                    _msg = _ti.refus_assignation(safe) or _msg
                except Exception:
                    pass
            await interaction.response.send_message(_msg, ephemeral=True)
            return
        cfg = load_identities_config()
        cfg.setdefault(safe, {})["enabled"] = enabled
        save_identities_config(cfg)
        # Aussi nettoyer le pool de rotation
        welcome_cfg = load_welcome_config()
        pool = welcome_cfg.get("rotation_pool", [])
        if not enabled and safe in pool:
            pool.remove(safe)
            welcome_cfg["rotation_pool"] = pool
            save_welcome_config(welcome_cfg)
        await interaction.response.send_message(
            f"✅ Identité `{safe}` : {'**activée**' if enabled else '**désactivée** (skip lors des nouvelles assignations)'}",
            ephemeral=True,
        )

    @app_commands.command(name="identitystatus", description="[ADMIN] Voir le statut activé/désactivé de chaque identité")
    async def identitystatus(self, interaction: discord.Interaction):
        if not await self.require_admin(interaction):
            return
        identities = list_identities()
        if not identities:
            await interaction.response.send_message("Aucune identité.", ephemeral=True)
            return
        lines = []
        for n in identities:
            status = "✅ Active" if is_identity_active(n) else "❌ Désactivée"
            lines.append(f"• `{n}` — {status}")
        # Les reserves ne tournent jamais : on les nomme, pour qu'un dossier
        # absent de cette liste ne passe pas pour perdu.
        _res = reserves_hors_liste()
        if _res:
            lines.append(f"_{len(_res)} réserve(s) hors rotation (contenu "
                         f"partagé) : {', '.join(_res)}_")
        await interaction.response.send_message(
            f"**Statut des identités** ({len(identities)})\n" + "\n".join(lines),
            ephemeral=True,
        )


    @app_commands.command(name="welcometest", description="[ADMIN] Simule l'arrivée d'un membre")
    @app_commands.describe(user="Sur quel user simuler (défaut: toi)")
    async def welcometest(self, interaction: discord.Interaction, user: discord.Member = None):
        if not await self.require_admin(interaction):
            return
        target = user or interaction.user
        await self.on_member_join(target)
        await interaction.response.send_message(
            f"✅ Welcome simulé pour {target.mention}", ephemeral=True
        )

    @app_commands.command(
        name="rolesmarche",
        description="[ADMIN] Pose @Jailbreak FR / @Jailbreak US sur les VA selon leur identité",
    )
    async def rolesmarche(self, interaction: discord.Interaction):
        if not await self.require_admin(interaction):
            return
        if interaction.guild is None:
            await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
            return
        await interaction.response.send_message(
            "🎭 Mise à jour des rôles de marché…", ephemeral=True)

        async def _run():
            poses, retires, sans = await appliquer_roles_marche(interaction.guild)
            txt = (f"✅ **{poses}** rôle(s) posé(s)"
                   + (f", {retires} retiré(s)" if retires else "")
                   + (f" · {sans} VA sans identité" if sans else "")
                   + "\n_Les rôles sont affichés séparément : la liste de droite "
                     "regroupe désormais les membres par marché._")
            try:
                await interaction.followup.send(txt, ephemeral=True)
            except Exception:
                pass

        interaction.client.loop.create_task(_run())

    @app_commands.command(
        name="resetmenus",
        description="[ADMIN] Repose les 3 messages permanents des salons -menu, dans le bon ordre",
    )
    @app_commands.describe(salon="Ne remettre a neuf QUE ce salon -menu (sinon : tous)")
    async def resetmenus(self, interaction: discord.Interaction,
                         salon: discord.TextChannel = None):
        if not await self.require_admin(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
            return
        # Plus de bridage au serveur US : la purge ne touche que les
        # messages du bot, donc plus rien a proteger. Les menus poses
        # suivent le marche du PROPRIETAIRE de chaque salon (_ensure_us_menu),
        # un salon FR recoit donc des models FR.
        cibles = ([salon] if salon is not None
                  else [c for c in guild.text_channels if c.name.endswith("-menu")])
        if not cibles:
            await interaction.response.send_message(
                "Aucun salon `-menu` trouvé.", ephemeral=True)
            return
        await interaction.response.send_message(
            f"🧹 Remise à neuf de {len(cibles)} salon(s) `-menu`…", ephemeral=True)

        async def _run():
            # Le General n'existe que sur le serveur US (decision du
            # proprietaire) : ailleurs, annoncer « 3 messages » ferait
            # chercher un message qui n'a pas ete pose.
            try:
                import guild_features as _gf
                _us = _gf.is_us_guild(guild)
            except Exception:
                _us = False
            faits, rates, sans_general = [], [], []
            for ch in cibles:
                try:
                    _etat = {}
                    ok = await reset_us_menu(self.bot, ch, etat=_etat)
                    (faits if ok else rates).append(ch.name)
                    # On annonce ce qui a ETE pose, salon par salon : le
                    # General peut echouer seul (import, envoi refuse, 429)
                    # alors que le menu et le panneau sont en place.
                    if ok and _us and _etat.get("general") is not True:
                        sans_general.append(ch.name)
                except Exception as e:
                    rates.append(f"{ch.name} ({type(e).__name__})")
                await asyncio.sleep(1.2)          # on menage l'API Discord
            if not _us:
                _poses = ("menu + panneau d'actions épinglés (le ✨ General "
                          "n'existe que sur le serveur US)")
            elif sans_general and len(sans_general) >= len(faits):
                _poses = "menu + panneau d'actions épinglés, ✨ General NON posé"
            elif sans_general:
                _poses = (f"menu + panneau d'actions épinglés, ✨ General dans "
                          f"{len(faits) - len(sans_general)} sur {len(faits)}")
            else:
                _poses = "menu, panneau d'actions et ✨ General épinglés"
            txt = f"✅ **{len(faits)}** salon(s) remis à neuf — {_poses}."
            if sans_general:
                txt += (f"\n⚠️ ✨ General non posé : {', '.join(sans_general[:8])}"
                        + (f" (+{len(sans_general) - 8})" if len(sans_general) > 8 else "")
                        + " — voir le journal du bot (_ensure_us_general).")
            if rates:
                txt += f"\n⚠️ Échecs : {', '.join(rates[:8])}"
            try:
                await interaction.followup.send(txt, ephemeral=True)
            except Exception:
                pass

        interaction.client.loop.create_task(_run())

    @app_commands.command(
        name="ticketsall",
        description="[ADMIN] Serveur US : RANGE les tickets — crée les manquants, vire les doublons, remet l'ordre",
    )
    async def ticketsall(self, interaction: discord.Interaction):
        if not await self.require_admin(interaction):
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
            return
        import guild_features as gf
        if not gf.is_us_guild(guild):
            await interaction.response.send_message(
                f"🔒 Réservé aux serveurs US ({gf.noms_us()}) — protection du serveur principal.",
                ephemeral=True)
            return
        # RÉCONCILIATEUR : l'objectif est « les salons de US_TICKET_SUFFIXES, c'est tout » —
        # menu → content → numero-mail → download, groupés par personne,
        # sans doublon ni orphelin.
        # Serveur aux outils communs (YouCham) : le -content seul par personne
        # (suffixes_us). Le MOTIF, lui, reste celui de tous les suffixes : un
        # -menu, -spoofer… d'avant (le dossier d'essai de roucham_79944) y est
        # un salon de trop, listé avant confirmation comme les orphelins.
        import re as _re
        pat = _re.compile(r"-(" + "|".join(_re.escape(s) for s in US_TICKET_SUFFIXES) + r")$")
        voulus = suffixes_us(guild)
        commun = voulus != US_TICKET_SUFFIXES
        # Celui qui lance la commande n'a pas de dossier sur Youl4b. Sur YouCham
        # (propriétaire, 30/10/2026 : « génère le truc pour Roucham et pour
        # moi aussi »), il a son -content comme tout le monde : sans ça, le
        # sien était listé comme orphelin à supprimer.
        members = [m for m in guild.members
                   if not m.bot and (commun or m.id != interaction.user.id)]
        expected = {}
        for m in members:
            for s in voulus:
                expected[_us_ticket_name(m, s)] = m
        _oc = None
        if commun:
            # Importe sur YouCham seulement : avant le test, un module absent
            # du deploiement bloquait aussi /ticketsall sur Youl4b.
            try:
                import outils_communs as _oc
            except Exception as e:                           # noqa: BLE001
                # Sans le module, on ne sait plus reconnaitre les salons
                # communs : mieux vaut ne rien ranger que risquer de les
                # supprimer.
                await interaction.response.send_message(
                    f"⚠️ outils_communs illisible ({type(e).__name__}) : rien n'est rangé.",
                    ephemeral=True)
                return
        # Clé = nom NORMALISÉ (tirets sosies inclus) : les salons créés à la main
        # qui RESSEMBLENT aux nôtres comptent comme le même salon.
        by_name = {}
        for c in guild.text_channels:
            nn = nom_sans_decor(c.name)
            # « all-download » finit comme un ticket : sans cette exclusion il
            # passait pour l'orphelin d'un membre « all » et partait à la
            # suppression, archive des téléchargements comprise. Les salons
            # communs de 🧰 OUTILS non plus, quel que soit leur nom un jour.
            if (pat.search(nn) and not salon_de_service(nn)
                    and not (_oc is not None and _oc.est_salon_outil(c))):
                by_name.setdefault(nn, []).append(c)
        n_create = sum(1 for n in expected if n not in by_name)
        # Outils communs : le -content d'un VA qui a changé de pseudo garde son
        # ancien nom. Il est à lui (seul membre nommé dans ses droits :
        # outils_communs.content_de) -- ni orphelin à supprimer avec ce qu'il
        # a reçu, ni salon manquant à recréer. Youl4b n'a pas ce rattrapage.
        a_soi = {}
        warn = []
        if commun:
            for m in members:
                c = _oc.content_de(guild, m)
                if c is not None:
                    a_soi[c.id] = m
            n_create = sum(1 for m in members if m not in a_soi.values())
            # Un -content au nom d'un membre qui n'est PAS a lui (« lea.m » et
            # « leam » ont le meme nom de salon ; un pseudo libere repris) :
            # garde -- il est peut-etre a un VA parti, avec ce qu'il a recu --
            # mais dit, pour qu'un humain tranche.
            for n, chans in sorted(by_name.items()):
                if n in expected and n.endswith("-content"):
                    for c in chans:
                        if c.id not in a_soi:
                            warn.append(f"#{c.name} porte le nom de {_us_base(expected[n])} "
                                        "sans être à lui : gardé, à vérifier")
        # Doublons : MÊME pseudo+type -> ON N'EN GARDE QU'UN (demande user :
        # « même pseudo direct sup »). On garde le plus ancien AVEC messages
        # (le contenu généré vit dans -content), sinon le plus ancien tout court.
        # Les -menu en trop partent direct (le menu se reposte tout seul).
        # Outils communs : jamais le -content d'un membre (a_soi), meme au
        # meme nom qu'un autre -- deux VA dont les pseudos ne different que
        # d'un point ont des salons du meme nom, et l'un des deux partait.
        del_dups = []
        for n, chans in sorted(by_name.items()):
            if len(chans) < 2:
                continue
            chans = sorted(chans, key=lambda c: c.id)  # plus ancien d'abord
            if n.endswith("-menu"):
                del_dups += chans[1:]
                continue
            with_msgs = [c for c in chans if c.last_message_id]
            keep = with_msgs[0] if with_msgs else chans[0]
            del_dups += [c for c in chans if c.id != keep.id and c.id not in a_soi]
        # Orphelins : le nom (même normalisé) ne correspond à aucun membre actuel
        # (membre parti, salon créé à la main avec des lettres sosies…). Demande
        # user : on SUPPRIME tout ce qui est au format ticket sans propriétaire —
        # la liste complète est affichée avant confirmation.
        del_orph = []
        for n, chans in sorted(by_name.items()):
            if n in expected:
                continue
            del_orph.extend(c for c in chans if c.id not in a_soi)

        cog = self
        inv_id = interaction.user.id
        # Suppressions dédupliquées par id (un doublon peut aussi être orphelin)
        to_del = list({c.id: c for c in del_dups + del_orph}.values())
        plan = []
        if n_create:
            plan.append(f"➕ **{n_create}** salon(s) manquant(s) à créer")
        if to_del:
            _nd = ", ".join("#" + c.name for c in to_del[:8]) + ("…" if len(to_del) > 8 else "")
            plan.append(f"🗑 **{len(to_del)}** salon(s) à supprimer — doublons/orphelins ({_nd})")
        else:
            plan.append("🗑 rien à supprimer (aucun doublon ni orphelin détecté)")
        # derive du tuple : ce texte annoncait encore « 3 salons, menu ->
        # content -> numero-mail » alors qu'il y en a 5 (download, spoofer)
        if commun:
            plan.append(f"📁 un salon `-content` par personne, dans « {_oc.CATEGORIE_PERSO} » ; "
                        f"les salons communs de {_oc.CATEGORIE} et l'archive ne sont pas touchés")
        else:
            plan.append("📁 un **dossier par personne** (catégorie à son pseudo) avec ses "
                        f"{len(US_TICKET_SUFFIXES)} salons dans l'ordre "
                        + " → ".join(f"`{s}`" for s in US_TICKET_SUFFIXES))
        warn_txt = ("\n⚠️ " + "\n⚠️ ".join(warn[:5])) if warn else ""

        class _ConfirmAll(discord.ui.View):
            def __init__(self):
                super().__init__(timeout=300)
                self._started = False

            async def on_timeout(self):
                try:
                    await interaction.edit_original_response(
                        content="⏱️ Confirmation expirée — relance `/ticketsall` si tu veux toujours le faire.",
                        view=None)
                except Exception:
                    pass

            @discord.ui.button(label="✅ Ranger tout ça", style=discord.ButtonStyle.danger)
            async def go(self, itx: discord.Interaction, button: discord.ui.Button):
                if itx.user.id != inv_id:
                    await itx.response.send_message("Pas pour toi.", ephemeral=True)
                    return
                # Anti double-clic / double-run : section SYNCHRONE (aucun await
                # avant), sinon 2 interactions en rafale lancent 2 boucles.
                if self._started or guild.id in _TICKETSALL_RUNNING:
                    await itx.response.send_message("Déjà en cours.", ephemeral=True)
                    return
                self._started = True
                _TICKETSALL_RUNNING.add(guild.id)
                self.stop()
                try:
                    await itx.response.edit_message(
                        content="🔄 Rangement lancé (suppressions → dossiers → ordre) — je préviens ici à la fin.",
                        view=None)
                    # 1) Suppressions (doublons + orphelins, dédupliqués)
                    removed = 0
                    for c in to_del:
                        try:
                            await c.delete(reason="ticketsall : doublon/orphelin")
                            removed += 1
                        except Exception as e:
                            log.error(f"ticketsall delete {c.id}: {e}")
                        await asyncio.sleep(0.8)
                    # 1b) Dossiers orphelins VIDES (ex: ancien pseudo) -> supprimés
                    orph_bases = set()
                    for c in to_del:
                        nn = nom_sans_decor(c.name)
                        m2 = pat.search(nn)
                        if m2:
                            orph_bases.add(nn[:m2.start()])
                    member_bases = {_us_base(m) for m in members}
                    for cat2 in list(guild.categories):
                        nn = nom_sans_decor(cat2.name)
                        if nn in orph_bases and nn not in member_bases and not cat2.channels:
                            try:
                                await cat2.delete(reason="ticketsall : dossier orphelin vide")
                                removed += 1
                            except Exception:
                                pass
                            await asyncio.sleep(0.5)
                    # 2) Dossier + 3 salons + ordre + menu, membre par membre
                    ok = failed = 0
                    for m in sorted(members, key=_us_base):
                        if guild.get_member(m.id) is None:
                            continue  # parti entre-temps
                        try:
                            created, errors = await create_us_tickets(guild, m, bot=cog.bot)
                            ok += len(created)
                            if errors:
                                failed += len(errors)
                                log.error(f"ticketsall: {errors} (member={m.id})")
                        except Exception as e:
                            failed += 1
                            log.error(f"ticketsall exception: {e} (member={m.id})")
                        await asyncio.sleep(0.5)
                    # 2b) Outils communs : un ancien dossier dont le -content
                    # vient de rejoindre 📁 SALONS PERSO reste vide. Son nom est
                    # celui d'un membre, 1b le gardait donc : on le retire ici,
                    # VIDE seulement (le cache de Discord suit les deplacements).
                    if commun:
                        await asyncio.sleep(2.0)
                        for cat2 in list(guild.categories):
                            nn = nom_sans_decor(cat2.name)
                            if (nn in (orph_bases | member_bases) and not cat2.channels
                                    and not _oc.est_categorie_outils(cat2)
                                    and not _oc.est_categorie_perso(cat2)):
                                try:
                                    await cat2.delete(reason="ticketsall : ancien dossier vide")
                                    removed += 1
                                except Exception as e:               # noqa: BLE001
                                    log.warning(f"ticketsall : dossier vide {cat2.name} "
                                                f"non supprime ({type(e).__name__}: {e})")
                                await asyncio.sleep(0.5)
                    # 3) Récap par personne : « lui c'est good, lui aussi »
                    lines = []
                    for m in sorted(members, key=_us_base):
                        if commun:
                            have = 1 if _oc.content_de(guild, m) is not None else 0
                            _n = 1
                        else:
                            have = sum(1 for s in US_TICKET_SUFFIXES
                                       if discord.utils.find(
                                           lambda c, n=_us_ticket_name(m, s): nom_sans_decor(c.name) == n,
                                           guild.text_channels))
                            _n = len(US_TICKET_SUFFIXES)
                        lines.append(("✅" if have == _n else "🛠") + f" `{_us_base(m)}` — {have}/{_n}")
                    msg = (f"✅ <@{inv_id}> Rangement terminé : {removed} supprimé(s), "
                           f"{ok} créé(s)"
                           + (f", {failed} échec(s) (voir logs)" if failed else "") + "\n"
                           + "\n".join(lines))
                    try:
                        await itx.followup.send(msg[:1990], ephemeral=True)
                    except Exception:
                        # followup expiré (gros serveur) -> message public dans le salon
                        try:
                            await itx.channel.send(msg[:1990])
                        except Exception:
                            pass
                finally:
                    _TICKETSALL_RUNNING.discard(guild.id)

        await interaction.response.send_message(
            (f"⚠️ **{guild.name}** — rangement des tickets ({len(members)} membre(s), toi et les bots exclus) :\n"
             + "\n".join("• " + p for p in plan)
             + warn_txt + "\nConfirme 👇")[:1990],
            view=_ConfirmAll(), ephemeral=True)

    @app_commands.command(
        name="intropics",
        description="[ADMIN] Gere les photos attachees au message intro paiement",
    )
    @app_commands.describe(
        action="Action: add (ajouter), list (lister), remove (supprimer 1), clear (tout effacer)",
        image="Photo (requis si action=add)",
        name="Nom de fichier (requis si action=remove, vu via action=list)",
    )
    @app_commands.choices(action=[
        app_commands.Choice(name="add", value="add"),
        app_commands.Choice(name="list", value="list"),
        app_commands.Choice(name="remove", value="remove"),
        app_commands.Choice(name="clear", value="clear"),
    ])
    async def intropics(
        self,
        interaction: discord.Interaction,
        action: app_commands.Choice[str],
        image: discord.Attachment = None,
        name: str = None,
    ):
        if not await self.require_admin(interaction):
            return
        act = action.value

        if act == "add":
            if image is None:
                await interaction.response.send_message(
                    "Tu dois fournir une photo dans le parametre `image`.", ephemeral=True
                )
                return
            await interaction.response.defer(ephemeral=True)
            ext = Path(image.filename).suffix.lower()
            if ext not in IMAGE_EXTS:
                await interaction.followup.send(
                    f"Format non supporte. Accepte: {', '.join(sorted(IMAGE_EXTS))}",
                    ephemeral=True,
                )
                return
            INTRO_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
            existing = list_intro_images()
            if len(existing) >= 10:
                await interaction.followup.send(
                    "Max 10 photos (limite Discord). Fais `/intropics action:clear` ou remove.",
                    ephemeral=True,
                )
                return
            next_index = len(existing) + 1
            safe_name = f"{next_index:02d}_{Path(image.filename).name}"
            (INTRO_IMAGES_DIR / safe_name).write_bytes(await image.read())
            await interaction.followup.send(
                f"✅ Photo ajoutee: `{safe_name}` ({len(existing) + 1}/10).",
                ephemeral=True,
            )
            return

        if act == "list":
            images = list_intro_images()
            if not images:
                await interaction.response.send_message(
                    "Aucune photo d'intro configuree.", ephemeral=True
                )
                return
            lines = [
                f"{i+1}. `{p.name}` ({p.stat().st_size // 1024} Ko)"
                for i, p in enumerate(images)
            ]
            await interaction.response.send_message(
                f"**Photos intro paiement** ({len(images)}/10):\n" + "\n".join(lines),
                ephemeral=True,
            )
            return

        if act == "remove":
            if not name:
                await interaction.response.send_message(
                    "Tu dois fournir le nom de fichier dans `name`. Vois la liste avec action=list.",
                    ephemeral=True,
                )
                return
            # Seulement une photo de la liste : colle au dossier, le nom
            # « ../../.env » effacait n'importe quel fichier du serveur.
            target = next((p for p in list_intro_images() if p.name == name.strip()), None)
            if target is None:
                await interaction.response.send_message(
                    f"`{name}` introuvable.", ephemeral=True
                )
                return
            await interaction.response.defer(ephemeral=True)
            try:
                # A la corbeille, comme sur le site : jamais efface pour de bon.
                # Dans un fil : la corbeille attend la fin du rangement des
                # doublons (tout le vault relu), et tout le bot attendait avec.
                import doublons_vault as _dv
                rates = (await asyncio.to_thread(_dv.supprimer, [target]))["echecs"]
                if rates:
                    raise RuntimeError("; ".join(f"{n} : {r}" for n, r in rates)[:300])
            except Exception as e:
                await interaction.followup.send(f"Erreur: {e}", ephemeral=True)
                return
            await interaction.followup.send(
                f"✅ `{name}` supprimee.", ephemeral=True
            )
            return

        if act == "clear":
            images = list_intro_images()
            for p in images:
                try:
                    p.unlink()
                except Exception:
                    pass
            await interaction.response.send_message(
                f"✅ {len(images)} photo(s) supprimee(s).", ephemeral=True
            )
            return

    @app_commands.command(
        name="setadmintoken",
        description="[OWNER] Configure le token du 2e bot (admin) et restart",
    )
    @app_commands.describe(token="Token Discord du bot admin (sera caché immédiatement)")
    async def setadmintoken(self, interaction: discord.Interaction, token: str):
        # Owner only (pas whitelist)
        owner_id = await self.get_owner_id()
        if interaction.user.id != owner_id:
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        token = token.strip()
        if len(token) < 50 or "." not in token:
            await interaction.response.send_message(
                "❌ Token invalide (trop court ou format incorrect).", ephemeral=True
            )
            return
        ok = _write_env_var("DISCORD_ADMIN_TOKEN", token)
        if not ok:
            await interaction.response.send_message(
                "❌ Erreur ecriture .env. Verifie les permissions du fichier.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            "✅ Token sauvegardé dans `.env`.\n"
            "🔄 Le bot redémarre dans 3 sec — systemd va le relancer "
            "et le bot admin va se connecter automatiquement.\n"
            "Attends ~15-20 sec puis fais `/sync` sur les 2 bots.",
            ephemeral=True,
        )
        _schedule_exit(3.0)

    @app_commands.command(
        name="restartbot",
        description="[OWNER] Force le redémarrage du bot (systemd le relance)",
    )
    async def restartbot(self, interaction: discord.Interaction):
        owner_id = await self.get_owner_id()
        if interaction.user.id != owner_id:
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        await interaction.response.send_message(
            "🔄 Restart dans 2 sec...", ephemeral=True
        )
        _schedule_exit(2.0)

    @app_commands.command(
        name="postcommands",
        description="[ADMIN] Poste la liste des commandes de ce bot dans ce salon (à pin)",
    )
    async def postcommands(self, interaction: discord.Interaction):
        if not await self.require_admin(interaction):
            return
        await interaction.response.defer()
        embeds = build_commands_embeds(self.bot)
        # 1er embed avec interaction.followup, le reste avec channel.send
        first = embeds[0]
        await interaction.followup.send(embed=first)
        for emb in embeds[1:]:
            await interaction.channel.send(embed=emb)


def build_commands_embeds(bot):
    """Construit 1+ embeds qui listent toutes les slash commands de ce bot.

    Groupe par section (Public / Admin / Owner) basee sur le prefixe de la description.
    Decoupe automatiquement si depasse les limites Discord (6000 char / embed, 1024 / field).
    """
    cmds = list(bot.tree.get_commands())
    cmds.sort(key=lambda c: c.name)
    sections = {"🌐 Public (pour les VAs)": [], "🔧 Admin": [], "👑 Owner": []}
    for cmd in cmds:
        desc = (cmd.description or "").strip()
        if desc.startswith("[OWNER]"):
            sections["👑 Owner"].append((cmd.name, desc.replace("[OWNER]", "").strip()))
        elif desc.startswith("[ADMIN]"):
            sections["🔧 Admin"].append((cmd.name, desc.replace("[ADMIN]", "").strip()))
        else:
            sections["🌐 Public (pour les VAs)"].append((cmd.name, desc))

    bot_name = bot.user.name if bot.user else "Bot"
    embeds = []
    current = discord.Embed(
        title=f"📚 Commandes — {bot_name}",
        description=f"Total : **{len(cmds)}** commandes",
        color=discord.Color.blurple(),
    )

    def _length(emb):
        # Approx: sum titles + description + field name+value
        n = len(emb.title or "") + len(emb.description or "")
        for f in emb.fields:
            n += len(f.name) + len(f.value)
        return n

    def _flush_field(section_name, lines):
        """Ajoute des fields a l'embed courant, en creant un nouvel embed si trop gros."""
        nonlocal current
        if not lines:
            return
        # Chunker les lignes pour rester sous 1024 par field
        chunk = ""
        chunk_idx = 0
        for line in lines:
            if len(chunk) + len(line) + 1 > 1000:
                # Push le chunk
                name = section_name + (f" (suite)" if chunk_idx > 0 else f" — {len(lines)}")
                # Verifier limite embed 6000
                if _length(current) + len(name) + len(chunk) > 5800 or len(current.fields) >= 24:
                    embeds.append(current)
                    current = discord.Embed(color=discord.Color.blurple())
                current.add_field(name=name, value=chunk, inline=False)
                chunk_idx += 1
                chunk = line
            else:
                chunk = (chunk + "\n" + line) if chunk else line
        if chunk:
            name = section_name + (f" (suite)" if chunk_idx > 0 else f" — {len(lines)}")
            if _length(current) + len(name) + len(chunk) > 5800 or len(current.fields) >= 24:
                embeds.append(current)
                current = discord.Embed(color=discord.Color.blurple())
            current.add_field(name=name, value=chunk, inline=False)

    for section_name, items in sections.items():
        if not items:
            continue
        lines = [f"`/{n}` — {d[:70]}" for n, d in items]
        _flush_field(section_name, lines)

    current.set_footer(text="Auto-générée — relance /postcommands pour rafraîchir")
    embeds.append(current)
    return embeds


async def setup(bot):
    await bot.add_cog(Welcome(bot))
