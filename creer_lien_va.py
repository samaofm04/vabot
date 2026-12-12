# -*- coding: utf-8 -*-
"""creer_lien_va.py — le panneau « 🔗 Créer un lien » du staff de You FR.

Propriétaire, 03/12/2026 : « il y a des VA, ils ont des @, mais je peux pas
leur créer leur lien […] un truc qui me propose de leur créer, par rapport à
la model […] ils sont automatiquement rangés au bon endroit ».

Sur ce serveur, c'est le RÔLE de model qui fait tout : il crée les liens JB
(liens_jb_fr), écrit la model dans le pseudo (pseudo_model) et range le VA
sous sa model dans 🔗・liens (salon_liens). Le panneau ne refait donc rien de
tout ça : il DONNE le rôle de la model choisie, crée le lien tout de suite
pour pouvoir le montrer, et laisse le reste suivre comme d'habitude. Un seul
chemin : un lien posé par le panneau et un lien né d'un rôle donné à la main
sont le même lien.

Le panneau vit dans la catégorie 🔒 STAFF (il prend ses droits). Il nomme les
membres encore sans rôle de model — sans les notifier — et porte un seul
menu : choisir un membre. La model se choisit ensuite, en privé.

Ce module porte la règle et se teste sans bot ; le cog (cogs/pseudomodel)
l'appelle aux mêmes moments que la répartition.
"""
from __future__ import annotations

import asyncio
import copy
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import safe_json

#: Tours de 8 s à attendre la page preess d'un lien neuf (le service du VPS
#: met une minute) avant de répondre sans elle.
ATTENTE_PAGE = 12

ETAT = Path(__file__).resolve().parent / "data" / "creer_lien_va.json"
NOM = "🔗・créer-un-lien"
CATEGORIE = "🔒 STAFF"
TITRE = "### 🔗 Créer un lien"
#: custom_id du menu du panneau : fixe, pour répondre après un redémarrage.
ID_MENU = "clv:va"
PLAFOND = 1900

_VERROUS: Dict[int, asyncio.Lock] = {}


def serveur(guild) -> bool:
    """Le panneau n'existe que là où un rôle de model crée des liens JB."""
    try:
        import liens_jb_fr as lj
        return guild is not None and bool(lj.models_du_serveur(guild))
    except Exception:                                        # noqa: BLE001
        return False


def models(guild) -> Tuple[str, ...]:
    import liens_jb_fr as lj
    return tuple(lj.models_du_serveur(guild))


def peut(membre) -> bool:
    """Qui a le droit de créer un lien : un rôle donné crée des trackings
    MyPuls, qui ne s'effacent pas. Les administrateurs seulement."""
    p = getattr(membre, "guild_permissions", None)
    return bool(getattr(p, "administrator", False))


def sans_lien(guild) -> List[Tuple[int, str]]:
    """[(id, nom)] des membres à qui il reste un lien à créer : ni bot, ni
    administrateur, ni propriétaire, et aucun rôle de model — Lia comprise
    (propriétaire, 03/12/2026 : « Lia, ça n'a rien à voir sur ce truc-là »)."""
    import pseudo_model as pm
    tous = tuple(pm.models_du_serveur(guild))
    out = []
    for m in list(getattr(guild, "members", None) or []):
        if getattr(m, "bot", False) or peut(m) or m.id == getattr(guild, "owner_id", None):
            continue
        if pm.models_du_membre(m, tous):
            continue
        nom = str(getattr(m, "name", "") or "").strip()
        if nom:
            out.append((int(m.id), nom))
    return sorted(out, key=lambda t: (t[1].casefold(), t[1]))


def texte(guild) -> str:
    """Le message du panneau : le titre, puis les membres sans rôle de model.
    Coupé en « … +N » avant 2000 signes."""
    lignes = [TITRE]
    vas = sans_lien(guild)
    for i, (uid, _nom) in enumerate(vas):
        ligne = f"<@{uid}>"
        if len("\n".join(lignes + [ligne])) > PLAFOND:
            lignes.append(f"… +{len(vas) - i}")
            break
        lignes.append(ligne)
    if len(lignes) == 1:
        lignes.append("—")
    return "\n".join(lignes)


# ──────────────────────────────────────────────────────────────── l'état ──

def _etat() -> dict:
    d = safe_json.load(ETAT, default={})
    return d if isinstance(d, dict) else {}


def _noter(gid, valeurs: dict) -> None:
    d = copy.deepcopy(_etat())
    g = d.setdefault(str(gid), {})
    if all(g.get(k) == v for k, v in valeurs.items()):
        return
    g.update(valeurs)
    ETAT.parent.mkdir(parents=True, exist_ok=True)
    if not safe_json.write(ETAT, d, indent=1):
        print("[creer-lien] etat non ecrit : salon et message relus au prochain passage",
              flush=True)


