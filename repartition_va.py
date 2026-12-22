# -*- coding: utf-8 -*-
"""La répartition des VA par model : un salon, une colonne par model.

POURQUOI (propriétaire, 10/11/2026, devant You FR)
    « Je peux avoir un emploi du temps avec les VA par model stp, répartition
    VA, crée le channel et tu drop un [message] qui dépend des rôles sur le
    serveur », puis « fais un salon et y a les différentes [models], genre une
    colonne Amelia, une colonne Emma etc. ». Maquette validée le même jour :
    🗓️・répartition-va dans 📣 ANNONCES ET SUIVI, six colonnes et une case
    « Sans model ».

CE QUE LE SALON MONTRE
    Un seul message du bot, un embed : une colonne par model (champs
    « inline », trois par rangée), dans l'ordre des models du serveur, et
    sous chacune les VA qui portent son rôle, par nom d'utilisateur Discord
    — celui de leur salon perso « <pseudo>-content ». Un VA à deux models est
    dans les deux colonnes. Dessous, « Sans model » : les membres sans aucun
    rôle de model, ni bot ni propriétaire du serveur. Aucun texte d'aide (le
    propriétaire retire toutes les notices), aucun montant.

SOUS LE TABLEAU : UNE CARTE PAR MODEL, LES DEUX LIENS DE CHACUN
    Propriétaire, même jour : « je voulais genre la liste [où] tout le monde
    voit [les] comptes des autres, les liens des autres », puis « je veux
    pas les comptes … je veux le lien où ils [mettent] des comptes », et :
    « une liste avec genre écrit Prisca, son lien youlab et après son lien
    gms, après les autres, par catégorie ». Un embed par model, dans l'ordre
    des models, à la couleur de son rôle ; pour chaque VA qui porte le rôle :
    son nom, 📷 sa page de comptes youl4b.com/mes-comptes/<jeton> pour cette
    model (comptes_tickets.page_du_va, la page de TRUST INSTAGRAM, préparée
    au besoin sur la fiche qui porte son pseudo Discord), puis 🔗 son lien
    GetMySocial (cartes_va_fr.lien_gms : le registre des liens FR, montré
    s'il est en service) ou « pas encore de lien ».

    LES PAGES SONT LISIBLES DE TOUS, en connaissance de cause : chacune
    permet d'ajouter, de modifier et de retirer les comptes de son VA (jamais
    d'afficher un mot de passe). Le propriétaire a choisi la liste publique
    plutôt qu'un bouton qui ne donne à chacun que la sienne.

    Les cartes privées des -content (cartes_va_fr) sont retirées : tout est
    ici. Un lien créé arrive au passage des trente minutes.

    AMELIA, EMMA, LOLA, ALICIA : LE LIEN JB, MAIS PAR RÔLE (23/11/2026)
    Pour les models de guild_features.LIENS_JB, le lien montré est celui de
    l'équipe VA JB FR (liens_jb_fr). Du 10 au 23/11 ces cartes listaient
    TOUS les VA ; depuis : « uniquement quand y a le rôle … là ils se
    perdent ». Chaque carte ne liste que les porteurs du rôle.

LES RÔLES : CEUX DU PSEUDO, PAS UNE SECONDE LISTE
    Un membre est sous une model quand pseudo_model dit qu'il en porte le
    rôle (models_du_serveur, models_du_membre). Une seconde reconnaissance
    aurait fini par diverger : un VA « (AMELIA) » dans son pseudo absent de
    la colonne Amelia (CLAUDE.md, « deux mappings valent deux comportements »).

QUAND LE MESSAGE CHANGE
    cogs/pseudomodel appelle planifier() à chaque rôle donné ou retiré, à
    chaque arrivée ou départ, à chaque rôle renommé : quelques secondes plus
    tard (un rôle donné par trois clics fait un seul envoi), le message est
    réécrit s'il a changé. Toutes les trente minutes, et au démarrage, il
    repasse (assurer) : un rôle donné pendant un redémarrage n'arrive jamais
    comme événement. Le message est retrouvé par son id gardé dans
    data/repartition_va.json, sinon dans le salon : jamais un second.

LE SALON
    Retrouvé par son id gardé, sinon par son nom (sans décor ni accent,
    outils_communs._cle) partout sur le serveur : renommé ou déplacé à la
    main, il reste le sien. Absent : créé dans 📣 ANNONCES ET SUIVI, dont il
    prend les droits (tout le monde lit, personne n'écrit) ; sans cette
    catégorie, en lecture seule à son propre compte (outils_communs.droits_outil).
"""
from __future__ import annotations

