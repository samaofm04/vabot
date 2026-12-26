import os
import logging
import traceback
import asyncio
import aiohttp
import discord
from discord.ext import commands
from dotenv import load_dotenv
import guild_features
from process_health import watch_health

load_dotenv()

# Le bot, le site et une centaine de taches de fond partagent UN verrou
# d'interpreteur. Un fil qui lit un fichier le lache, puis attend qu'un fil en
# plein calcul le rende : par defaut 5 ms, a chaque lecture. La page d'accueil
# en fait des milliers : le 20/12/2026 elle mettait 20 s a sortir pour 0,6 s de
# calcul reel (py-spy), et un simple /version 7 s. A 1 ms, les fils qui
# calculent cedent cinq fois plus vite ; le cout est quelques bascules en plus.
import sys
sys.setswitchinterval(0.001)

TOKEN = os.getenv("DISCORD_TOKEN")
ADMIN_TOKEN = os.getenv("DISCORD_ADMIN_TOKEN")
PREFIX = os.getenv("PREFIX", "!")

# Repartition des cogs entre les 2 bots
# Repartition entre les DEUX applications Discord, et ce n'est pas un detail
# d'organisation : Discord plafonne CHAQUE APPLICATION a 100 commandes slash.
# Le bot principal etait exactement a 100, et quatre cogs ne se chargeaient
# donc plus du tout — en silence, l'erreur partant dans un journal que
# personne ne lit. Leurs commandes n'existaient plus sur Discord.
#
# vaactivity, vasort, tgrouter et numeros sont passes sur le bot admin, qui a
# son propre budget (69/100 avant le deplacement). Ils travaillent tous sur
# « YouLab AGENCY », ou le bot admin est present.
#
# CE QU'IL FAUT SAVOIR AVANT D'EN DEPLACER D'AUTRES : le bot admin n'est QUE
# sur YouLab AGENCY, quand le principal est aussi sur « YouLab AGENCY THREADS »
# et « Youl4b » (US). Un cog qui doit agir sur ces deux-la ne peut pas
# demenager tant que le bot admin n'y est pas invite.
#
# L'etat des deux applications se lit sur youl4b.com/version : serveurs,
# commandes sur 100, cogs charges, et les cogs en echec avec leur erreur.
MAIN_COGS = ["welcome", "onboarding", "autopost", "general", "user", "cta_reminder", "noctustest", "clickrecap", "sheetssync", "telechargement",
             # Salon -spoofer des VA : ZERO commande slash (le bot est a 100/100).
             "spoofer", "reportcomptes", "noctuspool", "sessionsvoc",
             # Fenetre du salon spoofer-ultime (POLE IG) : ZERO commande slash.
             "spoofer_ultime",
             # Releve qui est en vocal pendant son shift de chatting. Il
             # declare ZERO commande slash : le bot en porte deja 101 pour
             # un plafond de 100, et un cog qui en ajouterait une ferait
             # echouer la synchronisation de tout l arbre. Il n ecrit rien
             # sur le planning tant que presence_shift ne dit pas
             # ecrire=true ; en attendant il ne fait que construire la
             # couverture, qui est ce qui permettra de juger sans accuser
             # a tort.
             "presenceshift",
             # Coupe le chat MyPuls d un membre connecte depuis deux endroits
             # (deux IP) et envoie au proprietaire un bouton pour le remettre
             # (multi_appareils.py). ZERO commande slash.
             "multiappareils",
             # Categorie « 🧰 Outils » du serveur FR (salons communs spoofer
             # et download) : ZERO commande slash, comme spoofer.
             "outils",
             # Compteur « 🔓 VA Jailbreak : n » de MARCHE FR (Jailbreak FR
             # de Youl4b), chaque heure : ZERO commande slash.
             "compteurjailbreak",
             # Les bangers de Youl4b et de Va IG recopies sur You US et You FR
             # (bangers_miroir.py), toutes les dix minutes : ZERO commande
             # slash. Ici, et pas en fin de liste : le patch peach_accueil du
             # VPS s'appuie sur les trois dernieres lignes de cette liste.
             # (Ne pas ecrire ici le NOM des deux listes : des essais
             # decoupent ce fichier dessus.)
             "bangersmiroir",
             # You FR : le role d'une model s'ecrit dans le pseudo du membre,
             # « yous1m (AMELIA) » (pseudo_model.py). ZERO commande slash.
             "pseudomodel",
             # Salon « id-fast-lien » de POLE IG : chaque lien Instagram pose
             # est remplace par sa video + le lien propre (fast_lien.py). ZERO
             # commande slash.
             "fastlien",
             # Salon -generateur-de-lien des VA US (un lien GetMySocial par
             # identite) : ZERO commande slash, comme spoofer.
             "generateur_lien",
             # Salon admin « bases-identites » du serveur US : nom + 2 photos
             # -> page TEMPLATE <identite> dans GetMySocial. ZERO commande
             # slash ; sur le PRINCIPAL parce que le bot admin n'est pas sur
             # le serveur US.
             "bases_identite"]