def _verrou(gid) -> asyncio.Lock:
    v = _VERROUS.get(gid)
    if v is None:
        v = _VERROUS[gid] = asyncio.Lock()
    return v


# ──────────────────────────────────────────────────────────── les menus ──

def vue_panneau():
    """Le menu du panneau : choisir un membre. Sans durée de vie et à id
    fixe : enregistré au chargement du cog, il répond après un redémarrage."""
    import discord

    class Panneau(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=None)

        @discord.ui.select(cls=discord.ui.UserSelect, custom_id=ID_MENU,
                           placeholder="Choisir un VA", min_values=1, max_values=1)
        async def choisir(self, interaction, select):
            await choix_du_va(interaction, select.values[0])

    return Panneau()


def vue_models(guild, uid: int):
    """Les boutons des models, pour ce VA. Privés et courts : pas besoin de
    survivre à un redémarrage."""
    import discord
    import repartition_va as rv

    class Models(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=600)
            for model in models(guild):
                b = discord.ui.Button(label=model.capitalize(),
                                      emoji=rv.EMOJIS.get(model, rv.EMOJI_AUTRE),
                                      style=discord.ButtonStyle.secondary)
                b.callback = self._clic(model)
                self.add_item(b)

        def _clic(self, model):
            async def clic(interaction):
                await choix_de_la_model(interaction, uid, model)
            return clic

    return Models()


async def choix_du_va(interaction, choisi) -> None:
    import discord
    guild = interaction.guild
    if not serveur(guild) or not peut(interaction.user):
        await interaction.response.send_message("Réservé aux administrateurs.", ephemeral=True)
        return
    membre = guild.get_member(int(choisi.id))
    if membre is None or getattr(membre, "bot", False):
        await interaction.response.send_message("Ce compte n'est pas un membre du serveur.",
                                                ephemeral=True)
        return
    await interaction.response.send_message(
        f"<@{membre.id}>", view=vue_models(guild, int(membre.id)), ephemeral=True,
        allowed_mentions=discord.AllowedMentions.none())


async def creer_pour(guild, membre, model: str, par: str = "") -> dict:
    """Donne le rôle de `model` au membre et crée son lien. Rend {ok,
    public_url, erreur, role_donne}. Le rôle est donné AVANT le lien : c'est
    lui qui range le VA, et un lien sans rôle ne serait montré nulle part."""
    import liens_jb_fr as lj
    import pseudo_model as pm
    if model not in models(guild):
        return {"ok": False, "erreur": f"« {model} » n'a pas de lien sur ce serveur"}
    role = pm.role_de(guild, model)
    if role is None:
        return {"ok": False, "erreur": f"le rôle {model.capitalize()} n'existe pas sur le serveur"}
    donne = False
    if role not in list(getattr(membre, "roles", None) or []):
        try:
            await membre.add_roles(role, reason=f"Créer un lien ({par or 'panneau'})")
            donne = True
        except Exception as e:                               # noqa: BLE001
            return {"ok": False,
                    "erreur": f"rôle {role.name} non donné ({type(e).__name__}: {e})"[:300]}
    try:
        r = await asyncio.to_thread(lj.creer, int(membre.id), str(membre.name), model,
                                    f"panneau Créer un lien ({par})")
    except Exception as e:                                   # noqa: BLE001
        r = {"ok": False, "erreur": f"{type(e).__name__}: {e}"}
    url = str(r.get("public_url") or "")
    if r.get("ok") and not url:
        # Lien créé sans GetMySocial (12/12/2026) : sa page preess est
        # fabriquée par le service du VPS, en une minute environ. On l'attend
        # pour pouvoir la montrer ; au-delà, elle arrivera dans 🔗・liens.
        for _ in range(ATTENTE_PAGE):
            await asyncio.sleep(8)
            url = lj.lien_public(int(membre.id), model)
            if url:
                break
        try:
            await asyncio.to_thread(lj.suivre_preess)
        except Exception as e:                               # noqa: BLE001
            print(f"[creer-lien] suivi des pages preess ({type(e).__name__}: {e})", flush=True)
    return {"ok": bool(r.get("ok")), "public_url": url,
            "erreur": str(r.get("erreur") or ""), "role_donne": donne}


