# -*- coding: utf-8 -*-
"""POLE IG FR : « 🔗 Lien GetMySocial », sous « 🔗 Lien OpenScale ».

POURQUOI (propriétaire, 24/12/2026, sur le menu du pôle IG)
    « change le nom de lien en lien OpenScale et mets en bas lien GetMySocial,
    comme ça ils peuvent générer aussi des liens GetMySocial […] toujours avec
    le même tracking et tout, ils peuvent éditer tout ça », puis, en exemple,
    une page en deux temps (comesayhi.page : photo, nom, « Continuer », puis
    la page à boutons).

CE QU'EST UN LIEN GETMYSOCIAL DU PÔLE
    Une page de l'équipe VA JB FR, à l'image de la page modèle de la model
    (« <model>tlg »), dont les boutons OF / MYM portent les trackings MyPuls
    du lien du VA (registre liens_jb_fr) : AUCUN tracking n'est créé ici.
    Elle est en « Bridge » (deeplink_mode), comme l'exemple : GetMySocial la
    sert alors sur un domaine Bridge. Les liens JB d'avant le 12/12 (ceux qui
    ont un link_id) restent tels quels et sont montrés en premier : les passer
    en Bridge changerait leur adresse, et la bio du VA tomberait en 404.

    Hors France → Lexie : seulement pour les VA au rôle « Noum » (16/12 :
    « à part pour les VA de Noum, mets pas le truc […] sur Lexie »).

CE QUI N'EST PAS FAIT ICI
    Rien n'est supprimé. Une page créée qui se relit mal est coupée, jamais
    donnée. Lia (marché US) n'a pas de page modèle dans cette équipe.
"""
from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import discord

import safe_json

ETAT = Path(__file__).resolve().parent / "data" / "liens_gms_pole.json"

MODELS = ("amelia", "emma", "lola", "alicia")
#: Liens GetMySocial au plus par VA et par model (l'ancien compris). OpenScale
#: en donne 15 ; ici chaque lien compte dans l'offre GetMySocial.
MAX = 5
DOMAINE_BRIDGE = "comesayhi.page"
BASE_HORS_FR = "https://onlyfans.com/lexie"
PAYS_FR = ("FR", "BE", "CH", "LU", "MC", "RE", "GP", "MQ", "GF", "YT", "NC", "PF")
ROLE_NOUM = "noum"
ESSAIS_ADRESSE = 25

_VERROU_FICHIER = threading.Lock()
_VERROUS: Dict[str, threading.Lock] = {}


def _verrou(cle: str) -> threading.Lock:
    with _VERROU_FICHIER:
        return _VERROUS.setdefault(cle, threading.Lock())


def _etat() -> Dict[str, Any]:
    d = safe_json.load(ETAT, default={}) or {}
    return d if isinstance(d, dict) else {}


def _noter(cle: str, entree: Dict[str, Any]) -> bool:
    """Ajoute le lien, ou remplace celui de même link_id (après une
    modification). Rend faux si le registre n'est pas écrit."""
    with _VERROU_FICHIER:
        d = _etat()
        liste = d.setdefault("liens", {}).setdefault(cle, [])
        for i, e in enumerate(liste):
            if e.get("link_id") == entree.get("link_id"):
                liste[i] = {**e, **entree}
                break
        else:
            liste.append(entree)
        ETAT.parent.mkdir(parents=True, exist_ok=True)
        return bool(safe_json.write(ETAT, d, indent=1))


def liens(uid: Any, model: str) -> List[Dict[str, Any]]:
    """Ses liens GetMySocial pour cette model : d'abord son lien JB d'avant
    (s'il en a un), puis ceux générés ici. Chaque entrée : {link_id,
    public_url, nom?, bio?}."""
    import liens_jb_fr as lj
    notes = (_etat().get("liens") or {}).get(f"{int(uid)}:{model}")
    notes = [dict(e) for e in notes if isinstance(e, dict) and e.get("link_id")] \
        if isinstance(notes, list) else []
    jb = lj.lien_de(uid, model) or {}
    if jb.get("link_id") and jb.get("public_url"):
        lid = str(jb["link_id"])
        deja = next((e for e in notes if e["link_id"] == lid), {})
        notes = [{**deja, "link_id": lid, "public_url": str(jb["public_url"])}] \
            + [e for e in notes if e["link_id"] != lid]
    return notes


