# -*- coding: utf-8 -*-
"""Spoofer IG et Spoofer X : les salons 🚀・spoofer-ig et 🚀・spoofer-x (POLE IG).
Un bouton, puis un panneau avec le fichier en haut et les reglages d'OOPSIE.
Depuis le 26/12/2026 aussi : l'IG sur TRUST INSTAGRAM, le X sur TRUST X.

POURQUOI (proprietaire, 25/12/2026, dicte)
    « il pourrait y avoir un truc en mode setting [...] pour que je puisse
    choisir directement a partir d'ici les reglages ». Le miroir, ecarte
    d'abord, puis redemande (« quand meme le truc miroir un peu [...] avec un
    pourcentage ») : 0 % par defaut. Puis « la meme chose pour Twitter », avec
    « l'iOS qu'on veut, l'Android qu'on veut, off, random », et des noms
    « moins compliques » : Spoofer IG, Spoofer X (ex « Spoofer Ultime »).

LE MEME MENU QU'OOPSIE
    « le meme menu » : ses noms (Strength, Variants, Speed shift, Trim ends,
    Mirror), et ses boutons. Trim ends « en mode plus et moins, jusqu'a une
    seconde ». « Directement avoir le menu et juste un grand truc pour mettre
    la video » : le panneau s'ouvre tout de suite, le bouton de la video en haut
    (puis la video elle-meme), LANCER en bas, grise tant qu'il n'y en a pas.
    Il a plus de cinq rangees : d'ou un LayoutView (composants V2). Une fenetre
    Discord reste obligatoire pour deposer le fichier. « Image » n'est PAS dans
    le menu d'OOPSIE (option de sa ligne de commande, --video-spoof) : gardee a
    sa demande, sous son seul nom. « Parallel spoofs » ne change rien au
    resultat : laisse de cote.
    Spoofer X suit l'ecran Twitter d'OOPSIE : Strength, Copies, Mirror (oui ou
    non), EXIF camera et l'appareil ; photos ET videos. L'EXIF ne s'ecrit que
    dans les photos (mesure le 25/12 : rien d'un iPhone dans les videos).

OU ARRIVENT LES VERSIONS
    « ca envoie pour les personnes dans le content directement [...] pas besoin
    de laisser les trucs la » : dans le -content de qui a demande, cree s'il
    n'en a pas (la regle de l'autre spoofer). La demande, et la video deposee a
    la main, sont retirees du salon une fois les versions livrees.
    Sur les deux TRUST : dans son ticket, comme 📤・spoofer a cote. La demande y
    est postee aussi, jamais dans le salon commun (tous les VA verraient sa
    video) ; pas de ticket, pas de livraison.

QUI FAIT LE TRAVAIL
    Pas ce serveur : OOPSIE, sur le Mac du proprietaire (sa licence est liee a
    sa machine). Ici on poste une DEMANDE dans le salon ; le programme du Mac
    (~/oopsie-auto/spoofer_ultime.py) la lit, livre les versions et la retire.
    Mac eteint : la demande attend dans le salon.
"""
from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path

import discord
from discord.ext import commands

import guild_features