import asyncio
import copy
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import safe_json

ETAT = Path(__file__).resolve().parent / "data" / "repartition_va.json"

CATEGORIE = "📣 ANNONCES ET SUIVI"
NOM = "🗓️・répartition-va"
TITRE = "🗓️ Répartition VA"

#: ANCIENS cœurs des titres. Plus affichés depuis le 22/12/2026 (propriétaire :
#: « tu peux retirer le cœur et tout, c'est des conneries, les cœurs ») : ils ne
#: servent qu'à reconnaître un message posé avant (sans_coeur), pour le
#: réécrire au lieu d'en poser un second.
EMOJIS = {"amelia": "🩷", "emma": "💜", "sarah": "💙",
          "julia": "🩵", "lola": "🧡", "alicia": "💛", "lia": "❤️"}
EMOJI_AUTRE = "▫️"
SANS_MODEL = "⚪ SANS MODEL"


def sans_coeur(texte: str) -> str:
    """Un titre de model sans l'ancien cœur : « 💛 ALICIA · 2 » → « ALICIA · 2 »."""
    for e in (*EMOJIS.values(), EMOJI_AUTRE):
        texte = texte.replace(f"{e} ", "", 1)
    return texte

VIDE = "—"
PAS_DE_LIEN = "pas encore de lien"
PAGE_INDISPONIBLE = "page pas encore prête"
#: Description d'un embed : 4096 signes. Le reste sert à « … +N ».
PLAFOND_DETAIL = 3900

#: Discord : 1024 signes par champ, 6000 par embed. 7 champs × 800 tiennent.
PLAFOND_CHAMP = 800
#: Un rôle donné en trois clics : un seul envoi.
DELAI_SEC = 5.0

_PLANIFIES: Dict[int, "asyncio.Task"] = {}
_ENCORE: set = set()
_VERROUS: Dict[int, asyncio.Lock] = {}
#: gid -> (id du message, empreinte posée) : rien à relire si rien n'a changé.
_POSE: Dict[int, Tuple[int, tuple]] = {}
#: (gid, model) -> (id du message, empreinte posée), pour le détail par model.
_POSE_M: Dict[Tuple[int, str], Tuple[int, tuple]] = {}
_DITS: set = set()


def _dire_une_fois(cle: str, texte: str) -> None:
    if cle not in _DITS:
        _DITS.add(cle)
        print(texte, flush=True)


# ─────────────────────────────────────────────────────────── la règle ──

def serveur(guild) -> bool:
    """Ce serveur a-t-il le salon de répartition ? (guild_features.REPARTITION_VA)"""
    try:
        import guild_features as gf
        return bool(gf.repartition_va(guild))
    except Exception:                                        # noqa: BLE001
        return False


def _nom(membre) -> str:
    return str(getattr(membre, "name", "") or "").strip() or str(getattr(membre, "id", "?"))


def _cle_tri(n: str):
    return (n.casefold(), n)


def par_model(guild) -> Tuple[List[Tuple[str, List[Tuple[str, int]]]], List[str]]:
    """([(model, [(nom, id) des VA])...] dans l'ordre des models, [noms sans
    model]). Les noms sont triés sans tenir compte de la casse. Les bots ne
    comptent pas ; le propriétaire du serveur n'est sous une model que s'il
    en porte le rôle, et jamais dans « Sans model »."""
    import pseudo_model as pm
    models = pm.models_du_serveur(guild)
    colonnes: Dict[str, List[Tuple[str, int]]] = {m: [] for m in models}
    sans: List[str] = []
    proprio = getattr(guild, "owner_id", None)
    for membre in list(getattr(guild, "members", None) or []):
        if getattr(membre, "bot", False):
            continue
        siennes = pm.models_du_membre(membre, models)
        for m in siennes:
            colonnes[m].append((_nom(membre), int(getattr(membre, "id", 0) or 0)))
        if not siennes and getattr(membre, "id", None) != proprio:
            sans.append(_nom(membre))
    return ([(m, sorted(colonnes[m], key=lambda t: _cle_tri(t[0]))) for m in models],
            sorted(sans, key=_cle_tri))