ADMIN_COGS = ["admin", "geelark", "vaactivity", "vasort", "tgrouter", "numeros",
              # Banc d'essai des menus. Sur le bot ADMIN et pas le
              # principal : celui-ci declare deja 101 commandes pour un
              # plafond Discord de 100, une de plus ferait echouer la
              # synchronisation de tout son arbre. Ici il reste 22 places.
              "menutest",
              # Coffre d'adresses Outlook (salon #adresse-outlook de Va IG) :
              # ZERO commande slash, QUE des boutons. Sur le bot ADMIN comme
              # numeros : c'est lui qui voit les salons VA de Va IG.
              "outlook",
              # Alertes Telegram au staff (cookie GetMySocial, salons du
              # serveur Spam, categories de Va IG) : ZERO commande slash. Il
              # lit aussi les serveurs que seul le principal voit
              # (cogs/alertes.py).
              "alertes",
              # Bot Telegram perso (page /tgperso) : ZERO commande slash.
              # En fin de liste : la tete de la liste porte le contexte d'un
              # patch local du VPS (peach_accueil), qui tomberait.
              "tgperso"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("vabot")


def make_intents():
    intents = discord.Intents.default()
    intents.members = True  # necessaire pour on_member_join
    return intents


#: Le seul cog du bot principal qui sert les serveurs de
#: guild_features.SPOOFER_SEUL (TRUST X, TRUST INSTAGRAM).
COG_SPOOFER = "SpooferUltime"


def _serveur_de(arg):
    """L'id du serveur d'un evenement (membre, message, salon, clic…), ou None."""
    if isinstance(arg, discord.Guild):
        return arg.id
    return getattr(arg, "guild_id", None) or getattr(getattr(arg, "guild", None), "id", None)


class ArbreCommandes(discord.app_commands.CommandTree):
    """Aucune commande slash du bot principal sur les serveurs du Spoofer."""

    async def interaction_check(self, interaction):
        if getattr(self.client, "_label", "") != "main" or \
                not guild_features.spoofer_seul(interaction.guild_id):
            return True
        if interaction.type is discord.InteractionType.application_command:
            await interaction.response.send_message(
                "Cette commande ne sert pas sur ce serveur.", ephemeral=True)
        return False


class VABot(commands.Bot):
    def __init__(self, label: str, cogs_to_load: list):
        super().__init__(command_prefix=PREFIX, intents=make_intents(), tree_cls=ArbreCommandes)
        self._label = label
        self._cogs_to_load = cogs_to_load

    @property
    def guilds(self):
        """Les serveurs que les cogs parcourent : sans ceux ou le bot principal
        n'est que pour le Spoofer, qui les demande par leur id (get_guild)."""
        tous = super().guilds
        if getattr(self, "_label", "") != "main":
            return tous
        return [g for g in tous if not guild_features.spoofer_seul(g)]

    def dispatch(self, event_name, /, *args, **kwargs):
        """Un evenement d'un serveur du Spoofer ne va qu'au Spoofer. Les clics
        et les fenetres ne passent pas par ici (discord.py les remet au bouton
        lui-meme) : seuls les ecouteurs des cogs sont concernes."""
        if getattr(self, "_label", "") != "main" or \
                not any(guild_features.spoofer_seul(g) for g in map(_serveur_de, args) if g):
            super().dispatch(event_name, *args, **kwargs)
            return
        nom = "on_" + event_name
        for f in self.extra_events.get(nom, []):
            cog = getattr(f, "__self__", None)
            if isinstance(cog, commands.Cog) and cog.qualified_name == COG_SPOOFER:
                self._schedule_event(f, nom, *args, **kwargs)

    async def connect(self, *, reconnect=True):
        """Retry a failed first gateway handshake in discord.py 2.7.1.

        Its reconnect path reads ws.sequence even when a first HTTP 503
        left ws unset. Retry connect only, keeping loaded cogs and tasks.
        """
        delay = 5
        while not self.is_closed():
            try:
                return await super().connect(reconnect=reconnect)
            except AttributeError as exc:
                initial_network_failure = (
                    self.ws is None
                    and exc.name == "sequence"
                    and exc.obj is None
                    and isinstance(exc.__context__, (
                        aiohttp.ClientError, OSError, discord.HTTPException,
                        discord.GatewayNotFound, asyncio.TimeoutError,
                    ))
                )
                if not reconnect or self.is_closed() or not initial_network_failure:
                    raise
                log.warning(
                    "[%s] Connexion Discord initiale interrompue ; nouvel essai dans %ss",
                    self._label, delay,
                )
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)

    async def setup_hook(self):
        # Les echecs sont GARDES, pas seulement journalises. Les journaux du
        # VPS ne se lisent pas depuis un poste : quand une commande slash
        # n'apparait pas sur Discord, on en etait reduit a deviner laquelle des
        # trois causes c'etait. La page /version les affiche maintenant.
        self.echecs_cogs = []
        self.etat_sync = "pas encore tentee"
        for cog_name in self._cogs_to_load:
            path = f"./cogs/{cog_name}.py"
            if not os.path.exists(path):
                log.warning(f"[{self._label}] cog {cog_name} introuvable, skip")
                self.echecs_cogs.append(f"{cog_name} : fichier introuvable")
                continue
            try:
                await self.load_extension(f"cogs.{cog_name}")
                log.info(f"[{self._label}] Cog charge: {cog_name}")
            except Exception as e:
                log.error(f"[{self._label}] Erreur chargement {cog_name}: {e}")
                log.error(traceback.format_exc())
                self.echecs_cogs.append(f"{cog_name} : {type(e).__name__}: {e}")
        try:
            synced = await self.tree.sync()
            log.info(f"[{self._label}] {len(synced)} slash commands synchronisees")
            self.etat_sync = f"{len(synced)} commande(s) synchronisee(s)"
        except Exception as e:
            log.warning(f"[{self._label}] Sync echoue (rate-limit?): {e}")
            self.etat_sync = f"ECHEC : {type(e).__name__}: {e}"