GUILDE = 1569560463887442022          # POLE IG FR/US
#: et les deux TRUST. Le nom du salon dit lequel des deux menus il porte.
GUILDES = (GUILDE, *map(int, guild_features.SPOOFER_SEUL))
#: « cle » : ce qui distingue les deux menus. `bouton` de l'IG inchange : le
#: bouton deja pose dans le salon continue de marcher.
RESEAUX = {
    "ig": {"salon": "spoofer-ig", "nom": "Spoofer IG", "bouton": "ult:go",
           "depot": "📤  METTRE TA VIDÉO", "champ": "Ta vidéo", "refus": "Envoie une vidéo mp4 ou mov."},
    "x": {"salon": "spoofer-x", "nom": "Spoofer X", "bouton": "ult:x",
          "depot": "📤  METTRE TA PHOTO OU VIDÉO", "champ": "Ta photo ou ta vidéo",
          "refus": "Envoie une photo (jpg, png, heic) ou une vidéo (mp4, mov)."},
}
#: debut d'une demande : le programme du Mac ne lit, des messages du bot, que
#: ceux-la
MARQUE = "🎛️"
FORCES = (("minimal", "Minimal"), ("medium", "Medium"), ("hard", "Hard"), ("extreme", "Extreme"))
BASCULES = (("vitesse", "Speed shift"), ("image", "Image"))
VIDEOS = (".mp4", ".mov", ".m4v")
PHOTOS = (".jpg", ".jpeg", ".png", ".webp", ".heic")
#: « EXIF camera » et « --exif-device » d'OOPSIE (liste lue dans son programme)
EXIFS = (("random", "Random"), ("ios", "iOS"), ("android", "Android"), ("off", "Off"))
APPAREILS = {
    "ios": (("ios_iphone_15_pro_max", "iPhone 15 Pro Max · iOS 17.5.1"),
            ("ios_iphone_15", "iPhone 15 · iOS 17.4.1"), ("ios_iphone_14_pro", "iPhone 14 Pro · iOS 17.1"),
            ("ios_iphone_13_pro", "iPhone 13 Pro · iOS 16.6"), ("ios_iphone_13", "iPhone 13 · iOS 16.3.1"),
            ("ios_iphone_12", "iPhone 12 · iOS 15.7"), ("ios_iphone_11", "iPhone 11 · iOS 15.1"),
            ("ios_iphone_se", "iPhone SE · iOS 16.5")),
    "android": (("and_samsung_s24_ultra", "Samsung Galaxy S24 Ultra"), ("and_samsung_s23", "Samsung Galaxy S23"),
                ("and_samsung_s21", "Samsung Galaxy S21"), ("and_pixel_8_pro", "Google Pixel 8 Pro"),
                ("and_pixel_7", "Google Pixel 7"), ("and_oneplus_11", "OnePlus 11"),
                ("and_xiaomi_13", "Xiaomi 13")),
}
#: part des versions retournees comme dans un miroir (--mirror-pct d'OOPSIE)
MIROIRS = (0, 25, 50, 75, 100)
#: « Variants » : une liste Discord tient au plus 25 choix
VARIANTES = 20
#: « Trim ends » en dixiemes de seconde : 1 s au plus
COUPE_MAX = 10


def large(texte: str) -> str:
    """« un long bouton bien visible » : un bouton Discord n'a que la largeur de
    son texte. Des espaces cadratins (U+2003) l'allongent sans rien dessiner ;
    les U+200B aux bouts empechent Discord de les retirer. PAS de U+2800 : le
    Mac les dessine en petits points."""
    return "\u200b" + "\u2003" * 8 + texte + "\u2003" * 8 + "\u200b"


def fichiers_acceptes(reseau: str):
    return VIDEOS + PHOTOS if reseau == "x" else VIDEOS


LANCER = large("▶️  LANCER")


def reseau_du_salon(canal):
    """"ig", "x", ou None si ce salon n'est pas le notre."""
    if getattr(getattr(canal, "guild", None), "id", 0) not in GUILDES:
        return None
    nom = str(getattr(canal, "name", ""))
    return next((cle for cle, r in RESEAUX.items() if nom.endswith(r["salon"])), None)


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
    """Le -content de la personne, cree s'il manque ; sur TRUST, son ticket.
    None si impossible."""
    try:
        if guild_features.spoofer_seul(guilde):
            import outils_tickets as ot
            # tickets.json pese 1 Mo : lu hors de la boucle de Discord
            tickets = await asyncio.to_thread(ot._tickets, str(guilde.id))
            sien = ot.ticket_de(tickets, membre.id)
            return guilde.get_channel(int(sien)) if sien else None
        import outils_communs as oc
        return await oc.perso_ou_creer(guilde, membre)
    except Exception as e:                                   # noqa: BLE001
        print(f"[spoofer-ultime] salon perso : {type(e).__name__}: {e}", flush=True)
        return None


def refus(guilde) -> str:
    """Ce qu'on dit a qui n'a nulle part ou recevoir ses versions."""
    if guild_features.spoofer_seul(guilde):
        import outils_tickets as ot
        return ot.TEXTE_SANS_TICKET
    return "Ton salon perso n'a pas pu être créé."


#: TRUST : le programme du Mac ne peut pas lire des centaines de tickets. Un
#: fichier vide « <salon>-<message> » par demande lui dit ou elle est ; il
#: l'efface en la prenant. Lu par ssh, comme il signale sa presence.
DEMANDES = Path(__file__).resolve().parent.parent / "data" / "spoofer_demandes"


async def poster(canal, cible, texte: str, **kw):
    """La demande : dans le salon du bouton, ou sur TRUST dans le ticket."""
    if not guild_features.spoofer_seul(cible.guild):
        await canal.send(texte, **kw)
        return
    m = await cible.send(texte, **kw)
    try:
        DEMANDES.mkdir(parents=True, exist_ok=True)
        (DEMANDES / f"{cible.id}-{m.id}").touch()
    except OSError:                          # le Mac ne la verrait jamais
        await m.delete()
        raise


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