def repartition(guild) -> Tuple[List[Tuple[str, List[str]]], List[str]]:
    """([(model, [noms des VA])...] dans l'ordre des models, [noms sans model])."""
    colonnes, sans = par_model(guild)
    return [(m, [n for n, _uid in vas]) for m, vas in colonnes], sans


def _valeur(noms: List[str]) -> str:
    """Les noms, un par ligne, échappés (« a_b_c » ne doit pas passer en
    italique), coupés en « … +N » au-delà de PLAFOND_CHAMP."""
    if not noms:
        return VIDE
    import discord
    lignes: List[str] = []
    for i, n in enumerate(noms):
        ligne = discord.utils.escape_markdown(n)
        # 12 signes de côté : la place de « … +N ».
        if len("\n".join(lignes + [ligne])) > PLAFOND_CHAMP - 12:
            lignes.append(f"… +{len(noms) - i}")
            break
        lignes.append(ligne)
    return "\n".join(lignes)


def champs(guild) -> List[Tuple[str, str, bool]]:
    """Les champs de l'embed : (nom, valeur, inline)."""
    colonnes, sans = repartition(guild)
    out = [(f"{m.upper()} · {len(noms)}", _valeur(noms), True)
           for m, noms in colonnes]
    out.append((f"{SANS_MODEL} · {len(sans)}", _valeur(sans), False))
    return out


def empreinte_champs(titre, liste) -> tuple:
    return (str(titre or ""), tuple((str(n), str(v), bool(i)) for n, v, i in liste))


def empreinte_message(message) -> Optional[tuple]:
    """L'empreinte de l'embed posé, ou None s'il n'en porte pas."""
    embeds = list(getattr(message, "embeds", None) or [])
    if not embeds:
        return None
    e = embeds[0]
    return empreinte_champs(getattr(e, "title", ""),
                            [(f.name, f.value, f.inline) for f in (getattr(e, "fields", None) or [])])


def embed(guild):
    import discord
    e = discord.Embed(title=TITRE)
    for n, v, i in champs(guild):
        e.add_field(name=n, value=v, inline=i)
    return e


# ─────────────────────────────────────────── le détail par model ──

def page_comptes(gid, uid: int, nom: str, model: str) -> str:
    """L'adresse youl4b.com/mes-comptes/<jeton> du VA pour cette model : sa
    page déjà liée, sinon une neuve sur la fiche qui porte son pseudo
    Discord, à défaut une fiche à son nom (comptes_tickets.page_du_va). ""
    si elle n'a pas pu être préparée — c'est dit, une fois."""
    try:
        import comptes_tickets as ct
        url, _fiche, refus = ct.page_du_va(str(gid), str(uid), nom, model)
    except Exception as e:                                   # noqa: BLE001
        url, refus = "", f"{type(e).__name__}: {e}"
    if not url:
        _dire_une_fois(f"page:{uid}:{model}:{refus}", f"[repartition-va] page des comptes de "
                       f"{nom} ({model}) non préparée : {refus}"[:300])
    return url


def description_model(vas: List[Tuple[str, str, str]], stats: Optional[List[str]] = None) -> str:
    """Le texte d'une model, UNE LIGNE PAR VA. vas = [(nom, page des
    comptes, lien GMS)], une adresse vide si elle manque :

        **priscah0017_30005** · [📷 Mes comptes](https://youl4b.com/mes-comptes/…) · 🔗 pas encore de lien

    Propriétaire, 23/11/2026, devant les adresses brutes : « c'est pas très
    propre … des cartes plus stylées par model », maquette « une ligne par
    VA » choisie. Le lien GMS s'affiche par son nom (aliciapeachy).
    Au-delà de PLAFOND_DETAIL signes, la fin devient « … +N VA » : jamais
    coupée au milieu d'une ligne."""
    if not vas:
        return VIDE
    import discord
    lignes: List[str] = []
    for i, (nom, page, gms) in enumerate(vas):
        p = f"[📷 Mes comptes]({page})" if page else f"📷 {PAGE_INDISPONIBLE}"
        court = discord.utils.escape_markdown(gms.rstrip("/").rsplit("/", 1)[-1]) if gms else ""
        g = f"[🔗 {court}]({gms})" if gms else f"🔗 {PAS_DE_LIEN}"
        ligne = f"**{discord.utils.escape_markdown(nom)}**  ·  {p}  ·  {g}"
        # « 📊 Mes stats » : sa page perso, sa ligne seule (23/11/2026 : « le
        # truc solo … pour voir ses stats juste pour lui »)
        if stats and i < len(stats) and stats[i]:
            ligne += f"  ·  [📊 Mes stats]({stats[i]})"
        if len("\n".join(lignes + [ligne])) > PLAFOND_DETAIL:
            lignes.append(f"… +{len(vas) - i} VA")
            break
        lignes.append(ligne)
    return "\n".join(lignes)


