# -*- coding: utf-8 -*-
"""Le salon 🚀・spoofer-ultime (POLE IG) : un bouton, la video, puis un panneau
avec les reglages d'OOPSIE.

POURQUOI (proprietaire, 25/12/2026, dicte)
    « il pourrait y avoir un truc en mode setting [...] pour que je puisse
    choisir directement a partir d'ici les reglages ». Le miroir, ecarte
    d'abord, puis redemande (« quand meme le truc miroir un peu [...] avec un
    pourcentage ») : 0 % par defaut.

LE MEME MENU QU'OOPSIE
    « le meme menu » : ses noms (Strength, Variants, Speed shift, Trim ends,
    Mirror), et ses boutons. Trim ends « en mode plus et moins, jusqu'a une
    seconde » : une fenetre Discord ne sait pas le faire (cinq lignes, pas de
    boutons), d'ou un panneau prive sur cinq rangees, et une fenetre qui ne
    demande que la video. « Ta video, faudrait que ca soit en haut » : la
    fenetre passe en premier, la video s'affiche au-dessus des reglages, et le
    bouton qui lance est en bas, comme dans OOPSIE. « Image » n'est PAS dans le menu d'OOPSIE (option de
    sa ligne de commande, --video-spoof) : gardee a sa demande, sous son seul
    nom. « Parallel spoofs » ne change rien au resultat : laisse de cote.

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
BASCULES = (("vitesse", "Speed shift"), ("image", "Image"))
VIDEOS = (".mp4", ".mov", ".m4v")
#: part des versions retournees comme dans un miroir (--mirror-pct d'OOPSIE)
MIROIRS = (0, 25, 50, 75, 100)
#: « Variants » : une liste Discord tient au plus 25 choix
VARIANTES = 20
#: « Trim ends » en dixiemes de seconde : 1 s au plus
COUPE_MAX = 10
#: « un long bouton bien visible » : un bouton Discord n'a que la largeur de son
#: texte. Des espaces cadratins (U+2003) l'allongent sans rien dessiner ; les
#: U+200B aux bouts empechent Discord de les retirer. PAS de U+2800 : le Mac les
#: dessine en petits points.
LANCER = "\u200b" + "\u2003" * 8 + "▶️  LANCER" + "\u2003" * 8 + "\u200b"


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


def duree(dixiemes: int) -> str:
    return f"{dixiemes / 10:.1f}".replace(".", ",") + " s" if dixiemes else "Off"


def texte_demande(q: int, force: str, options, cible: int, url: str = "",
                  miroir: int = 0, coupe: int = 0) -> str:
    """La ligne lue par le programme du Mac. `coupe` : Trim ends en dixiemes de
    seconde. `url` : la video quand elle n'est pas rejointe au message."""
    choisies = [cle for cle, _n in BASCULES if cle in set(options)]
    if coupe:
        choisies.append(f"coupe {coupe / 10:.1f}")
    if miroir:
        choisies.append(f"miroir {miroir}")
    ligne = (f"{MARQUE} {q} version{'s' if q > 1 else ''} · {force} · "
             f"{', '.join(choisies) or 'sans option'} → <#{cible}>")
    return f"{ligne}\n[ta vidéo]({url})" if url else ligne


