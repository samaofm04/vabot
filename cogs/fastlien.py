# -*- coding: utf-8 -*-
"""Salon « id-fast-lien » : un lien Instagram posé devient la vidéo + le lien.

Toute la règle (quels liens, d'où vient le fichier, ce que ça coûte, le
registre) est dans fast_lien.py, qui se teste sans bot. Ce cog écoute le
salon et envoie.

REMPLACER, PAS RÉPONDRE
    Propriétaire, 18/12/2026 : « je drop le lien et après il est supprimé et
    remplacé par la vidéo avec le lien, le bon lien comme il faut. » Un
    message fait UNIQUEMENT de liens de publication est donc remplacé : le bot
    poste la vidéo, le lien propre et qui l'a posé, puis supprime l'original.
    L'original n'est supprimé qu'APRÈS, et seulement si chaque lien a eu sa
    vidéo : un téléchargement raté ne doit jamais faire perdre le lien.
    Un message qui porte aussi une phrase ou un lien de profil reste en
    place, et la vidéo lui est accrochée en réponse.

AUCUNE COMMANDE SLASH : le bot principal en a 100 sur 100.

SUR LE BOT PRINCIPAL (Ryuk) : c'est lui qui est sur POLE IG.

LE TEXTE DU MESSAGE SE LIT PAR REST, PAS PAR LA PASSERELLE
    main.make_intents ne demande pas message_content : à l'arrivée d'un
    message, `message.content` est VIDE. L'activer dans le code toucherait
    aussi le bot admin, dont l'application n'a peut-être pas l'option, et un
    bot qui la demande sans l'avoir ne se connecte plus du tout. L'événement
    ne sert donc que de signal ; le texte est relu par fetch_message, que
    Discord rend complet.

DEUX ENTRÉES, UN SEUL VERROU
    on_message (tout de suite) et une boucle de rattrapage (les messages
    arrivés pendant un redémarrage : chaque push redémarre le bot). Les deux
    passent par le même verrou et le même registre : un lien n'est posté
    qu'une fois. Si le registre a été perdu (coupure entre l'envoi et
    l'écriture), le rattrapage reconnaît ce que le bot a DÉJÀ posté après le
    message — une réponse accrochée, ou le même lien propre — et ne le
    reposte pas.

SEULEMENT SUR LA MACHINE DE PRODUCTION, comme cogs/bangersmiroir : armé aussi
sur le Mac, chaque lien aurait reçu deux réponses.
"""
from __future__ import annotations

import asyncio
import os
import traceback
from pathlib import Path

import discord
from discord.ext import commands, tasks

import fast_lien as fl

#: Le rattrapage, en minutes.
PERIODE_MIN = 10
#: Après le démarrage : le bot principal finit de charger ses serveurs.
ATTENTE_DEMARRAGE_SEC = 90
#: Messages relus à chaque rattrapage.
HISTORIQUE = 100


def _machine_prod() -> bool:
    try:
        from web_upload import _machine_proprietaire
    except Exception:
        # site absent : la regle reste la meme, dite ici
        return os.environ.get("VA_MACHINE_PROD") == "1"
    return _machine_proprietaire("fast-lien")


def salon_suivi(canal) -> bool:
    nom = getattr(canal, "name", "") or ""
    try:
        from cogs.welcome import nom_sans_decor
        nom = nom_sans_decor(nom)
    except Exception:
        nom = nom.strip().lower()
    return nom in fl.SALONS


def _plafond(canal) -> int:
    """Ce que le serveur accepte par fichier, marge d'envoi déduite."""
    from cogs.telechargement import _limite, _MARGE_ENVOI
    return max(1, _limite(canal) - _MARGE_ENVOI)


def _mo(octets: int) -> str:
    return f"{octets / 1048576:.0f} Mo"