def texte_demande_x(q: int, force: str, cible: int, url: str = "", miroir: bool = False,
                    exif: str = "random", appareil: str = "") -> str:
    """La meme ligne, pour Spoofer X : « x » dit au Mac quel OOPSIE lancer."""
    choisies = ["x"] + (["miroir"] if miroir else [])
    choisies.append(f"exif {exif} {appareil}".strip())
    ligne = (f"{MARQUE} {q} version{'s' if q > 1 else ''} · {force} · "
             f"{', '.join(choisies)} → <#{cible}>")
    return f"{ligne}\n[ton fichier]({url})" if url else ligne


class FenetreVideo(discord.ui.Modal):
    """La seule facon de deposer un fichier : une petite fenetre."""

    def __init__(self, panneau):
        r = RESEAUX[panneau.reseau]
        super().__init__(title=r["nom"], custom_id=f"ult:vid:{discord.utils.utcnow().timestamp():.0f}")
        self.panneau = panneau
        self.video = discord.ui.FileUpload(custom_id="ult:video", min_values=1, max_values=1,
                                           required=True)
        self.add_item(discord.ui.Label(text=r["champ"], component=self.video))

    async def on_submit(self, interaction: discord.Interaction):
        pieces = list(self.video.values or [])
        reseau = self.panneau.reseau
        if not pieces or not str(pieces[0].filename or "").lower().endswith(fichiers_acceptes(reseau)):
            await interaction.response.send_message(RESEAUX[reseau]["refus"], ephemeral=True)
            return
        self.panneau.piece = pieces[0]
        self.panneau.dessiner()
        await interaction.response.edit_message(view=self.panneau)


async def en_fichier(piece, interaction):
    """La video a rejoindre a un message, ou None si elle est trop lourde."""
    if int(piece.size or 0) > int(getattr(interaction, "filesize_limit", 0) or 0):
        return None
    try:
        return await piece.to_file()
    except Exception as e:                                   # noqa: BLE001
        print(f"[spoofer-ultime] video non reprise : {type(e).__name__}: {e}", flush=True)
        return None


def message_seul(texte: str) -> discord.ui.LayoutView:
    """Le panneau une fois parti : un message en composants V2 ne peut pas
    redevenir un message a texte."""
    v = discord.ui.LayoutView()
    v.add_item(discord.ui.TextDisplay(texte))
    return v


#: « menu pas disponible » quand le Mac n'est pas la. Son programme rafraichit
#: l'heure de ce fichier toutes les 20 s (un fil a part : une demande peut durer
#: des minutes). Eteint, en veille, sans reseau ou programme arrete : il vieillit.
PRESENCE = Path("/run/spoofer_ultime.vu")
PRESENCE_MAX = 75
INDISPONIBLE = "🔴 **Menu indisponible.**\n{} est hors ligne."
HORS_LIGNE = "🔴 **{} est hors ligne.**\nTon fichier partira dès qu'il revient."


def mac_present() -> bool:
    try:
        return time.time() - PRESENCE.stat().st_mtime < PRESENCE_MAX
    except OSError:                                  # jamais signale
        return False


