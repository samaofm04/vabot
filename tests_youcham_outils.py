"""YouCham : outils communs (menu, spoofer, download, numéro) et UN salon perso par VA.

Propriétaire, 30/10/2026, maquette validée : « sur YouCham, un salon où tout
le monde voit un menu en commun, un spoofer en commun, un download en commun,
un numéro en commun, et un content qui est leur ticket à eux, personnel »,
puis « oui vas-y construis-le sur YouCham ». Youl4b garde ses dossiers.

Ce que ce fichier prouve, avec de faux objets Discord (aucun réseau, rien
d'écrit dans le vrai data/) :
  1. La liste : guild_features.OUTILS_COMMUNS = {YouCham}, un serveur US.
  2. L'arrivée sur YouCham : UN salon <pseudo>-content dans 📁 SALONS PERSO
     (privé, rangé par pseudo, débordement à 50) ; Youl4b : toujours 5 salons.
  3. 🧰 OUTILS : quatre salons en lecture seule, créés une fois, panneaux
     posés une fois (bouton du menu persistant).
  3b. 📊・click-et-sub, au changement de quinzaine (01/11 : « garde une trace
     de la période d'avant, toujours ») : le panneau devient l'image de la
     quinzaine finie, sans bouton, jamais retirée, redessinée jusqu'au tour
     de midi ; un panneau neuf dessous ; aussi au premier passage sans
     quinzaine notée ; un échec (image, envoi, archivage) ne perd rien et se
     réessaie ; jamais deux panneaux vivants, jamais deux archives. Le
     panneau disparu avant le changement (retiré à la main, clé changée) :
     l'entretien poste l'archive avant le neuf.
  4. Chaque outil livre dans le -content du CLIQUEUR, jamais dans le salon
     commun ; deux VA reçoivent chacun chez eux ; l'identité est portée par
     le clic ; le staff sans -content dont Discord refuse le salon est
     refusé en éphémère.
  5. /ticketsall sur YouCham : ni les outils ni l'archive ne sont supprimés,
     l'ancien dossier d'essai est rangé.
  6. Aucun texte ne contient « YouLab ».
  8. Un clic sans -content (membre arrivé avant les outils communs) le crée
     dans 📁 SALONS PERSO puis livre dedans, pour les quatre outils ; la
     fenêtre (📤, 👤) reste la première réponse ; deux clics simultanés = un
     salon ; Discord qui refuse = REFUS ; un bot n'en a jamais.

Lancer depuis la racine du dépôt : python tests_youcham_outils.py
"""
from __future__ import annotations

import asyncio
import contextlib
import io
import os
import pathlib
import sys
import tempfile
import types

BOT = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(BOT))
os.chdir(BOT)
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

import discord  # noqa: E402

OKS, FAILS = [], []
TEXTES = []          # tout ce qui est dit a quelqu'un : aucun « YouLab »


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("OK   " if cond else "FAIL ") + label
          + (f"  [{str(detail)[:300]}]" if detail and not cond else ""))


YOUL4B = 1535758943324999711
YOUCHAM = 1565640097146347533
VA_IG = 1505418484052394004
RYUK, REM = 1505416430840189041, 1509505792666108074

DATA = BOT / "data"


def _instantane():
    if not DATA.exists():
        return {}
    return {str(p.relative_to(DATA)): p.stat().st_mtime_ns
            for p in DATA.rglob("*") if p.is_file()}


AVANT = _instantane()
TMP = pathlib.Path(tempfile.mkdtemp(prefix="yc_outils_"))


# ─────────────────────────────────────────────────────── faux Discord ──

class _Rep404:
    status, reason = 404, "Not Found"


class _Rep403:
    status, reason = 403, "Forbidden"


def _interdit():
    """Ce que Discord rend quand le bot n'a plus le droit de creer un salon."""
    return discord.Forbidden(_Rep403(), "Missing Permissions")


def _ns_composant(d):
    """Un composant tel que discord.py le rend lu d'un message (custom_id,
    children, accessory, media) a partir du dict d'une vue."""
    n = types.SimpleNamespace(custom_id=d.get("custom_id"), type=d.get("type"), url=d.get("url"))
    enfants = [_ns_composant(x) for x in d.get("components", []) or []]
    n.children = enfants
    n.components = enfants
    if d.get("accessory"):
        n.accessory = _ns_composant(d["accessory"])
    if isinstance(d.get("media"), dict):
        n.media = types.SimpleNamespace(url=d["media"].get("url"))
    # une galerie (type 12) : ses images, chacune avec son adresse
    n.items = [types.SimpleNamespace(media=types.SimpleNamespace(url=(it.get("media") or {}).get("url")))
               for it in d.get("items", []) or [] if isinstance(it, dict)]
    return n


class Role:
    def __init__(self, i, name="@everyone"):
        self.id, self.name = i, name

    def __hash__(self):
        return hash(("role", self.id))

    def __eq__(self, o):
        return isinstance(o, Role) and o.id == self.id


class Membre:
    def __init__(self, uid, name, guild=None, bot=False):
        self.id, self.name, self.bot, self.guild = uid, name, bot, guild
        self.roles = []
        self.display_name = name
        self.mention = f"<@{uid}>"

    def __hash__(self):
        return hash(("membre", self.id))

    def __eq__(self, o):
        return isinstance(o, Membre) and o.id == self.id


class Message:
    _n = 900000

    def __init__(self, salon, author, content=None, view=None, ephemeral=False):
        Message._n += 1
        self.id = Message._n
        self.channel, self.author, self.content = salon, author, content
        self.embeds, self.attachments = [], []
        self.flags = types.SimpleNamespace(ephemeral=ephemeral, components_v2=view is not None)
        self.vue = view
        self.components = [_ns_composant(c) for c in (view.to_components() if view else [])]
        self.supprime = False
        self.type = discord.MessageType.default

    async def delete(self, *a, **k):
        self.supprime = True
        if self.channel is not None and self in self.channel.messages:
            self.channel.messages.remove(self)

    async def edit(self, **kw):
        if kw.get("view") is not None:
            self.vue = kw["view"]
            self.components = [_ns_composant(c) for c in kw["view"].to_components()]
        if "attachments" in kw:
            # comme Discord : les pièces jointes sont REMPLACÉES
            self.attachments = [types.SimpleNamespace(filename=getattr(f, "filename", None))
                                for f in kw["attachments"] or []]
        self.channel.edites.append(self.id)


class Salon:
    _n = 1000

    def __init__(self, guild, name, category=None, kind="texte"):
        Salon._n += 1
        self.id, self.name, self.guild, self.kind = Salon._n, name, guild, kind
        self.category_id = getattr(category, "id", None)
        self.position = Salon._n
        self.overwrites = {}
        self.messages, self.edites = [], []
        self.last_message_id = None
        self.supprime = False

    @property
    def category(self):
        return next((c for c in self.guild._cats if c.id == self.category_id), None)

    @property
    def mention(self):
        return f"<#{self.id}>"

    async def send(self, content=None, **kw):
        f = kw.get("file")
        if f is not None:
            try:
                f.close()
            except Exception:
                pass
        for f in kw.get("files") or []:
            try:
                f.close()
            except Exception:
                pass
        m = Message(self, self.guild.me, content, kw.get("view"))
        m.attachments = [types.SimpleNamespace(filename=getattr(f, "filename", None))
                         for f in ([kw["file"]] if kw.get("file") is not None else []) + list(kw.get("files") or [])]
        self.messages.append(m)
        self.last_message_id = m.id
        if content:
            TEXTES.append(str(content))
        return m

    def history(self, limit=100, **kw):
        msgs = list(reversed(self.messages))[:limit]

        async def _gen():
            for m in msgs:
                yield m
        return _gen()

    async def fetch_message(self, mid):
        for m in self.messages:
            if m.id == int(mid):
                return m
        raise discord.NotFound(_Rep404(), "Unknown Message")

    def get_partial_message(self, mid):
        salon = self

        class _P:
            async def delete(self_):
                m = await salon.fetch_message(mid)
                await m.delete()

            async def edit(self_, **kw):
                m = await salon.fetch_message(mid)
                await m.edit(**kw)
        return _P()

    async def pins(self):
        return []

    async def purge(self, limit=100, check=None, **kw):
        partis = [m for m in list(self.messages) if check is None or check(m)]
        for m in partis:
            await m.delete()
        return partis

    async def set_permissions(self, cible, overwrite=None, reason=""):
        if overwrite is None:
            self.overwrites.pop(cible, None)
        else:
            self.overwrites[cible] = overwrite

    async def delete(self, reason=""):
        self.supprime = True
        self.guild._salons.remove(self)
        self.guild.supprimes.append(self.name)

    async def move(self, **kw):
        g = self.guild
        if "category" in kw:
            self.category_id = getattr(kw["category"], "id", None)
        freres = sorted((c for c in g._salons if c.category_id == self.category_id and c is not self),
                        key=lambda c: c.position)
        if kw.get("beginning"):
            freres.insert(0, self)
        elif kw.get("after") is not None:
            freres.insert(freres.index(kw["after"]) + 1, self)
        else:
            freres.append(self)
        for i, c in enumerate(freres):
            c.position = i
        g.deplaces.append((self.name, {k: getattr(v, "name", v) for k, v in kw.items()
                                       if k != "reason"}))


class Categorie:
    _n = 500

    def __init__(self, guild, name):
        Categorie._n += 1
        self.id, self.name, self.guild = Categorie._n, name, guild
        self.position = Categorie._n
        self.overwrites = {}

    @property
    def channels(self):
        return [c for c in self.guild._salons if c.category_id == self.id]

    @property
    def text_channels(self):
        return sorted((c for c in self.channels if c.kind == "texte"), key=lambda c: c.position)

    async def delete(self, reason=""):
        self.guild._cats.remove(self)
        self.guild.supprimes.append("[cat] " + self.name)

    async def move(self, **kw):
        g = self.guild
        cats = sorted((c for c in g._cats if c is not self), key=lambda c: c.position)
        if kw.get("beginning"):
            cats.insert(0, self)
        elif kw.get("after") is not None:
            cats.insert(cats.index(kw["after"]) + 1, self)
        else:
            cats.append(self)
        for i, c in enumerate(cats):
            c.position = i
        g.deplaces.append(("[cat] " + self.name, {k: getattr(v, "name", v) for k, v in kw.items()
                                                 if k != "reason"}))


class Guilde:
    def __init__(self, gid, name):
        self.id, self.name = gid, name
        self.unavailable = False
        self.default_role = Role(gid)
        self.me = Membre(RYUK, "Ryuk.exe", self, bot=True)
        self.members, self.roles, self.emojis = [self.me], [], []
        self._cats, self._salons = [], []
        self.crees, self.supprimes, self.deplaces = [], [], []
        self.filesize_limit = 10 * 1024 * 1024
        #: une exception a lever a toute creation (Discord qui refuse)
        self.bloque = None

    def _refuser(self):
        if self.bloque is not None:
            raise self.bloque

    @property
    def categories(self):
        return sorted(self._cats, key=lambda c: c.position)

    @property
    def text_channels(self):
        return sorted((c for c in self._salons if c.kind == "texte"),
                      key=lambda c: (getattr(c.category, "position", -1), c.position))

    @property
    def channels(self):
        return list(self._cats) + list(self._salons)

    def get_member(self, uid):
        return next((m for m in self.members if m.id == uid), None)

    def get_channel(self, cid):
        return next((c for c in self._salons if c.id == cid), None)

    async def fetch_channel(self, cid):
        c = self.get_channel(cid)
        if c is None:
            raise discord.NotFound(_Rep404(), "Unknown Channel")
        return c

    async def create_category(self, name, overwrites=None, reason="", **kw):
        self._refuser()
        c = Categorie(self, name)
        c.overwrites = overwrites or {}
        self._cats.append(c)
        self.crees.append(("categorie", name))
        return c

    async def create_text_channel(self, name, category=None, overwrites=None, reason="", **kw):
        self._refuser()
        if category is not None and len(category.channels) >= 50:
            raise discord.HTTPException(types.SimpleNamespace(status=400, reason="Bad Request"),
                                        "Maximum number of channels in category reached (50)")
        c = Salon(self, name, category)
        c.overwrites = overwrites or {}
        self._salons.append(c)
        self.crees.append(("salon", name))
        return c

    def ajoute(self, name, category=None, kind="texte"):
        c = Salon(self, name, category, kind)
        self._salons.append(c)
        return c

    def ajoute_cat(self, name):
        c = Categorie(self, name)
        self._cats.append(c)
        return c


class Rep:
    def __init__(self):
        self.fait, self.type = False, None
        self.envois, self.modales, self.editions = [], [], []

    def is_done(self):
        return self.fait

    async def send_message(self, content=None, **kw):
        self.fait, self.type = True, discord.InteractionResponseType.channel_message
        for f in [kw.get("file")] + list(kw.get("files") or []):
            if f is not None:
                try:
                    f.close()
                except Exception:
                    pass
        self.envois.append((content, kw))
        if content:
            TEXTES.append(str(content))

    async def defer(self, **kw):
        self.fait, self.type = True, discord.InteractionResponseType.deferred_message_update

    async def send_modal(self, modal):
        self.fait = True
        self.modales.append(modal)

    async def edit_message(self, **kw):
        self.fait, self.type = True, discord.InteractionResponseType.message_update
        self.editions.append(kw)


class Suivi:
    def __init__(self, itx):
        self.itx, self.envois, self.editions = itx, [], []

    async def send(self, content=None, **kw):
        self.envois.append((content, kw))
        if content:
            TEXTES.append(str(content))
        return Message(self.itx.channel, self.itx.guild.me, content, kw.get("view"),
                       ephemeral=bool(kw.get("ephemeral")))

    async def edit_message(self, mid, **kw):
        self.editions.append((mid, kw))


class Client:
    def __init__(self, cogs=None):
        self.cogs = cogs or {}
        self.user = types.SimpleNamespace(id=RYUK)

    def get_cog(self, nom):
        return self.cogs.get(nom)


class Itx:
    def __init__(self, guilde, salon, user, cogs=None, message=None, ephemere=False):
        self.guild, self.channel, self.user = guilde, salon, user
        self.client = Client(cogs)
        self.response = Rep()
        self.followup = Suivi(self)
        self.message = message or Message(salon, guilde.me, ephemeral=ephemere)
        self.data = {}
        self.filesize_limit = 10 * 1024 * 1024
        self.originale = None
        self.token, self.application_id = "jeton-%d" % id(self), REM

    async def original_response(self):
        self.originale = Message(self.channel, self.guild.me, ephemeral=True)
        return self.originale


def courir(coro):
    return asyncio.run(coro)


def _ids(vue):
    return [getattr(c, "custom_id", None) for c in vue.walk_children()
            if getattr(c, "custom_id", None)]


async def _instant(*a, **k):
    return None


import guild_features as gf  # noqa: E402
import outils_communs as oc  # noqa: E402
import cogs.welcome as w  # noqa: E402

oc.ETAT = TMP / "outils_communs.json"
#: La page et l'image de la quinzaine (📊・click-et-sub) : les vraies liraient
#: la clé dans data/, MyPuls et GetMySocial, à chaque oc.assurer de la suite.
URL_CLICS = "https://youl4b.com/infloww/liens?k=CLE-VA&c=lia"
IMAGES = []
IMAGE = {"png": b"\x89PNG-1", "alt": "Lia · quinzaine du 16/10 au 31/10"}


async def _fausse_image(guilde, bot, **periode):
    IMAGES.append(getattr(guilde, "id", None))
    return dict(IMAGE)


oc.url_clics = lambda: URL_CLICS
oc.image_clics = _fausse_image
#: La quinzaine du panneau (01/11) : la vraie lirait infloww_liens. Fixe ici :
#: le panneau ne change de quinzaine que dans la section 3b.
QUINZ_OCT = {"du": "2026-10-16", "au": "2026-10-31", "prec_du": "2026-10-01", "prec_au": "2026-10-15"}
oc._quinzaines_clics = lambda: dict(QUINZ_OCT)


def youcham(n_va=2, avec_outils=True):
    """YouCham tel qu'il est le 30/10 (catégories communes, all-download),
    plus `n_va` VA déjà arrivés et, si demandé, 🧰 OUTILS posé."""
    g = Guilde(YOUCHAM, "YouCham")
    txt = g.ajoute_cat("Salons textuels")
    g.archive = g.ajoute("⬇️・all-download", txt)
    g.ajoute("général", txt)
    g.rem = Membre(REM, "Rem", g, bot=True)
    g.members.append(g.rem)
    g.vas = []
    for i in range(n_va):
        m = Membre(7000 + i, f"va_{chr(97 + i)}", g)
        g.members.append(m)
        g.vas.append(m)
    g.staff = Membre(6000, "boss_staff", g)
    g.members.append(g.staff)
    if avec_outils:
        cat = g.ajoute_cat(oc.CATEGORIE)
        g.outils = {cle: g.ajoute(nom, cat) for cle, nom in oc.SALONS}
    return g


# ════════════════════════════════════════════════ 1. la liste ══
print("1. La liste des serveurs aux outils communs")
check("OUTILS_COMMUNS = {YouCham, You US, You FR}, sous-ensemble des serveurs US",
      gf.OUTILS_COMMUNS == {str(YOUCHAM), gf.YOU_US_GUILD_ID, gf.YOU_FR_GUILD_ID}
      and gf.OUTILS_COMMUNS <= gf.US_GUILD_IDS, gf.OUTILS_COMMUNS)
check("📊・click-et-sub : YouCham seul (You US et You FR n'ont pas ses chiffres)",
      gf.CLICS_ET_SUBS == {str(YOUCHAM)} and gf.clics_et_subs(YOUCHAM)
      and not any(gf.clics_et_subs(x) for x in (gf.YOU_US_GUILD_ID, gf.YOU_FR_GUILD_ID,
                                                YOUL4B, VA_IG, None)))
check("YouCham oui (id entier, texte, objet) ; Youl4b, Va IG et rien non",
      gf.outils_communs(YOUCHAM) and gf.outils_communs(str(YOUCHAM))
      and gf.outils_communs(types.SimpleNamespace(id=YOUCHAM))
      and not any(gf.outils_communs(x) for x in (YOUL4B, VA_IG, None, 0, "x")))
check("suffixes : -content seul sur YouCham, dossier complet sur Youl4b",
      w.suffixes_us(Guilde(YOUCHAM, "y")) == ("content",)
      and w.suffixes_us(Guilde(YOUL4B, "l")) == w.US_TICKET_SUFFIXES)
check("Youl4b garde ses 5 salons (+ le générateur) dans le tuple",
      w.US_TICKET_SUFFIXES[:5] == ("menu", "spoofer", "download", "numero-mail", "content"))
_src_oc = (BOT / "outils_communs.py").read_text(encoding="utf-8")
check("outils_communs ne recopie pas l'id de YouCham", str(YOUCHAM) not in _src_oc)


# ═══════════════════════════════════════════ 2. l'arrivée d'un VA ══
print("2. Arrivée : un salon -content, rangé, privé")
poses = []


def _pose(nom):
    async def f(bot, ch, *a, **k):
        poses.append((nom, ch.name))
        return True
    return f


_sauve_d = {k: getattr(w, k) for k in ("_ensure_us_menu", "_ensure_num_panel", "_ensure_dl_panel",
                                       "_ensure_spoof_panel", "_ensure_gdl_panel", "gdl_ouvert",
                                       "_membre_bot_admin", "load_pending", "save_pending",
                                       "load_welcome_config")}