def titre_model(model: str, n: int) -> str:
    return f"{model.upper()} · {n} VA"


def _prefixe_model(model: str) -> str:
    """Le début du titre, qui ne change pas avec le nombre de VA."""
    return f"{model.upper()} ·"


def donnees_details(gid, colonnes, jb=()) -> List[Tuple[str, str]]:
    """[(model, description)]. Lit et écrit le disque (registres des liens,
    pages des comptes) et lit la liste GetMySocial : hors de la boucle. Pour
    une model de `jb`, le lien est celui de l'équipe VA JB FR (liens_jb_fr) ;
    pour les autres, celui de Va IG (cartes_va_fr.lien_gms)."""
    import cartes_va_fr as cv
    import liens_jb_fr as lj
    statuts = cv._statuts_gms() if any(m not in jb for m, vas in colonnes if vas) else {}
    import liens_you_fr as lyf
    out = []
    for model, vas in colonnes:
        lignes = [(nom, page_comptes(gid, uid, nom, model),
                   (lj.lien_public(uid, model) if model in jb else cv.lien_gms(uid, model, statuts))
                   # repli : le lien que compte la page de suivi You FR
                   # (Franky sur Lia, liens posés à la main)
                   or lyf.lien_public(uid, nom, model))
                  for nom, uid in vas]
        stats = []
        for _nom, uid in vas:
            try:
                import domaines
                stats.append(lyf.lien_stats(domaines.site(gid), uid, model)
                             if model in lyf.PAGES else "")
            except Exception:                                # noqa: BLE001
                stats.append("")
        out.append((model, description_model(lignes, stats)))
    return out


def vignette_model(gid, model: str) -> str:
    """L'adresse publique de la photo de la model (route /pp-model du site),
    "" si elle n'en a pas. Propriétaire, 23/11/2026 : « les pp des models …
    carré … sur le Discord dans répartition ». La vignette d'un embed est
    affichée carrée par Discord, en haut à droite. ?v= change avec la photo :
    Discord garde sinon l'ancienne en cache."""
    try:
        import domaines
        import liens_you_fr as lyf
        p = lyf.AVATARS_DIR / f"{lyf.AVATARS[model]}.img"
        v = int(p.stat().st_mtime)
        return f"{domaines.site(gid)}/pp-model/{model}.webp?v={v}"
    except Exception:                                        # noqa: BLE001
        return ""


def embed_model(model: str, n: int, description: str, couleur: Optional[int],
                vignette: str = ""):
    import discord
    e = discord.Embed(title=titre_model(model, n), description=description, colour=couleur)
    if vignette:
        e.set_thumbnail(url=vignette)
    return e


def empreinte_detail(e) -> Optional[tuple]:
    if e is None:
        return None
    c = getattr(e, "colour", None)
    vig = getattr(getattr(e, "thumbnail", None), "url", None) or ""
    return (str(getattr(e, "title", "") or ""), str(getattr(e, "description", "") or ""),
            getattr(c, "value", None) if c is not None else None, str(vig))


def _embed_de(message):
    embeds = list(getattr(message, "embeds", None) or [])
    return embeds[0] if embeds else None


# ──────────────────────────────────────────────────────────── l'état ──

def _etat() -> dict:
    d = safe_json.load(ETAT, default={})
    return d if isinstance(d, dict) else {}


