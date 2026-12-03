# -*- coding: utf-8 -*-
"""tests_creer_lien_va.py — le panneau « 🔗 Créer un lien » du staff de You FR.

Ce que ce fichier prouve, sans réseau et sans rien écrire dans le vrai data/ :
  1. La liste : les membres sans rôle de model, ni bot ni admin ni Lia.
  2. Le salon : créé dans 🔒 STAFF, un seul panneau, réécrit seulement quand
     la liste change, retrouvé par son titre si data/ est perdu.
  3. La création : rôle donné PUIS lien créé ; rôle déjà là = pas redonné ;
     rôle refusé = rien créé ; lien en échec = dit, rôle gardé.
  4. Les droits : un non-admin est refusé, rien n'est donné.
  5. Le cog : menu enregistré au chargement, panneau gardé par VA_MACHINE_PROD.

Lancement : python tests_creer_lien_va.py
"""
from __future__ import annotations

import asyncio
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

VRAIS = [BOT / "data" / n for n in ("creer_lien_va.json", "salon_liens.json", "liens_jb_fr.json")]
AVANT = [f.stat().st_mtime if f.exists() else None for f in VRAIS]

import discord                          # noqa: E402

import creer_lien_va as clv             # noqa: E402
import guild_features as gf             # noqa: E402
import liens_jb_fr as lj                # noqa: E402
import salon_liens as sl                # noqa: E402

OKS, FAILS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("OK   " if cond else "FAIL ") + label
          + (f"  [{str(detail)[:400]}]" if detail and not cond else ""))


ns = types.SimpleNamespace
TMP = pathlib.Path(tempfile.mkdtemp(prefix="tst_creer_lien_"))
clv.ETAT = TMP / "creer_lien_va.json"
sl.ETAT = TMP / "salon_liens.json"
lj.ETAT = TMP / "liens_jb_fr.json"

CREES = []
ECHEC = {"on": False}


def _creer(uid, pseudo, model, par="bot"):
    if ECHEC["on"]:
        return {"ok": False, "erreur": "GetMySocial en pause"}
    CREES.append((uid, pseudo, model))
    return {"ok": True, "public_url": f"https://getmysocial.com/{model}{uid}"}


lj.creer = _creer
YOU_FR, YOU_US = int(gf.YOU_FR_GUILD_ID), int(gf.YOU_US_GUILD_ID)
RYUK = 1505416430840189041


class Membre:
    def __init__(self, mid, name, roles=(), bot=False, admin=False, refuse=False):
        self.id, self.name, self.bot, self.roles = mid, name, bot, list(roles)
        self.guild_permissions = ns(administrator=admin)
        self.refuse, self.donnes = refuse, []

    async def add_roles(self, role, reason=None):
        if self.refuse:
            raise discord.Forbidden(ns(status=403, reason="x"), "Missing Permissions")
        self.roles.append(role)
        self.donnes.append(role.name)


class Message:
    def __init__(self, canal, mid, content, view=None, author=RYUK):
        self.canal, self.id, self.content, self.view = canal, mid, content, view
        self.author, self.edits = ns(id=author), 0

    async def edit(self, content=None, view=None, allowed_mentions=None):
        self.edits += 1
        self.content = content

    async def delete(self):
        self.canal.messages = [m for m in self.canal.messages if m is not self]


class Canal:
    _n = 9000

    def __init__(self, name, category=None, overwrites=None):
        Canal._n += 1
        self.id, self.name, self.category, self.overwrites = Canal._n, name, category, overwrites
        self.messages, self.envois = [], []

    async def send(self, content=None, view=None, allowed_mentions=None, **k):
        Canal._n += 1
        m = Message(self, Canal._n, content, view)
        self.messages.append(m)
        self.envois.append((content, view, allowed_mentions))
        return m

    async def fetch_message(self, mid):
        for m in self.messages:
            if m.id == mid:
                return m
        raise discord.NotFound(ns(status=404, reason="x"), "Unknown Message")

    def history(self, limit=50):
        c = self

        async def gen():
            for m in sorted(c.messages, key=lambda m: -m.id)[:limit]:
                yield m
        return gen()


R = {n: ns(id=i, name=n) for i, n in enumerate(("Amelia", "Emma", "Lola", "Alicia", "Lia",
                                                "TEAM LEADER", "Proxy 1"), 50)}


