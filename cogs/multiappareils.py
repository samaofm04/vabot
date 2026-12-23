# -*- coding: utf-8 -*-
"""Chaque minute : qui est connecte a MyPuls depuis deux endroits a la fois.

OU PARTENT LES MESSAGES : dans le salon de la direction sur YouLab AGENCY
(connexions_discord.py, poste par Siri). Le proprietaire recoit en plus, en
prive, chaque coupure automatique avec son bouton « Reactiver », et tout
ce que le salon n'a pas pu prendre.

CE COG NE FAIT QUE TOURNER ET ENVOYER. Le jugement (meme endroit ou pas,
qui est intouchable, la coupure et la remise) vit dans multi_appareils.py,
qui se teste sans bot (tests_multi_appareils.py).

ZERO COMMANDE SLASH, OBLIGATOIRE : le bot principal en declare deja 101
pour un plafond de 100 ; un cog qui en ajoute une echoue entierement, en
silence (voir presenceshift).

SEULEMENT SUR LA MACHINE DE PRODUCTION (VA_MACHINE_PROD=1) : un bot lance
sur un poste couperait les memes chatteurs une seconde fois et enverrait
les alertes en double.

LE BOUTON SURVIT AUX REDEMARRAGES : le VPS redemarre a chaque commit. Le
bouton a un custom_id fixe, la vue est reenregistree au chargement, et la
coupure a reactiver se lit dans le pied du message.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands, tasks

import connexions_discord as cnx
import multi_appareils as ma

log = logging.getLogger("vabot.multiappareils")
PARIS = ZoneInfo("Europe/Paris")
ROUGE, ORANGE, VERT, GRIS = 0xE5484D, 0xF5A524, 0x30A46C, 0x8B8D98


def _icone(app):
    return "📱" if app.get("type") == "mobile" else ("💻" if app.get("type") == "desktop" else "🖥️")


def _lignes_appareils(apps):
    out = []
    for a in apps:
        sur = (" · sur " + ", ".join(a["comptes"])) if a.get("comptes") else ""
        op = (" · " + a["operateur"]) if a.get("operateur") else ""
        out.append("%s **%s** · %s%s · `%s`%s" % (_icone(a), a["appareil"], a["lieu"], op, a["ip"], sur))
    return "\n".join(out)


class Reactiver(discord.ui.View):
    def __init__(self, cog=None):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Réactiver", emoji="✅", style=discord.ButtonStyle.success,
                       custom_id="multiapp:reactiver")
    async def reactiver(self, interaction: discord.Interaction, _b: discord.ui.Button):
        cog = self.cog or interaction.client.get_cog("MultiAppareils")
        if not cog or interaction.user.id != await cog.proprio():
            await interaction.response.send_message("Seul le propriétaire peut réactiver.", ephemeral=True)
            return
        msg = interaction.message
        pied = (msg.embeds[0].footer.text if msg and msg.embeds and msg.embeds[0].footer else "") or ""
        m = re.search(r"coupure ([0-9a-f]{10})", pied)
        if not m:
            await interaction.response.send_message("Coupure introuvable dans ce message.", ephemeral=True)
            return
        await interaction.response.defer()
        res = await asyncio.to_thread(ma.reactiver, m.group(1), str(interaction.user))
        e = msg.embeds[0]
        heure = datetime.now(PARIS).strftime("%H:%M")
        if res.get("ok"):
            e.colour = VERT
            e.title = "✅ %s réactivé à %s" % (res.get("nom") or "?", heure)
            await msg.edit(embed=e, view=None)
        else:
            noms = await asyncio.to_thread(cog.noms)
            det = "\n".join("%s : %s" % (noms.get(x["creator_id"], x["creator_id"]), x["erreur"])
                            for x in res.get("echecs") or []) or res.get("erreur") or "?"
            await interaction.followup.send("Réactivation incomplète :\n" + det[:1800])


class MultiAppareils(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._proprio = None
        self._noms = {}
        self._noms_t = 0.0
        bot.add_view(Reactiver(self))
        if os.environ.get("VA_MACHINE_PROD") == "1":
            self.boucle.start()
        else:
            log.info("[multiappareils] pas la machine de production : surveillance non lancée")

    def cog_unload(self):
        self.boucle.cancel()

    async def proprio(self) -> int:
        if self._proprio is None:
            app = await self.bot.application_info()
            self._proprio = app.owner.id
        return self._proprio

    def noms(self):
        if time.time() - self._noms_t > 3600 or not self._noms:
            try:
                self._noms = ma.noms_comptes() or self._noms
                self._noms_t = time.time()
            except Exception:
                pass
        return self._noms

    @tasks.loop(seconds=60)
    async def boucle(self):
        try:
            msgs = await asyncio.to_thread(ma.tour)
        except Exception:
            log.exception("[multiappareils] tour en échec")
            return
        if not msgs:
            return
        noms = await asyncio.to_thread(self.noms)
        rates = await asyncio.to_thread(cnx.publier, msgs, noms)
        # Une connexion ordinaire ratee ne vaut pas un message prive.
        msgs = [m for m in msgs if m["genre"] == "coupe" or (m in rates and m["genre"] != "connexions")]
        if not msgs:
            return
        try:
            dest = await self.bot.fetch_user(await self.proprio())
        except Exception:
            log.exception("[multiappareils] propriétaire introuvable : %d message(s) perdus", len(msgs))
            return
        for m in msgs:
            try:
                await self._envoyer(dest, m, noms)
            except Exception:
                log.exception("[multiappareils] envoi en échec : %s", m.get("genre"))

    @boucle.before_loop
    async def _attendre(self):
        await self.bot.wait_until_ready()

    async def _envoyer(self, dest, m, noms):
        g = m["genre"]
        if g == "aveugle":
            await dest.send(embed=discord.Embed(
                colour=GRIS, title="👁️ Surveillance des appareils MyPuls à l'arrêt",
                description="Personne ne sera coupé tant que ça dure.\n" + m["erreur"]))
            return
        if g == "revu":
            await dest.send(embed=discord.Embed(colour=VERT, title="👁️ Surveillance des appareils MyPuls reprise"))
            return
        e = discord.Embed(description=_lignes_appareils(m["appareils"]))
        if g == "nouveau":
            e.colour = ORANGE
            e.title = "⚠️ Nouvel appareil : %s" % m["nom"]
            await dest.send(embed=e)
            return
        if g == "signale":
            e.colour = ORANGE
            e.title = "⚠️ %s connecté à %d endroits, pas coupé" % (m["nom"], len(m["appareils"]))
            e.add_field(name="Pourquoi pas coupé", value=m["raison"][:1000], inline=False)
            await dest.send(embed=e)
            return
        # coupe
        e.colour = ROUGE
        if m.get("faits"):
            e.title = "🚫 %s coupé : connecté à %d endroits" % (m["nom"], len(m["appareils"]))
            e.add_field(name="Chat retiré sur",
                        value=", ".join(str(noms.get(c, c)) for c in m["faits"])[:1000], inline=False)
        else:
            e.title = "⚠️ %s connecté à %d endroits : la coupure a échoué" % (m["nom"], len(m["appareils"]))
        if m.get("echecs"):
            e.add_field(name="MyPuls a refusé",
                        value="\n".join("%s : %s" % (noms.get(x["creator_id"], x["creator_id"]), x["erreur"])
                                        for x in m["echecs"])[:1000], inline=False)
        e.set_footer(text="coupure %s" % m["coupe_id"])
        await dest.send(embed=e, view=Reactiver(self) if m.get("faits") else None)


async def setup(bot):
    await bot.add_cog(MultiAppareils(bot))