def _noter(gid, **valeurs) -> None:
    d = copy.deepcopy(_etat())
    g = d.setdefault(str(gid), {})
    if all(g.get(k) == v for k, v in valeurs.items()):
        return
    g.update(valeurs)
    ETAT.parent.mkdir(parents=True, exist_ok=True)
    if not safe_json.write(ETAT, d, indent=1):
        print("[repartition-va] etat non ecrit : salon et message relus au prochain passage",
              flush=True)


def _note(gid, cle) -> Optional[int]:
    try:
        v = (_etat().get(str(gid)) or {}).get(cle)
        return int(v) if v else None
    except (TypeError, ValueError):
        return None


# ──────────────────────────────────────────────────────── le salon ──

def _cle(nom) -> str:
    import outils_communs as oc
    return oc._cle(nom)


def salon_nomme(guild, nom: str, sid: Optional[int] = None):
    """Un salon par son id gardé, sinon par son nom (sans décor ni accent,
    partout sur le serveur : renommé ou déplacé à la main, il reste le sien)."""
    import discord
    textes = list(getattr(guild, "text_channels", None) or [])
    if sid:
        c = discord.utils.get(textes, id=sid)
        if c is not None:
            return c
    return discord.utils.find(lambda c: _cle(c.name) == _cle(nom), textes)


def salon(guild):
    """Le salon de répartition (par son id gardé, sinon par son nom), ou None."""
    return salon_nomme(guild, NOM, _note(guild.id, "salon"))


async def creer_salon_annonces(guild, nom: str, raison: str, bilan) -> Optional[object]:
    """Crée `nom` dans 📣 ANNONCES ET SUIVI, dont il prend les droits (tout le
    monde lit, personne n'écrit, Ryuk écrit) ; sans la catégorie, en lecture
    seule à son compte. Partagé avec le salon 🔗・liens (salon_liens)."""
    cat = next((c for c in (getattr(guild, "categories", None) or [])
                if _cle(c.name) == _cle(CATEGORIE)), None)
    try:
        if cat is not None:
            c = await guild.create_text_channel(nom, category=cat, reason=raison)
        else:
            import outils_communs as oc
            c = await guild.create_text_channel(
                nom, overwrites=oc.droits_outil(guild, (getattr(guild, "me", None),)),
                reason=raison)
            bilan["rates"].append(f"{CATEGORIE} introuvable : salon cree hors categorie")
    except Exception as e:                                   # noqa: BLE001
        bilan["rates"].append(f"{nom} non cree ({type(e).__name__}: {e})"[:200])
        return None
    bilan["crees"].append(c.name)
    return c


#: La couleur du rôle créé pour une model hors marché (rouge).
COULEURS_EN_PLUS = {"lia": 0xE74C3C}


async def _roles_en_plus(guild, bilan) -> None:
    """Le rôle des models hors marché (guild_features.MODELS_EN_PLUS : Lia
    sur You FR), créé UNE fois. Propriétaire, 23/11/2026 : « ajoute un rôle
    Lia ». Son id est noté : retiré ensuite à la main, il ne revient pas."""
    import guild_features as gf
    import pseudo_model as pm
    for model in gf.models_en_plus(guild):
        if _note(guild.id, f"role_{model}"):
            continue
        r = pm.role_de(guild, model)
        if r is None:
            try:
                import discord
                r = await guild.create_role(name=model.capitalize(),
                                            colour=discord.Colour(COULEURS_EN_PLUS.get(model, 0)),
                                            reason="Rôle de model demandé par le propriétaire")
                bilan["crees"].append(f"rôle {r.name}")
            except Exception as ex:                          # noqa: BLE001
                bilan["rates"].append(f"rôle {model} ({type(ex).__name__}: {ex})"[:200])
                continue
        _noter(guild.id, **{f"role_{model}": r.id})
    # les rôles à donner une fois (gf.ROLES_A_DONNER) : rôle trouvé par son
    # nom, membre par son nom d'utilisateur ; fait, c'est noté
    for model, noms in gf.roles_a_donner(guild).items():
        r = pm.role_de(guild, model)
        for nom in noms:
            if _note(guild.id, f"donne_{model}_{nom}"):
                continue
            m = next((m for m in list(getattr(guild, "members", None) or [])
                      if str(getattr(m, "name", "")).casefold() == nom.casefold()), None)
            if r is None or m is None:
                bilan["rates"].append(f"rôle {model} pour {nom} : "
                                      f"{'rôle' if r is None else 'membre'} introuvable")
                continue
            try:
                if r not in list(getattr(m, "roles", None) or []):
                    await m.add_roles(r, reason="Demandé par le propriétaire")
                    bilan["crees"].append(f"rôle {r.name} → {nom}")
            except Exception as ex:                          # noqa: BLE001
                bilan["rates"].append(f"rôle {model} pour {nom} ({type(ex).__name__}: {ex})"[:200])
                continue
            _noter(guild.id, **{f"donne_{model}_{nom}": int(getattr(m, "id", 0) or 1)})


