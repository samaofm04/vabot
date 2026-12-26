# -*- coding: utf-8 -*-
"""tests_spoofer_trust.py — Ryuk sur TRUST X et TRUST INSTAGRAM : le Spoofer,
et rien d'autre.

Propriétaire, 26/12/2026 : Spoofer X sur TRUST X, Spoofer IG sur TRUST
INSTAGRAM, « à côté de l'autre spoofer ». Ryuk y a été invité pour ça, avec le
rôle BOSS. Or un serveur que le code ne connaît pas a TOUTES les fonctions du
bot principal : au premier ✅ posé, il aurait ouvert un second ticket au VA et
lui aurait fermé les salons du serveur un par un.

Ce que ce fichier prouve, avec les VRAIES classes de discord.py (aucun réseau,
rien d'écrit dans data/) :
  1. Un événement de ces serveurs n'arrive qu'au Spoofer ; ailleurs, tous les
     cogs le reçoivent comme avant.
  2. Les boucles des cogs ne voient pas ces serveurs, le Spoofer les trouve.
  3. Les commandes slash du bot principal y sont refusées, et le bot admin
     (Rem, qui sert le numéro de TRUST INSTAGRAM) n'est pas touché.

Lancement : python tests_spoofer_trust.py
"""
from __future__ import annotations

import asyncio
import os
import pathlib
import sys
from types import SimpleNamespace as NS

BOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(BOT))
# main.py lit .env : ces valeurs passent devant, aucun vrai jeton ne sert ici
os.environ["DISCORD_TOKEN"] = "essai"
os.environ["DISCORD_ADMIN_TOKEN"] = ""

import discord                                               # noqa: E402
from discord.ext import commands                             # noqa: E402

import guild_features as gf                                  # noqa: E402
import main                                                  # noqa: E402

OKS, FAILS = [], []

TRUST_X, TRUST_IG = 1445108485090971710, 1488331963575177247
POLE_IG, VA_IG = 1569560463887442022, 1505418484052394004


def check(nom, ok, detail=""):
    (OKS if ok else FAILS).append(nom)
    print(("  OK   " if ok else "  ECHEC ") + nom + ("" if ok else f"  [{detail}]"))


def section(t):
    print("\n=== " + t)


# ─── 1. Les événements ────────────────────────────────────────────────────
section("Un evenement de TRUST ne va qu'au Spoofer")
RECUS = []


class Autre(commands.Cog):
    """Ce que font welcome, pseudomodel, fastlien… : écouter tout le monde."""

    @commands.Cog.listener()
    async def on_member_join(self, m):
        RECUS.append(("autre", "join", m.guild.id))

    @commands.Cog.listener()
    async def on_member_update(self, a, b):
        RECUS.append(("autre", "update", b.guild.id))

    @commands.Cog.listener()
    async def on_guild_channel_update(self, a, b):
        RECUS.append(("autre", "salon", b.guild.id))

    @commands.Cog.listener()
    async def on_message(self, m):
        RECUS.append(("autre", "message", getattr(m.guild, "id", None)))

    @commands.Cog.listener()
    async def on_interaction(self, i):
        RECUS.append(("autre", "clic", i.guild_id))

    @commands.Cog.listener()
    async def on_ready(self):
        RECUS.append(("autre", "ready", None))


class SpooferUltime(commands.Cog):
    @commands.Cog.listener()
    async def on_message(self, m):
        RECUS.append(("spoofer", "message", getattr(m.guild, "id", None)))

    @commands.Cog.listener()
    async def on_ready(self):
        RECUS.append(("spoofer", "ready", None))


async def bot_essai(label):
    b = main.VABot(label, [])
    await b._async_setup_hook()
    await b.add_cog(Autre())
    await b.add_cog(SpooferUltime())
    b.process_commands = lambda m: asyncio.sleep(0)          # pas de vrai message ici
    return b


async def envoyer(bot, gid):
    RECUS.clear()
    g = NS(id=gid)
    bot.dispatch("member_join", NS(guild=g))
    bot.dispatch("member_update", NS(guild=g), NS(guild=g))
    bot.dispatch("guild_channel_update", NS(guild=g), NS(guild=g))
    bot.dispatch("message", NS(guild=g, author=NS(bot=False)))
    bot.dispatch("interaction", NS(guild_id=gid, guild=g))
    for _ in range(5):
        await asyncio.sleep(0)
    return sorted((q, e) for q, e, _g in RECUS)