_sleep = asyncio.sleep
try:
    for k in ("_ensure_us_menu", "_ensure_num_panel", "_ensure_dl_panel", "_ensure_spoof_panel",
              "_ensure_gdl_panel"):
        setattr(w, k, _pose(k))
    w.gdl_ouvert = lambda base: False
    w._membre_bot_admin = lambda g: getattr(g, "rem", None)
    w.load_pending = lambda: {}
    w.save_pending = lambda d: None
    w.load_welcome_config = lambda: {"auto_create_ticket_on_join": True}
    asyncio.sleep = _instant

    class _FauxWelcome:
        bot = None

        async def _accueillir(self, member, cfg):
            poses.append(("accueillir", member.name))

    g = youcham(n_va=0)
    nouveau = Membre(7100, "roucham_79944", g)
    g.members.append(nouveau)
    courir(w.Welcome.on_member_join(_FauxWelcome(), nouveau))
    crees = [x for x in g.crees]
    perso = [c for c in g.categories if oc.est_categorie_perso(c)]
    ct = oc.content_de(g, nouveau)
    check("YouCham : l'arrivée crée UNE catégorie 📁 SALONS PERSO et UN salon",
          crees == [("categorie", "📁 SALONS PERSO"), ("salon", "roucham_79944-content")], crees)
    check("le salon s'appelle <pseudo>-content (nom de _us_ticket_name) et vit dans SALONS PERSO",
          ct is not None and ct.name == w._us_ticket_name(nouveau, "content")
          and ct.category is perso[0], getattr(ct, "name", None))
    check("aucun panneau posé à l'arrivée (ni menu, ni numéro, ni spoofer, ni download)",
          not poses, poses)
    ow = ct.overwrites
    check("privé : @everyone ne voit pas ; le VA voit, écrit, joint",
          ow[g.default_role].view_channel is False and ow[nouveau].view_channel is True
          and ow[nouveau].send_messages is True and ow[nouveau].attach_files is True)
    check("Ryuk et Rem y ont leur règle (Rem y écrit la carte du numéro)",
          ow[g.me].send_messages is True and ow[g.rem].send_messages is True
          and ow[g.rem].view_channel is True)
    check("📁 SALONS PERSO cachée à @everyone",
          perso[0].overwrites[g.default_role].view_channel is False)
    cr, err = courir(w.create_us_tickets(g, nouveau))
    check("relancé : rien de plus (idempotent)", not cr and not err and len(g.crees) == 2,
          (cr, err, g.crees))

    # rangé par pseudo, un seul déplacement
    g = youcham(n_va=0)
    cat = courir(oc.categorie_perso(g))
    for n in ("aaa-content", "ccc-content", "eee-content"):
        g.ajoute(n, cat)
    for n, attendu in (("bbb", ["aaa", "bbb", "ccc", "eee"]), ("000", ["000", "aaa", "bbb", "ccc", "eee"]),
                       ("zzz", ["000", "aaa", "bbb", "ccc", "eee", "zzz"])):
        g.deplaces.clear()
        m = Membre(len(g.members) + 8000, n, g)
        g.members.append(m)
        courir(w.create_us_tickets(g, m))
        ordre = [c.name[:-len("-content")] for c in cat.text_channels]
        check(f"rangé par pseudo : {n} à sa place, un déplacement au plus",
              ordre == attendu and len(g.deplaces) <= 1, (ordre, g.deplaces))
    check("le dernier alphabétique n'est pas déplacé (déjà en fin)", not g.deplaces, g.deplaces)
    # un salon tout juste créé n'est pas encore dans le cache de discord.py
    g.deplaces.clear()
    hors_cache = Salon(g, "bbc-content", cat)
    hors_cache.position = 10 ** 6
    courir(oc.ranger_content(hors_cache))
    check("salon pas encore dans le cache : rangé quand même (après bbb)",
          g.deplaces == [("bbc-content", {"after": "bbb-content"})], g.deplaces)

    # débordement à 50
    g = youcham(n_va=0)
    cat1 = courir(oc.categorie_perso(g))
    for i in range(50):
        g.ajoute(f"plein{i:02d}-content", cat1)
    m = Membre(8800, "nouvelle_recrue", g)
    g.members.append(m)
    cr, err = courir(w.create_us_tickets(g, m))
    ct = oc.content_de(g, m)
    check("50 salons dans 📁 SALONS PERSO : « 📁 SALONS PERSO 2 » créée, le salon y va",
          not err and ct is not None and ct.category.name == "📁 SALONS PERSO 2"
          and len(cat1.channels) == 50, (err, getattr(getattr(ct, "category", None), "name", None)))
    m2 = Membre(8801, "deuxieme_recrue", g)
    g.members.append(m2)
    courir(w.create_us_tickets(g, m2))
    check("la suivante va aussi dans « … 2 » (pas de 3e catégorie)",
          oc.content_de(g, m2).category.name == "📁 SALONS PERSO 2"
          and sum(1 for c in g.categories if oc.est_categorie_perso(c)) == 2)

    # ancien dossier (roucham) : le -content rejoint SALONS PERSO, rien de recréé
    g = youcham(n_va=0)
    rc = Membre(7100, "roucham_79944", g)
    g.members.append(rc)
    dossier = g.ajoute_cat("roucham_79944")
    vieux = {s: g.ajoute(f"roucham_79944-{s}", dossier)
             for s in ("menu", "spoofer", "download", "numero-mail", "content")}
    vieux["content"].overwrites = {g.default_role: discord.PermissionOverwrite(view_channel=False),
                                   rc: discord.PermissionOverwrite(view_channel=True)}
    cr, err = courir(w.create_us_tickets(g, rc))
    check("ancien dossier : son -content rejoint 📁 SALONS PERSO, aucun salon créé",
          not cr and not err and oc.est_categorie_perso(vieux["content"].category)
          and not any(x[0] == "salon" for x in g.crees), (cr, err, g.crees))
    check("ancien dossier : le salon garde ses droits (pas de synchronisation)",
          vieux["content"].overwrites.get(rc) is not None)

    # pseudo changé : le -content à l'ancien nom est retrouvé par ses droits
    g = youcham(n_va=0)
    cat = courir(oc.categorie_perso(g))
    va = Membre(7200, "x0btc", g)
    g.members.append(va)
    ancien = g.ajoute("4vbtc-content", cat)
    ancien.overwrites = {g.default_role: discord.PermissionOverwrite(view_channel=False),
                         va: discord.PermissionOverwrite(view_channel=True), g.me:
                         discord.PermissionOverwrite(view_channel=True)}
    cr, err = courir(w.create_us_tickets(g, va))
    check("pseudo changé : le -content à l'ancien nom est le sien, aucun doublon",
          oc.content_de(g, va) is ancien and not cr, cr)
    manager = Membre(7201, "manager_x", g)
    g.members.append(manager)
    partage = g.ajoute("autre-content", cat)
    partage.overwrites = {va: discord.PermissionOverwrite(view_channel=True),
                          manager: discord.PermissionOverwrite(view_channel=True)}
    check("un -content à DEUX membres nommés n'est le salon d'aucun des deux par repli",
          oc.content_de(g, manager) is None)

    # Youl4b : toujours 5 salons
    gl = Guilde(YOUL4B, "Youl4b")
    ml = Membre(9100, "roucham_79944", gl)
    gl.members.append(ml)
    poses.clear()
    cr, err = courir(w.create_us_tickets(gl, ml))
    check("Youl4b : toujours le dossier de 5 salons, dans l'ordre",
          [c.name for c in gl.text_channels]
          == ["roucham_79944-" + s for s in ("menu", "spoofer", "download", "numero-mail", "content")]
          and gl.crees[0] == ("categorie", "roucham_79944"), [c.name for c in gl.text_channels])
    check("Youl4b : menu, numéro, download et spoofer posés comme avant",
          sorted(p[0] for p in poses) == ["_ensure_dl_panel", "_ensure_num_panel",
                                          "_ensure_spoof_panel", "_ensure_us_menu"], poses)
    check("Youl4b : aucune catégorie 📁 SALONS PERSO",
          not any(oc.est_categorie_perso(c) for c in gl.categories))

    # rattrapage des dossiers : rien sur YouCham
    g = youcham(n_va=1)
    cat = courir(oc.categorie_perso(g))
    c1 = g.ajoute("va_a-content", cat)
    c1.overwrites = {g.vas[0]: discord.PermissionOverwrite(view_channel=True)}
    b = courir(w.completer_dossiers_us(g, ("spoofer", "generateur-de-lien")))
    check("completer_dossiers_us sur YouCham : aucun -spoofer ni -generateur-de-lien",
          not b["crees"] and not any(x[0] == "salon" for x in g.crees), b)
finally:
    for k, v in _sauve_d.items():
        setattr(w, k, v)
    asyncio.sleep = _sleep


# ═══════════════════════════════════════ 3. 🧰 OUTILS et panneaux ══
print("3. Salons communs et panneaux")
import cogs.spoofer as spf  # noqa: E402
import cogs.telechargement as tl  # noqa: E402
import cogs.user as u  # noqa: E402

_sauve_e = {"emojis": (u.ensure_identity_emojis, u.ensure_reserve_emojis, u.ensure_action_emojis),
            "adm": w._membre_bot_admin}


async def _rien_emoji(*a, **k):
    return {}


class _FauxSpfCog:
    def __init__(self, bot):
        self.bot = bot
        self.en_cours = set()

    assurer_panneau = spf.Spoofer.assurer_panneau


class _FauxDlCog:
    def __init__(self, bot):
        self.bot = bot
        self.choix = {}
        self.livrees = []
        self.retenus = []

    def retenir(self, uid, pseudo, n):
        self.retenus.append((uid, pseudo, n))
        self.choix[uid] = (pseudo, n)
        return True

    def reserver(self, uid, pseudo):
        return ""

    def liberer(self, uid, pseudo):
        pass

    async def livrer(self, canal, username, combien, **kw):
        self.livrees.append((canal, username, combien, kw))


class _FauxBot:
    def __init__(self, guildes=()):
        self.user = types.SimpleNamespace(id=RYUK)
        self.guilds = list(guildes)
        self.vues = []
        self.cogs = {}

    def get_cog(self, n):
        return self.cogs.get(n)

    def add_view(self, v):
        self.vues.append(v)


_sauve_e["url"] = oc.url_clics
_sauve_e["image"] = oc.image_clics
try:
    u.ensure_identity_emojis = u.ensure_reserve_emojis = u.ensure_action_emojis = _rien_emoji
    asyncio.sleep = _instant
    oc.url_clics = lambda: URL_CLICS
    oc.image_clics = _fausse_image
    g = youcham(n_va=0, avec_outils=False)
    w._membre_bot_admin = lambda gg: getattr(gg, "rem", None)
    bot = _FauxBot([g])
    bot.cogs = {"Spoofer": _FauxSpfCog(bot), "Telechargement": _FauxDlCog(bot)}
    b1 = courir(oc.assurer(g, bot))
    cat = discord.utils.find(oc.est_categorie_outils, g.categories)
    noms = [c.name for c in cat.text_channels] if cat else []
    check("🧰 OUTILS créée avec ses 5 salons, dans l'ordre (📊・click-et-sub en dernier, 31/10)",
          cat is not None
          and noms == ["📋・menu", "📤・spoofer", "⬇️・download", "📱・numéro", "📊・click-et-sub"], noms)
    check("🧰 OUTILS placée en tête du serveur, une fois",
          g.categories[0] is cat and any(d[0] == "[cat] 🧰 OUTILS" for d in g.deplaces), g.deplaces)
    sal = {oc._cle(c.name): c for c in cat.text_channels}
    ok_droits = True
    for c in sal.values():
        o = c.overwrites[g.default_role]
        ok_droits &= (o.view_channel is True and o.read_message_history is True
                      and o.send_messages is False and o.add_reactions is False
                      and o.create_public_threads is False and o.create_private_threads is False
                      and o.send_messages_in_threads is False)
        ok_droits &= c.overwrites[g.me].send_messages is True
    check("lecture seule pour tous : voir, historique ; ni écrire, ni réagir, ni fil",
          ok_droits)
    check("Rem a sa règle dans 📱・numéro seulement",
          g.rem in sal["numero"].overwrites and all(g.rem not in sal[k].overwrites
                                                    for k in ("menu", "spoofer", "download",
                                                              "click-et-sub")))
    check("chaque salon commun est reconnu (et le bon outil)",
          all(oc.est_salon_outil(sal[k], k) for k in oc.CLES)
          and not oc.est_salon_outil(sal["menu"], "spoofer"))
    du_bot = lambda c: [m for m in c.messages if m.author.id == RYUK]  # noqa: E731
    check("menu : UN panneau, un bouton « 📋 Ouvrir mon menu », aucun texte",
          len(du_bot(sal["menu"])) == 1 and du_bot(sal["menu"])[0].content is None
          and oc.MENU_ID in oc._ids(du_bot(sal["menu"])[0])
          and not any(isinstance(x, discord.ui.TextDisplay) for x in oc.PanneauMenu().walk_children()))
    check("spoofer : UN panneau [🔢 5][📤 Spoofer]",
          len(du_bot(sal["spoofer"])) == 1
          and {"spf:qb:5", "spf:go:5"} <= oc._ids(du_bot(sal["spoofer"])[0]))
    check("download : UN panneau (compte + options)",
          len(du_bot(sal["download"])) == 1
          and {"dl:compte", "dl:tout", "dl:reels"} <= oc._ids(du_bot(sal["download"])[0]))
    check("numéro : pas posé par Ryuk (c'est Rem, cogs/numeros)", not du_bot(sal["numero"]))
    clics = du_bot(sal["click-et-sub"])
    check("click-et-sub : UN panneau, un bouton-lien vers la page Lia (clé des VA), aucun texte",
          len(clics) == 1 and clics[0].content is None and oc._urls(clics[0]) == {URL_CLICS}
          and not any(isinstance(x, discord.ui.TextDisplay) for x in oc.PanneauClics(URL_CLICS).walk_children()),
          [oc._urls(m) for m in clics])
    import liens_image as _li  # noqa: E402
    check("click-et-sub : l'image de la quinzaine dans le MÊME message, le bouton dessous (31/10)",
          [a.filename for a in clics[0].attachments] == [_li.NOM]
          and [c.type for c in clics[0].components] == [12, 1]
          and any(isinstance(x, discord.ui.MediaGallery) for x in clics[0].vue.walk_children()),
          ([a.filename for a in clics[0].attachments], [c.type for c in clics[0].components]))
    check("1er passage : bilan sans échec", not b1["rates"], b1)
    n_crees = len(g.crees)
    b2 = courir(oc.assurer(g, bot))
    check("2e passage : rien de créé, aucun panneau reposté",
          len(g.crees) == n_crees and not b2["panneaux"] and not b2["rates"]
          and all(len(du_bot(sal[k])) == 1 for k in ("menu", "spoofer", "download", "click-et-sub")), b2)
    # la clé de la page changée : l'ancien bouton mènerait à « Lien invalide »
    oc.url_clics = lambda: URL_CLICS.replace("CLE-VA", "CLE-NEUVE")
    b2b = courir(oc.assurer(g, bot))
    check("click-et-sub : clé changée, l'ancien panneau est remplacé par UN neuf",
          b2b["panneaux"] == ["click-et-sub"] and len(du_bot(sal["click-et-sub"])) == 1
          and oc._urls(du_bot(sal["click-et-sub"])[0]) == {URL_CLICS.replace("CLE-VA", "CLE-NEUVE")}, b2b)
    oc.url_clics = lambda: URL_CLICS
    courir(oc.assurer(g, bot))
    # l'heure pile : l'image est redessinée, le message reste le même
    pan = du_bot(sal["click-et-sub"])[0]
    n_ed, n_im = len(sal["click-et-sub"].edites), len(IMAGES)
    check("heure pile : l'image redessinée sur place (même message, pièce jointe remplacée)",
          courir(oc.maj_clics(sal["click-et-sub"], bot)) is True and len(IMAGES) == n_im + 1
          and sal["click-et-sub"].edites[n_ed:] == [pan.id] and len(du_bot(sal["click-et-sub"])) == 1
          and [a.filename for a in pan.attachments] == [_li.NOM], sal["click-et-sub"].edites[n_ed:])

    async def _image_ratee(guilde, bot, **periode):
        return {"erreur": "MyPuls n'a pas répondu"}
    oc.image_clics = _image_ratee
    n_ed = len(sal["click-et-sub"].edites)
    check("lecture ratée : l'image d'avant reste (aucune édition, pas de bouton seul)",
          courir(oc.maj_clics(sal["click-et-sub"], bot)) is False
          and len(sal["click-et-sub"].edites) == n_ed and [a.filename for a in pan.attachments] == [_li.NOM])
    oc.image_clics = _fausse_image
    # Discord ne liste pas les fichiers d'un message V2 dans attachments : la
    # galerie suffit à dire que l'image est là (relu sur YouCham le 31/10)
    pan.attachments = []
    n_im = len(IMAGES)
    courir(oc.assurer(g, bot))
    check("panneau avec sa galerie mais sans attachments (V2) : pas redessiné à chaque entretien",
          oc._porte_image(pan) and len(IMAGES) == n_im, len(IMAGES) - n_im)
    pan.components = [_ns_composant(c) for c in oc.PanneauClics(URL_CLICS).to_components()]
    courir(oc.assurer(g, bot))
    check("panneau sans image (d'avant) : l'entretien la lui ajoute, sans reposter",
          len(du_bot(sal["click-et-sub"])) == 1 and du_bot(sal["click-et-sub"])[0] is pan
          and [a.filename for a in pan.attachments] == [_li.NOM] and oc._porte_image(pan))
    check("_porte_image : l'adresse Discord d'une galerie (cdn …/quinzaine_lia.png?ex=…)",
          oc._porte_image(types.SimpleNamespace(attachments=[], components=[types.SimpleNamespace(
              items=[types.SimpleNamespace(media=types.SimpleNamespace(
                  url="https://cdn.discordapp.com/attachments/1/2/quinzaine_lia.png?ex=6ae7&is=1"))],
              children=[], components=[])]))
          and not oc._porte_image(types.SimpleNamespace(attachments=[], components=[])))
    check("salon_outil : le 📊・click-et-sub de YouCham ; rien ailleurs",
          oc.salon_outil(g, "click-et-sub") is sal["click-et-sub"]
          and oc.salon_outil(Guilde(YOUL4B, "l"), "click-et-sub") is None)
    # état perdu (data/ repartie de zéro) : le panneau est retrouvé dans le salon
    oc.ETAT.unlink()
    b3 = courir(oc.assurer(g, bot))
    check("état perdu : le panneau du menu est retrouvé en relisant le salon, pas reposté",
          len(du_bot(sal["menu"])) == 1 and not b3["panneaux"], b3)
    # panneau supprimé à la main : reposé, une fois
    du_bot(sal["menu"])[0].channel.messages.clear()
    b4 = courir(oc.assurer(g, bot))
    check("panneau supprimé à la main : reposé une fois",
          b4["panneaux"] == ["menu"] and len(du_bot(sal["menu"])) == 1, b4)
    check("Youl4b : aucun salon commun créé", not courir(oc.assurer(Guilde(YOUL4B, "l"), bot))["crees"])
    # You US et You FR (10/11/2026) : les quatre outils de YouCham, sans son
    # 📊・click-et-sub -- la page de Lia est celle des VA de YouCham.
    _n_img = len(IMAGES)
    for _gid_y, _nom_y in ((int(gf.YOU_US_GUILD_ID), "You US"), (int(gf.YOU_FR_GUILD_ID), "You FR")):
        gy = Guilde(_gid_y, _nom_y)
        gy.rem = Membre(REM, "Rem", gy, bot=True)
        gy.members.append(gy.rem)
        by = courir(oc.assurer(gy, bot))
        caty = discord.utils.find(oc.est_categorie_outils, gy.categories)
        nomsy = [c.name for c in caty.text_channels] if caty else []
        check(f"{_nom_y} : 🧰 OUTILS avec quatre salons, SANS 📊・click-et-sub",
              nomsy == ["📋・menu", "📤・spoofer", "⬇️・download", "📱・numéro"] and not by["rates"],
              (nomsy, by))
        saly = {oc._cle(c.name): c for c in caty.text_channels}
        check(f"{_nom_y} : panneaux du menu, du spoofer et du download posés ; le numéro attend Rem",
              by["panneaux"] == ["menu", "spoofer", "download"]
              and all(len(du_bot(saly[k])) == 1 for k in ("menu", "spoofer", "download"))
              and not du_bot(saly["numero"]) and gy.rem in saly["numero"].overwrites, by)
        check(f"{_nom_y} : salons_de / cles_de sans click-et-sub, salon_outil ne le trouve pas",
              oc.cles_de(gy) == ("menu", "spoofer", "download", "numero")
              and oc.salon_outil(gy, "click-et-sub") is None
              and oc.salon_outil(gy, "menu") is saly["menu"])
        # un « click-et-sub » créé à la main dans 🧰 OUTILS n'est pas un outil ici :
        # le tour de l'heure n'y pose pas l'image des VA de YouCham
        _main = gy.ajoute("📊・click-et-sub", caty)
        check(f"{_nom_y} : un click-et-sub créé à la main n'est PAS reconnu (aucune image de Lia)",
              not oc.est_salon_outil(_main) and oc.salon_outil(gy, "click-et-sub") is None)
        _nc = len(gy.crees)
        by2 = courir(oc.assurer(gy, bot))
        check(f"{_nom_y} : 2e passage, rien de créé ni reposté",
              len(gy.crees) == _nc and not by2["panneaux"] and not by2["rates"]
              and not _main.messages, by2)
    check("You US / You FR : aucune image de la quinzaine de Lia dessinée", len(IMAGES) == _n_img,
          len(IMAGES) - _n_img)
    check("YouCham garde ses cinq salons (salons_de)",
          oc.cles_de(g) == oc.CLES and oc.CLES[-1] == oc.CLE_CLICS == "click-et-sub")
    # « 🔗 Lien » sous le menu (12/12/2026) : là où les VA ont des liens JB (You FR).
    import liens_jb_fr as _lj  # noqa: E402
    import tempfile as _tf  # noqa: E402
    import safe_json  # noqa: E402
    _lj.ETAT = pathlib.Path(_tf.mkdtemp(prefix="tst_ocm_lien_")) / "liens_jb_fr.json"
    _lj.creer = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("aucun lien créé depuis un essai"))
    gfr, gus = Guilde(int(gf.YOU_FR_GUILD_ID), "You FR"), Guilde(int(gf.YOU_US_GUILD_ID), "You US")
    check("avec_lien : You FR oui, You US et YouCham non",
          oc.avec_lien(gfr) and not oc.avec_lien(gus) and not oc.avec_lien(g))
    courir(oc.assurer(gfr, bot)); courir(oc.assurer(gus, bot))
    _menu = lambda gg: oc.salon_outil(gg, "menu")  # noqa: E731
    _pfr = du_bot(_menu(gfr))
    check("You FR : UN panneau, « Ouvrir mon menu », « Lien OpenScale » puis « Lien GetMySocial », aucun texte",
          len(_pfr) == 1 and _ids(_pfr[0].vue) == [oc.MENU_ID, oc.LIEN_ID, oc.LIEN_GMS_ID]
          and len(_pfr[0].vue.children) == 3
          and [c.label for c in _pfr[0].vue.walk_children() if getattr(c, "custom_id", None)]
          == ["Ouvrir mon menu", "Lien OpenScale", "Lien GetMySocial"]
          and not any(isinstance(x, discord.ui.TextDisplay) for x in _pfr[0].vue.walk_children()),
          _ids(_pfr[0].vue) if _pfr else None)
    check("You US et YouCham : pas de bouton Lien",
          oc.LIEN_ID not in oc._ids(du_bot(_menu(gus))[0]) and oc.LIEN_ID not in oc._ids(du_bot(sal["menu"])[0]))
    # panneau posé AVANT le bouton : modifié, jamais reposté
    _c = _menu(gfr)
    _c.messages.clear()
    _vieux = Message(_c, types.SimpleNamespace(id=RYUK), view=oc.PanneauMenu())
    _c.messages.append(_vieux)
    oc._noter(gfr.id, "menu", _vieux.id)
    _b = courir(oc.assurer(gfr, bot))
    check("panneau d'avant : le bouton Lien y est AJOUTÉ par modification, rien de reposté",
          du_bot(_c) == [_vieux] and oc.LIEN_ID in oc._ids(_vieux) and _vieux.id in _c.edites
          and "menu" not in _b["panneaux"], (_b, oc._ids(_vieux)))
    _ne = len(_c.edites)
    courir(oc.assurer(gfr, bot))
    check("passage suivant : panneau ni modifié ni reposté", len(_c.edites) == _ne and du_bot(_c) == [_vieux])
    oc.ETAT.unlink()
    courir(oc.assurer(gfr, bot))
    check("état perdu : panneau retrouvé dans le salon, bouton Lien gardé, pas de second",
          du_bot(_c) == [_vieux] and oc.LIEN_ID in oc._ids(_vieux))

    class _Rep:
        def __init__(self):
            self.envois = []

        async def send_message(self, content=None, **kw):
            self.envois.append((content, kw))

        async def send(self, content=None, **kw):
            self.envois.append((content, kw))

    def _clic(membre):
        r = _Rep()
        courir(oc.montrer_lien(types.SimpleNamespace(guild=gfr, user=membre, response=r, followup=r)))
        return r.envois

    _role = lambda n: types.SimpleNamespace(name=n)  # noqa: E731
    safe_json.write(_lj.ETAT, {"liens": {
        "71:amelia": {"public_url": "https://getmysocial.com/ameliapeachy", "shortcode": "ameliapeachy"},
        "71:emma": {"public_url": "https://getmysocial.com/emmapeachy", "shortcode": "emmapeachy"},
        "71:lola": {"public_url": "https://getmysocial.com/lolapeachy", "shortcode": "lolapeachy"},
        "71:alicia": {"public_url": "https://getmysocial.com/aliciapeachy", "shortcode": "aliciapeachy"}}})
    safe_json.write(_lj.ETAT.parent / "liens_preess_fr.json",
                    {"adresses": {"ameliapeachy": "https://preess.me/ameliapeachy",
                                  "lolapeachy": "https://preess.me/lolapeachy"}})
    va = Membre(71, "faxx103", gfr)
    va.roles = [_role("Amelia")]
    e = _clic(va)
    check("clic « 🔗 Lien », un rôle : SON lien seul dans le message (copie preess), éphémère, sans aperçu",
          e == [("https://preess.me/ameliapeachy", {"ephemeral": True, "suppress_embeds": True})], e)
    va.roles = [_role("Lola"), _role("Emma")]
    e = _clic(va)
    # 15/12/2026 (« si on en a plusieurs, ça lui propose […] select la modèle ») :
    # plusieurs models, le choix d'abord, dans l'ordre des models du serveur
    # 16/12/2026 : boutons persistants (oc.ChoixModel enveloppe le Select)
    _dyn = [i for i in ((e[0][1].get("view").children) if e and e[0][1].get("view") else [])
            if isinstance(i, oc.ChoixModel)]
    _sel = [d.item for d in _dyn]
    check("deux rôles : le choix de la model d'abord (Emma puis Lola), éphémère",
          len(e) == 1 and e[0][1].get("ephemeral") is True and len(_sel) == 1
          and [o.value for o in _sel[0].options] == ["emma", "lola"], e)
    if _sel:
        check("choix de la model : persistant (custom_id fixe, vue sans délai)",
              _sel[0].custom_id == "pl:choix" and e[0][1]["view"].timeout is None, _sel[0].custom_id)
        _r2 = _Rep()
        courir(_dyn[0].callback(types.SimpleNamespace(guild=gfr, user=va, response=_r2, followup=_r2,
                                                      data={"values": ["lola"]})))
        check("model choisie : SON lien seul (sans copie → adresse GetMySocial pour Emma, preess pour Lola)",
              _r2.envois == [("https://preess.me/lolapeachy", {"ephemeral": True, "suppress_embeds": True})],
              _r2.envois)
    va.roles = []
    e = _clic(va)
    check("aucun rôle de model : ses quatre liens", len(e) == 4 and e[0][0] == "https://preess.me/ameliapeachy", e)
    autre = Membre(72, "nouveau", gfr)
    autre.roles = [_role("Amelia")]
    e = _clic(autre)
    check("VA sans lien : refus court, éphémère",
          e == [(oc.PAS_DE_LIEN, {"ephemeral": True})], e)
    check("aucun montant dans ce que montre le bouton",
          not any(ch in (c or "") for c, _k in _clic(va) for ch in "$€"))

    vue = oc.PanneauMenu()
    check("bouton du menu : vue persistante (custom_id fixe, sans délai)",
          vue.is_persistent() and _ids(vue) == [oc.MENU_ID])
    check("avec le lien : vue persistante, deux boutons",
          oc.PanneauMenu(lien=True).is_persistent()
          and _ids(oc.PanneauMenu(lien=True)) == [oc.MENU_ID, oc.LIEN_ID, oc.LIEN_GMS_ID])
    # le cog Outils l'enregistre au démarrage et lance l'entretien
    import cogs.outils as co  # noqa: E402

    class _Boucle:
        def __init__(self):
            self.lance = False

        def start(self):
            self.lance = True

    fo = types.SimpleNamespace(bot=_FauxBot(), _entretien=_Boucle(), _numeros=_Boucle(),
                               _outils_communs=_Boucle(), _clics_quinzaine=_Boucle())
    courir(co.Outils.cog_load(fo))
    check("cog Outils : bouton du menu rattaché au démarrage (add_view) et entretien lancé",
          any(isinstance(v, oc.PanneauMenu) for v in fo.bot.vues) and fo._outils_communs.lance)
    check("cog Outils : la vue rattachée sert aussi « 🔗 Lien »",
          any(isinstance(v, oc.PanneauMenu) and oc.LIEN_ID in _ids(v) for v in fo.bot.vues))
    check("cog Outils : l'image de la quinzaine redessinée à chaque heure pile, heure de Paris",
          fo._clics_quinzaine.lance and len(co.Outils._clics_quinzaine.time) == 24
          and all(t_.minute == 0 and str(t_.tzinfo) == "Europe/Paris" for t_ in co.Outils._clics_quinzaine.time))
    _maj_vus = []
    _vraie_maj = oc.maj_clics

    async def _fausse_maj(canal, bb, message=None):
        _maj_vus.append(canal.guild.id)
        return True
    oc.maj_clics = _fausse_maj
    try:
        courir(co.Outils._clics_quinzaine.coro(types.SimpleNamespace(
            bot=_FauxBot([Guilde(YOUL4B, "l"), g, Guilde(VA_IG, "v")]))))
    finally:
        oc.maj_clics = _vraie_maj
    check("heure pile : YouCham seul (son 📊・click-et-sub)", _maj_vus == [YOUCHAM], _maj_vus)
    vus = []
    _assurer = oc.assurer

    async def _faux_assurer(gg, bb):
        vus.append(gg.id)
        return {}
    oc.assurer = _faux_assurer
    try:
        courir(co.Outils._outils_communs.coro(types.SimpleNamespace(
            bot=_FauxBot([Guilde(YOUL4B, "l"), Guilde(YOUCHAM, "y"), Guilde(VA_IG, "v")]))))
    finally:
        oc.assurer = _assurer
    check("entretien des outils communs : YouCham seul", vus == [YOUCHAM], vus)