def urls(uid: Any, model: str) -> List[str]:
    return [str(e.get("public_url") or "") for e in liens(uid, model)]


def est_noum(membre) -> bool:
    return any(str(getattr(r, "name", "") or "").strip().casefold() == ROLE_NOUM
               for r in (getattr(membre, "roles", None) or []))


def regles_hors_fr() -> List[Dict[str, str]]:
    """Les pays hors FR → Lexie, comme sur les liens JB d'avant."""
    import liens_va
    try:
        from babel import Locale
        noms = Locale("en").territories
    except Exception:                                        # noqa: BLE001
        noms = {}                       # un libellé de l'éditeur, rien de plus
    return [{"country_code": c, "country_name": noms.get(c, c), "destination_url": BASE_HORS_FR}
            for c in liens_va.TOUS_LES_PAYS if c not in PAYS_FR]


def _boutons(gabarit: Dict[str, Any], trackings: Dict[str, str], noum: bool) -> List[Dict[str, Any]]:
    """Les boutons de la page modèle vers SES trackings, 18+ au clic. La règle
    Lexie du gabarit est retirée, puis reposée pour les seuls VA de Noum."""
    import liens_fr
    import liens_jb_fr as lj
    out = []
    for b in lj._boutons(gabarit, trackings):
        if liens_fr.plateforme(b.get("url")):
            regles = [g for g in (b.get("geofilters") or [])
                      if "onlyfans.com/lexie" not in str(g.get("destination_url") or "")]
            b["geofilters"] = regles_hors_fr() if noum else regles
        out.append(b)
    return out


def _voulu(boutons: List[Dict[str, Any]]) -> list:
    """Ce qu'on relit : adresse, 18+ et pays de chaque bouton OF / MYM."""
    import liens_fr
    return [(str(b.get("url")), bool(b.get("is_age_restricted")),
             sorted((str(g.get("country_code")), str(g.get("destination_url")))
                    for g in (b.get("geofilters") or [])))
            for b in boutons if liens_fr.plateforme(b.get("url"))]


