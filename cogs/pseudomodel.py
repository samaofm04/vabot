# -*- coding: utf-8 -*-
"""Les rôles de model de You FR : le pseudo (« yous1m (AMELIA) ») et le
salon 🗓️・répartition-va. Les événements.

Ce cog ne fait qu'ÉCOUTER : un rôle donné ou retiré, un pseudo changé, et il
demande à pseudo_model.py — qui porte toute la règle et se teste sans bot —
de poser le bon pseudo. Toutes les trente minutes, et au démarrage, il
repasse sur tous les membres : un changement de rôle fait pendant un
redémarrage du bot (un par déploiement) n'arrive jamais comme événement.

La répartition des VA par model (repartition_va.py, 10/11/2026) suit les
mêmes rôles : chaque rôle donné ou retiré, chaque arrivée ou départ, chaque
rôle renommé lui demande une mise à jour, et le passage des trente minutes
la revoit. Un seul cog pour les deux : ils lisent la même reconnaissance des
rôles (pseudo_model.models_du_membre).

Les cartes de model des VA (cartes_va_fr.py, 10/11/2026 : lien GMS et 📷
Ajouter mes comptes dans leur -content) suivent les mêmes rôles, de la même
façon ; leur bouton est enregistré ici (cog_load), pour répondre après un
redémarrage.

AUCUNE COMMANDE SLASH : le bot principal en a 100 sur 100.

SUR LE BOT PRINCIPAL (Ryuk) : c'est lui qui est sur You FR, en administrateur.
Aucun état sur le disque pour le pseudo : le poser deux fois ne change rien.
La répartition garde l'id de son salon et de son message
(data/repartition_va.json), pour ne jamais en poser un second.
"""
from __future__ import annotations

import asyncio
import os
import traceback

from discord.ext import commands, tasks

#: Le passage de rattrapage, en minutes.
PERIODE_MIN = 30
#: Après le démarrage : le bot finit de charger les membres de ses serveurs.
ATTENTE_DEMARRAGE_SEC = 60