class Guilde:
    def __init__(self, gid=YOU_FR, staff=True):
        self.id, self.name, self.owner_id = gid, "You FR", 99
        self.me = Membre(RYUK, "Ryuk.exe", bot=True)
        self.default_role = Membre(gid, "@everyone")     # hachable, comme un vrai rôle
        self.roles = list(R.values())
        self.categories = [ns(id=1, name="📣 ANNONCES ET SUIVI")] + ([ns(id=2, name="🔒 STAFF")] if staff else [])
        self.text_channels, self.creations = [], []
        self.members = [
            Membre(2, "faxx103", [R["Amelia"]]),
            Membre(3, "jesus057230"),
            Membre(4, "Andeye7", [R["Proxy 1"]]),
            Membre(5, "francky04268", [R["Lia"]]),
            Membre(6, "noum0075", [R["TEAM LEADER"]], admin=True),
            Membre(99, "yous1m"),
            Membre(RYUK, "Ryuk.exe", bot=True),
        ]

    def get_member(self, mid):
        return next((m for m in self.members if m.id == mid), None)

    async def create_text_channel(self, name, category=None, overwrites=None, reason=None):
        c = Canal(name, category, overwrites)
        self.creations.append((name, category))
        self.text_channels.append(c)
        return c


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ── 1. La liste ───────────────────────────────────────────────────────────
print("\n── 1. La liste")
g = Guilde()
check("sans lien : ni rôle de model, ni Lia, ni admin, ni propriétaire, ni bot — triés",
      clv.sans_lien(g) == [(4, "Andeye7"), (3, "jesus057230")], clv.sans_lien(g))
check("le panneau les nomme sous le titre, rien d'autre",
      clv.texte(g) == "### 🔗 Créer un lien\n<@4>\n<@3>", clv.texte(g))
gv = Guilde()
gv.members = [m for m in gv.members if m.id not in (3, 4)]
check("personne : « — »", clv.texte(gv) == "### 🔗 Créer un lien\n—")
gb = Guilde()
gb.members = [Membre(1000 + i, f"va{i:03d}") for i in range(400)]
tb = clv.texte(gb)
check("400 membres : coupé en « … +N » sous 2000 signes",
      len(tb) <= 2000 and tb.splitlines()[-1].startswith("… +"), len(tb))
check("You US : pas de panneau", not clv.serveur(Guilde(YOU_US)))

# ── 2. Le salon ───────────────────────────────────────────────────────────
print("\n── 2. Le salon")
b = run(clv.assurer(g))
canal = g.text_channels[0] if g.text_channels else None
check("salon 🔗・créer-un-lien créé dans 🔒 STAFF", g.creations == [("🔗・créer-un-lien", g.categories[1])],
      g.creations)
envoi = canal.envois[0] if canal and canal.envois else (None, None, None)
check("un panneau, avec son menu, sans notifier personne",
      b["envoye"] and len(canal.messages) == 1 and envoi[1] is not None
      and envoi[2] is not None and not envoi[2].users and not envoi[2].everyone, b)
menu = [c for c in envoi[1].children] if envoi[1] else []
check("le menu : un seul choix de membre, id fixe, sans durée de vie",
      len(menu) == 1 and isinstance(menu[0], discord.ui.UserSelect)
      and menu[0].custom_id == clv.ID_MENU and envoi[1].timeout is None, menu)
b = run(clv.assurer(g))
check("second passage : rien renvoyé ni réécrit",
      not b["envoye"] and not b["maj"] and len(canal.envois) == 1 and canal.messages[0].edits == 0, b)
g.members.append(Membre(7, "nouveau"))
b = run(clv.assurer(g))
check("un membre arrive : le panneau est MODIFIÉ, pas renvoyé",
      b["maj"] and len(canal.envois) == 1 and "<@7>" in canal.messages[0].content, b)
clv.ETAT.unlink()
b = run(clv.assurer(g))
check("data/ perdu : salon retrouvé par son nom, panneau par son titre",
      len(g.creations) == 1 and not b["envoye"] and len(canal.messages) == 1, b)
g0 = Guilde(staff=False)
run(clv.assurer(g0))
dr = g0.text_channels[0].overwrites if g0.text_channels else {}
check("sans 🔒 STAFF : le salon naît caché à @everyone",
      dr and dr[g0.default_role].view_channel is False, dr)

# ── 3. La création ────────────────────────────────────────────────────────
print("\n── 3. La création")
jesus = g.get_member(3)
r = run(clv.creer_pour(g, jesus, "lola", par="yous1m"))
check("rôle Lola donné, lien lola créé pour lui",
      r["ok"] and r["role_donne"] and jesus.donnes == ["Lola"]
      and CREES == [(3, "jesus057230", "lola")] and r["public_url"].endswith("/lola3"), (r, CREES))