def creer(uid: Any, pseudo: str, model: str, noum: bool) -> Dict[str, Any]:
    """Une page GetMySocial de plus pour ce VA et cette model, avec les
    trackings de son lien. Rend {ok, url, erreur}. Bloquant (réseau) : à
    lancer dans un fil."""
    import gms
    import liens_fr
    import liens_jb_fr as lj
    import pages_va
    model = str(model or "").lower()
    cfg = liens_fr.MODELS.get(model)
    if model not in MODELS or not cfg:
        return {"ok": False, "erreur": "Pas de lien GetMySocial pour cette model."}
    cle = f"{int(uid)}:{model}"
    with _verrou(cle):
        deja = liens(uid, model)
        if len(deja) >= MAX:
            return {"ok": False, "erreur": f"Tu as déjà tes {MAX} liens GetMySocial."}
        jb = lj.lien_de(uid, model) or {}
        trackings = dict(jb.get("trackings") or {})
        if not trackings:
            return {"ok": False, "erreur": "Ton lien n'est pas encore prêt, reclique dans quelques minutes."}

        def _rate(cause: str, message: str = "Lien non créé, reclique dans un instant.") -> Dict[str, Any]:
            print(f"[gms-pole] {pseudo}/{model} : ECHEC {cause}", flush=True)
            return {"ok": False, "erreur": message}

        pourquoi = liens_fr.gms_indisponible()
        if pourquoi:
            return _rate(pourquoi, "GetMySocial est en pause, reclique plus tard.")
        try:
            base = liens_fr.lien_de_base(model)
            if not base:
                return _rate(f"pas de page modèle « {model}tlg »")
            gabarit = liens_fr.lire_lien(base)
        except Exception as e:                               # noqa: BLE001
            return _rate(f"page modèle illisible ({type(e).__name__}: {e})")
        boutons = _boutons(gabarit, trackings, noum)
        if not _voulu(boutons):
            return _rate("aucun bouton OF / MYM avec ses trackings sur la page modèle")

        numero = int(jb.get("numero") or 0)
        nom = f"{jb.get('display_name') or lj.nom_du_lien(model, numero, pseudo)} · {len(deja) + 1}"[:60]
        corps = lj._payload_page(gabarit)
        corps.pop("domain", None)         # getmysocial.com n'accepte plus de lien neuf (12/12)
        corps.update({"type": "landing", "display_name": nom, "team_id": lj.EQUIPE,
                      "buttons": boutons, "deeplink_mode": "bridge", "domain": DOMAINE_BRIDGE})
        try:
            import liens_va
            groupe = liens_va.groupe_manager(lj.EQUIPE, cfg["nom"])
            if groupe:
                corps["group_id"] = groupe
        except Exception as e:                               # noqa: BLE001
            print(f"[gms-pole] groupe {cfg['nom']} : {type(e).__name__}: {e}", flush=True)

        lien, sc = None, ""
        for essai in range(ESSAIS_ADRESSE):
            sc = liens_fr._mots_doux(model, numero + 40 + len(deja) * 7 + essai)
            r = lj._appel("create_link", {**corps, "shortcode": sc, "bridge": {"handle": sc}})
            if r.get("ok"):
                lien = liens_fr._objet(r)
                break
            err = str(r.get("error") or "")
            if "plan_limit" in err:
                return _rate(err[:200], "GetMySocial est plein : préviens le staff.")
            if "shortcode" not in err.lower():
                return _rate(f"GetMySocial refuse la page : {err[:200]}")
        if not lien or not lien.get("id"):
            return _rate("aucune adresse libre")
        lid = str(lien["id"])

        # La marque GetMySocial revenait quand la création ignorait ce champ
        # (10/11) : reposé, puis la page est RELUE avant d'être donnée.
        if gabarit.get("whitelabel") is not None:
            lj._appel("update_link", {"link_id": lid, "team_id": lj.EQUIPE,
                                      "whitelabel": gabarit["whitelabel"]})
        relu = gms.get_link(lid, lj.EQUIPE)
        page = relu.get("link") if relu.get("ok") else None
        if not page or _voulu(page.get("buttons") or []) != _voulu(boutons):
            gms.disable_link(lid)
            return _rate(f"page {lid} relue autrement : coupée ({str(relu.get('error'))[:120]})")

        url = gms.adresse_du_lien(lid, sc, page)
        entree = {"link_id": lid, "public_url": url, "shortcode": sc, "display_name": nom,
                  "pseudo": pseudo, "trackings": trackings, "noum": bool(noum),
                  "nom": pages_va.nettoyer(page.get("name_user"), pages_va.MAX_NOM),
                  "bio": pages_va.nettoyer(page.get("bio"), pages_va.MAX_BIO, lignes=4),
                  "quand": int(time.time())}
        if not _noter(cle, entree):
            gms.disable_link(lid)
            return _rate(f"registre data/liens_gms_pole.json non écrit : page {lid} coupée")
        print(f"[gms-pole] {nom} -> {url} (trackings {sorted(trackings)}, noum {noum})", flush=True)
        return {"ok": True, "url": url, "erreur": ""}


def modifier(uid: Any, model: str, n: int, nom: Optional[str] = None, bio: Optional[str] = None,
             photo: Optional[bytes] = None, fond: Optional[bytes] = None) -> Dict[str, Any]:
    """Change ce qui est donné (None : on n'y touche pas) sur SON lien n. Les
    boutons ne sont pas renvoyés : tracking, 18+ et pays restent. Bloquant."""
    import liens_jb_fr as lj
    import pages_va
    cle = f"{int(uid)}:{model}"
    with _verrou(cle):
        liste = liens(uid, model)
        if not 1 <= n <= len(liste):
            return {"ok": False, "erreur": "Lien inconnu."}
        e = liste[n - 1]

        def _ecrits(ecrits: Dict[str, Any]) -> None:
            _noter(cle, {"link_id": e["link_id"], "public_url": e["public_url"],
                         **{k: v for k, v in ecrits.items() if k in ("nom", "bio")}})

        return pages_va._modifier("pole-gms", str(uid), {"nom": e.get("display_name")}, e["link_id"],
                                  lj.EQUIPE, nom, bio, None, "", photo, fond=fond, noter=_ecrits)


# ─────────────────────────────────────────────────────────────── Discord ──
# Même forme que « Lien OpenScale » : la model, sa liste, ✏️ par lien, ➕.
# Boutons persistants (custom_id « gl:… ») : ils répondent encore après un
# redémarrage du bot.

PAS_ENCORE = "Pas encore de lien GetMySocial pour Lia."
_PAS_A_TOI = "Ce lien n'est pas (ou plus) à toi."