class PanneauUltime(discord.ui.LayoutView):
    """Le fichier et les reglages, visibles de la seule personne qui a clique."""

    def __init__(self, reseau: str = "ig"):
        super().__init__(timeout=3600)
        self.reseau = reseau
        self.exif = "random"
        self.appareil = ""
        self.piece = None
        self.parti = False
        self.force = "medium"
        self.nombre = 3
        self.coupe = 0                       # dixiemes de seconde
        self.miroir = 0                      # IG : en %, X : 0 ou 1
        self.options = {"vitesse", "image"}
        self.dessiner()

    def _bouton(self, rangee, nom, action=None, style=discord.ButtonStyle.secondary, eteint=False):
        b = discord.ui.Button(label=nom, style=style, disabled=eteint)
        if action is not None:
            async def clic(interaction: discord.Interaction):
                action()
                self.dessiner()
                await interaction.response.edit_message(view=self)
            b.callback = clic
        rangee.add_item(b)
        return b

    def _liste(self, choix, courant, poser, lire=int):
        s = discord.ui.Select(options=[
            discord.SelectOption(label=nom, value=str(v), default=v == courant) for v, nom in choix])

        async def choisir(interaction: discord.Interaction):
            poser(lire(s.values[0]))
            self.dessiner()
            await interaction.response.edit_message(view=self)
        s.callback = choisir
        return discord.ui.ActionRow(s)

    def dessiner(self):
        gris, bleu = discord.ButtonStyle.secondary, discord.ButtonStyle.primary
        self.clear_items()
        cadre = discord.ui.Container()
        rangee = discord.ui.ActionRow()
        if self.piece is None:
            depot = self._bouton(rangee, large(RESEAUX[self.reseau]["depot"]), style=bleu)
        else:                                       # la video, en haut
            signe = "🎬" if self.piece.filename.lower().endswith(VIDEOS) else "🖼️"
            cadre.add_item(discord.ui.TextDisplay(f"{signe} **{self.piece.filename}**"))
            cadre.add_item(discord.ui.MediaGallery(discord.MediaGalleryItem(self.piece.url)))
            depot = self._bouton(rangee, "Changer de fichier" if self.reseau == "x" else "Changer de vidéo")

        async def ouvrir(interaction: discord.Interaction):
            await interaction.response.send_modal(FenetreVideo(self))
        depot.callback = ouvrir
        cadre.add_item(rangee)

        rangee = discord.ui.ActionRow()                             # Strength
        for cle, nom in FORCES:
            self._bouton(rangee, nom, lambda c=cle: setattr(self, "force", c),
                         bleu if self.force == cle else gris)
        cadre.add_item(rangee)
        if self.reseau == "x":
            self._reglages_x(cadre, bleu, gris)
        else:
            self._reglages_ig(cadre, bleu, gris)
        rangee = discord.ui.ActionRow()
        self._bouton(rangee, LANCER, style=discord.ButtonStyle.success,
                     eteint=self.piece is None).callback = self.lancer
        cadre.add_item(rangee)
        self.add_item(cadre)

    def _reglages_ig(self, cadre, bleu, gris):
        cadre.add_item(self._liste([(n, f"Variants : {n}") for n in range(1, VARIANTES + 1)],
                                   self.nombre, lambda v: setattr(self, "nombre", v)))
        rangee = discord.ui.ActionRow()
        self._bouton(rangee, "−", lambda: setattr(self, "coupe", max(0, self.coupe - 1)),
                     eteint=self.coupe <= 0)
        self._bouton(rangee, f"Trim ends : {duree(self.coupe)}", eteint=True)
        self._bouton(rangee, "+", lambda: setattr(self, "coupe", min(COUPE_MAX, self.coupe + 1)),
                     eteint=self.coupe >= COUPE_MAX)
        for cle, nom in BASCULES:                                   # Speed shift, Image
            allume = cle in self.options
            self._bouton(rangee, f"{nom} : {'On' if allume else 'Off'}",
                         lambda c=cle: self.options.symmetric_difference_update({c}),
                         bleu if allume else gris)
        cadre.add_item(rangee)
        cadre.add_item(self._liste([(p, f"Mirror : {p} %") for p in MIROIRS], self.miroir,
                                   lambda v: setattr(self, "miroir", v)))

    def _reglages_x(self, cadre, bleu, gris):
        cadre.add_item(self._liste([(n, f"Copies : {n}") for n in range(1, VARIANTES + 1)],
                                   self.nombre, lambda v: setattr(self, "nombre", v)))
        rangee = discord.ui.ActionRow()
        self._bouton(rangee, f"Mirror : {'On' if self.miroir else 'Off'}",
                     lambda: setattr(self, "miroir", 0 if self.miroir else 1),
                     bleu if self.miroir else gris)
        cadre.add_item(rangee)

        def choisir_exif(v):
            self.exif, self.appareil = v, ""
        cadre.add_item(self._liste([(c, f"EXIF camera : {n}") for c, n in EXIFS], self.exif,
                                   choisir_exif, str))
        if self.exif in APPAREILS:                          # « l'iOS qu'on veut »
            genre = "iPhone" if self.exif == "ios" else "Android"
            cadre.add_item(self._liste([("hasard", f"{genre} : au hasard"), *APPAREILS[self.exif]],
                                       self.appareil or "hasard",
                                       lambda v: setattr(self, "appareil", "" if v == "hasard" else v), str))

    def demande(self, cible: int, url: str = "") -> str:
        if self.reseau == "x":
            return texte_demande_x(self.nombre, self.force, cible, url, bool(self.miroir),
                                   self.exif, self.appareil)
        return texte_demande(self.nombre, self.force, self.options, cible, url, self.miroir, self.coupe)

    async def lancer(self, interaction: discord.Interaction):
        if self.parti or self.piece is None:                        # double clic
            await interaction.response.defer()
            return
        self.parti = True
        await interaction.response.defer()

        async def rater(texte):
            self.parti = False
            await interaction.followup.send(texte, ephemeral=True)

        cible = await salon_de(interaction.guild, interaction.user)
        if cible is None:
            await rater(refus(interaction.guild))
            return
        # Message ordinaire (channel.send), pas une reponse differee : celle-ci
        # prend son numero AVANT d'avoir son texte, et le programme du Mac, qui
        # lit les messages dans l'ordre, la depassait vide.
        fichier = await en_fichier(self.piece, interaction)
        try:
            if fichier is not None:
                await poster(interaction.channel, cible, self.demande(cible.id), file=fichier)
            else:
                await poster(interaction.channel, cible, self.demande(cible.id, self.piece.url),
                             suppress_embeds=True)
        except Exception as e:                               # noqa: BLE001
            print(f"[spoofer-ultime] demande non postee : {type(e).__name__}: {e}", flush=True)
            await rater("Demande non envoyée, réessaie.")
            return
        await interaction.edit_original_response(
            view=message_seul(f"C'est parti : ça arrive dans <#{cible.id}>."
                              if mac_present() else HORS_LIGNE.format(RESEAUX[self.reseau]["nom"])))


