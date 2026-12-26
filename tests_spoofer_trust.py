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
  4. Les deux nouveaux salons livrent dans le TICKET du cliqueur, et rien d'un
     VA ne passe par le salon commun ; POLE IG ne change pas.

Lancement : python tests_spoofer_trust.py
"""
from __future__ import annotations

import asyncio
import os
import pathlib
import sys
import tempfile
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
import outils_communs as oc                                  # noqa: E402
import outils_tickets as ot                                  # noqa: E402
from cogs import spoofer_ultime as su                        # noqa: E402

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


# ─── 2. Spoofer IG et Spoofer X sur TRUST ─────────────────────────────────
VA, SANS, TICKET, CONTENT = 7001, 7002, 9001, 9002
DOSSIER = pathlib.Path(tempfile.mkdtemp(prefix="spoofer_trust_")) / "demandes"
su.DEMANDES = DOSSIER                                        # jamais le vrai data/
ot._tickets = lambda gid: {str(TICKET): str(VA)} if int(gid) in (TRUST_X, TRUST_IG) else {}


class Message(NS):
    async def delete(self):
        self.salon.messages.remove(self)

    async def reply(self, texte, **kw):
        return await self.salon.send(texte, **kw)


class Salon:
    def __init__(self, cid, nom, guilde):
        self.id, self.name, self.guild, self.messages = cid, nom, guilde, []

    async def send(self, texte="", **kw):
        m = Message(id=10_000 + len(self.messages), content=texte, salon=self, author=NS(id=1, bot=True),
                    components=[NS(children=v.children) for v in [kw.get("view")] if v], kw=kw)
        self.messages.append(m)
        return m

    async def history(self, limit=30):
        for m in reversed(self.messages[-limit:]):
            yield m


class Guilde:
    def __init__(self, gid, *noms):
        self.id = gid
        self.text_channels = [Salon(100 + k, n, self) for k, n in enumerate(noms)]

    def get_channel(self, cid):
        return next((c for c in self.text_channels if c.id == cid), None)

    def salon(self, fin):
        return next(c for c in self.text_channels if c.name.endswith(fin))


class Reponse:
    def __init__(self, dits):
        self.dits = dits

    async def send_message(self, texte=None, view=None, ephemeral=False):
        self.dits.append(("panneau" if view is not None else texte, ephemeral))

    async def defer(self):
        pass


def clic(salon, uid):
    dits = []

    async def suite(texte, ephemeral=False):
        dits.append((texte, ephemeral))

    async def fin(view=None):
        dits.append(("fin", view.children[0].content))
    return NS(guild=salon.guild, guild_id=salon.guild.id, channel=salon, user=NS(id=uid), dits=dits,
              response=Reponse(dits), followup=NS(send=suite), edit_original_response=fin,
              filesize_limit=10 * 1024 * 1024)


class Piece(NS):
    async def to_file(self):
        return "FICHIER"


def piece(nom, poids=1000):
    return Piece(filename=nom, size=poids, url="https://cdn.discordapp.com/ephemeral-attachments/1/2/" + nom)


async def essais_salons():
    section("Quel salon porte quel menu")
    pole = Guilde(POLE_IG, "📤・spoofer", "🚀・spoofer-ig", "🚀・spoofer-x")
    ig = Guilde(TRUST_IG, "📋・menu", "📤・spoofer", "🚀・spoofer-ig")
    x = Guilde(TRUST_X, "📤・spoofer", "🚀・spoofer-x")
    ailleurs = Guilde(VA_IG, "🚀・spoofer-ig")
    for g in (ig, x):
        g.text_channels.append(Salon(TICKET, "va-201", g))
    pole.text_channels.append(Salon(CONTENT, "va-content", pole))
    vus = {(g.id, c.name): su.reseau_du_salon(c) for g in (pole, ig, x, ailleurs) for c in g.text_channels}
    check("spoofer-ig et spoofer-x sont reconnus sur les trois serveurs, l'ancien 📤・spoofer jamais",
          {k: v for k, v in vus.items() if v} == {
              (POLE_IG, "🚀・spoofer-ig"): "ig", (POLE_IG, "🚀・spoofer-x"): "x",
              (TRUST_IG, "🚀・spoofer-ig"): "ig", (TRUST_X, "🚀・spoofer-x"): "x"}, vus)
    check("les outils des tickets ne prennent pas ces salons pour l'ancien spoofer",
          ot._cle_salon("🚀・spoofer-ig") != ot._cle_salon("📤・spoofer")
          and ot._cle_salon("🚀・spoofer-x") != ot._cle_salon("📤・spoofer"))

    section("Le bouton")
    tous = {g.id: g for g in (pole, ig, x, ailleurs)}
    cog = su.SpooferUltime(NS(get_guild=tous.get, user=NS(id=1)))
    await cog.on_ready()
    await cog.on_ready()
    poses = {(g.id, c.name): [m.components[0].children[0].custom_id for m in c.messages]
             for g in tous.values() for c in g.text_channels if c.messages}
    check("pose une seule fois par salon, meme apres un second demarrage", poses == {
        (POLE_IG, "🚀・spoofer-ig"): ["ult:go"], (POLE_IG, "🚀・spoofer-x"): ["ult:x"],
        (TRUST_IG, "🚀・spoofer-ig"): ["ult:go"], (TRUST_X, "🚀・spoofer-x"): ["ult:x"]}, poses)

    section("Le clic")
    su.mac_present = lambda: True
    demandes_perso = []

    async def perso(guilde, membre):
        demandes_perso.append((guilde.id, membre.id))
        return pole.get_channel(CONTENT)
    oc.perso_ou_creer = perso
    for g, reseau, nom in ((ig, "ig", "TRUST INSTAGRAM"), (x, "x", "TRUST X")):
        s = g.salon("spoofer-" + reseau)
        i = clic(s, VA)
        await su.BoutonUltime(reseau).ouvrir(i)
        check(f"{nom} : un VA avec ticket ouvre le panneau, pour lui seul", i.dits == [("panneau", True)], i.dits)
        i = clic(s, SANS)
        await su.BoutonUltime(reseau).ouvrir(i)
        check(f"{nom} : sans ticket, le meme refus que l'autre spoofer, avant de choisir un fichier",
              i.dits == [(ot.TEXTE_SANS_TICKET, True)], i.dits)
    i = clic(pole.salon("spoofer-ig"), SANS)
    await su.BoutonUltime("ig").ouvrir(i)
    check("POLE IG : le panneau s'ouvre pour tous, comme avant", i.dits == [("panneau", True)], i.dits)
    check("aucun salon -content demande sur TRUST", demandes_perso == [], demandes_perso)

    section("La demande")

    async def lancer(g, reseau, uid, fichier):
        p = su.PanneauUltime(reseau)
        p.piece = fichier
        i = clic(g.salon("spoofer-" + reseau), uid)
        await p.lancer(i)
        return i.dits
    for g, reseau, nom, fichier in ((ig, "ig", "TRUST INSTAGRAM", piece("reel.mp4")),
                                    (x, "x", "TRUST X", piece("photo.jpg"))):
        commun, ticket = g.salon("spoofer-" + reseau), g.get_channel(TICKET)
        avant = len(commun.messages)
        dits = await lancer(g, reseau, VA, fichier)
        m = ticket.messages[-1]
        check(f"{nom} : postee dans le ticket avec le fichier, rien dans le salon commun",
              m.content.startswith(su.MARQUE) and m.content.endswith(f"→ <#{TICKET}>")
              and m.kw.get("file") == "FICHIER" and len(commun.messages) == avant, m.content)
        check(f"{nom} : notee pour le Mac, « salon-message »",
              (DOSSIER / f"{TICKET}-{m.id}").exists(), list(DOSSIER.iterdir()))
        check(f"{nom} : le VA lit ou ca arrive", dits == [("fin", f"C'est parti : ça arrive dans <#{TICKET}>.")], dits)
    n = len(ig.get_channel(TICKET).messages)
    await lancer(ig, "ig", VA, piece("lourd.mov", 50 * 1024 * 1024))
    m = ig.get_channel(TICKET).messages[-1]
    check("trop lourd pour etre rejoint : le lien part dans le ticket, pas dans le salon commun",
          len(ig.get_channel(TICKET).messages) == n + 1 and "ephemeral-attachments" in m.content
          and len(ig.salon("spoofer-ig").messages) == 1, m.content)
    dits = await lancer(ig, "ig", SANS, piece("reel.mp4"))
    check("ticket ferme entre-temps : refus, rien de poste", dits == [(ot.TEXTE_SANS_TICKET, True)]
          and len(ig.get_channel(TICKET).messages) == n + 1, dits)
    notees = sorted(DOSSIER.iterdir())
    su.DEMANDES = pathlib.Path(__file__)                     # un fichier : le dossier ne peut pas naitre
    dits = await lancer(ig, "ig", VA, piece("reel.mp4"))
    su.DEMANDES = DOSSIER
    check("demande impossible a noter : retiree du ticket, et le VA l'apprend",
          dits == [("Demande non envoyée, réessaie.", True)]
          and len(ig.get_channel(TICKET).messages) == n + 1, dits)
    n = len(pole.salon("spoofer-ig").messages)
    await lancer(pole, "ig", SANS, piece("reel.mp4"))
    m = pole.salon("spoofer-ig").messages[-1]
    check("POLE IG : la demande reste dans le salon, vers le -content, sans rien noter",
          len(pole.salon("spoofer-ig").messages) == n + 1 and m.content.endswith(f"→ <#{CONTENT}>")
          and demandes_perso == [(POLE_IG, SANS)] and sorted(DOSSIER.iterdir()) == notees, m.content)

    section("Un fichier depose a la main")
    for g, reseau in ((ig, "ig"), (x, "x"), (pole, "ig")):
        s = g.salon("spoofer-" + reseau)
        n = len(s.messages)
        await cog.on_message(Message(channel=s, guild=g, author=NS(id=VA, bot=False), content="5 hard",
                                     attachments=[piece("reel.mp4")], salon=s))
        fait = len(s.messages) - n
        check(f"{'POLE IG : la meme demande, comme avant' if g is pole else str(g.id) + ' : ignore, comme sur 📤・spoofer'}",
              fait == (1 if g is pole else 0), fait)


asyncio.run(essais_salons())

print("=" * 70)
print(f"RESULTAT : {len(OKS)} OK / {len(FAILS)} ECHEC(S)")
print("=" * 70)
for x in FAILS:
    print("  - " + x)
sys.exit(1 if FAILS else 0)