def _models_du(membre, guilde) -> list:
    import outils_communs as oc
    try:
        return oc.models_du_lien(guilde, membre)
    except Exception as e:                                   # noqa: BLE001
        print(f"[gms-pole] models de {getattr(membre, 'id', '?')} : {type(e).__name__}: {e}", flush=True)
        return []


def _a_lui(interaction, model: str) -> bool:
    return model in MODELS and model in _models_du(interaction.user, interaction.guild)


def _texte(model: str, liste: List[str]) -> str:
    return (f"**🔗 {model.title()} · GetMySocial** · {len(liste)}/{MAX}\n"
            + "\n".join(f"{i} · {u}" for i, u in enumerate(liste, 1))).strip()


def _vue(model: str, liste: List[str]) -> discord.ui.View:
    vue = discord.ui.View(timeout=None)
    for i in range(1, min(len(liste), MAX) + 1):
        vue.add_item(BoutonGms("pen", model, i, label=str(i), emoji="✏️"))
    if len(liste) < MAX:
        vue.add_item(BoutonGms("add", model, 0, label="Générer un lien", emoji="➕",
                               style=discord.ButtonStyle.primary))
    return vue


async def _montrer_model(interaction, model: str) -> None:
    liste = urls(interaction.user.id, model)
    await interaction.response.send_message(_texte(model, liste), view=_vue(model, liste),
                                            ephemeral=True, suppress_embeds=True)


async def montrer(interaction) -> None:
    """Clic sur « 🔗 Lien GetMySocial »."""
    import outils_communs as oc
    tous = _models_du(interaction.user, interaction.guild)
    models = [m for m in tous if m in MODELS]
    if not models:
        await interaction.response.send_message(PAS_ENCORE if tous else oc.PAS_DE_LIEN, ephemeral=True)
        return
    if len(models) == 1:
        await _montrer_model(interaction, models[0])
        return
    vue = discord.ui.View(timeout=None)
    vue.add_item(ChoixGms(models))
    await interaction.response.send_message("**🔗 Tes liens GetMySocial**", view=vue, ephemeral=True)