finally:
    u.ensure_identity_emojis, u.ensure_reserve_emojis, u.ensure_action_emojis = _sauve_e["emojis"]
    w._membre_bot_admin = _sauve_e["adm"]
    oc.url_clics = _sauve_e["url"]
    oc.image_clics = _sauve_e["image"]
    asyncio.sleep = _sleep


# ═════════════ 3b. la quinzaine finie reste dans le 📊・click-et-sub (01/11) ══
# Propriétaire, 01/11/2026, devant « 01/11 → 01/11 · quinzaine en cours », tout
# à 0 : « ça doit faire un repost ... comment ils font pour voir combien de
# subs ils ont fait pour la période d'avant sans cliquer ; garde une trace de
# la période d'avant, toujours ».
print("3b. Changement de quinzaine : la finie reste, un panneau neuf dessous")
import datetime as _dtq  # noqa: E402
from zoneinfo import ZoneInfo as _ZIq  # noqa: E402

import liens_image as _liq  # noqa: E402

QUINZ_NOV = {"du": "2026-11-01", "au": "2026-11-01", "prec_du": "2026-10-16", "prec_au": "2026-10-31"}
NOM_OCT = _liq.nom_archive("2026-10-16", "2026-10-31")
_PARIS = _ZIq("Europe/Paris")
PERIODE = {"q": QUINZ_OCT}
HEURE = {"t": _dtq.datetime(2026, 10, 31, 23, 0, tzinfo=_PARIS)}
DESSINS = []        # (du, au, terminee) de chaque image demandée
RATEES = set()      # « finie » / « cours » : ce genre d'image ne se fait pas


def _a(j, h, mi=0, s=0):
    """Une heure de Paris, le jour `j` (« 2026-11-01 »)."""
    d = _dtq.date.fromisoformat(j)
    return _dtq.datetime(d.year, d.month, d.day, h, mi, s, tzinfo=_PARIS)


async def _image_periode(guilde, bot, du=None, au=None, terminee=False):
    DESSINS.append((du, au, terminee))
    await _sleep(0)         # rend la main : l'essai de concurrence en a besoin
    if ("finie" if terminee else "cours") in RATEES:
        return {"erreur": "MyPuls n'a pas répondu"}
    return {"png": b"\x89PNG-q",
            "alt": "Lia · quinzaine %sdu %s au %s" % ("terminée " if terminee else "", du, au)}


def _salon_clics(q=None, t=None):
    """Un YouCham neuf, son 📊・click-et-sub, un faux bot ; l'état vidé."""
    if oc.ETAT.exists():
        oc.ETAT.unlink()
    oc._DITS.clear()
    RATEES.clear()
    PERIODE["q"], HEURE["t"] = q or QUINZ_OCT, t or _a("2026-10-31", 23)
    gq = youcham(n_va=0)
    return gq, gq.outils["click-et-sub"], _FauxBot([gq])


def _etat_q():
    return oc._etat().get(str(YOUCHAM)) or {}


def _du_bot(c):
    return [m for m in c.messages if m.author.id == RYUK]


def _vivants(c):
    return [m for m in _du_bot(c) if oc._vivant(m)]


def _archives(c):
    return [m for m in _du_bot(c) if not oc._vivant(m)]


def _est_archive(m, nom=NOM_OCT):
    """Une archive : l'image de la quinzaine finie, seule (galerie), sans
    bouton ni lien, sous son nom à elle ; toujours dans le salon."""
    return (not m.supprime and m in m.channel.messages and not oc._urls(m)
            and [c.type for c in m.components] == [12]
            and [a.filename for a in m.attachments] == [nom] and oc._porte_fichier(m, nom)
            and not oc._porte_image(m))


def _alt(m):
    return [it.description for x in m.vue.walk_children() if isinstance(x, discord.ui.MediaGallery)
            for it in x.items]


@contextlib.contextmanager
def _journal():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        yield out


def _refus(*a, **k):
    raise discord.HTTPException(types.SimpleNamespace(status=500, reason="Internal Server Error"),
                                "Discord en panne")


async def _refuse(*a, **k):
    _refus()