class FastLien(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._verrou = asyncio.Lock()
        self._arme = _machine_prod()
        #: dit une seule fois par jour, pas à chaque passage
        self._reserve_dite = ""
        if self._arme:
            self.boucle.start()

    def cog_unload(self):
        self.boucle.cancel()

    # ─────────────────────────────────────────────────────── entrées ──

    @commands.Cog.listener()
    async def on_message(self, message):
        try:
            if (not self._arme or message.guild is None or message.author.bot
                    or not salon_suivi(message.channel)):
                return
            await self.traiter(message.channel, message.id)
        except Exception:
            traceback.print_exc()

    @tasks.loop(minutes=PERIODE_MIN)
    async def boucle(self):
        try:
            for guild in list(getattr(self.bot, "guilds", []) or []):
                for canal in list(getattr(guild, "text_channels", []) or []):
                    if salon_suivi(canal):
                        await self.rattraper(canal)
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

    async def rattraper(self, canal) -> int:
        """Reprend les messages du salon restés sans vidéo ; rend le nombre."""
        try:
            # Les PLUS RÉCENTS d'abord, puis remis dans l'ordre : avec
            # oldest_first=True, Discord rend les cent PREMIERS messages
            # d'après la borne, et une fois le salon plus long que ça le
            # rattrapage n'aurait plus jamais vu les derniers liens posés.
            msgs = [m async for m in canal.history(limit=HISTORIQUE, after=fl.DEPUIS,
                                                   oldest_first=False)]
            msgs.reverse()
        except discord.HTTPException as e:
            print(f"[fast-lien] relecture de #{canal.name} impossible "
                  f"(HTTP {getattr(e, 'status', '?')})", flush=True)
            return 0
        moi = getattr(getattr(self.bot, "user", None), "id", 0)
        # Ce que le bot a DÉJÀ posté : filet si le registre a été perdu ou
        # n'a pas pu s'écrire après un envoi.
        repondus = {m.reference.message_id for m in msgs
                    if m.author.id == moi and m.reference is not None}
        postes = [(m.id, l["code"]) for m in msgs if m.author.id == moi
                  for l in fl.liens(m.content or "") if l["code"]]
        n = 0
        for m in msgs:
            if m.author.bot:
                continue
            if m.id in repondus and not fl.fiche(m.id):
                fl.noter(m.id, fait=True, retrouve=True)
                continue
            deja = {code for (bid, code) in postes if bid > m.id}
            if await self.traiter(canal, m.id, m, deja):
                n += 1
        return n

    # ───────────────────────────────────────────────────── un message ──

    async def traiter(self, canal, mid: int, message=None, deja=frozenset()) -> bool:
        """Traite les liens d'un message. Vrai si quelque chose a été envoyé.

        `deja` : les shortcodes que le bot a postés APRÈS ce message.
        """
        async with self._verrou:
            e = fl.fiche(mid)
            if e.get("fait"):
                return False
            if message is None:
                try:
                    message = await canal.fetch_message(mid)
                except discord.NotFound:
                    return False
                except discord.HTTPException as ex:
                    # le rattrapage le reprendra
                    print(f"[fast-lien] message {mid} illisible "
                          f"(HTTP {getattr(ex, 'status', '?')})", flush=True)
                    return False
            return await self._repondre(canal, message, e, deja)

    async def _repondre(self, canal, message, e: dict, deja=frozenset()) -> bool:
        texte = message.content or ""
        utiles = [l for l in fl.liens(texte) if l["genre"] in ("media", "share")]
        if not utiles:
            return False
        remplacer = fl.pur(texte)
        faits = dict(e.get("liens") or {})
        essais = int(e.get("essais") or 0)
        en_trop = max(0, len(utiles) - fl.MAX_LIENS)
        envoye, a_retenter, attente = False, False, False
        for l in utiles[:fl.MAX_LIENS]:
            if l["url"] in faits:
                continue
            issue = await self._un_lien(canal, message, l, remplacer, deja,
                                        dernier_essai=essais + 1 >= fl.MAX_ESSAIS)
            if issue == "reserve":
                attente = True
                break
            if issue == "retenter" and essais + 1 >= fl.MAX_ESSAIS + 3:
                # Discord refuse l'envoi passage après passage : on arrête de
                # frapper, l'original reste et le journal garde la raison
                print(f"[fast-lien] {l['url']} : abandonné après "
                      f"{essais + 1} essais", flush=True)
                issue = "abandon"
            if issue == "retenter":
                a_retenter = True
                continue
            faits[l["url"]] = issue
            envoye = envoye or issue != "ignore"
        if en_trop and "en_trop" not in faits:
            # jamais écarté en silence : le dire dans le salon, une fois
            if await self._envoyer(canal, message,
                                   f"⚠️ {en_trop} lien(s) de plus dans ce message : "
                                   f"je n'en prends que {fl.MAX_LIENS} par message.",
                                   repondre=True):
                faits["en_trop"] = en_trop
        fait = not attente and not a_retenter
        champs = dict(fait=fait, liens=faits,
                      essais=essais + (1 if a_retenter else 0),
                      auteur=str(getattr(message.author, "name", "")),
                      salon=getattr(canal, "id", 0))
        # Le registre AVANT la suppression : une coupure entre les deux laisse
        # l'original en double de la vidéo, jamais un lien perdu.
        fl.noter(message.id, **champs)
        if (fait and remplacer
                and all(faits.get(l["url"]) == "ok" for l in utiles)):
            fl.noter(message.id, original=await self._supprimer(message))
        return envoye

    async def _supprimer(self, message) -> str:
        """Retire le message d'origine, remplacé par celui du bot."""
        try:
            await message.delete()
            return "supprime"
        except discord.NotFound:
            return "supprime"
        except Exception as ex:                               # noqa: BLE001
            # la vidéo est postée : l'original reste en double, et on le dit
            print(f"[fast-lien] message {message.id} non supprimé : "
                  f"{type(ex).__name__} {getattr(ex, 'status', '')}", flush=True)
            return "garde"

    async def _un_lien(self, canal, message, l: dict, remplacer: bool,
                       deja, dernier_essai: bool) -> str:
        """L'issue pour UN lien : "ok", "ignore", "introuvable", "trop_lourd",
        "retenter" (panne, on reviendra) ou "reserve" (plus de requêtes)."""
        import hiker_medias as hm
        url, code, propre = l["url"], l["code"], l["propre"]
        if not code:
            code, propre, err = await asyncio.to_thread(fl.resoudre_share, url)
            if err:
                print(f"[fast-lien] {url} : {err}", flush=True)
                if not dernier_essai:
                    return "retenter"
                await self._envoyer(canal, message,
                                    f"⚠️ Lien illisible ({err})\n<{url}>",
                                    repondre=True)
                return "introuvable"
            if not code:
                # un profil partagé : pas de vidéo à joindre
                print(f"[fast-lien] {url} : ne mène pas à une publication", flush=True)
                return "ignore"
        if code in deja:
            print(f"[fast-lien] {code} : déjà posté, registre rattrapé", flush=True)
            return "ok"
        cpt = hm.Compteur()
        try:
            chemins, err = await asyncio.to_thread(fl.fichiers, code, cpt)
        except (hm.ReserveEpuisee, hm.SoldeEpuise) as ex:
            jour = fl.budget()["jour"]
            if self._reserve_dite != jour:
                self._reserve_dite = jour
                print(f"[fast-lien] en attente : {ex}", flush=True)
                await self._envoyer(canal, message,
                                    f"⏳ Vidéo en attente : {str(ex)[:300]}",
                                    repondre=True)
            return "reserve"
        except Exception as ex:                               # noqa: BLE001
            chemins, err = [], f"{type(ex).__name__}: {str(ex)[:120]}"
        if not chemins:
            print(f"[fast-lien] {code} : {err}", flush=True)
            if not dernier_essai:
                return "retenter"
            await self._envoyer(canal, message,
                                "⚠️ Vidéo introuvable (publication supprimée ou "
                                f"compte privé)\n<{propre}>", repondre=True)
            return "introuvable"
        print(f"[fast-lien] {code} : {len(chemins)} fichier(s), "
              f"{cpt.requetes} requête(s) HikerAPI", flush=True)
        return await self._livrer(canal, message, propre, chemins, remplacer)

    async def _livrer(self, canal, message, propre: str, chemins,
                      remplacer: bool) -> str:
        """La vidéo et son lien propre : un message à part si l'original va
        être remplacé (avec qui l'a posé, sinon on ne le saurait plus), une
        réponse accrochée sinon."""
        from cogs.telechargement import repartir, _limite
        plafond = _plafond(canal)
        prets, temporaires, lourds = [], [], []
        for p in chemins:
            p = Path(p)
            taille = p.stat().st_size
            if taille <= plafond:
                prets.append(p)
                continue
            leger = None
            if p.suffix.lower() == ".mp4":
                leger = await asyncio.to_thread(fl.alleger, p, plafond)
            if leger is None:
                lourds.append(taille)
            else:
                prets.append(leger)
                temporaires.append(leger)
        try:
            lots, _ = repartir(prets, _limite(canal))
            # entre chevrons : sans ça Discord ajoute son aperçu Instagram
            # (une image fixe) sous la vidéo
            tete = f"<{propre}>"
            if remplacer:
                tete += f" · <@{message.author.id}>"
            if lourds:
                tete += ("\n⚠️ Trop lourd pour Discord, même allégé : "
                         + ", ".join(_mo(t) for t in lourds))
            if not lots:
                await self._envoyer(canal, message, tete, repondre=True)
                return "trop_lourd"
            ok = True
            for i, lot in enumerate(lots):
                ok = await self._envoyer(canal, message, tete if i == 0 else "",
                                         lot, repondre=not remplacer) and ok
            # Un envoi refusé par Discord est repris au passage suivant
            # (coupure, permission retirée) : le journal l'a dit.
            if not ok:
                return "retenter"
            return "trop_lourd" if lourds else "ok"
        finally:
            for t in temporaires:
                try:
                    t.unlink()
                except OSError:
                    pass

    async def _envoyer(self, canal, message, contenu: str = "", chemins=(),
                       repondre: bool = False) -> bool:
        """Un message du bot, qui ne lève jamais et ne notifie personne.

        repondre : accroché au message d'origine ; s'il a été supprimé
        entre-temps la réponse part quand même (fail_if_not_exists=False).
        """
        fichiers = []
        try:
            fichiers = [discord.File(str(p), filename=Path(p).name) for p in chemins]
            kw = {"files": fichiers} if fichiers else {}
            if contenu:
                kw["content"] = contenu[:2000]
            if repondre:
                kw["reference"] = message.to_reference(fail_if_not_exists=False)
                kw["mention_author"] = False
            await canal.send(allowed_mentions=discord.AllowedMentions.none(), **kw)
            return True
        except Exception as ex:                               # noqa: BLE001
            print(f"[fast-lien] envoi refusé dans #{getattr(canal, 'name', '?')} : "
                  f"{type(ex).__name__} {getattr(ex, 'status', '')}", flush=True)
            return False
        finally:
            for f in fichiers:
                try:
                    f.close()
                except Exception:
                    pass


async def setup(bot):
    await bot.add_cog(FastLien(bot))