class BoutonUltime(discord.ui.View):
    def __init__(self, reseau: str = "ig"):
        super().__init__(timeout=None)
        self.reseau = reseau
        b = discord.ui.Button(label="📤 Spoofer", style=discord.ButtonStyle.primary,
                              custom_id=RESEAUX[reseau]["bouton"])
        b.callback = self.ouvrir
        self.add_item(b)

    async def ouvrir(self, interaction: discord.Interaction):
        if not mac_present():
            await interaction.response.send_message(
                INDISPONIBLE.format(RESEAUX[self.reseau]["nom"]), ephemeral=True)
            return
        # TRUST sans ticket : dit avant d'avoir choisi un fichier, pas apres
        if (guild_features.spoofer_seul(interaction.guild)
                and await salon_de(interaction.guild, interaction.user) is None):
            await interaction.response.send_message(refus(interaction.guild), ephemeral=True)
            return
        await interaction.response.send_message(view=PanneauUltime(self.reseau), ephemeral=True)


def _porte_le_bouton(message, reseau: str) -> bool:
    return any(getattr(c, "custom_id", None) == RESEAUX[reseau]["bouton"]
               for r in message.components for c in getattr(r, "children", []))


class SpooferUltime(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        for reseau in RESEAUX:
            self.bot.add_view(BoutonUltime(reseau))

    @commands.Cog.listener()
    async def on_ready(self):
        """Le bouton, pose une fois dans chaque salon. Par l'id : bot.guilds ne
        montre pas les deux TRUST (main.py)."""
        for canal in [c for g in GUILDES for c in getattr(self.bot.get_guild(g), "text_channels", []) or []]:
            reseau = reseau_du_salon(canal)
            if reseau is None:
                continue
            try:
                async for m in canal.history(limit=30):
                    if m.author.id == self.bot.user.id and _porte_le_bouton(m, reseau):
                        break
                else:
                    await canal.send(view=BoutonUltime(reseau))
            except Exception as e:                           # noqa: BLE001
                print(f"[spoofer-ultime] bouton non pose : {type(e).__name__}: {e}", flush=True)

    @commands.Cog.listener()
    async def on_message(self, message):
        """Un fichier depose a la main dans un des salons : la meme demande que
        par le panneau, en reponse au message (le Mac retire les deux ensuite).
        Pas sur TRUST : le bouton seulement, comme 📤・spoofer a cote."""
        reseau = reseau_du_salon(message.channel)
        if message.author.bot or reseau is None or guild_features.spoofer_seul(message.guild):
            return
        pieces = [a for a in message.attachments if a.filename.lower().endswith(fichiers_acceptes(reseau))]
        if not pieces:
            return
        cible = await salon_de(message.guild, message.author)
        if cible is None:
            await message.reply("Ton salon perso n'a pas pu être créé.", mention_author=False)
            return
        q, force, miroir = reglages(message.content)
        texte = (texte_demande_x(q, force, cible.id, pieces[0].url, bool(miroir)) if reseau == "x"
                 else texte_demande(q, force, [c for c, _n in BASCULES], cible.id, pieces[0].url, miroir))
        # un fichier par message : le Mac retire le message avec la demande
        await message.reply(texte, mention_author=False, suppress_embeds=True)


async def setup(bot):
    await bot.add_cog(SpooferUltime(bot))