async def _creer_salon(guild, bilan):
    return await creer_salon_annonces(guild, NOM, "Répartition des VA par model", bilan)


async def _message(canal, bot_id):
    """Le message de répartition du salon (id gardé, sinon relu), doublons
    retirés ; None s'il n'y en a pas. Lève si Discord est injoignable : rien
    n'est alors reposté — un second message vaut moins qu'un passage raté."""
    import discord
    gid = canal.guild.id
    mid = _note(gid, "message")
    if mid:
        try:
            return await canal.fetch_message(mid)
        except discord.NotFound:
            pass
    poses = [m async for m in canal.history(limit=30)
             if getattr(getattr(m, "author", None), "id", None) == bot_id
             and (empreinte_message(m) or ("",))[0] == TITRE]
    if not poses:
        return None
    garde = max(poses, key=lambda m: m.id)
    for m in poses:
        if m is not garde:
            try:
                await m.delete()
            except Exception as e:                           # noqa: BLE001
                print(f"[repartition-va] message en double non retire : {e}", flush=True)
    return garde


async def _assurer_details(guild, canal, bot_id, forcer: bool, bilan: dict) -> None:
    """Un message par model sous le tableau, posé une fois, réécrit s'il a
    changé. Retrouvé par son id gardé, sinon dans le salon par le début de
    son titre (« ALICIA · ») ; un doublon est retiré."""
    import discord
    import cartes_va_fr as cv
    colonnes, _sans = par_model(guild)
    import liens_jb_fr as lj
    jb = tuple(lj.models_du_serveur(guild))
    # Chaque carte ne liste que les VA qui portent le rôle de la model, JB
    # compris. Propriétaire, 23/11/2026 : « je veux qu'ils voient leur lien
    # et où ranger les comptes uniquement quand y a le rôle … je sais que y
    # a tout mais là ils se perdent ». Avant : tous les VA sous les 4 models
    # JB (10/11). Les liens JB restent créés pour tous (liens_jb_fr).
    donnees = await asyncio.to_thread(donnees_details, guild.id, colonnes, jb)
    nb = {m: len(v) for m, v in colonnes}
    notes = dict((_etat().get(str(guild.id)) or {}).get("details") or {})
    historique = None
    for model, description in donnees:
        e = embed_model(model, nb[model], description, cv.couleur_du_role(guild, model),
                        vignette_model(guild.id, model))
        voulu = empreinte_detail(e)
        deja = _POSE_M.get((guild.id, model))
        mid = int(notes.get(model) or 0) or None
        if not forcer and deja and deja == (mid, voulu):
            continue
        msg = None
        if mid:
            try:
                msg = await canal.fetch_message(mid)
            except discord.NotFound:
                msg = None
        if msg is None:
            if historique is None:
                historique = [m async for m in canal.history(limit=50)
                              if getattr(getattr(m, "author", None), "id", None) == bot_id]
            poses = [m for m in historique
                     if sans_coeur(str(getattr(_embed_de(m), "title", "") or "")).startswith(_prefixe_model(model))]
            if poses:
                msg = max(poses, key=lambda m: m.id)
                for m in poses:
                    if m is not msg:
                        try:
                            await m.delete()
                        except Exception as ex:              # noqa: BLE001
                            print(f"[repartition-va] {model} en double non retire : {ex}", flush=True)
        if msg is None:
            msg = await canal.send(embed=e)
            bilan["details_poses"] += 1
        elif empreinte_detail(_embed_de(msg)) != voulu:
            await msg.edit(content=None, embed=e)
            bilan["details_maj"] += 1
        notes[model] = msg.id
        _POSE_M[(guild.id, model)] = (msg.id, voulu)
    _noter(guild.id, details=notes)