_sauve_q = {k: getattr(oc, k) for k in ("_quinzaines_clics", "_maintenant", "image_clics", "url_clics", "ETAT")}
try:
    oc.ETAT = TMP / "outils_communs_quinzaine.json"
    oc._quinzaines_clics = lambda: dict(PERIODE["q"])
    oc._maintenant = lambda: HEURE["t"]
    oc.image_clics = _image_periode
    oc.url_clics = lambda: URL_CLICS

    check("archive : PanneauArchive = l'image seule, ni bouton ni texte",
          [type(x).__name__ for x in oc.PanneauArchive(NOM_OCT, "x").walk_children()] == ["MediaGallery"]
          and not oc._urls(types.SimpleNamespace(components=[_ns_composant(c) for c in
                                                              oc.PanneauArchive(NOM_OCT, "x").to_components()])))

    # ── la pose, puis l'heure pile dans la même quinzaine
    g, sal, bot = _salon_clics()
    n_d = len(DESSINS)
    r = courir(oc._assurer_clics(sal, bot))
    vieux = _vivants(sal)[0] if _vivants(sal) else None
    check("pose : UN panneau sur la quinzaine en cours, sa quinzaine notée",
          r == 1 and vieux is not None and _du_bot(sal) == [vieux]
          and DESSINS[n_d:] == [("2026-10-16", "2026-10-31", False)]
          and _etat_q().get("click-et-sub") == vieux.id and _etat_q().get(oc.DU_CLICS) == "2026-10-16",
          (DESSINS[n_d:], _etat_q()))
    n_ed = len(sal.edites)
    check("même quinzaine : l'image redessinée sur place, rien de posté, aucune archive",
          courir(oc.maj_clics(sal, bot)) is True and sal.edites[n_ed:] == [vieux.id]
          and _du_bot(sal) == [vieux] and not _etat_q().get(oc.ARCHIVE_CLICS))

    # ── le 01/11 à minuit : la quinzaine change
    PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 0)
    n_d = len(DESSINS)
    with _journal() as j:
        r = courir(oc.maj_clics(sal, bot))
    vv = _vivants(sal)
    neuf = vv[0] if len(vv) == 1 else None
    check("01/11 : l'ancien panneau DEVIENT l'archive du 16/10 au 31/10 (image seule, sans bouton)",
          r is True and _est_archive(vieux) and _archives(sal) == [vieux]
          and any("terminée du 2026-10-16 au 2026-10-31" in (a_ or "") for a_ in _alt(vieux)),
          ([c.type for c in vieux.components], [a.filename for a in vieux.attachments], _alt(vieux)))
    check("01/11 : un panneau neuf posé DESSOUS (quinzaine en cours + 📊 Statistiques)",
          neuf is not None and neuf is not vieux and _du_bot(sal) == [vieux, neuf]
          and oc._urls(neuf) == {URL_CLICS} and oc._porte_image(neuf)
          and [a.filename for a in neuf.attachments] == [_liq.NOM], [m.id for m in _du_bot(sal)])
    check("01/11 : archive dessinée du 16/10 au 31/10 « terminée », le neuf sur le 01/11",
          sorted(DESSINS[n_d:]) == [("2026-10-16", "2026-10-31", True), ("2026-11-01", "2026-11-01", False)],
          DESSINS[n_d:])
    check("01/11 : état noté (panneau neuf, sa quinzaine, l'archive : id, du, au)",
          neuf is not None and _etat_q().get("click-et-sub") == neuf.id
          and _etat_q().get(oc.DU_CLICS) == "2026-11-01"
          and _etat_q().get(oc.ARCHIVE_CLICS) == {"id": vieux.id, "du": "2026-10-16", "au": "2026-10-31"},
          _etat_q())
    check("01/11 : le changement est dit dans le journal", "gardee dans le salon" in j.getvalue(), j.getvalue())

    # ── l'archive suit MyPuls jusqu'au tour de midi, puis ne bouge plus
    HEURE["t"] = _a("2026-11-01", 11)
    n_ed, n_d = len(sal.edites), len(DESSINS)
    check("01/11 11h : l'archive redessinée (MyPuls rattrape la veille), le panneau aussi, rien de posté",
          courir(oc.maj_clics(sal, bot)) is True and sorted(sal.edites[n_ed:]) == sorted([vieux.id, neuf.id])
          and ("2026-10-16", "2026-10-31", True) in DESSINS[n_d:] and _du_bot(sal) == [vieux, neuf]
          and _est_archive(vieux), (sal.edites[n_ed:], DESSINS[n_d:]))
    HEURE["t"] = _a("2026-11-01", 12, 0, 4)
    n_ed = len(sal.edites)
    check("01/11 12h00 (le tour de midi) : l'archive encore redessinée",
          courir(oc.maj_clics(sal, bot)) is True and vieux.id in sal.edites[n_ed:], sal.edites[n_ed:])
    for t_ in (_a("2026-11-01", 13), _a("2026-11-02", 9)):
        HEURE["t"] = t_
        n_ed, n_d = len(sal.edites), len(DESSINS)
        r = courir(oc.maj_clics(sal, bot))
        check(f"après midi ({t_:%d/%m %Hh}) : l'archive ne bouge plus, seul le panneau est redessiné",
              r is True and sal.edites[n_ed:] == [neuf.id] and not any(x[2] for x in DESSINS[n_d:])
              and _est_archive(vieux), (sal.edites[n_ed:], DESSINS[n_d:]))

    # ── l'entretien ne retire jamais l'archive
    n_ed = len(sal.edites)
    check("entretien : l'archive n'est jamais retirée, un seul panneau vivant, rien de redessiné",
          courir(oc._assurer_clics(sal, bot)) == 0 and _du_bot(sal) == [vieux, neuf]
          and _est_archive(vieux) and sal.edites[n_ed:] == [])
    oc.url_clics = lambda: URL_CLICS.replace("CLE-VA", "CLE-NEUVE")
    try:
        r = courir(oc._assurer_clics(sal, bot))
    finally:
        oc.url_clics = lambda: URL_CLICS
    vv = _vivants(sal)
    check("entretien, clé changée : le panneau vivant remplacé, l'archive reste (et reste notée)",
          r == 1 and len(vv) == 1 and vv[0] is not neuf and neuf.supprime and _est_archive(vieux)
          and _du_bot(sal) == [vieux, vv[0]] and _etat_q().get(oc.DU_CLICS) == "2026-11-01"
          and (_etat_q().get(oc.ARCHIVE_CLICS) or {}).get("id") == vieux.id, _etat_q())

    # ── premier passage après ce correctif : aucune quinzaine notée (le cas du 01/11)
    def _panneau_d_avant(sal_):
        """Le panneau tel que le bot le laissait avant ce correctif, déjà sur le 01/11."""
        return courir(sal_.send(view=oc.PanneauClics(URL_CLICS, _liq.NOM, "Lia · quinzaine du 01/11 au 01/11"),
                                files=[discord.File(io.BytesIO(b"x"), filename=_liq.NOM)]))

    g, sal, bot = _salon_clics(QUINZ_NOV, _a("2026-11-01", 1))
    vieux = _panneau_d_avant(sal)
    oc._noter(YOUCHAM, "click-et-sub", vieux.id)        # l'état d'avant : pas de quinzaine
    r = courir(oc.maj_clics(sal, bot))
    vv = _vivants(sal)
    check("1er passage sans quinzaine notée (01/11) : le panneau devient l'archive du 16/10 au 31/10",
          r is True and _est_archive(vieux) and len(vv) == 1 and _du_bot(sal) == [vieux, vv[0]]
          and _etat_q().get(oc.DU_CLICS) == "2026-11-01" and _etat_q().get("click-et-sub") == vv[0].id
          and _etat_q().get(oc.ARCHIVE_CLICS) == {"id": vieux.id, "du": "2026-10-16", "au": "2026-10-31"},
          _etat_q())
    g, sal, bot = _salon_clics(QUINZ_NOV, _a("2026-11-01", 1))
    vieux = _panneau_d_avant(sal)
    r = courir(oc._assurer_clics(sal, bot))
    vv = _vivants(sal)
    check("1er passage par l'entretien (démarrage), rien de noté : même chose, sans attendre l'heure pile",
          r == 0 and _est_archive(vieux) and len(vv) == 1 and _du_bot(sal) == [vieux, vv[0]]
          and _etat_q().get(oc.DU_CLICS) == "2026-11-01", _etat_q())
    oc.ETAT.unlink()
    n = len(sal.messages)
    r, r2 = courir(oc._assurer_clics(sal, bot)), courir(oc.maj_clics(sal, bot))
    check("état perdu ensuite : l'archive est relue dans le salon (nom d'image), pas de seconde archive",
          r == 0 and r2 is True and len(sal.messages) == n and _archives(sal) == [vieux]
          and len(_vivants(sal)) == 1 and _etat_q().get(oc.DU_CLICS) == "2026-11-01",
          (r, r2, len(sal.messages) - n, _etat_q()))

    # ── un échec ne perd rien, et se réessaie
    g, sal, bot = _salon_clics()
    courir(oc._assurer_clics(sal, bot))
    vieux = _vivants(sal)[0]
    comps, pj = list(vieux.components), [a.filename for a in vieux.attachments]
    PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 0)
    sal.send = _refuse
    n_ed = len(sal.edites)
    with _journal() as j:
        r1, r2 = courir(oc.maj_clics(sal, bot)), courir(oc.maj_clics(sal, bot))
    check("envoi refusé : l'ancien panneau tel quel, ni archive ni quinzaine notée",
          r1 is False and r2 is False and _du_bot(sal) == [vieux] and vieux.components == comps
          and [a.filename for a in vieux.attachments] == pj and oc._vivant(vieux) and sal.edites[n_ed:] == []
          and _etat_q().get(oc.DU_CLICS) == "2026-10-16" and _etat_q().get("click-et-sub") == vieux.id
          and not _etat_q().get(oc.ARCHIVE_CLICS), _etat_q())
    check("envoi refusé : la cause dite UNE fois sur deux tours",
          j.getvalue().count("panneau neuf refuse") == 1, j.getvalue())
    del sal.send
    r = courir(oc.maj_clics(sal, bot))
    check("envoi refusé : réessayé au tour suivant, et réussi",
          r is True and _est_archive(vieux) and len(_vivants(sal)) == 1
          and _etat_q().get(oc.DU_CLICS) == "2026-11-01", _etat_q())

    g, sal, bot = _salon_clics()
    courir(oc._assurer_clics(sal, bot))
    vieux = _vivants(sal)[0]
    PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 0)
    vieux.edit = _refuse
    with _journal() as j:
        r = courir(oc.maj_clics(sal, bot))
    check("archivage refusé : le neuf est retiré (jamais deux panneaux vivants), l'ancien intact",
          r is False and _du_bot(sal) == [vieux] and oc._vivant(vieux) and oc._porte_image(vieux)
          and _etat_q().get(oc.DU_CLICS) == "2026-10-16" and not _etat_q().get(oc.ARCHIVE_CLICS)
          and "non archive" in j.getvalue(), (j.getvalue(), _etat_q()))
    del vieux.edit
    r = courir(oc.maj_clics(sal, bot))
    check("archivage refusé : réessayé au tour suivant, et réussi",
          r is True and _est_archive(vieux) and len(_vivants(sal)) == 1, _etat_q())

    for genre in ("finie", "cours"):
        g, sal, bot = _salon_clics()
        courir(oc._assurer_clics(sal, bot))
        vieux = _vivants(sal)[0]
        PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 0)
        RATEES.add(genre)
        n_ed = len(sal.edites)
        with _journal() as j:
            r = courir(oc.maj_clics(sal, bot))
        check(f"image {genre} impossible : rien ne bouge (ni envoi, ni archive), la cause est dite",
              r is False and _du_bot(sal) == [vieux] and oc._vivant(vieux) and sal.edites[n_ed:] == []
              and _etat_q().get(oc.DU_CLICS) == "2026-10-16" and "impossible" in j.getvalue(),
              (j.getvalue(), sal.edites[n_ed:]))
        RATEES.clear()
        r = courir(oc.maj_clics(sal, bot))
        check(f"image {genre} impossible : réessayé au tour suivant, et réussi",
              r is True and _est_archive(vieux) and len(_vivants(sal)) == 1)

    # ── l'état écrit à moitié pointe l'archive : rien n'est retourné deux fois
    g, sal, bot = _salon_clics()
    courir(oc._assurer_clics(sal, bot))
    vieux = _vivants(sal)[0]
    PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 0)
    courir(oc.maj_clics(sal, bot))
    neuf = _vivants(sal)[0]
    oc._noter_valeurs(YOUCHAM, {"click-et-sub": vieux.id, oc.DU_CLICS: "2026-10-16", oc.ARCHIVE_CLICS: None})
    n = len(sal.messages)
    r = courir(oc.maj_clics(sal, bot))
    check("état écrit à moitié (il pointe l'archive) : rien n'est posté ni retourné",
          r is False and len(sal.messages) == n and _est_archive(vieux) and _vivants(sal) == [neuf])
    r = courir(oc._assurer_clics(sal, bot))
    check("… l'entretien retrouve le panneau et voit l'archive dans le salon : pas de seconde archive",
          r == 0 and len(sal.messages) == n and _archives(sal) == [vieux] and _vivants(sal) == [neuf]
          and _etat_q().get("click-et-sub") == neuf.id and _etat_q().get(oc.DU_CLICS) == "2026-11-01",
          _etat_q())

    # ── l'entretien du démarrage et l'heure pile en même temps : un seul tour
    g, sal, bot = _salon_clics()
    courir(oc._assurer_clics(sal, bot))
    vieux = _vivants(sal)[0]
    PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 0)

    async def _ensemble():
        return await asyncio.gather(oc._assurer_clics(sal, bot), oc.maj_clics(sal, bot))
    courir(_ensemble())
    check("entretien et heure pile ensemble : UN panneau neuf, UNE archive",
          len(_vivants(sal)) == 1 and _archives(sal) == [vieux] and _est_archive(vieux),
          [(m.id, oc._vivant(m)) for m in _du_bot(sal)])

    # ── la quinzaine illisible : rien ne bouge
    g, sal, bot = _salon_clics()
    courir(oc._assurer_clics(sal, bot))
    vieux = _vivants(sal)[0]
    n_ed = len(sal.edites)

    def _illisible():
        raise RuntimeError("infloww_liens illisible")
    oc._quinzaines_clics = _illisible
    with _journal() as j:
        r1, r2 = courir(oc.maj_clics(sal, bot)), courir(oc.maj_clics(sal, bot))
    oc._quinzaines_clics = lambda: dict(PERIODE["q"])
    check("quinzaine illisible : le panneau laissé tel quel, la cause dite une fois",
          r1 is False and r2 is False and _du_bot(sal) == [vieux] and sal.edites[n_ed:] == []
          and j.getvalue().count("quinzaine de la page Lia illisible") == 1, j.getvalue())

    # ── le panneau vivant disparu AVANT le changement de quinzaine (relecture
    # du 01/11) : maj_clics ne le relit plus à minuit et laisse faire
    # l'entretien, qui posait un neuf et notait le 01/11 -- la quinzaine du
    # 16 au 31/10 perdue sans une ligne au journal.
    g, sal, bot = _salon_clics()
    courir(oc._assurer_clics(sal, bot))
    courir(_vivants(sal)[0].delete())                   # retiré à la main le 31/10
    PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 0)
    with _journal() as j:
        r1 = courir(oc.maj_clics(sal, bot))
    HEURE["t"] = _a("2026-11-01", 3)
    n_d = len(DESSINS)
    with _journal() as j:
        r2 = courir(oc._assurer_clics(sal, bot))
    bots = _du_bot(sal)
    arch, neuf = bots if len(bots) == 2 else (None, None)
    check("panneau retiré le 31/10, entretien le 01/11 : l'archive du 16/10 au 31/10 postée, le neuf dessous",
          r1 is False and r2 == 1 and arch is not None and _est_archive(arch) and _vivants(sal) == [neuf]
          and oc._urls(neuf) == {URL_CLICS} and oc._porte_image(neuf)
          and sorted(DESSINS[n_d:]) == [("2026-10-16", "2026-10-31", True), ("2026-11-01", "2026-11-01", False)],
          ([(m.id, oc._vivant(m)) for m in bots], DESSINS[n_d:]))
    check("… état noté (panneau neuf, sa quinzaine, l'archive : id, du, au), et dit au journal",
          neuf is not None and _etat_q().get("click-et-sub") == neuf.id
          and _etat_q().get(oc.DU_CLICS) == "2026-11-01"
          and _etat_q().get(oc.ARCHIVE_CLICS) == {"id": arch.id, "du": "2026-10-16", "au": "2026-10-31"}
          and "gardee dans le salon" in j.getvalue(), (_etat_q(), j.getvalue()))
    HEURE["t"] = _a("2026-11-01", 11)
    n_ed = len(sal.edites)
    r = courir(oc.maj_clics(sal, bot))
    check("… cette archive redessinée avant midi, comme celle d'un panneau tourné",
          r is True and arch is not None and arch.id in sal.edites[n_ed:] and _est_archive(arch),
          sal.edites[n_ed:])
    HEURE["t"] = _a("2026-11-01", 13)
    n_ed = len(sal.edites)
    r = courir(oc.maj_clics(sal, bot))
    check("… plus après midi ; l'entretien ne la retire pas",
          r is True and neuf is not None and sal.edites[n_ed:] == [neuf.id]
          and courir(oc._assurer_clics(sal, bot)) == 0 and _du_bot(sal) == [arch, neuf] and _est_archive(arch),
          sal.edites[n_ed:])
    # le neuf retiré à son tour, l'état écrit à moitié (quinzaine d'avant
    # notée, archive notée) : elle est vue, pas de seconde archive
    for m_ in _vivants(sal):
        courir(m_.delete())
    oc._noter_valeurs(YOUCHAM, {oc.DU_CLICS: "2026-10-16"})
    n = len(sal.messages)
    r = courir(oc._assurer_clics(sal, bot))
    check("… archive déjà gardée, panneau de nouveau disparu : un neuf seul, pas de seconde archive",
          r == 1 and len(sal.messages) == n + 1 and _archives(sal) == [arch] and len(_vivants(sal)) == 1
          and _etat_q().get(oc.DU_CLICS) == "2026-11-01", _etat_q())

    # la clé change au moment même du changement : l'entretien retire l'ancien
    # (« Lien invalide » sinon), mais la finie est postée avant le neuf
    url_neuve = URL_CLICS.replace("CLE-VA", "CLE-NEUVE")
    g, sal, bot = _salon_clics()
    courir(oc._assurer_clics(sal, bot))
    vieux = _vivants(sal)[0]
    PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 0, 0, 5)
    oc.url_clics = lambda: url_neuve
    try:
        r = courir(oc._assurer_clics(sal, bot))
    finally:
        oc.url_clics = lambda: URL_CLICS
    bots = _du_bot(sal)
    check("clé changée au changement de quinzaine : l'ancien retiré, l'archive postée, le neuf dessous",
          r == 1 and vieux.supprime and len(bots) == 2 and _est_archive(bots[0])
          and oc._urls(bots[1]) == {url_neuve} and _etat_q().get(oc.DU_CLICS) == "2026-11-01"
          and (_etat_q().get(oc.ARCHIVE_CLICS) or {}).get("id") == bots[0].id,
          ([(m.id, oc._vivant(m)) for m in bots], _etat_q()))
    # premier passage (rien de noté) ET clé changée : le panneau d'avant est
    # retiré, la quinzaine qu'il montrait est gardée quand même
    g, sal, bot = _salon_clics(QUINZ_NOV, _a("2026-11-01", 1))
    vieux = _panneau_d_avant(sal)
    oc.url_clics = lambda: url_neuve
    try:
        r = courir(oc._assurer_clics(sal, bot))
    finally:
        oc.url_clics = lambda: URL_CLICS
    bots = _du_bot(sal)
    check("1er passage, rien de noté, clé changée : l'archive du 16/10 au 31/10 postée quand même",
          r == 1 and vieux.supprime and len(bots) == 2 and _est_archive(bots[0])
          and oc._urls(bots[1]) == {url_neuve} and _etat_q().get(oc.DU_CLICS) == "2026-11-01",
          ([(m.id, oc._vivant(m)) for m in bots], _etat_q()))
    # un salon neuf (ni panneau ni quinzaine notée) : pas d'archive d'une
    # quinzaine que personne n'a vue
    g, sal, bot = _salon_clics(QUINZ_NOV, _a("2026-11-01", 1))
    r = courir(oc._assurer_clics(sal, bot))
    check("salon neuf le 01/11 : le panneau seul, aucune archive",
          r == 1 and len(_du_bot(sal)) == 1 and _vivants(sal) == _du_bot(sal) and not _archives(sal)
          and _etat_q().get(oc.DU_CLICS) == "2026-11-01" and not _etat_q().get(oc.ARCHIVE_CLICS), _etat_q())

    # l'image de la finie impossible : le neuf est posé quand même (le bouton
    # d'abord), la quinzaine d'avant reste notée, et au tour suivant CE
    # panneau devient l'archive (_tourner)
    g, sal, bot = _salon_clics()
    courir(oc._assurer_clics(sal, bot))
    courir(_vivants(sal)[0].delete())
    PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 3)
    RATEES.add("finie")
    with _journal() as j:
        r = courir(oc._assurer_clics(sal, bot))
    RATEES.clear()
    vv = _vivants(sal)
    check("panneau disparu, image de la finie impossible : le neuf posé, la quinzaine d'avant reste notée, "
          "la cause dite",
          r == 1 and len(vv) == 1 and _du_bot(sal) == vv and _etat_q().get("click-et-sub") == vv[0].id
          and _etat_q().get(oc.DU_CLICS) == "2026-10-16" and not _etat_q().get(oc.ARCHIVE_CLICS)
          and "pas encore gardee" in j.getvalue(), (j.getvalue(), _etat_q()))
    HEURE["t"] = _a("2026-11-01", 4)
    r = courir(oc.maj_clics(sal, bot))
    vv2 = _vivants(sal)
    check("… au tour suivant, ce panneau devient l'archive du 16/10 au 31/10, un neuf dessous",
          r is True and len(vv) == 1 and _est_archive(vv[0]) and len(vv2) == 1 and vv2[0] is not vv[0]
          and _du_bot(sal) == [vv[0], vv2[0]] and _etat_q().get(oc.DU_CLICS) == "2026-11-01"
          and (_etat_q().get(oc.ARCHIVE_CLICS) or {}).get("id") == vv[0].id, _etat_q())

    # l'envoi de l'archive refusé (le panneau, lui, passe) : même chose, la
    # cause dite une fois sur deux entretiens
    g, sal, bot = _salon_clics()
    courir(oc._assurer_clics(sal, bot))
    courir(_vivants(sal)[0].delete())
    PERIODE["q"], HEURE["t"] = QUINZ_NOV, _a("2026-11-01", 3)
    _envoi_q = sal.send

    async def _sans_archive(*a, **k):
        if isinstance(k.get("view"), oc.PanneauArchive):
            _refus()
        return await _envoi_q(*a, **k)
    sal.send = _sans_archive
    try:
        with _journal() as j:
            r1 = courir(oc._assurer_clics(sal, bot))
            courir(_vivants(sal)[0].delete())
            r2 = courir(oc._assurer_clics(sal, bot))
    finally:
        del sal.send
    vv = _vivants(sal)
    check("panneau disparu, archive refusée : le neuf posé, rien de noté de la finie, la cause dite une fois",
          r1 == 1 and r2 == 1 and len(vv) == 1 and _du_bot(sal) == vv and not _archives(sal)
          and _etat_q().get(oc.DU_CLICS) == "2026-10-16" and not _etat_q().get(oc.ARCHIVE_CLICS)
          and j.getvalue().count("archive refusee") == 1, (j.getvalue(), _etat_q()))
    r = courir(oc.maj_clics(sal, bot))
    check("… réessayé au tour suivant, et réussi",
          r is True and len(vv) == 1 and _est_archive(vv[0]) and len(_vivants(sal)) == 1
          and _etat_q().get(oc.DU_CLICS) == "2026-11-01", _etat_q())

    # ── la fenêtre de rattrapage : jusqu'au tour de midi du 1er ou du 16
    HEURE["t"] = _a("2026-11-01", 11, 59)
    a1 = oc._rattrapage_ouvert("2026-10-31")
    HEURE["t"] = _a("2026-11-01", 12, 0, 30)
    a2 = oc._rattrapage_ouvert("2026-10-31")
    HEURE["t"] = _a("2026-11-01", 13, 0)
    a3 = oc._rattrapage_ouvert("2026-10-31")
    HEURE["t"] = _a("2026-11-16", 12, 0, 2)
    a4 = oc._rattrapage_ouvert("2026-11-15")
    check("rattrapage : ouvert jusqu'au tour de midi du lendemain de la fin, fermé à 13h",
          a1 and a2 and not a3 and a4 and not oc._rattrapage_ouvert("pas une date"), (a1, a2, a3, a4))
finally:
    for _k, _v in _sauve_q.items():
        setattr(oc, _k, _v)


# ═══════════════════════════ 4. livraison chez le cliqueur, jamais au commun ══
print("4. Chaque outil livre dans le -content du cliqueur")
g = youcham(n_va=2)
cat_p = None


async def _prepa():
    global cat_p
    cat_p = await oc.categorie_perso(g)
    # d'autres VA d'abord : la recherche « même catégorie » de Youl4b
    # prendrait le premier venu
    for i in range(5):
        autre = Membre(7500 + i, f"aaa_autre{i}", g)
        g.members.append(autre)
        c = g.ajoute(f"aaa_autre{i}-content", cat_p)
        c.overwrites = {autre: discord.PermissionOverwrite(view_channel=True)}
    for va in g.vas:
        c = g.ajoute(w._us_ticket_name(va, "content"), cat_p)
        c.overwrites = {g.default_role: discord.PermissionOverwrite(view_channel=False),
                        va: discord.PermissionOverwrite(view_channel=True)}
courir(_prepa())
VA1, VA2, STAFF = g.vas[0], g.vas[1], g.staff
# Le staff n'a pas de -content et Discord refuse de lui en creer un : c'est
# le seul cas ou le REFUS reste (un clic sans salon le cree, voir 8.).
g.bloque = _interdit()


async def _avec_creation(coro):
    """Le clic, puis la creation qu'il a lancee en tache de fond : asyncio.run
    l'annulerait sinon a la fin du clic."""
    r = await coro
    for t in list(oc._CREATIONS.values()):
        await t
    return r
CT1, CT2 = oc.content_de(g, VA1), oc.content_de(g, VA2)
S = g.outils
check("chaque VA a SON -content (pas le premier de la catégorie)",
      CT1.name == "va_a-content" and CT2.name == "va_b-content" and oc.content_de(g, STAFF) is None)


def _commun_vide():
    return all(not [m for m in c.messages if m.content or m.vue] for c in S.values())


# ── 4a. menu
print("  4a. menu")
_vrai_marche = u._jb_models_marche
u._jb_models_marche = lambda marche="us": ["lola", "julia"]