def register_sync_command(bot: commands.Bot, label: str):
    """Enregistre /sync sur ce bot."""
    @bot.tree.command(name="sync", description="[OWNER] Resync les slash commands")
    async def sync_slash(interaction: discord.Interaction):
        app = await bot.application_info()
        if interaction.user.id != app.owner.id:
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            synced = await bot.tree.sync()
            await interaction.followup.send(
                f"OK {len(synced)} commandes synchronisees ({label}).", ephemeral=True
            )
        except Exception as e:
            await interaction.followup.send(f"Erreur: {e}", ephemeral=True)


# Bot principal (VAs + onboarding + welcome + autopost)
main_bot = VABot("main", MAIN_COGS)
register_sync_command(main_bot, "main")


async def _dm_owner(bot, message: str):
    """Envoie un DM au owner du bot (pour debug). Silencieux si echec."""
    try:
        app = await bot.application_info()
        owner = app.owner
        if owner:
            await owner.send(message)
    except Exception as e:
        log.warning(f"DM owner echoue: {e}")


@main_bot.event
async def on_ready():
    log.info(f"[main] Bot connecte: {main_bot.user} (id: {main_bot.user.id})")
    await _dm_owner(
        main_bot,
        f"✅ **[MAIN]** Bot principal connecté : `{main_bot.user}`\n"
        f"ADMIN_TOKEN dans .env : {'✅ présent' if ADMIN_TOKEN else '❌ absent'}",
    )