async def choix_de_la_model(interaction, uid: int, model: str) -> None:
    import discord
    guild = interaction.guild
    if not serveur(guild) or not peut(interaction.user):
        await interaction.response.send_message("Réservé aux administrateurs.", ephemeral=True)
        return
    membre = guild.get_member(int(uid))
    if membre is None:
        await interaction.response.send_message("Ce membre a quitté le serveur.", ephemeral=True)
        return
    # GetMySocial et MyPuls répondent en plusieurs secondes : Discord n'en
    # laisse que trois avant de dire « l'interaction a échoué ».
    await interaction.response.defer(ephemeral=True, thinking=True)
    r = await creer_pour(guild, membre, model, par=str(getattr(interaction.user, "name", "")))
    import repartition_va as rv
    emoji = rv.EMOJIS.get(model, rv.EMOJI_AUTRE)
    if r["ok"] and not r["public_url"]:
        msg = f"{emoji} <@{uid}> : lien créé, sa page arrive dans 🔗・liens."
    elif r["ok"]:
        msg = f"{emoji} <@{uid}>\n{r['public_url']}"
    elif r.get("role_donne"):
        # le rôle est posé : le passage des 30 minutes reprendra le lien
        msg = (f"{emoji} <@{uid}> : rôle donné, lien pas encore créé — {r['erreur']}\n"
               "Il sera repris tout seul au prochain passage.")
    else:
        msg = f"❌ <@{uid}> : {r['erreur']}"
    await interaction.followup.send(msg[:1900], ephemeral=True, suppress_embeds=True,
                                    allowed_mentions=discord.AllowedMentions.none())
    try:
        import salon_liens as sl
        await sl.assurer(guild)
        await assurer(guild)
    except Exception as e:                                   # noqa: BLE001
        print(f"[creer-lien] salons non remis a jour ({type(e).__name__}: {e})", flush=True)


# ────────────────────────────────────────────────────────────── passage ──

async def _creer_salon(guild, bilan) -> Optional[object]:
    """Le salon, dans 🔒 STAFF dont il prend les droits. Sans la catégorie,
    caché à tout le monde : un panneau qui donne des rôles ne doit jamais
    naître public."""
    import discord
    import repartition_va as rv
    cat = next((c for c in (getattr(guild, "categories", None) or [])
                if rv._cle(c.name) == rv._cle(CATEGORIE)), None)
    try:
        if cat is not None:
            c = await guild.create_text_channel(NOM, category=cat,
                                                reason="Panneau Créer un lien (staff)")
        else:
            droits = {guild.default_role: discord.PermissionOverwrite(view_channel=False),
                      guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True)}
            c = await guild.create_text_channel(NOM, overwrites=droits,
                                                reason="Panneau Créer un lien (staff)")
            bilan["rates"].append(f"{CATEGORIE} introuvable : salon cree hors categorie, cache")
    except Exception as e:                                   # noqa: BLE001
        bilan["rates"].append(f"{NOM} non cree ({type(e).__name__}: {e})"[:200])
        return None
    bilan["crees"].append(c.name)
    return c


async def assurer(guild) -> dict:
    """Le salon et son panneau : créés une fois, puis le message est réécrit
    quand la liste des membres sans rôle a changé. Rend le bilan."""
    import discord
    import repartition_va as rv
    bilan = {"crees": [], "envoye": False, "maj": False, "rates": []}
    if not serveur(guild):
        return bilan
    async with _verrou(guild.id):
        g = _etat().get(str(guild.id)) or {}
        canal = rv.salon_nomme(guild, NOM, int(g.get("salon") or 0) or None)
        if canal is None:
            canal = await _creer_salon(guild, bilan)
            if canal is None:
                print(f"[creer-lien] {getattr(guild, 'name', '?')} : {bilan['rates']}", flush=True)
                return bilan
        _noter(guild.id, {"salon": canal.id})
        voulu = texte(guild)
        try:
            msg = None
            mid = int(g.get("message") or 0)
            if mid:
                try:
                    msg = await canal.fetch_message(mid)
                except discord.NotFound:
                    msg = None
            if msg is None:
                # data/ perdu : le panneau déjà posé est retrouvé par son titre
                moi = getattr(getattr(guild, "me", None), "id", None)
                poses = [m async for m in canal.history(limit=50)
                         if getattr(getattr(m, "author", None), "id", None) == moi
                         and str(getattr(m, "content", "") or "").split("\n", 1)[0] == TITRE]
                if poses:
                    msg = max(poses, key=lambda m: m.id)
                    for m in poses:
                        if m is not msg:
                            try:
                                await m.delete()
                            except Exception as e:           # noqa: BLE001
                                print(f"[creer-lien] panneau en double non retire : {e}", flush=True)
            if msg is None:
                msg = await canal.send(voulu, view=vue_panneau(),
                                       allowed_mentions=discord.AllowedMentions.none())
                bilan["envoye"] = True
            elif str(getattr(msg, "content", "") or "") != voulu:
                await msg.edit(content=voulu, view=vue_panneau(),
                               allowed_mentions=discord.AllowedMentions.none())
                bilan["maj"] = True
            _noter(guild.id, {"message": msg.id})
        except Exception as e:                               # noqa: BLE001
            bilan["rates"].append(f"panneau ({type(e).__name__}: {e})"[:200])
    if bilan["crees"] or bilan["envoye"] or bilan["rates"]:
        print(f"[creer-lien] {getattr(guild, 'name', '?')} : salon cree {bilan['crees']}, "
              f"panneau envoye {bilan['envoye']}, echecs {bilan['rates']}", flush=True)
    return bilan