class _FauxUserCog:
    """Le cog du menu : _run_for_model est le VRAI ; chaque action note qui
    l'a demandee, pour quelle identite, et parle par l'interaction recue."""

    def __init__(self):
        self.appels = []

    _run_for_model = u.UserCog._run_for_model

    def __getattr__(self, nom):
        if nom.startswith("__"):
            raise AttributeError(nom)

        async def action(itx, nombre=None):
            self.appels.append((nom, itx.user.id, u._IDENTITY_OVERRIDE.get(), nombre))
            await itx.followup.send(f"{nom} pour {u._IDENTITY_OVERRIDE.get()}")
        return action


UC = _FauxUserCog()
COGS = {"UserCog": UC}
try:
    itx = Itx(g, S["menu"], STAFF, COGS)
    courir(u.ouvrir_menu_commun(itx))
    check("📋 Ouvrir mon menu, staff dont Discord refuse le salon : clic acquitté, puis refus "
          "court en éphémère (une réponse)",
          not itx.response.envois and itx.response.is_done()
          and itx.followup.envois == [(oc.REFUS, {"ephemeral": True})],
          (itx.response.envois, itx.followup.envois))
    itx = Itx(g, S["menu"], VA1, COGS)
    courir(u.ouvrir_menu_commun(itx))
    env = itx.response.envois
    check("📋 Ouvrir mon menu, VA : le menu des models en éphémère, pour lui seul",
          len(env) == 1 and env[0][1].get("ephemeral") is True
          and any(i.startswith("jbus:ms:us:") for i in _ids(env[0][1]["view"])),
          env)
    check("… et rien n'est posé dans le salon commun", _commun_vide())

    async def _choisir(user, model):
        it = Itx(g, S["menu"], user, COGS, ephemere=True)
        await u._jb_model_panneau(it, UC, model)
        return it
    it_lola = courir(_choisir(VA1, "lola"))
    env = it_lola.response.envois
    ids_p = _ids(env[0][1]["view"]) if env else []
    check("choix d'une model : SON panneau en éphémère (identité dans chaque custom_id)",
          len(env) == 1 and env[0][1].get("ephemeral") is True
          and "jbus:qb:lola:5" in ids_p and "jbus:a:lola:pp:5" in ids_p
          and all(":lola:" in i for i in ids_p if i.startswith("jbus:")), ids_p[:6])
    check("le salon commun n'a aucun état de panneau retenu (_JB_PANNEAU_COURANT)",
          S["menu"].id not in u._JB_PANNEAU_COURANT)
    check("le menu des models du salon commun ne garde pas de choix affiché",
          not u._jb_menu_garde_choix(S["menu"]))
    premier = it_lola.originale
    it_julia = courir(_choisir(VA1, "julia"))
    check("nouveau choix : l'ancien panneau de la personne est effacé (05/09 : panneaux empilés)",
          premier is not None and premier.supprime
          and "jbus:a:julia:pp:5" in _ids(it_julia.response.envois[0][1]["view"]))
    it_b = courir(_choisir(VA2, "lola"))
    check("un autre VA qui choisit n'efface pas le panneau du premier",
          it_julia.originale is not None and not it_julia.originale.supprime)

    def _clic_action(user, ident, key, qty):
        it = Itx(g, S["menu"], user, COGS, ephemere=True)
        courir(u.JBActionButton(ident, key, qty).callback(it))
        return it
    UC.appels.clear()
    _clic_action(VA1, "lola", "pp", 3)
    _clic_action(VA2, "julia", "pp", 2)
    check("deux VA, même bouton : chacun reçoit dans SON -content",
          [m.content for m in CT1.messages] == ["profilepic pour lola"]
          and [m.content for m in CT2.messages] == ["profilepic pour julia"],
          ([m.content for m in CT1.messages], [m.content for m in CT2.messages]))
    check("identité et quantité portées par le clic", UC.appels == [
        ("profilepic", VA1.id, "lola", 3), ("profilepic", VA2.id, "julia", 2)], UC.appels)
    check("rien dans le salon commun ni chez les autres VA",
          _commun_vide() and not any(c.messages for c in cat_p.text_channels
                                     if c not in (CT1, CT2)))
    UC.appels.clear()
    it = _clic_action(STAFF, "lola", "pp", 1)
    check("staff dont Discord refuse le salon, qui clique une action : refus en éphémère, "
          "rien de généré",
          not UC.appels and not it.response.envois
          and it.followup.envois == [(oc.REFUS, {"ephemeral": True})]
          and _commun_vide(), (UC.appels, it.response.envois, it.followup.envois))
    # le -content ressort du clic, jamais par catégorie ; un clic DANS un -content y reste
    t = types.SimpleNamespace(channel=S["menu"], guild=g, user=VA2)
    check("_us_content_target : depuis le salon commun, le -content du cliqueur",
          u._us_content_target(t) is CT2)
    t = types.SimpleNamespace(channel=CT1, guild=g, user=VA1)
    check("_us_content_target : un clic dans un -content (menu des brutes) y reste",
          u._us_content_target(t) is CT1)
    t = Itx(g, S["menu"], STAFF, COGS)
    r = u._vers_content(t)
    check("_vers_content sans -content dans le salon commun : éphémère, jamais public",
          isinstance(r, u._JBRedirect) and object.__getattribute__(r, "_target") is None)
    # Youl4b : la recherche par dossier ne change pas
    gl = Guilde(YOUL4B, "l")
    dos = gl.ajoute_cat("bob")
    mn, cn = gl.ajoute("bob-menu", dos), gl.ajoute("bob-content", dos)
    check("Youl4b inchangé : depuis -menu, le -content du même dossier",
          u._us_content_target(types.SimpleNamespace(channel=mn, guild=gl, user=None)) is cn)

    # ── You FR et You US (10/11/2026) : le même menu commun, au marché du
    # SERVEUR. Aucun rôle @Jailbreak FR / US n'y est posé : sans
    # guild_features.MARCHE_SERVEUR, un membre de You FR recevait le menu US.
    def _serveur_you(gid, nom, pseudo):
        gy = Guilde(gid, nom)
        cy = gy.ajoute_cat(oc.CATEGORIE)
        sy = {cle: gy.ajoute(n, cy) for cle, n in oc.salons_de(gy)}
        va = Membre(7900 + (gid % 50), pseudo, gy)
        gy.members.append(va)
        py = courir(oc.categorie_perso(gy))
        ct = gy.ajoute(w._us_ticket_name(va, "content"), py)
        ct.overwrites = {gy.default_role: discord.PermissionOverwrite(view_channel=False),
                         va: discord.PermissionOverwrite(view_channel=True)}
        return gy, sy, va, ct

    for _gid_y, _nom_y, _marche_y in ((int(gf.YOU_FR_GUILD_ID), "You FR", "fr"),
                                      (int(gf.YOU_US_GUILD_ID), "You US", "us")):
        gy, sy, VAY, CTY = _serveur_you(_gid_y, _nom_y, "va_" + _marche_y)
        _autre = "us" if _marche_y == "fr" else "fr"
        itx = Itx(gy, sy["menu"], VAY, COGS)
        courir(u.ouvrir_menu_commun(itx))
        env = itx.response.envois
        ids_m = _ids(env[0][1]["view"]) if env else []
        check(f"{_nom_y} : 📋 Ouvrir mon menu donne le menu {_marche_y.upper()}, sans aucun rôle, "
              "en éphémère",
              len(env) == 1 and env[0][1].get("ephemeral") is True
              and any(i.startswith(f"jbus:ms:{_marche_y}:") for i in ids_m)
              and not any(i.startswith(f"jbus:ms:{_autre}:") for i in ids_m), ids_m)
        # un rôle de l'AUTRE marché posé à la main n'y change rien
        VAY.roles = [Role(41, "Jailbreak " + _autre.upper())]
        itx = Itx(gy, sy["menu"], VAY, COGS)
        courir(u.ouvrir_menu_commun(itx))
        ids_m = _ids(itx.response.envois[0][1]["view"]) if itx.response.envois else []
        check(f"{_nom_y} : même avec le rôle « Jailbreak {_autre.upper()} », le menu reste "
              f"{_marche_y.upper()}",
              any(i.startswith(f"jbus:ms:{_marche_y}:") for i in ids_m)
              and not any(i.startswith(f"jbus:ms:{_autre}:") for i in ids_m), ids_m)
        VAY.roles = []
        it = Itx(gy, sy["menu"], VAY, COGS, ephemere=True)
        courir(u._jb_model_panneau(it, UC, "lola"))
        env = it.response.envois
        ids_p = _ids(env[0][1]["view"]) if env else []
        actions = [i for i in ids_p if i.startswith("jbus:a:lola:")]
        check(f"{_nom_y} : choix d'une model, SON panneau en éphémère, des actions dedans",
              len(env) == 1 and env[0][1].get("ephemeral") is True and actions
              and all(":lola:" in i for i in ids_p if i.startswith("jbus:")), ids_p[:8])
        check(f"{_nom_y} : rien de posé dans les salons communs",
              all(not [m for m in c.messages if m.content or m.vue] for c in sy.values()))
        UC.appels.clear()
        _cle_a, _qte_a = actions[0].split(":")[3], int(actions[0].split(":")[4])
        it = Itx(gy, sy["menu"], VAY, COGS, ephemere=True)
        courir(u.JBActionButton("lola", _cle_a, _qte_a).callback(it))
        check(f"{_nom_y} : une action du panneau ({_cle_a}) est livrée dans le -content du cliqueur",
              len(UC.appels) == 1 and UC.appels[0][1:3] == (VAY.id, "lola")
              and len(CTY.messages) == 1 and CTY.messages[0].content.endswith("pour lola")
              and all(not [m for m in c.messages if m.content or m.vue] for c in sy.values()),
              (UC.appels, [m.content for m in CTY.messages]))
finally:
    u._jb_models_marche = _vrai_marche


# ── 4b. spoofer
print("  4b. spoofer")
SPF = _FauxSpfCog(_FauxBot())
CSPF = {"Spoofer": SPF}
check("📤・spoofer : salon spoofer (panneaux) et commun YouCham ; pas un salon commun de Va IG",
      spf._est_salon_spoofer(S["spoofer"]) and spf._commun_us(S["spoofer"])
      and not spf._commun_us(CT1))
it = Itx(g, S["spoofer"], STAFF, CSPF)
courir(_avec_creation(spf.SpfGo(3).callback(it)))
check("📤 Spoofer, staff sans -content : la fenêtre d'abord (la création suit, refusée ici)",
      len(it.response.modales) == 1 and not it.response.envois
      and oc.content_de(g, STAFF) is None and not oc._CREATIONS,
      (it.response.modales, it.response.envois))
it = Itx(g, S["spoofer"], VA1, CSPF)
courir(spf.SpfGo(3).callback(it))
check("📤 Spoofer, VA : la fenêtre, avec le nombre du bouton cliqué (custom_id)",
      len(it.response.modales) == 1 and it.response.modales[0].q == 3)


async def _quantite(user, msg_eph, valeur):
    it = Itx(g, S["spoofer"], user, CSPF, ephemere=msg_eph)
    m = spf.FenetreQuantite(5)
    m.nombre._value = valeur
    await m.on_submit(it)
    return it
it = courir(_quantite(VA1, False, "2"))
env = it.response.envois
check("🔢 dans le salon commun : SON panneau en éphémère, nombre dans le custom_id",
      len(env) == 1 and env[0][1].get("ephemeral") is True
      and "spf:go:2" in _ids(env[0][1]["view"]) and not it.response.editions, env)
check("… le panneau du salon n'est pas redessiné (il reste à 5 pour tous)",
      not S["spoofer"].edites and not it.response.editions)
it = courir(_quantite(VA1, True, "4"))
check("🔢 depuis son panneau éphémère : redessiné sur place, pas un 2e message",
      not it.response.envois and len(it.response.editions) == 1
      and "spf:go:4" in _ids(it.response.editions[0]["view"]))
check("le nombre n'est retenu nulle part (pas de fichier de quantités)",
      not (DATA / "spoofer_qte.json").exists() or "spoofer_qte.json" in AVANT)
for user, ct in ((VA1, CT1), (VA2, CT2)):
    t = Itx(g, S["spoofer"], user, CSPF)
    check(f"spoofer : versions livrées dans le -content de {user.name}",
          spf._cible_content(t) is ct)
check("spoofer : staff sans -content : nulle part",
      spf._cible_content(Itx(g, S["spoofer"], STAFF, CSPF)) is None)
_n1 = len(CT1.messages)
it = Itx(g, S["spoofer"], VA1, CSPF)
b = courir(spf.Spoofer.traiter(SPF, it, types.SimpleNamespace(filename="doc.pdf", size=10), 3))
check("spoofer : un refus (format) est dit dans SON -content, pas au commun",
      b["refus"] == "format" and len(CT1.messages) == _n1 + 1
      and "format non pris" in (CT1.messages[-1].content or "") and _commun_vide(), b)
it = Itx(g, S["spoofer"], STAFF, CSPF)
b = courir(spf.Spoofer.traiter(SPF, it, types.SimpleNamespace(filename="a.jpg", size=10), 3))
check("spoofer : staff dont Discord refuse le salon, à la validation : refus éphémère, rien livré",
      b["refus"] == "salon" and it.response.envois == [(oc.REFUS, {"ephemeral": True})]
      and _commun_vide(), (b, it.response.envois))
_crees = len(g.crees)
n = courir(spf.Spoofer._provisionner(types.SimpleNamespace(bot=SPF.bot), g))
check("entretien du spoofer sur YouCham : aucun -spoofer provisionné", n == 0 and len(g.crees) == _crees)


# ── 4c. download
print("  4c. download")
DL = _FauxDlCog(_FauxBot())
CDL = {"Telechargement": DL}
check("⬇️・download : salon commun YouCham reconnu, -content non",
      tl._commun_us(S["download"]) and tl._commun(S["download"]) and not tl._commun_us(CT1))
check("download : livraison dans le -content du cliqueur, staff nulle part",
      tl.salon_de_livraison(S["download"], VA1) is CT1
      and tl.salon_de_livraison(S["download"], VA2) is CT2
      and tl.salon_de_livraison(S["download"], STAFF) is None)
P = tl.PanneauTelechargement(DL)
it = Itx(g, S["download"], STAFF, CDL)
courir(_avec_creation(P._compte(it)))
check("👤 compte, staff sans -content : la fenêtre d'abord (la création suit, refusée ici)",
      len(it.response.modales) == 1 and not it.response.envois
      and oc.content_de(g, STAFF) is None)
it = Itx(g, S["download"], STAFF, CDL)
m = tl.ModalCompte(DL)
m.pseudo._value, m.combien._value = "sky.ards", "3"
courir(m.on_submit(it))
check("👤 validé, staff dont Discord a refusé le salon : refus éphémère, pas d'options",
      it.response.envois == [(oc.REFUS, {"ephemeral": True})], it.response.envois)


async def _compte(user, eph=False):
    it = Itx(g, S["download"], user, CDL, ephemere=eph)
    m = tl.ModalCompte(DL)
    m.pseudo._value = "Sky.Ards"
    m.combien._value = "12"
    await m.on_submit(it)
    return it
it = courir(_compte(VA1))
env = it.response.envois
check("compte choisi au commun : les options en éphémère, pour lui seul",
      len(env) == 1 and env[0][1].get("ephemeral") is True
      and {"dl:compte", "dl:tout", "dl:reels", "dl:top"} <= set(_ids(env[0][1]["view"]))
      and DL.choix[VA1.id] == ("sky.ards", 12), env)
check("… le panneau du salon n'est pas réécrit avec son compte",
      not S["download"].edites and not it.message.supprime)
it = courir(_compte(VA1, eph=True))
check("compte rechoisi depuis son éphémère : redessiné sur place",
      not it.response.envois and len(it.response.editions) == 1)
DL.choix[VA2.id] = ("autre.compte", 5)
for user, ct in ((VA1, CT1), (VA2, CT2)):
    it = Itx(g, S["download"], user, CDL)
    courir(P._lancer(it, "reels"))
    check(f"Reels : livré dans le -content de {user.name}, confirmation éphémère courte",
          DL.livrees[-1][0] is ct and it.response.envois[0][1].get("ephemeral") is True)
DL.choix[STAFF.id] = ("x", 1)
it = Itx(g, S["download"], STAFF, CDL)
n_av = len(DL.livrees)
courir(P._lancer(it, "tout"))
check("Tout, staff dont Discord refuse le salon : clic acquitté, refus éphémère, rien livré",
      len(DL.livrees) == n_av and not it.response.envois and it.response.is_done()
      and it.followup.envois == [(oc.REFUS, {"ephemeral": True})],
      (it.response.envois, it.followup.envois))
dem = tl._Demande("sky.ards", "Reels", VA1, CT1)
check("download : la copie part dans le ⬇️・all-download de YouCham",
      dem.archive is g.archive)
check("download : le salon commun n'est pas un -download (ménage quotidien inchangé)",
      not tl._norm(S["download"].name).endswith("-download"))


# ── 4d. numéro
print("  4d. numéro")
import cogs.numeros as nm  # noqa: E402

check("📱・numéro : panneau commun ; un -content n'en est pas un",
      nm._salon_commun(S["numero"]) and not nm._salon_commun(CT1))
check("📱・numéro : salon PARTAGÉ (carte éphémère) ; ni un -content, ni un -numero-mail de Youl4b",
      nm._salon_partage(S["numero"]) and not nm._salon_partage(CT1)
      and not nm._salon_partage(Salon(Guilde(YOUL4B, "l"), "alice-numero-mail")))

#: Le registre des numeros, en memoire : le vrai (data/numgen_salons.json)
#: ne doit pas bouger. Une carte remplacee n'est pas retiree chez Discord.
_REG, _RETIREES = {}, []
_sauve_reg = (nm._salon, nm._salon_ecrire, nm._retirer_carte)


def _reg_ecrire(cid, **k):
    r = _REG.setdefault(str(cid), {})
    for c, v in k.items():
        if v is None:
            r.pop(c, None)
        else:
            r[c] = v


async def _faux_retirer(bot, carte, jeton, app, le):
    _RETIREES.append((carte.id, jeton))


nm._salon = lambda cid: dict(_REG.get(str(cid)) or {})
nm._salon_ecrire = _reg_ecrire
nm._retirer_carte = _faux_retirer


class _FauxNum:
    """Le cog des numeros, reduit a ce qu'un clic du 📱・numéro appelle : le
    vrai clic et la vraie carte, un achat simule."""
    clic_partage = nm.NumerosCog.clic_partage
    _carte_rouverte = nm.NumerosCog._carte_rouverte

    def __init__(self):
        self.bas, self.achats, self.actions = [], [], []
        self.bot = types.SimpleNamespace(user=types.SimpleNamespace(id=REM))

    async def _panneau_en_bas(self, canal):
        self.bas.append(canal)

    async def nouvelle_activation(self, itx, kind="sms", service="ig", par=None, canal=None):
        self.achats.append((kind, canal, itx.user.id))
        return True

    async def action_salon(self, itx, quoi, attendu=None, code_vu=None, canal=None):
        self.actions.append((quoi, canal))


def _carte_de(achat, salon, membre):
    """L'achat s'est-il fait dans la carte de `membre`, sur `salon` ?"""
    _k, carte, uid = achat
    return (isinstance(carte, nm._CartePerso) and carte.salon_id == salon.id
            and carte.uid == membre.id == uid)


def _carte_envoyee(it):
    """La reponse au clic : UNE carte, ephemere, avec l'avertissement."""
    if len(it.response.envois) != 1:
        return False
    _c, kw = it.response.envois[0]
    vue = kw.get("view")
    textes = " ".join(x.content for x in (vue.walk_children() if vue else [])
                      if isinstance(x, discord.ui.TextDisplay))
    return kw.get("ephemeral") is True and nm.AVERTISSEMENT in textes