class BoutonGms(discord.ui.DynamicItem[discord.ui.Button],
                template=r"gl:(?P<a>add|pen):(?P<m>[a-z]{2,12}):(?P<n>\d{1,2})"):
    def __init__(self, action: str, model: str, n: Any = 0, *, label: str = "·", emoji: Any = None,
                 style: discord.ButtonStyle = discord.ButtonStyle.secondary):
        self.action, self.model, self.n = str(action), str(model), int(n)
        super().__init__(discord.ui.Button(label=label, emoji=emoji, style=style,
                                           custom_id=f"gl:{self.action}:{self.model}:{self.n}"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls(match["a"], match["m"], match["n"])

    async def callback(self, interaction):
        if not _a_lui(interaction, self.model):
            await interaction.response.send_message(_PAS_A_TOI, ephemeral=True)
            return
        if self.action == "add":
            await _ajouter(interaction, self.model)
            return
        liste = liens(interaction.user.id, self.model)
        if not 1 <= self.n <= len(liste):
            await interaction.response.send_message("Lien inconnu.", ephemeral=True)
            return
        await interaction.response.send_modal(_Fenetre(self.model, self.n, liste[self.n - 1]))


class ChoixGms(discord.ui.DynamicItem[discord.ui.Select], template=r"gl:choix"):
    def __init__(self, models: Any = ()):
        super().__init__(discord.ui.Select(
            placeholder="Choisis ta model", custom_id="gl:choix",
            options=[discord.SelectOption(label=m.title(), value=m) for m in models]
            or [discord.SelectOption(label="·", value="·")]))

    @classmethod
    async def from_custom_id(cls, interaction, item, match, /):
        return cls()

    async def callback(self, interaction):
        v = list((getattr(interaction, "data", None) or {}).get("values") or []) or list(self.item.values or [])
        m = str(v[0]) if v else ""
        if not _a_lui(interaction, m):
            await interaction.response.send_message(_PAS_A_TOI, ephemeral=True)
            return
        await _montrer_model(interaction, m)


async def _ajouter(interaction, model: str) -> None:
    membre = interaction.user
    # un double appui sur ➕ donnerait deux liens
    if _verrou(f"{int(membre.id)}:{model}").locked():
        await interaction.response.send_message("⏳ Un instant, ta demande d'avant se termine.",
                                                ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        r = await asyncio.to_thread(creer, membre.id, str(getattr(membre, "name", "") or membre.id),
                                    model, est_noum(membre))
    except Exception as e:                                   # noqa: BLE001
        print(f"[gms-pole] ➕ {model} de {membre.id} : {type(e).__name__}: {e}", flush=True)
        r = {"ok": False, "erreur": "Lien non créé, reclique dans un instant."}
    if not r.get("ok"):
        await interaction.followup.send("✕ " + str(r.get("erreur")), ephemeral=True)
        return
    # l'adresse SEULE dans son message : un appui long la copie
    await interaction.followup.send(str(r["url"]), ephemeral=True, suppress_embeds=True)
    liste = urls(membre.id, model)
    await interaction.followup.send(_texte(model, liste), view=_vue(model, liste),
                                    ephemeral=True, suppress_embeds=True)


class _Fenetre(discord.ui.Modal):
    """Photo, nom, bio, bannière. Tout est facultatif : vide, on garde."""

    def __init__(self, model: str, n: int, avant: Dict[str, Any]):
        import pages_va
        super().__init__(title=f"{model.title()} · lien GetMySocial {n}"[:45], timeout=900)
        self.model, self.n = model, n
        self._avant = {k: str(avant.get(k) or "") for k in ("nom", "bio")}

        def texte(cle, longueur, style):
            v = self._avant[cle]
            return discord.ui.TextInput(style=style, max_length=longueur, required=False,
                                        default=v if v and len(v) <= longueur else None)
        self.photo = discord.ui.FileUpload(custom_id="photo", required=False, min_values=0, max_values=1)
        self.nom = texte("nom", pages_va.MAX_NOM, discord.TextStyle.short)
        self.bio = texte("bio", pages_va.MAX_BIO, discord.TextStyle.paragraph)
        self.fond = discord.ui.FileUpload(custom_id="fond", required=False, min_values=0, max_values=1)
        self.add_item(discord.ui.Label(text="Photo de profil", description="Vide : tu gardes la tienne",
                                       component=self.photo))
        self.add_item(discord.ui.Label(text="Nom", description="Vide : inchangé", component=self.nom))
        self.add_item(discord.ui.Label(text="Bio", description="Vide : inchangée", component=self.bio))
        self.add_item(discord.ui.Label(text="Bannière (image de fond)", description="Vide : tu gardes la tienne",
                                       component=self.fond))

    async def on_submit(self, interaction):
        import pages_va
        if not _a_lui(interaction, self.model):
            await interaction.response.send_message(_PAS_A_TOI, ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        images: Dict[str, Optional[bytes]] = {}
        for quoi, champ, preparer in (("photo", self.photo, pages_va.preparer_photo),
                                      ("fond", self.fond, pages_va.preparer_fond)):
            pieces = list(champ.values or [])
            if not pieces:
                images[quoi] = None
                continue
            if int(getattr(pieces[0], "size", 0) or 0) > pages_va.PHOTO_MAX:
                await interaction.followup.send("✕ Image trop lourde (8 Mo au plus).", ephemeral=True)
                return
            try:
                images[quoi], raison = await asyncio.to_thread(preparer, await pieces[0].read())
            except Exception:                                # noqa: BLE001
                images[quoi], raison = None, "image illisible"
            if images[quoi] is None:
                await interaction.followup.send(f"✕ {raison}", ephemeral=True)
                return
        champs = {}
        for cle, champ in (("nom", self.nom), ("bio", self.bio)):
            v = str(champ.value or "").strip()
            if v and v != self._avant[cle]:
                champs[cle] = v
        if not champs and not any(images.values()):
            await interaction.followup.send("Rien n'a changé.", ephemeral=True)
            return
        try:
            r = await asyncio.to_thread(modifier, interaction.user.id, self.model, self.n,
                                        champs.get("nom"), champs.get("bio"),
                                        images.get("photo"), images.get("fond"))
        except Exception as e:                               # noqa: BLE001
            print(f"[gms-pole] fenêtre {self.model} de {interaction.user.id} : {type(e).__name__}: {e}",
                  flush=True)
            r = None
        if not (r and r.get("ok")):
            print(f"[gms-pole] modification refusée : {(r or {}).get('erreur')}", flush=True)
        await interaction.followup.send(
            f"✅ Lien {self.n} à jour" if r and r.get("ok") else "✕ Page non modifiée, reclique dans un instant.",
            ephemeral=True)
