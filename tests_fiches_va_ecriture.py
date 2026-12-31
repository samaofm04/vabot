"""users.json (fiches des VA) : plus de vieille copie réécrite, plus de fichier
illisible pris pour vide, plus de suppression d'un VA revenu.

Audit du 31/12/2026 (ecritures-01, ecritures-03, ecritures-09). Tout se joue
dans un dossier temporaire, avec de faux objets Discord : aucun appel réel.

Lancer depuis la racine du dépôt : python tests_fiches_va_ecriture.py
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import pathlib
import sys
import tempfile
import types

BOT = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(BOT))
TMP = pathlib.Path(tempfile.mkdtemp(prefix="fiches_va_"))
os.chdir(TMP)                 # tout « data/ » relatif tombe ici, jamais dans le vrai
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import cogs.user as u                   # noqa: E402
import cogs.welcome as w                # noqa: E402
import guild_features as gf             # noqa: E402

OKS, FAILS = [], []


def check(nom, cond, detail=""):
    (OKS if cond else FAILS).append(nom)
    print(("OK   " if cond else "FAIL ") + nom
          + (f"  [{str(detail)[:300]}]" if detail != "" and not cond else ""))


USERS = TMP / "users.json"
w.USERS_FILE = u.USERS_FILE = USERS
w.PENDING_DELETIONS_FILE = TMP / "pending_deletions.json"
u.LINK_STATE_FILE = TMP / "link_state.json"

JOURNAL = []


class _Capte(logging.Handler):
    def emit(self, r):
        JOURNAL.append(r.getMessage())


logging.getLogger().addHandler(_Capte())
for _l in (w.log, u.log):
    _l.addHandler(_Capte())


def poser(d, chemin=USERS):
    if chemin.exists():
        os.chmod(chemin, 0o644)
    # Pas safe_json : il garderait une copie .prev et refuserait un fichier
    # illisible, or c est justement ce que ce test eprouve. Ce faux fichier vit
    # dans un dossier temporaire ; tests_site.py n accepte pas write_text ici.
    chemin.write_bytes(json.dumps(d).encode("utf-8"))


def lire(chemin=USERS):
    return json.loads(chemin.read_text(encoding="utf-8"))


def illisible(comment):
    """Pose deux fiches, puis casse la lecture du fichier."""
    poser({"1": {"identity": "lola", "payment": {"k": 1}}, "2": {"identity": "emma"}})
    if comment == "droits":
        os.chmod(USERS, 0)
        return None
    USERS.write_text('{"1": {"identity": "lo', encoding="utf-8")
    return USERS.read_bytes()


def run(c):
    return asyncio.run(c)


async def rien(*a, **k):
    return None


class Salon:
    def __init__(self, cid, nom, pendant=None):
        self.id, self.name, self.category = cid, nom, None
        self.pendant, self.supprime, self.mention = pendant, False, f"#{nom}"

    async def send(self, *a, **k):
        pass

    async def delete(self, reason=None):
        self.supprime = True
        await asyncio.sleep(0)
        if self.pendant:
            self.pendant()


class Guilde:
    def __init__(self, salons=(), membres=(), unavailable=False):
        self.id, self.name, self.unavailable = 5, "essai", unavailable
        self.text_channels = list(salons)
        self._s, self._m = {s.id: s for s in salons}, set(membres)

    def get_channel(self, c):
        return self._s.get(int(c))

    def get_member(self, m):
        return types.SimpleNamespace(id=int(m)) if int(m) in self._m else None


class Interaction:
    def __init__(self, guilde, uid=900):
        self.dits, self.guild, self.channel = [], guilde, None
        self.user = types.SimpleNamespace(id=uid, name="proprio", mention="@proprio")

        async def dire(texte=None, **k):
            self.dits.append(texte or "")
        self.response = types.SimpleNamespace(send_message=dire, defer=rien)
        self.followup = types.SimpleNamespace(send=dire)

        async def app():
            return types.SimpleNamespace(owner=types.SimpleNamespace(id=uid))
        self.client = types.SimpleNamespace(application_info=app)


ucog = u.UserCog.__new__(u.UserCog)
wcog = w.Welcome.__new__(w.Welcome)
wcog.require_admin = lambda i: asyncio.sleep(0, True)


def paiement(uid, adresse):
    return ucog._store_payment(uid, {"address": adresse})


# ── 1. ticket créé pendant qu'un autre VA enregistre son paiement ─────────
CREES = []
for nom in ("appliquer_roles_marche", "_isolate_va_and_grant", "sync_general_channel_access",
            "_push_content_menu"):
    setattr(w, nom, rien)
w.identite_pour_serveur = lambda g, i: i
w.pick_next_identity = lambda: "lola"
w.build_intro_files = lambda: []
gf.get_server_identity = lambda g: None
gf.enabled = lambda g, f: True
gf.threads_mode = lambda g: False
PENDANT = [None]


async def creer(guild, member, identity):
    await asyncio.sleep(0)
    if PENDANT[0]:
        PENDANT[0]()
    CREES.append(member.id)
    return Salon(700 + member.id, "va-neuf")
w.create_va_channel = creer
arrivant = types.SimpleNamespace(id=9, name="neuf", mention="@neuf")

poser({"1": {"identity": "emma"}, "9": {"identity": "emma", "insta_accounts": ["a"]}})


def autres_ecritures():
    paiement("1", "adresse-1")
    paiement("9", "adresse-9")
    d = lire()
    d["10"] = {"identity": "alicia", "channel_id": 710}
    poser(d)
PENDANT[0] = autres_ecritures
ch, err = run(w.setup_va_ticket(Guilde(), arrivant))
d = lire()
check("ticket : le paiement d'un autre VA, enregistré pendant la création, reste",
      (d["1"].get("payment") or {}).get("address") == "adresse-1", d)
check("ticket : la fiche d'un autre arrivant de la même seconde reste", "10" in d, d)
check("ticket : le paiement du VA lui-même reste",
      (d["9"].get("payment") or {}).get("address") == "adresse-9", d)
check("ticket, cas normal : salon et identité notés, le reste de la fiche gardé",
      err is None and d["9"]["channel_id"] == ch.id and d["9"]["identity"] == "emma"
      and d["9"]["insta_accounts"] == ["a"] and d["9"]["auto_post"] is True, d["9"])
PENDANT[0] = None
USERS.unlink()
ch, err = run(w.setup_va_ticket(Guilde(), arrivant))
check("ticket, tout premier VA (pas encore de fichier) : la fiche se crée",
      err is None and lire() == {"9": {"identity": "lola", "channel_id": ch.id, "auto_post": True}})


# ── 2. /setidentite : la lecture des historiques dure des minutes ─────────
class SalonVA(Salon):
    def history(self, **k):
        async def gen():
            await asyncio.sleep(0)
            if self.pendant:
                self.pendant()
            yield types.SimpleNamespace(content="Identité : lola", embeds=[], components=[])
        return gen()


w.list_identities = lambda *a, **k: ["lola", "emma"]
u._ch_handle_va = lambda n: n[3:] if n.startswith("va-") else ""
u._textes_v2 = lambda m: []
gf.set_server_identity = lambda g, i: None
poser({"1": {"identity": "emma", "channel_id": 11}, "2": {"identity": "emma"}})


def pendant_historique():
    paiement("1", "adresse-1")
    paiement("2", "adresse-2")
inter = Interaction(Guilde([SalonVA(11, "va-un", pendant_historique)]))
setid = next(getattr(u.UserCog, n) for n in dir(u.UserCog)
             if getattr(getattr(u.UserCog, n), "name", "") == "setidentite")
run(setid.callback(ucog, inter, identity="first"))
d = lire()
check("/setidentite first : les paiements enregistrés pendant la lecture restent",
      "payment" in d["1"] and "payment" in d["2"], d)
check("/setidentite first, cas normal : l'identité d'origine est remise et annoncée",
      d["1"]["identity"] == "lola" and d["2"]["identity"] == "emma"
      and "**1** VA(s) remis" in inter.dits[-1], (d, inter.dits))

# ── 3. /resetva : même croisement pendant la suppression du salon ─────────
poser({"1": {"identity": "emma"}, "7": {"identity": "lola", "channel_id": 70}})
sal = Salon(70, "va-sept", lambda: paiement("1", "adresse-1"))
sept = types.SimpleNamespace(id=7, name="sept", mention="@sept")
inter = Interaction(Guilde([sal]))
run(w.Welcome.resetva.callback(wcog, inter, sept, True))
d = lire()
check("/resetva : le paiement d'un autre VA enregistré pendant la suppression reste",
      "payment" in d["1"], d)
check("/resetva, cas normal : fiche effacée, salon supprimé, « ✅ »",
      "7" not in d and sal.supprime and "✅" in inter.dits[-1], inter.dits)

# ── 4. users.json illisible : rien n'est écrit par-dessus ─────────────────
for cas in ("droits", "abîmé"):
    avant = illisible(cas)
    if cas == "droits" and os.access(USERS, os.R_OK):
        print("--   lancé en root : le cas des droits ne se rejoue pas")
        continue
    JOURNAL.clear()
    prev = USERS.with_name("users.json.prev")
    prev.write_text('{"filet": {}}', encoding="utf-8")

    def intact():
        if cas == "droits":
            os.chmod(USERS, 0o644)
            ok = sorted(lire()) == ["1", "2"]
            os.chmod(USERS, 0)
            return ok
        return USERS.read_bytes() == avant
    rendu = paiement("55", "adresse-55")
    check(f"{cas} : le moyen de paiement n'est pas annoncé enregistré", rendu is False)
    check(f"{cas} : le fichier n'est pas remplacé par une seule fiche", intact())
    check(f"{cas} : le refus est au journal",
          any("users.json" in x and "REFUS" in x for x in JOURNAL), JOURNAL)
    if not intact():
        illisible(cas)
    CREES.clear()
    ch, err = run(w.setup_va_ticket(Guilde(), arrivant))
    check(f"{cas} : pas de 2e salon pour un VA dont la fiche ne se lit pas",
          ch is None and err and not CREES and intact(), (err, CREES))
    if not intact():
        illisible(cas)
    sal = Salon(70, "va-sept")
    inter = Interaction(Guilde([sal]))
    run(w.Welcome.resetva.callback(wcog, inter, sept, True))
    check(f"{cas} : /resetva n'efface rien et ne dit pas « ✅ »",
          intact() and "✅" not in inter.dits[-1], inter.dits)
    if not intact():
        illisible(cas)
    inter = Interaction(Guilde())
    run(next(getattr(u.UserCog, n) for n in dir(u.UserCog)
             if getattr(getattr(u.UserCog, n), "name", "") == "testidentite"
             ).callback(ucog, inter, "lola"))
    check(f"{cas} : /testidentite n'écrit rien et ne dit pas « ✅ »",
          intact() and "✅" not in inter.dits[-1], inter.dits)
    check(f"{cas} : la copie .prev n'est pas touchée", prev.read_text(encoding="utf-8") == '{"filet": {}}')

# panne d'un instant : illisible à la lecture, de nouveau lisible à l'écriture
poser({"1": {"identity": "lola"}, "2": {"identity": "emma"}})
_vrai = pathlib.Path.read_text


def _panne(self, *a, **k):
    if self == USERS:
        raise OSError(24, "Too many open files")
    return _vrai(self, *a, **k)


for nom, charger, sauver in (("user", lambda: u.load_json(USERS, {}),
                              lambda d: u.save_json(USERS, d)),
                             ("welcome", w.load_users, w.save_users)):
    pathlib.Path.read_text = _panne
    try:
        lu = charger()
    finally:
        pathlib.Path.read_text = _vrai
    lu["55"] = {"payment": {}}
    sauver(lu)
    check(f"panne d'un instant ({nom}) : les fiches restent", sorted(lire()) == ["1", "2"], lire())
    poser({"1": {"identity": "lola"}, "2": {"identity": "emma"}})

check("paiement, cas normal : enregistré, les autres fiches gardées, .prev à jour",
      paiement("55", "adresse-55") is True and sorted(lire()) == ["1", "2", "55"]
      and sorted(lire(USERS.with_name("users.json.prev"))) == ["1", "2"])
u._lr_mark_generated(3, url="https://exemple.test/x")
check("les autres fichiers du cog s'écrivent comme avant",
      (u._lr_existing(3) or {}).get("url") == "https://exemple.test/x")

# ── 5. suppression planifiée ──────────────────────────────────────────────
PEND = w.PENDING_DELETIONS_FILE
ARCH = TMP / "fiches_retirees.json"


def prevu(cid):
    return {"channel_id": cid, "guild_id": 5, "delete_at": "2020-01-01T00:00:00+00:00",
            "user_name": "x"}


def tour(guilde):
    wcog.bot = types.SimpleNamespace(guilds=[], get_guild=lambda i: guilde)
    run(w.Welcome.check_pending_deletions.coro(wcog))


F7, F8 = ({"identity": "lola", "channel_id": c, "payment": {"address": "a"}} for c in (70, 80))

s7 = Salon(70, "va-sept")
poser({"7": F7})
poser({"7": prevu(70)}, PEND)
tour(Guilde([s7], membres=[7]))
check("VA revenu sans que le bot l'ait vu : son salon n'est pas supprimé", not s7.supprime)
check("VA revenu : sa fiche reste, la suppression est annulée",
      lire() == {"7": F7} and lire(PEND) == {}, (lire(), lire(PEND)))

s7 = Salon(70, "va-sept")
poser({"7": F7})
poser({"7": prevu(70)}, PEND)
tour(Guilde([], unavailable=True))
check("serveur en panne Discord : rien n'est effacé, on réessaie plus tard",
      "7" in lire() and "7" in lire(PEND))


def retour_du_8():
    p = lire(PEND)
    p.pop("8", None)
    p["12"] = dict(prevu(120), delete_at="2999-01-01T00:00:00+00:00")
    poser(p, PEND)


s7, s8 = Salon(70, "va-sept", retour_du_8), Salon(80, "va-huit")
poser({"7": F7, "8": F8})
poser({"7": prevu(70), "8": prevu(80)}, PEND)
tour(Guilde([s7, s8]))
check("annulée pendant la suppression d'un autre : salon et fiche gardés",
      not s8.supprime and "8" in lire())
check("un départ noté pendant ce temps n'est pas perdu, l'annulé ne revient pas",
      list(lire(PEND)) == ["12"], lire(PEND))
check("cas normal : le VA toujours parti est supprimé", s7.supprime and "7" not in lire())
check("sa fiche est gardée dans fiches_retirees.json",
      ARCH.exists() and lire(ARCH)["7"][-1]["fiche"] == F7)

# pending illisible : on_member_remove ne remplace pas les 17 entrées par une
poser({"7": F7})
PEND.write_text('{"1": {"gar', encoding="utf-8")
w._serveur_fr = lambda g: False
g = Guilde([Salon(70, "va-sept")])
run(w.Welcome.on_member_remove(wcog, types.SimpleNamespace(id=7, name="s", bot=False, guild=g)))
check("départs illisibles : un nouveau départ n'écrase pas les autres",
      PEND.read_text(encoding="utf-8") == '{"1": {"gar')

# ── 6. ajoute a la relecture ──────────────────────────────────────────────
huit = types.SimpleNamespace(id=8, name="huit", mention="@huit")


def annuler():
    inter = Interaction(Guilde())
    run(w.Welcome.canceldeletion.callback(wcog, inter, huit))
    return inter.dits[-1]


check("départs illisibles : /canceldeletion dit que rien n'est annulé", "pas** annulée" in annuler())
poser({"8": prevu(80), "9": prevu(90)}, PEND)
check("/canceldeletion, cas normal : annulée, les autres départs gardés",
      "✅" in annuler() and list(lire(PEND)) == ["9"], lire(PEND))
check("/canceldeletion sans départ noté : même réponse qu'avant", "Aucune suppression" in annuler())
poser({"8": prevu(80)}, PEND)
_ecrire = w.safe_json.write_text
w.safe_json.write_text = lambda *a, **k: False
check("disque en panne : /canceldeletion ne dit pas « ✅ »", "✅" not in annuler())
w.safe_json.write_text = _ecrire

# le fichier s'abime PENDANT la creation du salon
poser({"1": {"identity": "emma"}})
PENDANT[0] = lambda: USERS.write_text('{"1": {"iden', encoding="utf-8")
JOURNAL.clear()
ch, err = run(w.setup_va_ticket(Guilde(), arrivant))
PENDANT[0] = None
check("fiches abîmées pendant la création : rien d'écrasé, le salon non noté est au journal",
      USERS.read_text(encoding="utf-8") == '{"1": {"iden'
      and any("709" in x and "PAS note" in x for x in JOURNAL), JOURNAL)

# les trois autres modes de /setidentite : refus dit, puis cas normal
w.list_active_identities = lambda *a, **k: ["lola"]
for mode in ("random", "category", "lola"):
    for casse in (True, False):
        poser({"1": {"identity": "emma", "channel_id": 11, "payment": {"address": "a"}}})
        if casse:
            USERS.write_text('{"1": {"iden', encoding="utf-8")
        sal = SalonVA(11, "va-un")
        sal.category = types.SimpleNamespace(name="lola")
        inter = Interaction(Guilde([sal]))
        run(setid.callback(ucog, inter, identity=mode, reassigner=mode != "category"))
        if casse:
            check(f"/setidentite {mode}, fiches illisibles : rien d'écrit, pas de « ✅ »",
                  USERS.read_text(encoding="utf-8") == '{"1": {"iden'
                  and "✅" not in inter.dits[-1], inter.dits)
        else:
            check(f"/setidentite {mode}, cas normal : identité posée, paiement gardé",
                  lire()["1"]["identity"] == "lola" and "payment" in lire()["1"]
                  and "✅" in inter.dits[-1], (lire(), inter.dits))

print(f"\n{len(OKS)} OK / {len(FAILS)} ECHEC(S)")
sys.exit(1 if FAILS else 0)