class PseudoModel(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._taches: set = set()
        self._jb_en_cours: set = set()
        self._liste_pole_verrou = asyncio.Lock()
        self._liste_pole_prevue = False
        self.boucle.start()

    def cog_unload(self):
        self.boucle.cancel()

    def _lancer_liens_jb(self, guild) -> None:
        """Un rôle de model donné : les liens JB du VA, sans attendre le
        passage des trente minutes."""
        try:
            import liens_jb_fr as lj
            if not lj.models_du_serveur(guild):
                return
            t = asyncio.create_task(self._liens_jb(guild))
            self._taches.add(t)
            t.add_done_callback(self._taches.discard)
        except Exception:
            traceback.print_exc()

    async def _liens_jb(self, guild) -> None:
        """Les quatre liens GetMySocial « JB FR » de chaque VA (liens_jb_fr),
        créés dans un fil (réseau, MyPuls) ; puis la liste de répartition les
        montre. Un passage à la fois par serveur : une demande pendant un
        passage est reprise par le suivant (trente minutes au plus)."""
        try:
            import liens_jb_fr as lj
            import repartition_va as rv
            if not lj.models_du_serveur(guild) or guild.id in self._jb_en_cours:
                return
            a_faire = lj.manquants(guild)
            if a_faire:
                self._jb_en_cours.add(guild.id)
                try:
                    bilan = await asyncio.to_thread(lj.assurer, guild, a_faire)
                finally:
                    self._jb_en_cours.discard(guild.id)
                if bilan.get("crees"):
                    rv.planifier(guild)
            # Liens créés sans GetMySocial (12/12/2026) : l'adresse preess
            # publiée par le service du VPS est reprise au registre, une page
            # encore attendue est redemandée. Disque seulement, dans un fil.
            suivi = await asyncio.to_thread(lj.suivre_preess)
            # Le service met une minute à fabriquer une page : on l'attend un
            # peu, pour que 🔗・liens et la répartition la montrent à ce
            # passage et non trente minutes plus tard.
            for _ in range(12):
                if not suivi.get("attente"):
                    break
                await asyncio.sleep(10)
                suivi = await asyncio.to_thread(lj.suivre_preess)
            if suivi.get("adoptes"):
                rv.planifier(guild)
            # Le salon 🔗・liens (salon_liens) : posé quand TOUS les liens
            # existent (son envoi notifie), tenu à jour ensuite — même quand
            # il n'y avait rien à créer (un VA parti, un rôle retiré).
            import salon_liens as sl
            await sl.assurer(guild)
        except Exception:
            traceback.print_exc()

    def _lancer_pole_us(self, guild) -> None:
        """POLE IG : le rôle Lia donne son tracking et son lien n°1 POLE US
        (liens_pole_us), dans un fil (MyPuls). Un passage à la fois."""
        try:
            import liens_pole_us as lpu
            if not lpu.est_pole(guild) or getattr(self, "_pole_us_en_cours", False):
                return

            async def passe():
                self._pole_us_en_cours = True
                try:
                    await asyncio.to_thread(lpu.suivre, guild)
                except Exception:
                    traceback.print_exc()
                finally:
                    self._pole_us_en_cours = False
            t = asyncio.create_task(passe())
            self._taches.add(t)
            t.add_done_callback(self._taches.discard)
        except Exception:
            traceback.print_exc()

    def _lancer_proxy_plein(self, guild) -> None:
        """Un rôle « Proxy N » a pu bouger : plus de 4 VA sur un proxy, et le
        staff est prévenu (proxy_plein). Dans un fil : l'envoi Telegram est du
        réseau. Sur la seule machine de production, pour qu'un bot lancé sur
        le Mac n'écrive pas au staff."""
        try:
            import os
            import proxy_plein as pp
            if os.environ.get("VA_MACHINE_PROD") != "1" or not pp.serveur(guild):
                return
            t = asyncio.create_task(asyncio.to_thread(pp.passer, guild))
            self._taches.add(t)
            t.add_done_callback(self._taches.discard)
        except Exception:
            traceback.print_exc()

    def _liens_va_ig(self, guild, membre) -> None:
        """Un rôle de model changé ici (You FR) : les liens FR du VA sur Va IG
        suivent tout de suite (cogs/welcome._liens_suivent, qui lit les rôles
        des deux serveurs : models_tous_serveurs). Sans ça, un lien coupé
        parce que Va IG n'a pas le rôle attendait le passage des 30 minutes."""
        try:
            import pseudo_model as pm
            if not pm.serveur(guild):
                return
            w = self.bot.get_cog("Welcome")
            if w is None or not hasattr(w, "_liens_suivent"):
                return
            from cogs.welcome import _serveur_fr
            for g in list(getattr(self.bot, "guilds", None) or []):
                if g is guild or not _serveur_fr(g) or g.get_member(membre.id) is None:
                    continue
                t = asyncio.create_task(w._liens_suivent(g, [membre.id]))
                self._taches.add(t)
                t.add_done_callback(self._taches.discard)
        except Exception:
            traceback.print_exc()

    async def cog_load(self):
        try:
            import cartes_va_fr as cv
            self.bot.add_dynamic_items(cv.BoutonComptes)
        except Exception:
            # sans lui, les boutons 📷 des cartes ne répondraient plus : dit
            traceback.print_exc()
        try:
            # le menu du panneau « 🔗 Créer un lien » : sans cet
            # enregistrement, il ne répond plus après un redémarrage
            import creer_lien_va as clv
            self.bot.add_view(clv.vue_panneau())
        except Exception:
            traceback.print_exc()

    def _lancer_creer_lien(self, guild) -> None:
        """Le panneau du staff nomme les membres sans rôle de model : il suit
        les rôles, les arrivées et les départs. Sur la seule machine de
        production : les essais font tourner ce cog sur de faux serveurs, et
        sans cette garde ils écriraient dans le vrai data/."""
        try:
            import os
            import creer_lien_va as clv
            if os.environ.get("VA_MACHINE_PROD") != "1" or not clv.serveur(guild):
                return
            t = asyncio.create_task(clv.assurer(guild))
            self._taches.add(t)
            t.add_done_callback(self._taches.discard)
        except Exception:
            traceback.print_exc()

    # ─── POLE IG FR : 📋・liste-va-fr (noms_equipe, 27/12/2026) ─────────────

    def _lancer_liste_pole(self, guild, delai: float = 5.0) -> None:
        """Un rôle changé : la liste suit, cinq secondes après (une rafale de
        rôles donnés d'un coup ne la redessine qu'une fois)."""
        try:
            import noms_equipe as ne
            if str(getattr(guild, "id", "")) != ne.POLE_IG or self._liste_pole_prevue:
                return
            self._liste_pole_prevue = True

            async def plus_tard():
                await asyncio.sleep(delai)
                self._liste_pole_prevue = False
                await self.liste_pole(guild)
            t = asyncio.create_task(plus_tard())
            self._taches.add(t)
            t.add_done_callback(self._taches.discard)
        except Exception:
            traceback.print_exc()

    async def _salon_liste_pole(self, guild):
        """📋 LISTES / 📋・liste-va-fr, créés une fois. Retrouvés par leur id,
        sinon par leur nom : jamais un second. Lus par le propriétaire et les
        TEAM LEADER seulement ; personne n'y écrit, le bot si."""
        import discord
        import noms_equipe as ne
        d = ne.etat()["pole"]
        salon = guild.get_channel(int(d.get("salon") or 0)) or discord.utils.get(guild.text_channels, name=ne.POLE_SALON)
        if salon is None:
            chef = discord.utils.find(lambda r: r.name.strip().upper() == ne.POLE_TEAM_LEADER, guild.roles)
            droits = {guild.default_role: discord.PermissionOverwrite(view_channel=False),
                      guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True,
                                                            read_message_history=True)}
            if chef is not None:
                droits[chef] = discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=False)
            categorie = discord.utils.get(guild.categories, name=ne.POLE_CATEGORIE) or await guild.create_category(
                ne.POLE_CATEGORIE, overwrites=droits, reason="Liste des VA par model (POLE IG FR)")
            salon = await guild.create_text_channel(ne.POLE_SALON, category=categorie, overwrites=droits,
                                                    reason="Liste des VA par model (POLE IG FR)")
        if str(salon.id) != str(d.get("salon") or ""):
            ne._changer(lambda x: x["pole"].__setitem__("salon", str(salon.id)))
        return salon

    async def liste_pole(self, guild) -> None:
        """Les noms validés dans les pseudos, puis la liste. Sur la seule
        machine de production : le bot lancé sur le Mac a le même jeton."""
        try:
            import noms_equipe as ne
            import pseudo_model as pm
            from discord.http import Route
            if str(getattr(guild, "id", "")) != ne.POLE_IG or os.environ.get("VA_MACHINE_PROD") != "1":
                return
            async with self._liste_pole_verrou:
                membres = [{"uid": str(m.id), "username": m.name, "global_name": m.global_name, "bot": m.bot,
                            "roles": [r.name for r in m.roles]} for m in guild.members]
                comptes = await asyncio.to_thread(ne.comptes_pole)
                listes = ne.lignes_pole(membres, str(guild.owner_id), comptes)
                ne.noter_proposes(listes["proposes"])
                # le nom validé entre dans le pseudo ; l'ancien est gardé avant
                models = pm.models_du_serveur(guild)
                for m in guild.members:
                    if ne.nom_pole(m.id) and not m.bot:
                        changer, _voulu = pm.pseudo_voulu(m, models)
                        if changer:
                            ne.noter_avant_pole(m.id, m.nick)
                            if await pm.appliquer(m) == "pose":
                                await asyncio.sleep(0.5)
                if not ne.etat()["pole"].get("ouvert"):
                    return                      # pas de salon avant son oui sur la maquette
                salon = await self._salon_liste_pole(guild)
                couleurs = {m: (pm.role_de(guild, m).colour.value if pm.role_de(guild, m) else 0) for m in ne.POLE_MODELS}
                vieux = [x for x in ne.etat()["pole"].get("messages") or [] if isinstance(x, dict)]
                poses = []
                for n, corps in enumerate(ne.corps_pole(listes, couleurs)):
                    avant = vieux[n] if n < len(vieux) else {}
                    empreinte = repr(corps)
                    if not (avant.get("id") and avant.get("empreinte") == empreinte):
                        mid = None
                        if avant.get("id"):
                            try:
                                await self.bot.http.request(Route("PATCH", "/channels/{channel_id}/messages/{message_id}",
                                                                  channel_id=salon.id, message_id=avant["id"]), json=corps)
                                mid = avant["id"]
                            except Exception as e:      # noqa: BLE001 — effacé à la main : on le repose
                                print(f"[liste-va-fr] message {avant['id']} non modifié ({type(e).__name__}) : reposé", flush=True)
                        if mid is None:
                            r = await self.bot.http.request(Route("POST", "/channels/{channel_id}/messages",
                                                                  channel_id=salon.id), json=corps)
                            mid = str(r["id"])
                        avant = {"id": mid, "empreinte": empreinte}
                    poses.append(avant)
                    reste = poses + vieux[n + 1:]       # noté à chaque message : une panne au milieu n'en double aucun
                    ne._changer(lambda x: x["pole"].__setitem__("messages", reste))
                for trop in vieux[len(poses):]:         # la liste a raccourci : ses propres messages en trop
                    try:
                        await self.bot.http.request(Route("DELETE", "/channels/{channel_id}/messages/{message_id}",
                                                          channel_id=salon.id, message_id=trop["id"]))
                    except Exception:                   # noqa: BLE001
                        pass
                ne._changer(lambda x: x["pole"].__setitem__("messages", poses))
        except Exception:
            traceback.print_exc()

    # ─── POLE IG FR : 📊 ACTIVITÉ, un salon par model (activite_pole, 29/12/2026) ─

    async def _salon_activite(self, guild, model: str, d: dict):
        """📊 ACTIVITÉ / 📊・activité-<model>, créés une fois, retrouvés par
        leur id puis par leur nom : jamais un second. Lus par les VA de la
        model et les TEAM LEADER ; personne n'y écrit, le bot si."""
        import discord
        import activite_pole as ap
        import noms_equipe as ne
        import pseudo_model as pm
        nom = ap.PREFIXE_SALON + model
        salon = guild.get_channel(int(d["salons"].get(model) or 0)) or discord.utils.get(guild.text_channels, name=nom)
        if salon is None:
            moi = discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True,
                                              attach_files=True, read_message_history=True)
            lire = discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=False,
                                               add_reactions=False, create_public_threads=False)
            base = {guild.default_role: discord.PermissionOverwrite(view_channel=False), guild.me: moi}
            chef = discord.utils.find(lambda r: r.name.strip().upper() == ne.POLE_TEAM_LEADER, guild.roles)
            if chef is not None:
                base[chef] = lire
            categorie = discord.utils.get(guild.categories, name=ap.CATEGORIE) or await guild.create_category(
                ap.CATEGORIE, overwrites=base, reason="Posting de la quinzaine par model (POLE IG FR)")
            droits = dict(base)
            role = pm.role_de(guild, model)
            if role is not None:
                droits[role] = lire
            salon = await guild.create_text_channel(nom, category=categorie, overwrites=droits,
                                                    reason="Posting de la quinzaine par model (POLE IG FR)")
        d["salons"][model] = str(salon.id)
        return salon

    async def activite_pole(self, guild) -> None:
        """Les salons 📊・activité-<model> : l'image de la date, puis les VA et
        leurs carrés de la quinzaine, lus comme la page Posting tracking. Un
        message par salon, modifié seulement quand il change."""
        try:
            import json as _json
            import noms_equipe as ne
            if str(getattr(guild, "id", "")) != ne.POLE_IG or os.environ.get("VA_MACHINE_PROD") != "1":
                return
            if len(guild.members) < 0.9 * int(guild.member_count or 0):
                print(f"[activite] POLE IG : {len(guild.members)} membres lus sur {guild.member_count}, rien n'est posé",
                      flush=True)
                return
            import activite_pole as ap
            import pseudo_model as pm
            from discord.http import Route
            membres = [{"id": str(m.id), "pseudo": str(m.name or ""), "photo": "",
                        "nom": ne.nom_affiche_pole(m.id) or "", "roles": {pm.cle(r.name) for r in m.roles}}
                       for m in guild.members if not m.bot and m.id != guild.owner_id]

            def calcul():
                from pathlib import Path
                import jailbreak as jb
                import marche
                import suivi_posting as sp
                d = sp.fiches(sp.avec_les_roles(jb.list_all(), membres),
                              sp.stats_reduites(Path("data") / "va_insta_3_stats_cache.json"),
                              lambda i: marche.de(i) == "fr", periode="quinzaine")
                return d, ap.par_model(d, membres)
            async with self._liste_pole_verrou:
                d, groupes = await asyncio.to_thread(calcul)
                auj, jours = d["aujourdhui"], d["jours"]
                titre = ap.titre_date(auj, jours[0])
                e = ap.etat()
                for model in ne.POLE_MODELS:
                    fiches_m = groupes.get(model) or []
                    if not fiches_m and model not in e["salons"]:
                        continue                # pas de VA : pas de salon (il viendra avec le premier)
                    role = pm.role_de(guild, model)
                    couleur = role.colour.value if role else 0
                    corps = ap.corps(model, fiches_m, jours, auj, couleur)
                    empreinte = repr((titre, couleur, corps))
                    avant = e["messages"].get(model) or {}
                    if avant.get("id") and avant.get("empreinte") == empreinte:
                        continue
                    salon = await self._salon_activite(guild, model, e)
                    ap.ecrire(e)
                    png = await asyncio.to_thread(ap.image, titre, couleur)
                    form = [{"name": "payload_json", "value": _json.dumps(corps)},
                            {"name": "files[0]", "value": png, "filename": ap.IMAGE, "content_type": "image/png"}]
                    mid = None
                    if avant.get("id"):
                        try:
                            await self.bot.http.request(Route("PATCH", "/channels/{channel_id}/messages/{message_id}",
                                                              channel_id=salon.id, message_id=avant["id"]), form=form)
                            mid = avant["id"]
                        except Exception as x:          # noqa: BLE001 — effacé à la main : on le repose
                            print(f"[activite] {model} : message {avant['id']} non modifié ({type(x).__name__}) : reposé",
                                  flush=True)
                    if mid is None:
                        r = await self.bot.http.request(Route("POST", "/channels/{channel_id}/messages",
                                                              channel_id=salon.id), form=form)
                        mid = str(r["id"])
                    e["messages"][model] = {"id": mid, "empreinte": empreinte}
                    ap.ecrire(e)
                    await asyncio.sleep(1)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_interaction(self, interaction):
        """Le crayon ✏️ de 📋・liste-va-fr et sa fenêtre : noms_equipe.traiter,
        comme sur YouLab AGENCY. La réponse part telle quelle (fenêtre ou
        message éphémère) : aucune vue discord.py n'a ce custom_id."""
        try:
            import noms_equipe as ne
            from discord.http import Route
            data = getattr(interaction, "data", None) or {}
            cid = str(data.get("custom_id") or "")
            if (not cid.startswith(ne.PREFIXE) or str(interaction.guild_id or "") != ne.POLE_IG
                    or os.environ.get("VA_MACHINE_PROD") != "1"):
                return
            charge = {"type": interaction.type.value, "guild_id": ne.POLE_IG, "data": data,
                      "member": {"permissions": str(interaction.permissions.value),
                                 "user": {"id": str(interaction.user.id)}}}
            rep = ne.traiter(charge)
            if rep is None:
                return
            await self.bot.http.request(Route("POST", "/interactions/{interaction_id}/{interaction_token}/callback",
                                              interaction_id=interaction.id, interaction_token=interaction.token), json=rep)
            if cid.startswith(ne.PREFIXE + "envoi:") and str(rep.get("data", {}).get("content", "")).startswith("✅"):
                self._lancer_liste_pole(interaction.guild, delai=0.5)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        try:
            import pseudo_model as pm
            import repartition_va as rv
            guild = getattr(after, "guild", None)
            roles_changes = (list(getattr(before, "roles", []) or [])
                             != list(getattr(after, "roles", []) or []))
            if roles_changes:
                rv.planifier(guild)
                import cartes_va_fr as cv
                cv.planifier(guild)
                self._liens_va_ig(guild, after)
                self._lancer_liens_jb(guild)
                self._lancer_pole_us(guild)
                self._lancer_proxy_plein(guild)
                self._lancer_creer_lien(guild)
                self._lancer_liste_pole(guild)
            if not pm.serveur(guild):
                return
            # Seuls les rôles et le pseudo comptent : l'événement part aussi
            # pour une exclusion temporaire ou un avatar de serveur.
            if not roles_changes and getattr(before, "nick", None) == getattr(after, "nick", None):
                return
            await pm.appliquer(after)
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_member_join(self, member):
        try:
            import repartition_va as rv
            rv.planifier(getattr(member, "guild", None))
            self._lancer_creer_lien(getattr(member, "guild", None))
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        try:
            import repartition_va as rv
            rv.planifier(getattr(member, "guild", None))
            # ses cartes partent avec lui
            import cartes_va_fr as cv
            cv.planifier(getattr(member, "guild", None))
            self._lancer_creer_lien(getattr(member, "guild", None))
        except Exception:
            traceback.print_exc()

    @commands.Cog.listener()
    async def on_guild_role_update(self, before, after):
        try:
            # « Amelia » renommé « Amélia 🩷 » reste la model ; renommé
            # « Ancienne », ses VA passent dans « Sans model ».
            if getattr(before, "name", None) != getattr(after, "name", None):
                import repartition_va as rv
                rv.planifier(getattr(after, "guild", None))
            if (getattr(before, "name", None) != getattr(after, "name", None)
                    or getattr(before, "colour", None) != getattr(after, "colour", None)):
                import cartes_va_fr as cv
                cv.planifier(getattr(after, "guild", None))
        except Exception:
            traceback.print_exc()

    @tasks.loop(minutes=PERIODE_MIN)
    async def boucle(self):
        try:
            import pseudo_model as pm
            import repartition_va as rv
            for guild in list(getattr(self.bot, "guilds", []) or []):
                if pm.serveur(guild):
                    await pm.passer(guild)
                if rv.serveur(guild):
                    await rv.assurer(guild, forcer=True)
                import cartes_va_fr as cv
                # éteintes le 10/11 : le passage efface celles encore posées
                if cv.serveur(guild) or cv.cartes_posees(guild):
                    await cv.assurer(guild)
                await self._liens_jb(guild)
                self._lancer_pole_us(guild)
                # rattrapage : un rôle Proxy donné pendant un redémarrage
                self._lancer_proxy_plein(guild)
                self._lancer_creer_lien(guild)
                await self.liste_pole(guild)
                await self.activite_pole(guild)
        except Exception:
            # une exception non attrapee tue une tasks.loop sans rien dire
            traceback.print_exc()

    @boucle.before_loop
    async def _avant(self):
        try:
            await self.bot.wait_until_ready()
            await asyncio.sleep(ATTENTE_DEMARRAGE_SEC)
        except Exception:
            traceback.print_exc()


async def setup(bot):
    await bot.add_cog(PseudoModel(bot))
