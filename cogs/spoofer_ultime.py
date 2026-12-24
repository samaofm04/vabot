# -*- coding: utf-8 -*-
"""Le salon 🚀・spoofer-ultime (POLE IG) : un bouton, une fenetre avec la video
et les reglages.

POURQUOI (proprietaire, 25/12/2026, dicte)
    « il pourrait y avoir un truc en mode setting [...] pour que je puisse
    choisir directement a partir d'ici les reglages ». Le miroir, ecarte
    d'abord, puis redemande (« quand meme le truc miroir un peu [...] avec un
    pourcentage ») : 0 % par defaut.

LE MEME MENU QU'OOPSIE
    « le meme menu » : ses noms (Strength, Variants, Speed shift, Trim ends,
    Mirror). « Image » n'est PAS dans son menu (option de sa ligne de commande,
    --video-spoof) : gardee a sa demande, et dite « en plus » pour qu'il sache
    d'ou elle vient. « Parallel spoofs » ne change rien au resultat : laisse de cote.
    Une fenetre Discord a cinq lignes au plus : Speed shift, Trim ends et
    Image partagent la meme.

OU ARRIVENT LES VERSIONS
    « ca envoie pour les personnes dans le content directement [...] pas besoin
    de laisser les trucs la » : dans le -content de qui a demande, cree s'il
    n'en a pas (la regle de l'autre spoofer). La demande, et la video deposee a
    la main, sont retirees du salon une fois les versions livrees.

QUI FAIT LE TRAVAIL
    Pas ce serveur : OOPSIE, sur le Mac du proprietaire (sa licence est liee a
    sa machine). Ici on poste une DEMANDE dans le salon ; le programme du Mac
    (~/oopsie-auto/spoofer_ultime.py) la lit, livre les versions et la retire.
    Mac eteint : la demande attend dans le salon.
"""
from __future__ import annotations

import re

import discord
from discord.ext import commands

GUILDE = 1569560463887442022          # POLE IG FR/US, et seulement lui
SALON = "spoofer-ultime"
#: debut d'une demande : le programme du Mac ne lit, des messages du bot, que
#: ceux-la
MARQUE = "🎛️"
FORCES = (("minimal", "Minimal"), ("medium", "Medium"), ("hard", "Hard"), ("extreme", "Extreme"))
OPTIONS = (("vitesse", "Speed shift", "Change un peu la vitesse (avec Image)", True),
           ("coupe", "Trim ends", "Coupe 0,2 s au début et à la fin", False),
           ("image", "Image (en plus d'OOPSIE)",
            "Zoom, inclinaison, couleurs, grain. Décochée : l'image ne change pas", True))
VIDEOS = (".mp4", ".mov", ".m4v")
#: part des versions retournees comme dans un miroir (--mirror-pct d'OOPSIE)
MIROIRS = (0, 25, 50, 75, 100)
#: « Variants » : une liste Discord tient au plus 25 choix
VARIANTES = 20


def est_le_salon(canal) -> bool:
    return (getattr(getattr(canal, "guild", None), "id", 0) == GUILDE
            and str(getattr(canal, "name", "")).endswith(SALON))


def reglages(texte: str):
    """(nombre, force, miroir) ecrits avec une video deposee a la main :
    « 5 hard miroir 50 »."""
    t = str(texte or "").lower().replace("ê", "e")
    m = re.search(r"(?:miroir|mirror)\s*(\d{1,3})?", t)
    miroir = 0
    if m:
        miroir = min(100, int(m.group(1) or 100))
        t = t[:m.start()] + " " + t[m.end():]
    n = re.search(r"(?<!\d)(?:20|1\d|[1-9])(?!\d)", t)
    force = next((c for c, _n in reversed(FORCES) if c in t), "medium")
    return (int(n.group()) if n else 3), force, miroir


async def salon_de(guilde, membre):
    """Le -content de la personne, cree s'il manque. None si impossible."""
    try:
        import outils_communs as oc
        return await oc.perso_ou_creer(guilde, membre)
    except Exception as e:                                   # noqa: BLE001
        print(f"[spoofer-ultime] salon perso : {type(e).__name__}: {e}", flush=True)
        return None


def texte_demande(q: int, force: str, options, cible: int, url: str = "",
                  miroir: int = 0) -> str:
    """La ligne lue par le programme du Mac. `url` : la video quand elle n'est
    pas rejointe au message."""
    choisies = [cle for cle, _n, _d, _defaut in OPTIONS if cle in set(options)]
    if miroir:
        choisies.append(f"miroir {miroir}")
    ligne = (f"{MARQUE} {q} version{'s' if q > 1 else ''} · {force} · "
             f"{', '.join(choisies) or 'sans option'} → <#{cible}>")
    return f"{ligne}\n[ta vidéo]({url})" if url else ligne