class FenetreVideo(discord.ui.Modal, title="Spoofer Ultime"):
    """La video d'abord : les reglages viennent ensuite, en dessous d'elle."""

    def __init__(self):
        super().__init__(custom_id=f"ult:vid:{discord.utils.utcnow().timestamp():.0f}")
        self.video = discord.ui.FileUpload(custom_id="ult:video", min_values=1, max_values=1,
                                           required=True)
        self.add_item(discord.ui.Label(text="Ta vidéo", component=self.video))

    async def on_submit(self, interaction: discord.Interaction):
        pieces = list(self.video.values or [])
        if not pieces or not str(pieces[0].filename or "").lower().endswith(VIDEOS):
            await interaction.response.send_message("Envoie une vidéo mp4 ou mov.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        piece = pieces[0]
        texte = f"🎬 **{piece.filename}**"
        # la video jointe au panneau : Discord la montre au-dessus des boutons
        apercu = await en_fichier(piece, interaction)
        panneau = PanneauUltime(piece)
        if apercu is not None:
            await interaction.followup.send(texte, file=apercu, view=panneau, ephemeral=True)
        else:
            await interaction.followup.send(texte, view=panneau, ephemeral=True)


async def en_fichier(piece, interaction):
    """La video a rejoindre a un message, ou None si elle est trop lourde."""
    if int(piece.size or 0) > int(getattr(interaction, "filesize_limit", 0) or 0):
        return None
    try:
        return await piece.to_file()
    except Exception as e:                                   # noqa: BLE001
        print(f"[spoofer-ultime] video non reprise : {type(e).__name__}: {e}", flush=True)
        return None


class PanneauUltime(discord.ui.View):
    """Les reglages de la video, visibles de la seule personne qui l'a mise."""

    def __init__(self, piece):
        super().__init__(timeout=3600)
        self.piece = piece
        self.parti = False
        self.force = "medium"
        self.nombre = 3
        self.coupe = 0                       # dixiemes de seconde
        self.miroir = 0
        self.options = {"vitesse", "image"}
        self.dessiner()

    def _bouton(self, nom, rangee, action=None, style=discord.ButtonStyle.secondary, eteint=False):
        b = discord.ui.Button(label=nom, row=rangee, style=style, disabled=eteint)
        if action is not None:
            async def clic(interaction: discord.Interaction):
                action()
                self.dessiner()
                await interaction.response.edit_message(view=self)
            b.callback = clic
        self.add_item(b)
        return b

    def _liste(self, rangee, choix, courant, poser):
        s = discord.ui.Select(row=rangee, options=[
            discord.SelectOption(label=nom, value=str(v), default=v == courant) for v, nom in choix])

        async def choisir(interaction: discord.Interaction):
            poser(int(s.values[0]))
            self.dessiner()
            await interaction.response.edit_message(view=self)
        s.callback = choisir
        self.add_item(s)

    def dessiner(self):
        bleu, vert = discord.ButtonStyle.primary, discord.ButtonStyle.success
        self.clear_items()
        for cle, nom in FORCES:                                     # Strength
            self._bouton(nom, 0, lambda c=cle: setattr(self, "force", c),
                         bleu if self.force == cle else discord.ButtonStyle.secondary)
        self._liste(1, [(n, f"Variants : {n}") for n in range(1, VARIANTES + 1)], self.nombre,
                    lambda v: setattr(self, "nombre", v))
        self._bouton("−", 2, lambda: setattr(self, "coupe", max(0, self.coupe - 1)),
                     eteint=self.coupe <= 0)
        self._bouton(f"Trim ends : {duree(self.coupe)}", 2, eteint=True)
        self._bouton("+", 2, lambda: setattr(self, "coupe", min(COUPE_MAX, self.coupe + 1)),
                     eteint=self.coupe >= COUPE_MAX)
        # sur la rangee de Trim ends : « Lancer » doit avoir la sienne
        for cle, nom in BASCULES:                                   # Speed shift, Image
            allume = cle in self.options
            self._bouton(f"{nom} : {'On' if allume else 'Off'}", 2,
                         lambda c=cle: self.options.symmetric_difference_update({c}),
                         bleu if allume else discord.ButtonStyle.secondary)
        self._liste(3, [(p, f"Mirror : {p} %") for p in MIROIRS], self.miroir,
                    lambda v: setattr(self, "miroir", v))
        self._bouton(LANCER, 4, style=vert).callback = self.lancer

    async def lancer(self, interaction: discord.Interaction):
        if self.parti:                                              # double clic
            await interaction.response.defer()
            return
        self.parti = True
        await interaction.response.defer()

        async def rater(texte):
            self.parti = False
            await interaction.followup.send(texte, ephemeral=True)

        cible = await salon_de(interaction.guild, interaction.user)
        if cible is None:
            await rater("Ton salon perso n'a pas pu être créé.")
            return
        # Message ordinaire (channel.send), pas une reponse differee : celle-ci
        # prend son numero AVANT d'avoir son texte, et le programme du Mac, qui
        # lit les messages dans l'ordre, la depassait vide.
        fichier = await en_fichier(self.piece, interaction)
        try:
            if fichier is not None:
                await interaction.channel.send(
                    texte_demande(self.nombre, self.force, self.options, cible.id,
                                  miroir=self.miroir, coupe=self.coupe), file=fichier)
            else:
                await interaction.channel.send(
                    texte_demande(self.nombre, self.force, self.options, cible.id, self.piece.url,
                                  self.miroir, self.coupe), suppress_embeds=True)
        except Exception as e:                               # noqa: BLE001
            print(f"[spoofer-ultime] demande non postee : {type(e).__name__}: {e}", flush=True)
            await rater("Demande non envoyée, réessaie.")
            return
        await interaction.edit_original_response(
            content=f"C'est parti : ça arrive dans <#{cible.id}>.", attachments=[], view=None)


class BoutonUltime(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📤 Spoofer", style=discord.ButtonStyle.primary, custom_id="ult:go")
    async def ouvrir(self, interaction: discord.Interaction, _bouton: discord.ui.Button):
        await interaction.response.send_modal(FenetreVideo())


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
        le panneau, en reponse au message (le Mac retire les deux ensuite)."""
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
        # une video par message : le Mac retire le message avec la demande
        await message.reply(texte_demande(q, force, [c for c, _n in BASCULES], cible.id,
                                          videos[0].url, miroir),
                            mention_author=False, suppress_embeds=True)


async def setup(bot):
    await bot.add_cog(SpooferUltime(bot))