async def essais_evenements():
    ryuk, rem = await bot_essai("main"), await bot_essai("admin")
    tout = [("autre", "clic"), ("autre", "join"), ("autre", "message"), ("autre", "salon"),
            ("autre", "update"), ("spoofer", "message")]
    for gid, nom in ((TRUST_X, "TRUST X"), (TRUST_IG, "TRUST INSTAGRAM")):
        vu = await envoyer(ryuk, gid)
        check(f"{nom} : arrivee, role pose, salon deplace, message, clic -> seul le Spoofer "
              "recoit le message", vu == [("spoofer", "message")], vu)
        vu = await envoyer(rem, gid)
        check(f"{nom} : le bot admin (Rem) recoit tout, comme avant", vu == tout, vu)
    for gid, nom in ((POLE_IG, "POLE IG"), (VA_IG, "Va IG")):
        vu = await envoyer(ryuk, gid)
        check(f"{nom} : rien ne change", vu == tout, vu)
    RECUS.clear()
    ryuk.dispatch("ready")
    ryuk.dispatch("message", NS(guild=None, author=NS(bot=False)))
    for _ in range(5):
        await asyncio.sleep(0)
    check("un evenement sans serveur (demarrage) va a tous", ("autre", "ready", None) in RECUS
          and ("spoofer", "ready", None) in RECUS, RECUS)

    section("Les boucles des cogs ne voient pas TRUST")
    faux = {i: NS(id=i, name=str(i)) for i in (TRUST_X, TRUST_IG, POLE_IG, VA_IG)}
    ryuk._connection._guilds = dict(faux)
    rem._connection._guilds = dict(faux)
    check("bot.guilds (toutes les boucles) : POLE IG et Va IG seulement",
          [g.id for g in ryuk.guilds] == [POLE_IG, VA_IG], [g.id for g in ryuk.guilds])
    check("get_guild : le Spoofer trouve TRUST X et TRUST INSTAGRAM par leur id",
          ryuk.get_guild(TRUST_X) is faux[TRUST_X] and ryuk.get_guild(TRUST_IG) is faux[TRUST_IG])
    check("Rem voit toujours les quatre", len(list(rem.guilds)) == 4)

    section("Les commandes slash")
    dits = []

    async def dire(texte, **kw):
        dits.append((texte, kw.get("ephemeral")))

    async def permis(bot, gid, genre):
        return await bot.tree.interaction_check(
            NS(guild_id=gid, type=genre, response=NS(send_message=dire)))
    CMD, AUTO = discord.InteractionType.application_command, discord.InteractionType.autocomplete
    check("TRUST X : une commande de Ryuk est refusee, en prive",
          await permis(ryuk, TRUST_X, CMD) is False and len(dits) == 1 and dits[0][1] is True, dits)
    check("TRUST X : la saisie automatique est refusee sans message",
          await permis(ryuk, TRUST_X, AUTO) is False and len(dits) == 1, dits)
    check("POLE IG et messages prives : acceptees", await permis(ryuk, POLE_IG, CMD) is True
          and await permis(ryuk, None, CMD) is True)
    check("les commandes de Rem sur TRUST INSTAGRAM : acceptees, comme avant",
          await permis(rem, TRUST_IG, CMD) is True)


asyncio.run(essais_evenements())

section("La liste")
check("guild_features : id en nombre, en texte ou objet serveur",
      gf.spoofer_seul(TRUST_X) and gf.spoofer_seul(str(TRUST_IG)) and gf.spoofer_seul(NS(id=TRUST_X))
      and not gf.spoofer_seul(POLE_IG) and not gf.spoofer_seul(None))
check("les fonctions de ces serveurs ne changent pas (les tickets lisent get_features)",
      gf.get_features(TRUST_IG) == {"contenu"} and "contenu" in gf.get_features(TRUST_X))

print("=" * 70)
print(f"RESULTAT : {len(OKS)} OK / {len(FAILS)} ECHEC(S)")
print("=" * 70)
for x in FAILS:
    print("  - " + x)
sys.exit(1 if FAILS else 0)