_status = nm.numgen.status
nm.numgen.status = lambda: {"sms_ok": True, "mail_ok": True}
try:
    FN = _FauxNum()
    n_ct = [len(c.messages) for c in (CT1, CT2)]
    for user in (VA1, VA2):
        it = Itx(g, S["numero"], user)
        courir(nm.NumerosCog.clic(FN, it, "sms"))
        check(f"📱 Prendre un numéro ({user.name}) : acheté dans SA carte, sur le 📱・numéro",
              FN.achats[-1:] and _carte_de(FN.achats[-1], S["numero"], user), FN.achats[-1:])
        check(f"… la carte part en éphémère, avec « 3 numéros maximum » ({user.name})",
              _carte_envoyee(it), it.response.envois)
    check("… rien dans les -content : ni panneau, ni message",
          not FN.bas and [len(c.messages) for c in (CT1, CT2)] == n_ct)
    it = Itx(g, S["numero"], VA1)
    courir(nm.NumerosCog.clic(FN, it, "mail"))
    check("📧 Mail : même règle, et la carte d'avant est retirée",
          FN.achats[-1][0] == "mail" and _carte_de(FN.achats[-1], S["numero"], VA1)
          and _RETIREES[-1:] and _RETIREES[-1][0] == "%s:%s" % (S["numero"].id, VA1.id),
          (FN.achats[-1:], _RETIREES))
    n_cr = len(g.crees)
    it = Itx(g, S["numero"], STAFF)
    courir(nm.NumerosCog.clic(FN, it, "sms"))
    check("📱 staff sans -content : sa carte quand même, aucun salon créé",
          _carte_de(FN.achats[-1], S["numero"], STAFF) and len(g.crees) == n_cr
          and _carte_envoyee(it), (FN.achats[-1:], g.crees[n_cr:]))
    check("pas de quota ni de +33 sur YouCham (règles de -numero-mail de Youl4b)",
          not nm._serveur_fr(CT1) and nm._pays(CT1) is None
          and not nm._serveur_fr(nm._CartePerso(S["numero"], VA1.id)))

    # Propriétaire, 31/10 : « Faudrait le garder jusqu'à 20 minutes [...] le
    # numéro, il reste pendant 20 minutes ». Un numéro vivant se retrouve, il
    # ne se rachète pas ; la carte vit 20 min.
    import time as _t
    CLE1 = "%s:%s" % (S["numero"].id, VA1.id)

    def _numero_de_va1(age_min, code=None, kind="sms"):
        maintenant = int(_t.time())
        r = {"actif": {"id": "a1", "kind": kind, "valeur": "+1 555 000 1111",
                       "pris_le": maintenant - age_min * 60, "duree": nm.DUREE_CARTE_SEC},
             "jeton": "vieux-jeton", "app": REM, "jeton_le": maintenant - age_min * 60}
        if code:
            r.update(code_valeur=code, code_de="a1", code_affiche=False)
        _REG[CLE1] = r

    def _textes_envoyes(it):
        if not it.response.envois:
            return ""
        vue = it.response.envois[-1][1].get("view")
        return " ".join(x.content for x in (vue.walk_children() if vue else [])
                        if isinstance(x, discord.ui.TextDisplay))

    def _compte():
        return len(FN.achats), len(FN.actions)

    # La carte d'un reclic part DESSINÉE : aucune édition derrière.
    _maj = []
    _vrai_maj = nm.maj_panneau

    async def _faux_maj(bot, canal, souci="", solde=None, cog=None):
        _maj.append((canal.id, souci, _REG.get(str(canal.id), {}).get("jeton")))
        return True
    nm.maj_panneau = _faux_maj

    check("carte : 20 min moins la marge du rendu, plus les 15 min de Discord",
          19 * 60 <= nm.DUREE_CARTE_SEC < nm.DUREE_NUMERO_SEC, nm.DUREE_CARTE_SEC)
    _numero_de_va1(17)
    avant, n_ret = _compte(), len(_RETIREES)
    it = Itx(g, S["numero"], VA1)
    courir(nm.NumerosCog.clic(FN, it, "sms"))
    tx = _textes_envoyes(it)
    check("📱 reclic à 17 min, sans code : la carte rouvre CE numéro, rien n'est acheté ni rendu",
          _compte() == avant and "+15550001111" in tx and "En attente" in tx and not _maj
          and it.response.envois[-1][1].get("ephemeral") is True,
          (FN.achats[-1:], FN.actions, _maj, tx))
    check("… son « Expire » tombe à 20 min de la prise",
          "Expire <t:%d:R>" % (_REG[CLE1]["actif"]["pris_le"] + nm.DUREE_CARTE_SEC) in tx, tx)
    check("… le jeton du clic remplace l'ancien, l'ancienne carte est retirée",
          _REG[CLE1]["jeton"] == it.token and len(_RETIREES) == n_ret + 1, (_REG[CLE1], _RETIREES))
    _numero_de_va1(10, code="482913")
    avant = _compte()
    it = Itx(g, S["numero"], VA1)
    courir(nm.NumerosCog.clic(FN, it, "sms"))
    check("📱 reclic à 10 min, code arrivé carte figée : le code se voit, rien n'est racheté",
          _compte() == avant and "482913" in _textes_envoyes(it) and not _maj
          and _REG[CLE1].get("code_affiche") is True, (_textes_envoyes(it), _REG[CLE1], _maj))
    _numero_de_va1(21)
    avant = _compte()
    courir(nm.NumerosCog.clic(FN, Itx(g, S["numero"], VA1), "sms"))
    check("📱 reclic à 21 min : le numéro est mort, un neuf est acheté",
          len(FN.achats) == avant[0] + 1 and _carte_de(FN.achats[-1], S["numero"], VA1),
          FN.achats[-1:])
    _numero_de_va1(21, code="111222")
    avant = _compte()
    courir(nm.NumerosCog.clic(FN, Itx(g, S["numero"], VA1), "sms"))
    check("📱 reclic à 21 min, code reçu : remplacé (« Autre »), comme avant",
          FN.actions[-1:] and FN.actions[-1][0] == "autre" and len(FN.achats) == avant[0],
          FN.actions[-1:])
    _numero_de_va1(5)
    courir(nm.NumerosCog.clic(FN, Itx(g, S["numero"], VA1), "mail"))
    check("📧 Mail pendant un numéro vivant : le numéro est rendu (« Annuler »), pas rouvert",
          FN.actions[-1][0] == "annuler", FN.actions[-1:])

    # une carte figée (jeton mort) : son bouton la redessine par le jeton du clic
    try:
        _maj.clear()
        _numero_de_va1(16)
        avant = _compte()
        it = Itx(g, S["numero"], VA1, ephemere=True)
        courir(nm.NumerosCog.clic(FN, it, "sms"))
        check("carte figée, « Prendre un numéro » : redessinée sur CE numéro par le jeton neuf",
              _compte() == avant and _maj == [(CLE1, "", it.token)]
              and not it.response.envois, (_maj, FN.actions[-1:]))

        async def _rendu_ok(actif, contexte=""):
            return True, "ACCESS_CANCEL"
        _vrai_rendre, nm._rendre = nm._rendre, _rendu_ok
        try:
            _numero_de_va1(20)
            courir(nm.NumerosCog._carte_expiree(FN, nm._CartePerso(S["numero"], VA1.id),
                                                _REG[CLE1]["actif"]))
        finally:
            nm._rendre = _vrai_rendre
        check("fin de vie sans code : rendu, la carte dit « 20 min », le numéro quitte le registre",
              _maj[-1][1] == "⌛ Pas de code en 20 min : numéro rendu (remboursé)."
              and "actif" not in _REG[CLE1], (_maj[-1:], _REG[CLE1]))
    finally:
        nm.maj_panneau = _vrai_maj
        _REG.pop(CLE1, None)
finally:
    nm.numgen.status = _status

# la carte dans le -content : le ménage du panneau n'y touche JAMAIS aux livraisons
_sauve_n = (nm._salon, nm._salon_ecrire, nm._fichier_icone)
nm._salon = lambda cid: {}
nm._salon_ecrire = lambda cid, **k: None
nm._fichier_icone = lambda *a: None
try:
    livraison = courir(CT1.send("une video livree"))

    class _BotRem:
        user = types.SimpleNamespace(id=RYUK)
    ok = courir(nm.poser_panneau(_BotRem(), CT1, cog=object(), solde="—"))
    check("carte du numéro posée dans le -content, la livraison d'avant est gardée",
          ok and livraison in CT1.messages and not livraison.supprime
          and any("numgen:" in (i or "") for i in oc._ids(CT1.messages[-1])))
finally:
    nm._salon, nm._salon_ecrire, nm._fichier_icone = _sauve_n

# la boucle de Rem pose le panneau du salon commun, et lui seul
poses_n = []
_vrai_poser = nm.poser_panneau


async def _faux_poser(bot, c, cog=None, **k):
    poses_n.append(c.name)
    return True
nm.poser_panneau = _faux_poser
nm._salon = lambda cid: {}
try:
    courir(nm.NumerosCog._panneau_commun.coro(types.SimpleNamespace(
        bot=types.SimpleNamespace(guilds=[g]))))
finally:
    nm.poser_panneau = _vrai_poser
    nm._salon = _sauve_n[0]
check("Rem pose le panneau du 📱・numéro commun, et dans aucun -content",
      poses_n == ["📱・numéro"], poses_n)

# ── 4e. serveur « numéro seul » (YouLab | INSTAGRAM, 31/10)
print("  4e. serveur numéro seul")
import cogs.vasort as vs  # noqa: E402

SEUL = 1570000000000000001
_sauve_seul = dict(gf.NUMERO_SEUL)
gf.NUMERO_SEUL[str(SEUL)] = "Essai"
nm.numgen.status = lambda: {"sms_ok": True, "mail_ok": True}
try:
    gs = Guilde(SEUL, "YouLab | INSTAGRAM")
    cs = gs.ajoute_cat("Salons textuels")
    num_s, num_us, gen_s = (gs.ajoute("📱・numéro", cs), gs.ajoute("🇺🇸 numéro-usa", cs),
                            gs.ajoute("général", cs))
    check("aucune autre fonction de Rem n'y tourne (statut, tickets, onboarding…)",
          not any(gf.enabled(gs, f) for f in ("statut", "tickets", "onboarding", "clics",
                                              "liens", "rappels")),
          gf.get_features(SEUL))
    check("… le 🎬 Contenu des tickets (Revel) y reste servi",
          gf.get_features(SEUL) == {"contenu"} and gf.enabled(gs, "contenu"),
          gf.get_features(SEUL))
    check("le panneau va dans le salon « numéro » (📱・numéro, numéro-usa), pas dans général",
          nm._salon_commun(num_s) and nm._salon_commun(num_us) and not nm._salon_commun(gen_s))
    check("tout salon du serveur donne une carte : le numéro n'est jamais montré à tous",
          nm._salon_partage(num_s) and nm._salon_partage(gen_s))
    check("un salon « numéro » d'un autre serveur n'en devient pas un",
          not nm._salon_commun(Salon(Guilde(1570000000000000002, "x"), "📱・numéro"))
          and not nm._salon_partage(Salon(Guilde(1570000000000000002, "x"), "📱・numéro")))
    FNs = _FauxNum()
    vas = Membre(7300, "va_insta", gs)
    gs.members.append(vas)
    it = Itx(gs, num_s, vas)
    courir(nm.NumerosCog.clic(FNs, it, "sms"))
    check("📱 Prendre un numéro : acheté dans SA carte, éphémère, avec « 3 numéros maximum »",
          FNs.achats and _carte_de(FNs.achats[-1], num_s, vas) and _carte_envoyee(it),
          (FNs.achats, it.response.envois))
    poses_n = []
    nm.poser_panneau = _faux_poser
    try:
        courir(nm.NumerosCog._panneau_commun.coro(types.SimpleNamespace(
            bot=types.SimpleNamespace(guilds=[gs]))))
    finally:
        nm.poser_panneau = _vrai_poser
    check("la boucle de Rem y pose le panneau, dans les salons « numéro » seulement",
          sorted(poses_n) == sorted(["📱・numéro", "🇺🇸 numéro-usa"]), poses_n)
    tries = []
    _vrai_tri = vs.sort_guild

    async def _faux_tri(gg, create_seps=True):
        tries.append(gg.id)
        return 0, 0, 0
    vs.sort_guild = _faux_tri
    try:
        courir(vs.VASort.auto_sort.coro(types.SimpleNamespace(
            bot=types.SimpleNamespace(guilds=[gs, g]))))
    finally:
        vs.sort_guild = _vrai_tri
    check("le tri des salons va- n'y passe pas (il passe ailleurs)",
          tries == [g.id], tries)
    _vrai_jour = nm.numeros_du_jour
    carte_s = nm._CartePerso(num_s, vas.id, "va_insta")
    refus = []
    try:
        for n_pris, attendu in ((2, True), (3, False)):
            nm.numeros_du_jour = lambda uid, gid, maintenant=None, n=n_pris: (
                n if str(gid) == str(SEUL) and uid == vas.id else 0)
            it = Itx(gs, num_s, vas)
            ok = courir(nm._quota_fr_ok(it, carte_s, "sms"))
            refus.append((n_pris, ok, it.response.envois))
        it = Itx(g, S["numero"], VA1)
        nm.numeros_du_jour = lambda uid, gid, maintenant=None: 9
        ok_ycham = courir(nm._quota_fr_ok(it, nm._CartePerso(S["numero"], VA1.id), "sms"))
    finally:
        nm.numeros_du_jour = _vrai_jour
    check("3 numéros par jour : le 3e passe, le 4e est refusé (« Reviens demain »)",
          refus[0][1] is True and refus[1][1] is False
          and "Reviens demain" in str(refus[1][2]), refus)
    check("… la limite ne touche pas YouCham", ok_ycham is True)
    check("… ni le +33 du serveur FR", nm._pays(carte_s) is None and nm._pays(num_s) is None)
finally:
    gf.NUMERO_SEUL.clear()
    gf.NUMERO_SEUL.update(_sauve_seul)
    nm.numgen.status = _status


# ═══════════════════════════════════════════ 5. /ticketsall sur YouCham ══
print("5. /ticketsall sur YouCham")
_sauve_t = {k: getattr(w, k) for k in ("_membre_bot_admin",)}
try:
    asyncio.sleep = _instant
    w._membre_bot_admin = lambda gg: getattr(gg, "rem", None)
    g = youcham(n_va=2)
    admin = Membre(1, "proprio", g)
    g.members.append(admin)
    cat_p = courir(oc.categorie_perso(g))
    va1, va3 = g.vas[0], g.vas[1]
    c1 = g.ajoute("va_a-content", cat_p)
    c1.overwrites = {va1: discord.PermissionOverwrite(view_channel=True)}
    rc = Membre(7100, "roucham_79944", g)
    g.members.append(rc)
    dossier = g.ajoute_cat("roucham_79944")
    vieux = {s: g.ajoute(f"roucham_79944-{s}", dossier)
             for s in ("menu", "spoofer", "download", "numero-mail", "content")}
    vieux["content"].overwrites = {rc: discord.PermissionOverwrite(view_channel=True)}
    parti = g.ajoute("ancien_va-content", cat_p)
    renomme = Membre(7300, "nouveau_nom", g)
    g.members.append(renomme)
    c_ren = g.ajoute("ancien_nom-content", cat_p)
    c_ren.overwrites = {renomme: discord.PermissionOverwrite(view_channel=True)}
    outils_ids = {c.id for c in g.outils.values()}

    class _FauxW:
        bot = None

        async def require_admin(self, itx):
            return True

    it = Itx(g, g.archive, admin)
    courir(w.Welcome.ticketsall.callback(_FauxW(), it))
    texte, kw = it.response.envois[0]
    vue = kw.get("view")
    check("plan : les 4 salons de l'ancien dossier et le salon du VA parti, rien d'autre",
          "**5** salon(s) à supprimer" in texte and all(f"#roucham_79944-{s}" in texte for s in
                                                       ("menu", "spoofer", "download", "numero-mail"))
          and "#ancien_va-content" in texte, texte)
    check("plan : ni outils, ni archive, ni le -content de roucham, ni celui du VA renommé",
          not any(n in texte for n in ("📋・menu", "all-download", "#roucham_79944-content",
                                        "#ancien_nom-content", "#va_a-content")), texte)
    check("plan : un -content par personne dans 📁 SALONS PERSO ; outils et archive pas touchés",
          "salon `-content` par personne" in texte and "pas touchés" in texte, texte)
    check("plan : les manquants -- le staff, va_b et celui qui lance (le renommé a le sien)",
          "**3** salon(s) manquant(s)" in texte, texte)

    async def _confirmer():
        it2 = Itx(g, g.archive, admin)
        await vue.children[0].callback(it2)
        return it2
    it2 = courir(_confirmer())
    restants = {c.id for c in g.text_channels}
    check("après : les 4 salons communs sont toujours là, intacts",
          outils_ids <= restants and all(not c.supprime for c in g.outils.values()))
    check("après : l'archive all-download est toujours là", g.archive.id in restants)
    check("après : l'ancien dossier ne garde que son -content, rangé dans SALONS PERSO",
          all(vieux[s].supprime for s in ("menu", "spoofer", "download", "numero-mail"))
          and not vieux["content"].supprime and oc.est_categorie_perso(vieux["content"].category))
    check("après : la catégorie vide de l'ancien dossier est retirée",
          "[cat] roucham_79944" in g.supprimes, g.supprimes)
    check("après : le -content du VA renommé est gardé (rien perdu de ce qu'il a reçu)",
          not c_ren.supprime)
    check("après : va_b et le staff ont leur -content dans SALONS PERSO, aucun dossier",
          all(oc.content_de(g, m) is not None and oc.est_categorie_perso(oc.content_de(g, m).category)
              for m in (va3, g.staff))
          and not any(n.endswith(("-menu", "-spoofer", "-download", "-numero-mail"))
                      for n in (c.name for c in g.text_channels) if not w.salon_de_service(n)),
          [(m.name, getattr(oc.content_de(g, m), "name", None),
            getattr(getattr(oc.content_de(g, m), "category", None), "name", None))
           for m in (va3, g.staff)] + [c.name for c in g.text_channels])
    check("après : celui qui lance /ticketsall a aussi son -content (« et pour moi aussi »)",
          oc.content_de(g, admin) is not None
          and oc.est_categorie_perso(oc.content_de(g, admin).category))
    recap = it2.followup.envois[-1][0] if it2.followup.envois else ""
    check("récap : 1/1 par personne", "`va_b` — 1/1" in recap and "🛠" not in recap, recap)
finally:
    for k, v in _sauve_t.items():
        setattr(w, k, v)
    asyncio.sleep = _sleep


# ══════════════════════════════════ 7. constats de la relecture (30/10) ══
print("7. Constats de la relecture")