# Bot admin (cree dynamiquement si ADMIN_TOKEN dispo)
admin_bot = None
if ADMIN_TOKEN:
    admin_bot = VABot("admin", ADMIN_COGS)
    register_sync_command(admin_bot, "admin")

    @admin_bot.event
    async def on_admin_ready():
        log.info(f"[admin] Bot connecte: {admin_bot.user} (id: {admin_bot.user.id})")
        await _dm_owner(
            admin_bot,
            f"✅ **[ADMIN]** Bot admin connecté : `{admin_bot.user}`",
        )

    admin_bot.add_listener(on_admin_ready, "on_ready")


async def main_async():
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN manquant dans .env")

    log.info("=== Demarrage du bot ===")
    if ADMIN_TOKEN:
        log.info("ADMIN_TOKEN detecte -> les 2 bots seront lances")
    else:
        log.info("ADMIN_TOKEN absent -> seul le bot principal sera lance")

    # Mini site web d'upload (lancer une seule fois, dans un thread separe)
    try:
        from web_upload import start_in_thread, set_bot_ref, set_bot_admin_ref
        set_bot_ref(main_bot)
        # Le bot admin est une AUTRE application Discord : il a son propre
        # budget de 100 commandes. Le principal est sature — /version doit
        # pouvoir dire s il reste de la place ici.
        if admin_bot is not None:
            set_bot_admin_ref(admin_bot)
        start_in_thread()
        log.info("Mini site web demarre sur le port 8080")
    except Exception as e:
        log.warning(f"Impossible de demarrer le mini site web : {e}")

    # Cron quotidien : auto-refresh des cookies MyPuls pour qu'ils ne meurent jamais
    async def _mypuls_keepalive():
        # Attendre 60s au démarrage pour laisser tout se stabiliser
        await asyncio.sleep(60)
        # Un redemarrage ne renouvelle PAS un cookie renouvele il y a moins de
        # 12 h : chaque renouvellement ouvre une session neuve, et MyPuls envoie
        # alors un code par e-mail au proprietaire. Le 22/12/2026, il en recevait
        # un a chaque mise a jour du site, pour rien.
        try:
            import mypuls
            age = mypuls.last_refresh_age_hours()
            if age is not None and 0 <= age < 12 and not mypuls.load_config().get("cookies_refuses"):
                await asyncio.sleep((12 - age) * 3600)
        except Exception as e:
            log.warning(f"[mypuls] Age des cookies illisible : {e}")
        while True:
            try:
                import mypuls
                if mypuls.is_configured():
                    # to_thread : l'appel réseau ne gèle plus la boucle Discord
                    res = await asyncio.to_thread(mypuls.auto_refresh)
                    if res.get("ok"):
                        if res.get("rotated"):
                            log.info("[mypuls] Cookies refreshed (REMEMBERME prolonge)")
                    else:
                        log.warning(f"[mypuls] Auto-refresh echoue : {res.get('error')}")
            except Exception as e:
                log.warning(f"[mypuls] Erreur keepalive : {e}")
            # Toutes les 12 heures (le REMEMBERME dure ~7 jours, donc 12h c'est large)
            await asyncio.sleep(12 * 3600)

    asyncio.create_task(_mypuls_keepalive(), name="mypuls_keepalive")

    # Cron : traite les auto-deletes en attente toutes les 10 min
    # (stories planifiees via MyPuls Live avec option "auto-delete after X jours")
    async def _mypuls_pending_deletes():
        await asyncio.sleep(120)
        while True:
            try:
                import mypuls_scheduler as _ms
                res = await asyncio.to_thread(_ms.process_pending_deletes)
                if res.get("deleted"):
                    log.info(
                        f"[mypuls] Auto-delete cron: {res['deleted']} suppr, "
                        f"{res['failed']} fail, {res['remaining']} restantes"
                    )
            except Exception as e:
                log.warning(f"[mypuls] Erreur auto-delete cron : {e}")
            await asyncio.sleep(600)  # toutes les 10 min

    asyncio.create_task(_mypuls_pending_deletes(), name="mypuls_pending_deletes")

    # Cron : etend les campagnes MyPuls infinies (toutes les heures)
    # Chaque campagne active est etendue de 2 jours quand il reste < 1 jour
    # de planning. Evite de pousser des milliers d events d un coup.
    async def _mypuls_extend_campaigns():
        await asyncio.sleep(180)
        while True:
            try:
                import mypuls_campaigns as _mc
                res = await asyncio.to_thread(_mc.extend_due_campaigns)
                if res.get("extended"):
                    log.info(
                        f"[mypuls] Campaigns cron: {res['extended']} etendues, "
                        f"{res['planned']} planifies, {res['failed']} fails"
                    )
            except Exception as e:
                log.warning(f"[mypuls] Erreur extend campaigns : {e}")
            await asyncio.sleep(3600)  # toutes les heures

    asyncio.create_task(_mypuls_extend_campaigns(), name="mypuls_extend_campaigns")

    bot_states = {}

    async def _run_safe(bot, token, label):
        """Wrap bot.start dans un try/except pour qu'un bot qui crashe ne tue pas l'autre.

        Si l'admin bot crashe, on essaie de notifier l'owner via le main bot.
        """
        err_msg = None
        bot_states[label] = "running"
        try:
            await bot.start(token)
        except discord.LoginFailure as e:
            bot_states[label] = "blocked"
            err_msg = f"❌ **[{label.upper()}]** Token invalide. Refais `/setadmintoken` avec le bon token. ({e})"
            log.error(f"[{label}] Token invalide: {e}")
        except discord.PrivilegedIntentsRequired as e:
            bot_states[label] = "blocked"
            err_msg = (
                f"❌ **[{label.upper()}]** Privileged Intents requis. "
                f"Va sur https://discord.com/developers/applications → ton bot → Bot → "
                f"active **SERVER MEMBERS INTENT** → Save Changes. Puis fais `/restartbot`."
            )
            log.error(f"[{label}] PRIVILEGED INTENTS: {e}")
        except Exception as e:
            bot_states[label] = "failed"
            err_msg = f"❌ **[{label.upper()}]** Crash: {type(e).__name__}: {e}"
            log.error(f"[{label}] Bot crashe: {type(e).__name__}: {e}")
        finally:
            if bot_states[label] == "running":
                bot_states[label] = "stopped"
        # Notifier le owner via le main bot si c'est l'admin qui crashe
        if err_msg and label == "admin":
            # Attendre que main_bot soit connecte pour pouvoir DM
            for _ in range(30):
                if main_bot.is_ready():
                    await _dm_owner(main_bot, err_msg)
                    break
                await asyncio.sleep(1)

    bots = {"main": main_bot}
    tasks = {"main": asyncio.create_task(_run_safe(main_bot, TOKEN, "main"), name="main_bot")}
    if admin_bot is not None:
        bots["admin"] = admin_bot
        tasks["admin"] = asyncio.create_task(_run_safe(admin_bot, ADMIN_TOKEN, "admin"), name="admin_bot")

    # Keep health reporting alive even if bot tasks end while web threads live.
    # systemd recovers stopped tasks or an event loop that no longer responds.
    await watch_health(bots, tasks, bot_states)


if __name__ == "__main__":
    asyncio.run(main_async())