def _verrou(gid) -> asyncio.Lock:
    v = _VERROUS.get(gid)
    if v is None:
        v = _VERROUS[gid] = asyncio.Lock()
    return v


async def assurer(guild, forcer: bool = False) -> dict:
    """Le salon et son message, à jour. Idempotent : rien n'est recréé ni
    reposté, le message n'est réécrit que s'il a changé. Sans `forcer`, un
    contenu identique au dernier posé ne relit même pas le message ; le
    passage des trente minutes force, pour revoir un message supprimé à la
    main. Rend le bilan ; chaque échec y est compté et imprimé, aucun n'est tu."""
    bilan = {"crees": [], "pose": False, "maj": False, "details_poses": 0, "details_maj": 0,
             "rates": []}
    if guild is None or not serveur(guild):
        return bilan
    import pseudo_model as pm
    if not pm.models_du_serveur(guild):
        _dire_une_fois(f"models:{guild.id}", f"[repartition-va] {getattr(guild, 'name', '?')} : "
                       "aucune model pour ce serveur, salon non tenu")
        return bilan
    async with _verrou(guild.id):
        await _roles_en_plus(guild, bilan)
        canal = salon(guild)
        if canal is None:
            canal = await _creer_salon(guild, bilan)
        if canal is not None:
            _noter(guild.id, salon=canal.id)
            e = embed(guild)
            voulu = empreinte_champs(e.title, [(f.name, f.value, f.inline) for f in e.fields])
            deja = _POSE.get(guild.id)
            if forcer or not (deja and deja[1] == voulu and deja[0] == _note(guild.id, "message")):
                bot_id = getattr(getattr(guild, "me", None), "id", None)
                try:
                    msg = await _message(canal, bot_id)
                    if msg is None:
                        msg = await canal.send(embed=e)
                        bilan["pose"] = True
                    elif empreinte_message(msg) != voulu:
                        await msg.edit(content=None, embed=e)
                        bilan["maj"] = True
                    _noter(guild.id, message=msg.id)
                    _POSE[guild.id] = (msg.id, voulu)
                except Exception as ex:                      # noqa: BLE001
                    bilan["rates"].append(f"message ({type(ex).__name__}: {ex})"[:200])
            # Sous le tableau : liens et comptes, model par model.
            try:
                await _assurer_details(guild, canal, getattr(getattr(guild, "me", None), "id", None),
                                       forcer, bilan)
            except Exception as ex:                          # noqa: BLE001
                bilan["rates"].append(f"detail ({type(ex).__name__}: {ex})"[:200])
    if (bilan["crees"] or bilan["pose"] or bilan["maj"] or bilan["details_poses"]
            or bilan["details_maj"] or bilan["rates"]):
        print(f"[repartition-va] {getattr(guild, 'name', '?')} : crees {bilan['crees']}, "
              f"pose {bilan['pose']}, mis a jour {bilan['maj']}, details poses "
              f"{bilan['details_poses']} reecrits {bilan['details_maj']}, echecs {bilan['rates']}",
              flush=True)
    return bilan


# ──────────────────────────────────────────────────────── l'envoi ──

async def _plus_tard(guild, delai) -> None:
    gid = guild.id
    try:
        while True:
            _ENCORE.discard(gid)
            await asyncio.sleep(delai)
            await assurer(guild)
            if gid not in _ENCORE:
                return
    except Exception as e:                                   # noqa: BLE001
        print(f"[repartition-va] passage rate ({type(e).__name__}: {e})", flush=True)
    finally:
        _PLANIFIES.pop(gid, None)


def planifier(guild, delai: float = DELAI_SEC) -> bool:
    """Demande une mise à jour dans `delai` secondes. Une demande pendant
    l'attente ou l'envoi en vaut une de plus, pas deux. Rend True si une
    attente est (déjà) en cours."""
    if guild is None or not serveur(guild):
        return False
    t = _PLANIFIES.get(guild.id)
    if t is not None and not t.done():
        _ENCORE.add(guild.id)
        return True
    _PLANIFIES[guild.id] = asyncio.get_running_loop().create_task(_plus_tard(guild, delai))
    return True