class GuildeLente(Guilde):
    """Discord répond à la création, puis SON événement met l'objet dans le
    cache de discord.py un peu plus tard -- comme en vrai. `vrais` : ce que
    Discord compte dans chaque catégorie, cache ou pas."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.vrais = {}
        self.refus = 0

    async def create_category(self, name, overwrites=None, reason="", **kw):
        await _sleep(0.005)
        self._refuser()
        c = Categorie(self, name)
        c.overwrites = overwrites or {}
        self.crees.append(("categorie", name))
        asyncio.get_running_loop().call_later(0.05, self._cats.append, c)
        return c

    async def create_text_channel(self, name, category=None, overwrites=None, reason="", **kw):
        await _sleep(0.005)
        self._refuser()
        if category is not None:
            n = self.vrais.get(category.id, len(category.channels))
            if n >= 50:
                self.refus += 1
                raise discord.HTTPException(types.SimpleNamespace(status=400, reason="Bad Request"),
                                            "In parent_id: Maximum number of channels in category "
                                            "reached (50)")
            self.vrais[category.id] = n + 1
        c = Salon(self, name, category)
        c.overwrites = overwrites or {}
        self.crees.append(("salon", name))
        asyncio.get_running_loop().call_later(0.05, self._salons.append, c)
        return c


def _youcham_lent(n_plein=0):
    g = GuildeLente(YOUCHAM, "YouCham")
    g.rem = Membre(REM, "Rem", g, bot=True)
    g.members.append(g.rem)
    if n_plein:
        cat = g.ajoute_cat(oc.CATEGORIE_PERSO)
        for i in range(n_plein):
            g.ajoute(f"plein{i:02d}-content", cat)
        g.cat1 = cat
    return g


_sauve_7 = {"adm": w._membre_bot_admin, "marche": u._jb_models_marche,
            "emojis": (u.ensure_identity_emojis, u.ensure_reserve_emojis, u.ensure_action_emojis),
            "status": nm.numgen.status}
try:
    w._membre_bot_admin = lambda gg: getattr(gg, "rem", None)
    asyncio.sleep = _instant

    # ── 7a. deux pseudos, une même base (« lea.m » / « leam ») ; pseudo repris
    print("  7a. pseudos qui se ressemblent")
    g = youcham(n_va=0)
    lea, leam = Membre(7600, "lea.m", g), Membre(7601, "leam", g)
    g.members += [lea, leam]
    courir(w.create_us_tickets(g, lea))
    cr, err = courir(w.create_us_tickets(g, leam))
    c_lea, c_leam = oc.content_de(g, lea), oc.content_de(g, leam)
    check("« leam » après « lea.m » : son PROPRE salon, pas celui de lea.m",
          c_lea is not None and c_leam is not None and c_lea is not c_leam
          and c_lea.name == "leam-content" and c_leam.name == "leam-7601-content"
          and cr == [c_leam] and not err,
          (getattr(c_lea, "name", None), getattr(c_leam, "name", None), cr, err))
    check("… à lui seul : sa règle, pas celle de lea.m",
          c_leam.overwrites.get(leam) is not None and lea not in c_leam.overwrites
          and leam not in c_lea.overwrites)
    check("… rangé dans 📁 SALONS PERSO, et relancé : rien de plus",
          oc.est_categorie_perso(c_leam.category)
          and courir(w.create_us_tickets(g, leam)) == ([], []))
    S7 = g.outils
    check("spoofer, download : chacun reçoit chez lui",
          spf._cible_content(Itx(g, S7["spoofer"], leam, CSPF)) is c_leam
          and spf._cible_content(Itx(g, S7["spoofer"], lea, CSPF)) is c_lea
          and tl.salon_de_livraison(S7["download"], leam) is c_leam
          and tl.salon_de_livraison(S7["download"], lea) is c_lea)
    nm.numgen.status = lambda: {"sms_ok": True, "mail_ok": True}
    FN7 = _FauxNum()
    courir(nm.NumerosCog.clic(FN7, Itx(g, S7["numero"], leam), "sms"))
    check("numéro de « leam » : SA carte, rien dans un -content (ni le sien, ni celui de lea.m)",
          len(FN7.achats) == 1 and _carte_de(FN7.achats[0], S7["numero"], leam)
          and not FN7.bas, (FN7.bas, FN7.achats))
    u._jb_models_marche = lambda marche="us": ["lola", "julia"]
    UC.appels.clear()
    courir(u.JBActionButton("lola", "pp", 2).callback(Itx(g, S7["menu"], leam, COGS, ephemere=True)))
    check("menu de « leam » : le contenu chez lui",
          [m.content for m in c_leam.messages] == ["profilepic pour lola"] and not c_lea.messages,
          ([m.content for m in c_leam.messages], [m.content for m in c_lea.messages]))

    # un nouveau venu reprend le pseudo d'un VA parti
    g = youcham(n_va=0)
    cat = courir(oc.categorie_perso(g))
    vieux_bob = g.ajoute("bob-content", cat)
    vieux_bob.overwrites = {g.default_role: discord.PermissionOverwrite(view_channel=False),
                            discord.Object(id=4242): discord.PermissionOverwrite(view_channel=True)}
    courir(vieux_bob.send("la video du VA parti"))
    bob = Membre(7700, "bob", g)
    g.members.append(bob)
    cr, err = courir(w.create_us_tickets(g, bob))
    c_bob = oc.content_de(g, bob)
    check("pseudo repris : le nouveau « bob » a un salon neuf, pas l'historique de l'ancien",
          c_bob is not None and c_bob is not vieux_bob and c_bob.name == "bob-7700-content"
          and cr == [c_bob] and not vieux_bob.supprime,
          (getattr(c_bob, "name", None), cr, err))

    # /ticketsall : deux salons « leam-content » à deux personnes, et le salon
    # au nom de bob qui n'est pas à lui
    g = youcham(n_va=0)
    admin = Membre(1, "proprio", g)
    lea, leam, bob = Membre(7600, "lea.m", g), Membre(7601, "leam", g), Membre(7700, "bob", g)
    g.members += [admin, lea, leam, bob]
    cat = courir(oc.categorie_perso(g))
    a1 = g.ajoute("leam-content", cat)
    a1.overwrites = {lea: discord.PermissionOverwrite(view_channel=True)}
    a2 = g.ajoute("leam-content", cat)
    a2.overwrites = {leam: discord.PermissionOverwrite(view_channel=True)}
    courir(a2.send("livre a leam"))
    vb = g.ajoute("bob-content", cat)
    vb.overwrites = {discord.Object(id=4242): discord.PermissionOverwrite(view_channel=True)}
    nb = g.ajoute("bob-7700-content", cat)
    nb.overwrites = {bob: discord.PermissionOverwrite(view_channel=True)}

    class _FauxW7:
        bot = None

        async def require_admin(self, itx):
            return True

    it = Itx(g, g.archive, admin)
    courir(w.Welcome.ticketsall.callback(_FauxW7(), it))
    texte, kw = it.response.envois[0]
    check("/ticketsall : deux « leam-content » à deux VA, aucun n'est un doublon à supprimer",
          "#leam-content" not in texte and "rien à supprimer" in texte, texte)
    check("/ticketsall : le salon au nom de bob qui n'est pas à lui est gardé ET signalé",
          "#bob-content porte le nom de bob sans être à lui" in texte
          and "#bob-7700-content" not in texte, texte)
    it2 = Itx(g, g.archive, admin)
    courir(kw["view"].children[0].callback(it2))
    check("/ticketsall confirmé : les deux salons leam et les deux salons bob sont là",
          not any(c.supprime for c in (a1, a2, vb, nb)))
    recap = it2.followup.envois[-1][0] if it2.followup.envois else ""
    check("récap : lea.m, leam et bob à 1/1",
          all(f"`{n}` — 1/1" in recap for n in ("leam", "bob")) and "🛠" not in recap, recap)

    # ── 7b. arrivées simultanées
    print("  7b. arrivées simultanées")

    async def _ensemble(g, membres):
        r = await asyncio.gather(*(w.create_us_tickets(g, m) for m in membres))
        await _sleep(0.12)           # les événements de Discord arrivent
        return r

    g = _youcham_lent()
    A, B = Membre(7801, "arrivee_a", g), Membre(7802, "arrivee_b", g)
    g.members += [A, B]
    r = courir(_ensemble(g, (A, B)))
    perso = [c for c in g.categories if oc.est_categorie_perso(c)]
    check("deux arrivées dans la même seconde : UNE seule 📁 SALONS PERSO",
          [x for x in g.crees if x[0] == "categorie"] == [("categorie", "📁 SALONS PERSO")]
          and len(perso) == 1, g.crees)
    check("… et chacun son -content dedans, sans erreur",
          all(not err for _cr, err in r) and all(
              oc.content_de(g, m) is not None and oc.content_de(g, m).category is perso[0]
              for m in (A, B)), r)

    g = _youcham_lent()
    D = Membre(7806, "arrivee_f", g)
    g.members.append(D)

    async def _deux_fois():
        r1 = await w.create_us_tickets(g, D)
        r2 = await w.create_us_tickets(g, D)      # avant l'événement de Discord
        await _sleep(0.12)
        return r1, r2
    r1, r2 = courir(_deux_fois())
    check("relancé avant que Discord ait tout envoyé : ni second salon, ni déplacement",
          len(r1[0]) == 1 and r2 == ([], []) and not g.deplaces
          and sum(1 for x in g.crees if x[0] == "salon") == 1, (r1, r2, g.deplaces, g.crees))

    g = _youcham_lent(n_plein=49)
    A, B = Membre(7803, "arrivee_c", g), Membre(7804, "arrivee_d", g)
    g.members += [A, B]
    r = courir(_ensemble(g, (A, B)))
    ca, cb = oc.content_de(g, A), oc.content_de(g, B)
    check("à 49 salons, deux arrivées : la 50e dans la catégorie, la suivante dans « … 2 »",
          all(not err for _cr, err in r) and ca is not None and cb is not None
          and ca.category is g.cat1 and cb.category.name == "📁 SALONS PERSO 2"
          and [x for x in g.crees if x[0] == "categorie"] == [("categorie", "📁 SALONS PERSO 2")],
          (r, getattr(getattr(cb, "category", None), "name", None), g.crees))
    check("… sans essai refusé par Discord : le salon tout juste créé est compté",
          g.refus == 0, g.refus)

    g = _youcham_lent(n_plein=49)
    g.vrais[g.cat1.id] = 50          # un 50e que le cache n'a pas encore vu
    C = Membre(7805, "arrivee_e", g)
    g.members.append(C)
    r = courir(_ensemble(g, (C,)))
    cc = oc.content_de(g, C)
    check("Discord dit « pleine » malgré le compte : reprise dans « … 2 », le VA a son salon",
          not r[0][1] and cc is not None and cc.category.name == "📁 SALONS PERSO 2"
          and g.refus == 1, (r, g.refus))

    # ── 7c. outils_communs.py absent du déploiement : Youl4b ne bouge pas
    print("  7c. module absent : Youl4b inchangé")
    gl = Guilde(YOUL4B, "l")
    dos = gl.ajoute_cat("bob")
    mn, cn = gl.ajoute("bob-menu", dos), gl.ajoute("bob-content", dos)
    adm_l = Membre(1, "proprio", gl)
    bob_l = Membre(9200, "bob", gl)
    gl.members += [adm_l, bob_l]
    _vrai_oc = sys.modules["outils_communs"]
    sys.modules["outils_communs"] = None      # « import outils_communs » lève
    try:
        check("module absent : Youl4b, le -content du dossier est toujours trouvé",
              u._us_content_target(types.SimpleNamespace(channel=mn, guild=gl, user=bob_l)) is cn)
        check("module absent : spoofer, download, numéro et menu ne lisent pas YouCham sur Youl4b",
              not spf._clic_us(mn) and not tl._clic_us(mn) and not nm._clic_us(mn)
              and not u._salon_outil_commun(mn) and tl.salon_de_livraison(
                  gl.ajoute("bob-download", dos), bob_l) is cn)
        it = Itx(gl, mn, adm_l)
        courir(w.Welcome.ticketsall.callback(_FauxW7(), it))
        texte = it.response.envois[0][0] if it.response.envois else ""
        check("module absent : /ticketsall sur Youl4b range comme avant",
              "illisible" not in texte and "dossier par personne" in texte, texte)
        g = youcham(n_va=0)
        it = Itx(g, g.archive, Membre(1, "proprio", g))
        courir(w.Welcome.ticketsall.callback(_FauxW7(), it))
        texte = it.response.envois[0][0] if it.response.envois else ""
        check("module absent : /ticketsall sur YouCham refuse (ne supprime rien)",
              "illisible" in texte, texte)
    finally:
        sys.modules["outils_communs"] = _vrai_oc

    # ── 7d. salons communs renommés à la main
    print("  7d. salons communs renommés")
    u.ensure_identity_emojis = u.ensure_reserve_emojis = u.ensure_action_emojis = _rien_emoji
    g = youcham(n_va=2, avec_outils=False)
    cat_p = courir(oc.categorie_perso(g))
    for va in g.vas:
        c = g.ajoute(w._us_ticket_name(va, "content"), cat_p)
        c.overwrites = {va: discord.PermissionOverwrite(view_channel=True)}
    V1, V2, ST = g.vas[0], g.vas[1], g.staff
    K1 = oc.content_de(g, V1)
    bot7 = _FauxBot([g])
    bot7.cogs = {"Spoofer": _FauxSpfCog(bot7), "Telechargement": _FauxDlCog(bot7)}
    courir(oc.assurer(g, bot7))
    cat_o = discord.utils.find(oc.est_categorie_outils, g.categories)
    R = {oc._cle(c.name): c for c in cat_o.text_channels}
    etat = oc._etat().get(str(YOUCHAM)) or {}
    check("assurer note l'id de 🧰 OUTILS et de ses quatre salons (data/, safe_json)",
          etat.get("categorie") == cat_o.id
          and etat.get("salons") == {k: R[k].id for k in oc.CLES}, etat)
    for k, nouveau in (("menu", "📋・menus-va"), ("spoofer", "📤・spoof"),
                       ("download", "⬇️・dl"), ("numero", "📱・phone")):
        R[k].name = nouveau
    cat_o.name = "🧰 TOOLS"
    check("renommés (salons et catégorie) : toujours reconnus, chacun son outil",
          all(oc.est_salon_outil(R[k], k) for k in oc.CLES)
          and oc.est_categorie_outils(cat_o) and not oc.est_salon_outil(R["menu"], "numero"))
    n_crees = len(g.crees)
    b = courir(oc.assurer(g, bot7))
    check("renommés : l'entretien ne recrée ni catégorie ni salon, ne repose aucun panneau",
          len(g.crees) == n_crees and not b["panneaux"] and not b["rates"], (b, g.crees[n_crees:]))
    # le staff reste sans -content : Discord refuse de lui en creer un
    g.bloque = _interdit()
    # numéro : la carte du cliqueur, jamais le numéro dans le panneau renommé
    nm.numgen.status = lambda: {"sms_ok": True, "mail_ok": True}
    FN7 = _FauxNum()
    courir(nm.NumerosCog.clic(FN7, Itx(g, R["numero"], V1), "sms"))
    check("📱 renommé « phone » : toujours une carte éphémère, rien dans le -content",
          len(FN7.achats) == 1 and _carte_de(FN7.achats[0], R["numero"], V1)
          and not FN7.bas, (FN7.bas, FN7.achats))
    poses_n = []
    nm.poser_panneau = _faux_poser
    nm._salon = lambda cid: {}
    try:
        courir(nm.NumerosCog._panneau_commun.coro(types.SimpleNamespace(
            bot=types.SimpleNamespace(guilds=[g]))))
    finally:
        nm.poser_panneau = _vrai_poser
        nm._salon = _sauve_n[0]
    check("Rem repose son panneau dans le salon renommé, et nulle part ailleurs",
          poses_n == ["📱・phone"], poses_n)
    # download et spoofer
    check("⬇️ renommé : livré chez le cliqueur ; staff nulle part",
          tl.salon_de_livraison(R["download"], V1) is K1
          and tl.salon_de_livraison(R["download"], ST) is None)
    DL7 = _FauxDlCog(_FauxBot())
    it = Itx(g, R["download"], V1, {"Telechargement": DL7})
    m = tl.ModalCompte(DL7)
    m.pseudo._value, m.combien._value = "sky.ards", "5"
    courir(m.on_submit(it))
    check("⬇️ renommé : le compte choisi part en éphémère, le panneau de tous n'est pas réécrit",
          it.response.envois and it.response.envois[0][1].get("ephemeral") is True
          and not R["download"].edites)
    it = Itx(g, R["spoofer"], ST, CSPF)
    courir(_avec_creation(spf.SpfGo(3).callback(it)))
    b = courir(spf.Spoofer.traiter(SPF, Itx(g, R["spoofer"], ST, CSPF),
                                   types.SimpleNamespace(filename="a.jpg", size=10), 3))
    check("📤 renommé : staff sans salon (refusé par Discord) : fenêtre, puis rien livré, "
          "ni au commun",
          len(it.response.modales) == 1 and b["refus"] == "salon"
          and spf._cible_content(Itx(g, R["spoofer"], ST, CSPF)) is None
          and not [m for m in R["spoofer"].messages if m.content], b)
    it = Itx(g, R["spoofer"], V1, CSPF)
    fq = spf.FenetreQuantite(5)
    fq.nombre._value = "2"
    courir(fq.on_submit(it))
    check("📤 renommé : le 🔢 donne SON panneau en éphémère, celui du salon ne bouge pas",
          it.response.envois and it.response.envois[0][1].get("ephemeral") is True
          and not R["spoofer"].edites)
    # menu : le choix d'une model ne pose rien dans le salon renommé
    u._jb_models_marche = lambda marche="us": ["lola", "julia"]
    n_msgs = len(R["menu"].messages)
    it = Itx(g, R["menu"], V1, COGS, ephemere=True)
    courir(u._jb_model_panneau(it, UC, "lola"))
    check("📋 renommé : le panneau de la model en éphémère, rien d'épinglé dans le salon",
          it.response.envois and it.response.envois[0][1].get("ephemeral") is True
          and len(R["menu"].messages) == n_msgs and R["menu"].id not in u._JB_PANNEAU_COURANT
          and str(R["menu"].id) not in u._jb_panel_ids())
    # le filet tient même sans data/ (état perdu ET salons renommés)
    oc.ETAT.unlink()
    general = next(c for c in g.text_channels if c.name == "général")
    check("état perdu et salons renommés : plus reconnus par nom, mais rien n'y est livré",
          not oc.est_salon_outil(R["download"])
          and tl.salon_de_livraison(R["download"], ST) is None
          and tl.salon_de_livraison(R["download"], V1) is K1
          and spf._cible_content(Itx(g, R["spoofer"], ST, CSPF)) is None
          and nm._clic_commun(R["numero"]) and u._salon_outil_commun(R["menu"]))
    check("un salon public quelconque (« général ») de YouCham : livraison chez le cliqueur",
          tl.salon_de_livraison(general, V1) is K1 and tl.salon_de_livraison(general, ST) is None
          and spf._cible_content(Itx(g, general, V2, CSPF)) is oc.content_de(g, V2)
          and nm._clic_commun(general) and not nm._salon_commun(general))
    check("… mais un clic DANS un -content y reste (carte du numéro, menu des brutes)",
          not nm._clic_commun(K1) and tl.salon_de_livraison(K1, ST) is K1
          and not u._salon_outil_commun(K1))

    # ── 7e. pas de commande slash dans les salons communs
    print("  7e. lecture seule : pas de commande")
    for nom_cas, gg in (("sans vérification", youcham(n_va=0)),):
        d = oc.droits_outil(gg, (gg.me,))
        o = d[gg.default_role]
        check(f"salons communs ({nom_cas}) : ni commande slash, ni appli externe, ni activité",
              o.use_application_commands is False and o.use_external_apps is False
              and o.use_embedded_activities is False and o.view_channel is True
              and o.send_messages is False and d[gg.me].send_messages is True)
    _rv = oc._role_verifie
    gg = youcham(n_va=0)
    verifie = Role(55, "✅ Vérifié")
    oc._role_verifie = lambda guilde: verifie
    try:
        d = oc.droits_outil(gg, (gg.me,))
    finally:
        oc._role_verifie = _rv
    check("salons communs (avec vérification) : le vérifié voit, sans commande ; @everyone ne voit pas",
          d[gg.default_role].view_channel is False and d[verifie].view_channel is True
          and d[verifie].use_application_commands is False and d[verifie].send_messages is False)

    # ── 7f. changer de model : répondre AVANT d'effacer l'ancien panneau
    print("  7f. changer de model : réponse d'abord")
    g = youcham(n_va=1)
    cat_p = courir(oc.categorie_perso(g))
    kv = g.ajoute(w._us_ticket_name(g.vas[0], "content"), cat_p)
    kv.overwrites = {g.vas[0]: discord.PermissionOverwrite(view_channel=True)}
    it1 = Itx(g, g.outils["menu"], g.vas[0], COGS, ephemere=True)
    courir(u._jb_model_panneau(it1, UC, "lola"))
    ancien = it1.originale
    it2 = Itx(g, g.outils["menu"], g.vas[0], COGS, ephemere=True)
    vu = {}

    async def _effacer(*a, **k):
        vu["repondu"] = it2.response.is_done()
        ancien.supprime = True
    ancien.delete = _effacer
    courir(u._jb_model_panneau(it2, UC, "julia"))
    check("le nouveau panneau part AVANT l'effacement de l'ancien (10062 évité)",
          vu.get("repondu") is True and ancien.supprime, vu)
    check("… et c'est le nouveau qui est retenu pour la prochaine fois",
          u._DERNIER_PANNEAU_JB.get(g.vas[0].id) is it2.originale)
finally:
    w._membre_bot_admin = _sauve_7["adm"]
    u._jb_models_marche = _sauve_7["marche"]
    u.ensure_identity_emojis, u.ensure_reserve_emojis, u.ensure_action_emojis = _sauve_7["emojis"]
    nm.numgen.status = _sauve_7["status"]
    asyncio.sleep = _sleep


# ═══════════════════════ 8. clic sans -content : le salon est créé au clic ══
# Propriétaire, 30/10 : « 📋 Ouvrir mon menu » lui répondait REFUS -- arrivé
# avant les outils communs, il n'avait pas de -content --, puis « met ça aussi
# stp ». Un clic sans salon le crée, comme à l'arrivée, puis livre dedans.
print("8. Clic sans -content : le salon perso est créé au clic")
_sauve_8 = {"adm": w._membre_bot_admin, "marche": u._jb_models_marche,
            "status": nm.numgen.status, "principal": w._bot_principal}


def _perso_de(gg, m):
    """Le -content de `m`, s'il vit dans une 📁 SALONS PERSO."""
    c = oc.content_de(gg, m)
    return c if c is not None and oc.est_categorie_perso(c.category) else None


def _droits_ok(gg, c, m):
    """Les droits de create_us_tickets : privé ; le VA, Ryuk et Rem."""
    ow = getattr(c, "overwrites", None) or {}
    return (set(ow) == {gg.default_role, m, gg.me, gg.rem}
            and ow[gg.default_role].view_channel is False
            and ow[m].view_channel is True and ow[m].send_messages is True
            and ow[gg.me].view_channel is True and ow[gg.rem].view_channel is True)