check("il sort de la liste du panneau", (3, "jesus057230") not in clv.sans_lien(g))
r = run(clv.creer_pour(g, jesus, "lola"))
check("déjà le rôle : pas redonné", r["ok"] and not r["role_donne"] and jesus.donnes == ["Lola"], r)
r = run(clv.creer_pour(g, jesus, "lia"))
check("Lia : refusée, ni rôle ni lien", not r["ok"] and jesus.donnes == ["Lola"] and len(CREES) == 2, r)
dur = Membre(8, "dur", refuse=True)
g.members.append(dur)
n = len(CREES)
r = run(clv.creer_pour(g, dur, "emma"))
check("rôle refusé par Discord : aucun lien créé, c'est dit",
      not r["ok"] and "non donné" in r["erreur"] and len(CREES) == n, r)
ECHEC["on"] = True
andeye = g.get_member(4)
r = run(clv.creer_pour(g, andeye, "emma"))
ECHEC["on"] = False
check("GetMySocial en panne : rôle gardé (le passage reprendra), échec dit",
      not r["ok"] and r["role_donne"] and andeye.donnes == ["Emma"] and "pause" in r["erreur"], r)

# ── 4. Les droits ─────────────────────────────────────────────────────────
print("\n── 4. Les droits")


class Inter:
    def __init__(self, guild, user):
        self.guild, self.user, self.dits, self.suites = guild, user, [], []
        self.response = ns(send_message=self._dire, defer=self._defer)
        self.followup = ns(send=self._suite)

    async def _dire(self, content=None, **k):
        self.dits.append((content, k))

    async def _defer(self, **k):
        self.dits.append(("defer", k))

    async def _suite(self, content=None, **k):
        self.suites.append((content, k))


va = g.get_member(2)
nouveau = g.get_member(7)
i = Inter(g, va)
run(clv.choix_de_la_model(i, 7, "amelia"))
check("un VA (non admin) : refusé en privé, aucun rôle donné",
      i.dits and i.dits[0][1].get("ephemeral") and not nouveau.donnes and not i.suites, i.dits)
i = Inter(g, va)
run(clv.choix_du_va(i, ns(id=7)))
check("un VA ne voit pas les boutons des models", i.dits and "view" not in i.dits[0][1], i.dits)
admin = g.get_member(6)
i = Inter(g, admin)
run(clv.choix_du_va(i, ns(id=7)))
vue = i.dits[0][1].get("view") if i.dits else None
check("un admin : les boutons des 4 models, en privé",
      vue is not None and [b.label for b in vue.children] == ["Amelia", "Emma", "Lola", "Alicia"]
      and i.dits[0][1].get("ephemeral"), i.dits)
i = Inter(g, admin)
run(clv.choix_du_va(i, ns(id=RYUK)))
check("un bot choisi : refusé", i.dits and "view" not in i.dits[0][1], i.dits)
lj.vas_du_serveur = lambda guild: []        # le salon 🔗・liens n'est pas le sujet ici
i = Inter(g, admin)
run(clv.choix_de_la_model(i, 7, "amelia"))
check("clic d'un admin : rôle donné, lien rendu en privé sans aperçu ni notification",
      nouveau.donnes == ["Amelia"] and i.suites and i.suites[0][0].endswith("/amelia7")
      and i.suites[0][1].get("ephemeral") and i.suites[0][1].get("suppress_embeds"), (i.dits, i.suites))
check("aucun montant", not any("$" in (m.content or "") or "€" in (m.content or "") for m in canal.messages))

# ── 5. Le cog ─────────────────────────────────────────────────────────────
print("\n── 5. Le cog")
src = (BOT / "cogs" / "pseudomodel.py").read_text(encoding="utf-8")
check("le menu est enregistré au chargement (il répond après un redémarrage)",
      "self.bot.add_view(clv.vue_panneau())" in src)
corps = src[src.index("def _lancer_creer_lien"):src.index("async def cog_load") if src.index("async def cog_load") > src.index("def _lancer_creer_lien") else src.index("@commands.Cog.listener()")]
check("le panneau ne tourne que sur la machine de production", 'VA_MACHINE_PROD' in corps)
check("il suit les rôles, les arrivées, les départs et le passage des 30 min",
      src.count("self._lancer_creer_lien(") == 4, src.count("self._lancer_creer_lien("))

APRES = [f.stat().st_mtime if f.exists() else None for f in VRAIS]
check("vrai data/ intact", APRES == AVANT, list(zip([f.name for f in VRAIS], AVANT, APRES)))

print(f"\n{len(OKS)} OK, {len(FAILS)} FAIL")
if FAILS:
    print("ECHECS :")
    for f in FAILS:
        print("  - " + f)
sys.exit(1 if FAILS else 0)