class FenetreUltime(discord.ui.Modal, title="Spoofer Ultime"):
    def __init__(self):
        super().__init__(custom_id=f"ult:fen:{discord.utils.utcnow().timestamp():.0f}")
        self.video = discord.ui.FileUpload(custom_id="ult:video", min_values=1, max_values=1,
                                           required=True)
        self.force = discord.ui.Select(custom_id="ult:force", options=[
            discord.SelectOption(label=nom, value=cle, default=cle == "medium")
            for cle, nom in FORCES])
        self.nombre = discord.ui.Select(custom_id="ult:nombre", options=[
            discord.SelectOption(label=str(n), value=str(n), default=n == 3)
            for n in range(1, VARIANTES + 1)])
        self.options = discord.ui.CheckboxGroup(
            custom_id="ult:options", min_values=0, max_values=len(OPTIONS), required=False,
            options=[discord.CheckboxGroupOption(label=n, value=c, description=d, default=defaut)
                     for c, n, d, defaut in OPTIONS])
        self.miroir = discord.ui.Select(custom_id="ult:miroir", options=[
            discord.SelectOption(label=f"{p} %", value=str(p), default=p == 0) for p in MIROIRS])
        self.add_item(discord.ui.Label(text="Ta vidéo", component=self.video))
        self.add_item(discord.ui.Label(text="Strength", description="La force des changements",
                                       component=self.force))
        self.add_item(discord.ui.Label(text="Variants", description="Nombre de versions",
                                       component=self.nombre))
        self.add_item(discord.ui.Label(text="Speed shift / Trim ends / Image", component=self.options))
        self.add_item(discord.ui.Label(text="Mirror", description="Part des versions retournées (texte compris)",
                                       component=self.miroir))

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()

        async def dire(texte):
            await interaction.followup.send(texte, ephemeral=True)

        pieces = list(self.video.values or [])
        if not pieces or not str(pieces[0].filename or "").lower().endswith(VIDEOS):
            await dire("Envoie une vidéo mp4 ou mov.")
            return
        piece = pieces[0]
        q = int((self.nombre.values or ["3"])[0])
        force = (self.force.values or ["medium"])[0]
        options = list(self.options.values or [])
        miroir = int((self.miroir.values or ["0"])[0])
        cible = await salon_de(interaction.guild, interaction.user)
        if cible is None:
            await dire("Ton salon perso n'a pas pu être créé.")
            return
        # Message ordinaire (channel.send), pas une reponse differee : celle-ci
        # prend son numero AVANT d'avoir son texte, et le programme du Mac, qui
        # lit les messages dans l'ordre, la depassait vide.
        fichier = None
        if int(piece.size or 0) <= int(getattr(interaction, "filesize_limit", 0) or 0):
            try:
                fichier = await piece.to_file()
            except Exception as e:                           # noqa: BLE001
                print(f"[spoofer-ultime] video non reprise : {type(e).__name__}: {e}", flush=True)
        try:
            if fichier is not None:
                await interaction.channel.send(texte_demande(q, force, options, cible.id, miroir=miroir),
                                               file=fichier)
            else:
                await interaction.channel.send(
                    texte_demande(q, force, options, cible.id, piece.url, miroir),
                    suppress_embeds=True)
        except Exception as e:                               # noqa: BLE001
            print(f"[spoofer-ultime] demande non postee : {type(e).__name__}: {e}", flush=True)
            await dire("Demande non envoyée, réessaie.")
            return
        await dire(f"C'est parti : ça arrive dans <#{cible.id}>.")


class BoutonUltime(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📤 Spoofer", style=discord.ButtonStyle.primary, custom_id="ult:go")
    async def ouvrir(self, interaction: discord.Interaction, _bouton: discord.ui.Button):
        await interaction.response.send_modal(FenetreUltime())


def _porte_le_bouton(message) -> bool:
    return any(getattr(c, "custom_id", None) == "ult:go"
               for r in message.components for c in getattr(r, "children", []))


class SpooferUltime(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(BoutonUltime())

    @commands.Cog.listener()
    async def on_ready(self):
        """Le bouton, pose une fois dans le salon."""
        guilde = self.bot.get_guild(GUILDE)
        canal = discord.utils.find(est_le_salon, getattr(guilde, "text_channels", []) or [])
        if canal is None:
            return
        try:
            async for m in canal.history(limit=30):
                if m.author.id == self.bot.user.id and _porte_le_bouton(m):
                    return
            await canal.send(view=BoutonUltime())
        except Exception as e:                               # noqa: BLE001
            print(f"[spoofer-ultime] bouton non pose : {type(e).__name__}: {e}", flush=True)

    @commands.Cog.listener()
    async def on_message(self, message):
        """Une video deposee a la main dans le salon : la meme demande que par
        la fenetre, en reponse au message (le Mac retire les deux ensuite)."""
        if message.author.bot or not est_le_salon(message.channel):
            return
        videos = [a for a in message.attachments if a.filename.lower().endswith(VIDEOS)]
        if not videos:
            return
        cible = await salon_de(message.guild, message.author)
        if cible is None:
            await message.reply("Ton salon perso n'a pas pu être créé.", mention_author=False)
            return
        q, force, miroir = reglages(message.content)
        defaut = [c for c, _n, _d, coche in OPTIONS if coche]
        # une video par message : le Mac retire le message avec la demande
        await message.reply(texte_demande(q, force, defaut, cible.id, videos[0].url, miroir),
                            mention_author=False, suppress_embeds=True)


async def setup(bot):
    await bot.add_cog(SpooferUltime(bot))