def _outils_lents(gg):
    cat = gg.ajoute_cat(oc.CATEGORIE)
    return {cle: gg.ajoute(nom, cat) for cle, nom in oc.SALONS}


try:
    w._membre_bot_admin = lambda gg: getattr(gg, "rem", None)
    u._jb_models_marche = lambda marche="us": ["lola", "julia"]
    nm.numgen.status = lambda: {"sms_ok": True, "mail_ok": True}
    asyncio.sleep = _instant

    # ── 8a. menu
    print("  8a. menu")
    g = youcham(n_va=0)
    proprio, roucham = Membre(1, "proprio", g), Membre(7100, "roucham_79944", g)
    g.members += [proprio, roucham]
    S8 = g.outils
    itx = Itx(g, S8["menu"], proprio, COGS)
    courir(u.ouvrir_menu_commun(itx))
    c_p = _perso_de(g, proprio)
    check("📋 Ouvrir mon menu sans -content : salon créé dans 📁 SALONS PERSO, nom de l'arrivée",
          c_p is not None and c_p.name == w._us_ticket_name(proprio, "content")
          and ("categorie", "📁 SALONS PERSO") in g.crees, g.crees)
    check("… avec les droits de l'arrivée (privé : lui, Ryuk et Rem)",
          c_p is not None and _droits_ok(g, c_p, proprio),
          {getattr(k, "name", k): v.view_channel for k, v in getattr(c_p, "overwrites", {}).items()})
    env = itx.followup.envois
    check("… clic acquitté d'abord, puis le menu des models en suivi éphémère (une réponse)",
          itx.response.is_done() and not itx.response.envois and len(env) == 1
          and env[0][1].get("ephemeral") is True
          and any(i.startswith("jbus:ms:us:") for i in _ids(env[0][1]["view"])),
          (itx.response.envois, env))
    check("… et ce menu est retenu (effacé à la prochaine ouverture)",
          u._DERNIER_MENU_COMMUN.get(proprio.id) is not None)
    check("… rien dans le salon commun",
          not [m for m in S8["menu"].messages if m.content or m.vue])
    n = len(g.crees)
    itx = Itx(g, S8["menu"], proprio, COGS)
    courir(u.ouvrir_menu_commun(itx))
    check("rouvrir : rien de recréé, le menu en réponse directe comme avant",
          len(g.crees) == n and len(itx.response.envois) == 1 and not itx.followup.envois)
    UC.appels.clear()
    it = Itx(g, S8["menu"], roucham, COGS, ephemere=True)
    courir(u.JBActionButton("lola", "pp", 2).callback(it))
    c_r = _perso_de(g, roucham)
    check("action du panneau sans -content : salon créé, contenu livré DEDANS",
          c_r is not None and _droits_ok(g, c_r, roucham)
          and [m.content for m in c_r.messages] == ["profilepic pour lola"]
          and UC.appels == [("profilepic", roucham.id, "lola", 2)],
          (getattr(c_r, "name", None), UC.appels))
    check("… rien au commun ni chez un autre, aucun refus",
          not [m for m in S8["menu"].messages if m.content] and not c_p.messages
          and oc.REFUS not in [e[0] for e in it.response.envois + it.followup.envois])

    # ── 8b. spoofer : la fenêtre d'abord, la création derrière
    print("  8b. spoofer")
    sp_m = Membre(7101, "spoof_sans", g)
    g.members.append(sp_m)
    vu8 = {}

    async def _spf_clic():
        it = Itx(g, S8["spoofer"], sp_m, CSPF)
        await spf.SpfGo(2).callback(it)
        vu8["en_cours"] = oc.creation_en_cours(g, sp_m)
        vu8["salon_avant"] = oc.content_de(g, sp_m)
        for t in list(oc._CREATIONS.values()):
            await t
        return it
    it = courir(_spf_clic())
    check("📤 sans -content : la fenêtre est la PREMIÈRE réponse, la création tourne derrière",
          len(it.response.modales) == 1 and it.response.modales[0].q == 2
          and not it.response.envois and vu8["en_cours"] and vu8["salon_avant"] is None,
          (vu8, it.response.envois))
    c_s = _perso_de(g, sp_m)
    check("… puis le salon existe, droits de l'arrivée", c_s is not None and _droits_ok(g, c_s, sp_m))
    it = Itx(g, S8["spoofer"], sp_m, CSPF)
    b = courir(spf.Spoofer.traiter(SPF, it, types.SimpleNamespace(filename="doc.pdf", size=10), 2))
    check("… à la validation, cible_du_clic le retrouve : ce qui est dit part DEDANS",
          b["refus"] == "format" and c_s.messages
          and "format non pris" in (c_s.messages[-1].content or "") and not it.response.envois, b)

    gl8 = _youcham_lent()
    O8 = _outils_lents(gl8)
    vite = Membre(7102, "vite", gl8)
    gl8.members.append(vite)

    async def _valide_vite():
        it = Itx(gl8, O8["spoofer"], vite, CSPF)
        await spf.SpfGo(1).callback(it)
        en_cours = oc.creation_en_cours(gl8, vite)
        it2 = Itx(gl8, O8["spoofer"], vite, CSPF)
        await it2.response.defer()          # FenetreFichier.on_submit acquitte d'abord
        b = await spf.Spoofer.traiter(SPF, it2, types.SimpleNamespace(filename="doc.pdf", size=10), 1)
        await _sleep(0.12)                  # les événements de Discord arrivent
        return it, it2, en_cours, b
    it, it2, en_cours, b = courir(_valide_vite())
    c_v = oc.content_de(gl8, vite)
    check("📤 validée pendant la création : attendue, puis dite DANS le salon (pas de refus)",
          en_cours and b["refus"] == "format" and c_v is not None
          and any("format non pris" in (m.content or "") for m in c_v.messages)
          and oc.REFUS not in [e[0] for e in it2.response.envois + it2.followup.envois]
          and sum(1 for x in gl8.crees if x[0] == "salon") == 1, (b, gl8.crees))

    # ── 8c. download
    print("  8c. download")
    dl_m = Membre(7103, "dl_sans", g)
    g.members.append(dl_m)
    DL8 = _FauxDlCog(_FauxBot())
    CDL8 = {"Telechargement": DL8}
    P8 = tl.PanneauTelechargement(DL8)

    async def _dl_clic():
        it = Itx(g, S8["download"], dl_m, CDL8)
        await P8._compte(it)
        vu = (oc.creation_en_cours(g, dl_m), oc.content_de(g, dl_m))
        for t in list(oc._CREATIONS.values()):
            await t
        return it, vu
    it, vu = courir(_dl_clic())
    c_d = _perso_de(g, dl_m)
    check("👤 sans -content : la fenêtre est la PREMIÈRE réponse, la création tourne derrière",
          len(it.response.modales) == 1 and not it.response.envois and vu[0] and vu[1] is None, vu)
    check("… puis le salon existe, droits de l'arrivée", c_d is not None and _droits_ok(g, c_d, dl_m))
    it = Itx(g, S8["download"], dl_m, CDL8)
    m = tl.ModalCompte(DL8)
    m.pseudo._value, m.combien._value = "sky.ards", "4"
    courir(m.on_submit(it))
    check("… validée : ses options en éphémère",
          it.response.envois and it.response.envois[0][1].get("ephemeral") is True
          and "dl:tout" in _ids(it.response.envois[0][1]["view"]), it.response.envois)
    it = Itx(g, S8["download"], dl_m, CDL8)
    courir(P8._lancer(it, "reels"))
    check("… Reels : livré dans SON nouveau -content, confirmation en réponse directe",
          DL8.livrees and DL8.livrees[-1][0] is c_d
          and it.response.envois and it.response.envois[0][1].get("ephemeral") is True)

    vite2 = Membre(7104, "vite_dl", gl8)
    gl8.members.append(vite2)

    async def _dl_vite():
        it = Itx(gl8, O8["download"], vite2, CDL8)
        await P8._compte(it)
        it2 = Itx(gl8, O8["download"], vite2, CDL8)
        m = tl.ModalCompte(DL8)
        m.pseudo._value, m.combien._value = "sky.ards", "4"
        await m.on_submit(it2)              # création encore en cours
        it3 = Itx(gl8, O8["download"], vite2, CDL8)
        await P8._lancer(it3, "tout")       # l'attend
        await _sleep(0.12)
        return it2, it3
    it2, it3 = courir(_dl_vite())
    c_v2 = oc.content_de(gl8, vite2)
    check("👤 validée pendant la création : ses options, pas de refus",
          it2.response.envois and it2.response.envois[0][1].get("view") is not None
          and oc.REFUS not in [e[0] for e in it2.response.envois], it2.response.envois)
    check("… Tout : clic acquitté, création attendue, livré DEDANS, confirmation en suivi",
          c_v2 is not None and DL8.livrees[-1][0] is c_v2 and it3.response.is_done()
          and not it3.response.envois and it3.followup.envois
          and it3.followup.envois[0][1].get("ephemeral") is True
          and c_v2.mention in (it3.followup.envois[0][0] or ""),
          (it3.response.envois, it3.followup.envois))

    # ── 8d. numéro
    print("  8d. numéro")
    nu_m = Membre(7105, "num_sans", g)
    g.members.append(nu_m)
    FN8 = _FauxNum()
    it = Itx(g, S8["numero"], nu_m)
    n_cr = len(g.crees)
    courir(nm.NumerosCog.clic(FN8, it, "sms"))
    check("📱 sans -content : sa carte éphémère, et aucun salon créé pour ça",
          FN8.achats and _carte_de(FN8.achats[-1], S8["numero"], nu_m) and not FN8.bas
          and len(g.crees) == n_cr and _perso_de(g, nu_m) is None,
          (FN8.bas, FN8.achats, g.crees[n_cr:]))
    check("… une seule réponse : la carte, tout de suite (rien à créer d'abord)",
          _carte_envoyee(it) and not it.followup.envois, (it.response.envois, it.followup.envois))

    class GuildeVueRem(Guilde):
        """YouCham tel que le voit Rem : son propre cache, où le salon que
        Ryuk vient de créer n'est pas encore (l'événement suit)."""

        def __init__(self, vue_ryuk):
            super().__init__(YOUCHAM, "YouCham")
            self.me = Membre(REM, "Rem", self, bot=True)
            self.members = [self.me]
            self.vue_ryuk = vue_ryuk
            self.lus = []

        async def fetch_channel(self, cid):
            c = self.vue_ryuk.get_channel(cid)
            if c is None:
                raise discord.NotFound(_Rep404(), "Unknown Channel")
            copie = Salon(self, c.name)
            copie.id, copie.overwrites = c.id, dict(c.overwrites)
            self._salons.append(copie)
            self.lus.append(cid)
            return copie

    gR = GuildeVueRem(g)
    catR = gR.ajoute_cat(oc.CATEGORIE)
    numR = gR.ajoute("📱・numéro", catR)
    clic_R, clic_g = Membre(7106, "rem_clic", gR), Membre(7106, "rem_clic", g)
    gR.members.append(clic_R)
    g.members.append(clic_g)
    w._bot_principal = lambda: types.SimpleNamespace(
        get_guild=lambda gid: g if gid == YOUCHAM else None)
    # Le 📱・numéro ne cree plus de salon (carte ephemere, 31/10) : Rem n'appelle
    # plus perso_ou_creer, qui reste teste ici tel quel.
    vu_R = courir(oc.perso_ou_creer(gR, clic_R))
    c_ry = _perso_de(g, clic_g)
    check("perso_ou_creer chez Rem : le salon est créé par Ryuk, avec la règle de Ryuk ET de Rem",
          c_ry is not None and _droits_ok(g, c_ry, clic_g) and not gR.crees, (g.crees[-2:], gR.crees))
    check("… et rendu tel que Rem le voit (relu, pas l'objet de Ryuk)",
          vu_R is not None and vu_R.guild is gR and vu_R.id == c_ry.id and gR.lus == [c_ry.id],
          (vu_R, gR.lus))

    # Relecture du 30/10 : Ryuk pas encore pret (sa reference existe des avant
    # bot.start) ou en reconnexion, Rem en ligne. Le repli sur Rem creait un
    # salon SANS la regle de Ryuk, que rien ne repose ensuite.
    av_R, av_g = Membre(7110, "rem_aveugle", gR), Membre(7110, "rem_aveugle", g)
    gR.members.append(av_R)
    g.members.append(av_g)
    n_g, n_R = len(g.crees), len(gR.crees)
    for etat, principal in (
            ("hors ligne", types.SimpleNamespace(get_guild=lambda gid: None)),
            ("serveur unavailable", types.SimpleNamespace(
                get_guild=lambda gid: types.SimpleNamespace(id=gid, unavailable=True)))):
        w._bot_principal = lambda principal=principal: principal
        tampon = io.StringIO()
        with contextlib.redirect_stdout(tampon):
            vu = courir(oc.perso_ou_creer(gR, av_R))
        journal = tampon.getvalue()
        check(f"perso_ou_creer chez Rem, Ryuk {etat} : rien n'est créé (ni par Rem, ni par Ryuk)",
              vu is None and len(gR.crees) == n_R and len(g.crees) == n_g
              and oc.content_de(gR, av_R) is None and oc.content_de(g, av_g) is None,
              (gR.crees[n_R:], g.crees[n_g:], vu))
        check(f"… la cause au journal ({etat})",
              "non cree au clic" in journal and "ne voit pas ce serveur" in journal,
              journal[-300:])
    w._bot_principal = lambda: types.SimpleNamespace(
        get_guild=lambda gid: g if gid == YOUCHAM else None)
    vu = courir(oc.perso_ou_creer(gR, av_R))
    c_av = _perso_de(g, av_g)
    check("… Ryuk revenu, l'appel suivant crée le salon (par Ryuk) : rien n'est resté bloqué",
          c_av is not None and _droits_ok(g, c_av, av_g) and len(gR.crees) == n_R
          and vu is not None and vu.guild is gR and vu.id == c_av.id, (g.crees[n_g:], vu))
    w._bot_principal = _sauve_8["principal"]

    # ── 8e. clics simultanés
    print("  8e. clics simultanés")
    gl9 = _youcham_lent()
    O9 = _outils_lents(gl9)
    dbl = Membre(7107, "double_clic", gl9)
    gl9.members.append(dbl)
    FN9 = _FauxNum()

    async def _ensemble_clics():
        i1 = Itx(gl9, O9["menu"], dbl, COGS)
        i2 = Itx(gl9, O9["numero"], dbl)
        i3 = Itx(gl9, O9["spoofer"], dbl, CSPF)
        i4 = Itx(gl9, O9["menu"], dbl, COGS)
        await asyncio.gather(u.ouvrir_menu_commun(i1), nm.NumerosCog.clic(FN9, i2, "sms"),
                             spf.SpfGo(1).callback(i3), u.ouvrir_menu_commun(i4))
        for t in list(oc._CREATIONS.values()):
            await t
        await _sleep(0.12)
        return i1, i2, i3, i4
    i1, i2, i3, i4 = courir(_ensemble_clics())
    c9 = oc.content_de(gl9, dbl)
    check("quatre clics dans la même seconde (📋 ×2, 📱, 📤) : UN salon, UNE catégorie",
          sum(1 for x in gl9.crees if x[0] == "salon") == 1
          and [x for x in gl9.crees if x[0] == "categorie"] == [("categorie", "📁 SALONS PERSO")]
          and c9 is not None, gl9.crees)
    check("… et chacun s'en sert : menus ouverts, carte du numéro en éphémère, fenêtre ouverte",
          all(i.followup.envois and i.followup.envois[0][1].get("view") is not None for i in (i1, i4))
          and not FN9.bas and FN9.achats and _carte_de(FN9.achats[-1], O9["numero"], dbl)
          and _carte_envoyee(i2) and len(i3.response.modales) == 1
          and not [i for i in (i1, i2, i3, i4) if oc.REFUS in [e[0] for e in
                                                             i.response.envois + i.followup.envois]])

    # ── 8f. Discord refuse la création : REFUS, cause au journal
    print("  8f. création refusée")
    gf8 = youcham(n_va=0)
    gf8.bloque = _interdit()
    ref = Membre(7108, "refuse", gf8)
    gf8.members.append(ref)
    tampon = io.StringIO()
    with contextlib.redirect_stdout(tampon):
        itx = Itx(gf8, gf8.outils["menu"], ref, COGS)
        courir(u.ouvrir_menu_commun(itx))
    journal = tampon.getvalue()
    check("Discord refuse : REFUS au cliqueur (une seule réponse), ni salon ni catégorie",
          itx.followup.envois == [(oc.REFUS, {"ephemeral": True})] and not itx.response.envois
          and oc.content_de(gf8, ref) is None and not gf8.crees, (itx.followup.envois, gf8.crees))
    check("… et la cause au journal", "non cree au clic" in journal and "Forbidden" in journal,
          journal[-300:])

    # ── 8g. un bot n'a jamais de salon ; Youl4b inchangé
    print("  8g. bots, autres serveurs")
    gb = youcham(n_va=0)
    robot = Membre(424242, "un_bot", gb, bot=True)
    gb.members.append(robot)
    it_m = Itx(gb, gb.outils["menu"], robot, COGS)
    courir(u.ouvrir_menu_commun(it_m))
    it_s = Itx(gb, gb.outils["spoofer"], robot, CSPF)
    courir(spf.SpfGo(1).callback(it_s))
    it_d = Itx(gb, gb.outils["download"], robot, CDL8)
    courir(P8._compte(it_d))
    it_n = Itx(gb, gb.outils["numero"], robot)
    n_ach = len(FN8.achats)
    courir(nm.NumerosCog.clic(FN8, it_n, "sms"))
    check("un bot qui clique : aucun salon, refus avant toute fenêtre",
          not gb.crees and not it_s.response.modales and not it_d.response.modales
          and it_s.response.envois == [(oc.REFUS, {"ephemeral": True})]
          and it_d.response.envois == [(oc.REFUS, {"ephemeral": True})]
          and oc.REFUS in [e[0] for e in it_m.followup.envois], gb.crees)
    check("… ni numéro : un refus éphémère, rien acheté",
          len(FN8.achats) == n_ach and len(it_n.response.envois) == 1
          and it_n.response.envois[0][1].get("ephemeral") is True
          and it_n.response.envois[0][1].get("view") is None, it_n.response.envois)

    async def _bot_direct():
        return oc.lancer_perso(gb, robot), await oc.perso_ou_creer(gb, robot)
    check("lancer_perso / perso_ou_creer d'un bot : rien", courir(_bot_direct()) == (None, None)
          and not gb.crees)
    gy = Guilde(YOUL4B, "l")
    vy = Membre(9300, "vy", gy)
    gy.members.append(vy)

    async def _youl4b():
        return oc.lancer_perso(gy, vy), await oc.perso_ou_creer(gy, vy)
    check("Youl4b : ce chemin ne crée rien (ses dossiers ne changent pas)",
          courir(_youl4b()) == (None, None) and not gy.crees)
    check("aucune création laissée en cours", not oc._CREATIONS, list(oc._CREATIONS))
finally:
    w._membre_bot_admin = _sauve_8["adm"]
    u._jb_models_marche = _sauve_8["marche"]
    nm.numgen.status = _sauve_8["status"]
    w._bot_principal = _sauve_8["principal"]
    asyncio.sleep = _sleep


nm._salon, nm._salon_ecrire, nm._retirer_carte = _sauve_reg

# ═══════════════════════════════════════════════════ 6. « YouLab » ══
print("6. Textes")
check("aucun texte dit à quelqu'un ne contient « YouLab »",
      not [t for t in TEXTES if "youlab" in t.lower()], [t for t in TEXTES if "youlab" in t.lower()])
check("ni le module, ni le refus, ni les noms de salons",
      "youlab" not in _src_oc.lower() and "youlab" not in oc.REFUS.lower())
check("refus court, tutoiement, sans montant",
      len(oc.REFUS) < 80 and "Tu " in oc.REFUS and "$" not in oc.REFUS and "€" not in oc.REFUS)

# ═════════════════════════════════════════════════════ isolation ══
check("isolation : rien écrit ni modifié dans le vrai data/", _instantane() == AVANT,
      sorted(set(_instantane().items()) ^ set(AVANT.items()))[:5])

print("=" * 70)
print(f"RESULTAT : {len(OKS)} OK / {len(FAILS)} ECHEC(S)")
if FAILS:
    print("ECHECS :")
    for f in FAILS:
        print("  - " + f)
print("=" * 70)
sys.exit(1 if FAILS else 0)
