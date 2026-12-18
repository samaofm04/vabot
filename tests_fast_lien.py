# -*- coding: utf-8 -*-
"""tests_fast_lien.py — un lien Instagram posé dans « id-fast-lien » devient
la vidéo + le lien propre.

Propriétaire, 18/12/2026 : « quand je mets un lien, automatiquement tu me mets
la vidéo et tu me remets le lien avec la vidéo », puis « je drop le lien et il
est supprimé et remplacé par la vidéo avec le lien, le bon lien comme il
faut ».

Ce que ce fichier prouve, dans un dossier temporaire, avec un faux salon et
les VRAIES classes de discord.py (aucun réseau, rien d'écrit dans data/) :
  1. La lecture des liens, sur les adresses réellement postées dans le salon :
     reel, /share/, profil ; le lien propre ; ce qu'est un message « pur ».
  2. Un /share/ se résout par redirection, sans requête payante (reel, page de
     connexion avec « next », profil, panne).
  3. Un message fait d'un lien est REMPLACÉ : vidéo + lien propre + auteur,
     sans notifier, puis l'original supprimé — et seulement après l'envoi.
  4. Rien n'est perdu quand ça rate : l'original reste, trois essais, puis un
     avertissement ; réserve HikerAPI vide = pas un essai.
  5. Un message avec une phrase ou un profil n'est pas supprimé.
  6. Jamais deux fois : registre, verrou, et ce que le bot a déjà posté.
  7. Une vidéo trop lourde est allégée (vrai ffmpeg) sous la limite.
  8. Le cog : production seulement, bot principal, zéro commande, et il lit le
     texte par REST (la passerelle le rend vide).

Lancement : python tests_fast_lien.py
"""
from __future__ import annotations

import ast
import asyncio
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import types

BOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(BOT))

OKS, FAILS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("  OK    " if cond else "  ECHEC ") + label
          + ("" if cond or detail == "" else f"  →  {detail!r}"))


TMP = pathlib.Path(tempfile.mkdtemp(prefix="fast_lien_"))

import discord                                                   # noqa: E402
import fast_lien as fl                                           # noqa: E402
import hiker_medias as hm                                        # noqa: E402

# Tout ce qui s'écrit part dans le dossier temporaire.
fl.REGISTRE = TMP / "fast_lien.json"
fl.ALLEGES = TMP / "alleges"
fl.BUDGET_FILE = TMP / "fast_lien_hiker.json"

# ─────────────────────────────────────────────── 1. lecture des liens ──
print("\n1. Lecture des liens")
REEL = "https://www.instagram.com/reel/DdCaND8SSv9/?hvrq=MWE3b3R0NGZodTN4YQ=="
SHARE = "https://www.instagram.com/share/BBib6Kpu_B"
PROFIL = "https://www.instagram.com/mseleila?knvt=Mmd0b2VqMzR0cWpt"

l = fl.liens(REEL)
check("reel : reconnu, shortcode lu", len(l) == 1 and l[0]["genre"] == "media"
      and l[0]["code"] == "DdCaND8SSv9", l)
check("reel : le lien propre perd « ?hvrq=… »",
      l[0]["propre"] == "https://www.instagram.com/reel/DdCaND8SSv9/", l[0]["propre"])
check("/share/ : à résoudre", fl.liens(SHARE)[0]["genre"] == "share")
check("profil : pas une publication", fl.liens(PROFIL)[0]["genre"] == "autre")
check("/p/ garde /p/", fl.liens("https://instagram.com/p/Cabc12345/")[0]["propre"]
      == "https://www.instagram.com/p/Cabc12345/")
check("/pseudo/reel/CODE/ reconnu",
      fl.liens("https://www.instagram.com/lia.us/reel/DfFk5WARjow/")[0]["code"] == "DfFk5WARjow")
check("/reels/audio/… n'est pas une publication",
      fl.liens("https://www.instagram.com/reels/audio/1234567890/")[0]["genre"] == "autre")
check("même lien deux fois : une seule entrée", len(fl.liens(REEL + "\n" + REEL)) == 1)
check("ponctuation collée retirée",
      fl.liens("(https://www.instagram.com/reel/DdCaND8SSv9/).")[0]["code"] == "DdCaND8SSv9")
check("message pur : un lien seul", fl.pur(REEL) and fl.pur(SHARE + "\n" + REEL))
check("pas pur : une phrase avec le lien", not fl.pur("regarde ça " + REEL))
check("pas pur : un profil seul, ou mêlé", not fl.pur(PROFIL) and not fl.pur(REEL + " " + PROFIL))
check("pas pur : plus de liens que le plafond",
      not fl.pur("\n".join(f"https://www.instagram.com/reel/Dabcde{i:05d}/"
                           for i in range(fl.MAX_LIENS + 1))))

# ───────────────────────────────────────────────── 2. liens /share/ ──
print("\n2. Liens /share/")


class _R:
    def __init__(self, code, loc=""):
        self.status_code, self.headers = code, ({"location": loc} if loc else {})


def _faux_requests(reponses):
    appels = []

    def get(url, **kw):
        appels.append((url, kw))
        r = reponses[min(len(appels), len(reponses)) - 1]
        if isinstance(r, Exception):
            raise r
        return r
    return types.SimpleNamespace(get=get), appels


_vrai_requests = sys.modules.get("requests")


def _share(reponses):
    faux, appels = _faux_requests(reponses)
    sys.modules["requests"] = faux
    try:
        return fl.resoudre_share(SHARE), appels
    finally:
        if _vrai_requests is None:
            sys.modules.pop("requests", None)
        else:
            sys.modules["requests"] = _vrai_requests


(r, appels) = _share([_R(302, "https://www.instagram.com/reel/DgkjHVSt6Z_/?cnvx=MTlp")])
check("redirection vers un reel : shortcode + lien propre, sans suivre plus loin",
      r == ("DgkjHVSt6Z_", "https://www.instagram.com/reel/DgkjHVSt6Z_/", "")
      and len(appels) == 1 and appels[0][1].get("allow_redirects") is False, r)
(r, _) = _share([_R(302, "https://www.instagram.com/accounts/login/?next=%2Freel%2FDgkjHVSt6Z_%2F")])
check("page de connexion : la destination est lue dans « next »", r[0] == "DgkjHVSt6Z_", r)
(r, _) = _share([_R(302, "https://www.instagram.com/joliebrunettx/")])
check("profil partagé : ni code ni erreur", r == ("", "", ""), r)
(r, _) = _share([_R(429)])
check("refus d'Instagram : une erreur, à retenter", r[0] == "" and r[2] == "HTTP 429", r)
(r, _) = _share([OSError("réseau")])
check("panne réseau : une erreur, pas une exception", r[0] == "" and "OSError" in r[2], r)

# ─────────────────────────────────────────────── 2 bis. la réserve ──
print("\n2 bis. Réserve HikerAPI à part")
import hiker_reels as hk                                         # noqa: E402

_vrais = (hk.get_token, hk._appel, hm.BUDGET_FILE)
hm.BUDGET_FILE = TMP / "telechargement_hiker.json"
VUS = []
REPONSE = [({"code": "DdCaND8SSv9", "media_type": 2, "pk": "1",
             "video_url": "https://cdn.example/v.mp4"}, "")]


def _faux_appel(chemin, jeton, timeout, **params):
    VUS.append((chemin, params))
    return REPONSE[0]


hk.get_token = lambda: "jeton-de-test"
hk._appel = _faux_appel
cpt = hm.Compteur()
post, err = fl.publication("DdCaND8SSv9", cpt)
check("une publication = UNE requête /v1/media/by/code",
      VUS == [("/v1/media/by/code", {"code": "DdCaND8SSv9"})] and cpt.requetes == 1, VUS)
check("rendue dans la forme du téléchargeur (vidéo + lien CDN)",
      err == "" and post and post["genre"] == "video"
      and post["elements"][0]["url"] == "https://cdn.example/v.mp4", (post, err))
check("comptée sur la réserve du salon, pas sur celle du téléchargeur",
      fl.budget()["utilise"] == 1 and hm.budget()["utilise"] == 0,
      (fl.budget(), hm.budget()))
REPONSE[0] = (None, "HTTP 404")
check("publication supprimée : une erreur lisible, pas une exception",
      fl.publication("Dabsent12345") == (None, "HTTP 404"))
REPONSE[0] = (None, "HTTP 402 solde")
try:
    fl.publication("DdCaND8SSv9")
    leve = False
except hm.SoldeEpuise:
    leve = True
check("solde HikerAPI épuisé : dit comme tel", leve)
import safe_json                                                 # noqa: E402
safe_json.write(fl.BUDGET_FILE, {"jour": fl.budget()["jour"], "utilise": fl.PLAFOND_JOUR})
avant = len(VUS)
try:
    fl.publication("DdCaND8SSv9")
    leve = False
except hm.ReserveEpuisee as ex:
    leve = f"{fl.PLAFOND_JOUR}/{fl.PLAFOND_JOUR}" in str(ex)
check("réserve du jour atteinte : aucun appel, et le message donne le compte",
      leve is True and len(VUS) == avant, leve)
safe_json.write(fl.BUDGET_FILE, {"jour": "2000-01-01", "utilise": 999, "plafond": 7})
check("un nouveau jour repart de zéro et garde le plafond réglé à la main",
      fl.budget()["restant"] == 7, fl.budget())
hk.get_token, hk._appel, hm.BUDGET_FILE = _vrais

# ──────────────────────────────────────────────── faux salon Discord ──


class Auteur:
    def __init__(self, id_, bot=False, name="yous1m"):
        self.id, self.bot, self.name = id_, bot, name


class Msg:
    def __init__(self, salon, id_, auteur, content, reference=None):
        self.channel, self.id, self.author, self.content = salon, id_, auteur, content
        self.guild = salon.guild
        self.reference = reference
        self.supprime = False

    def to_reference(self, fail_if_not_exists=True):
        return discord.MessageReference(message_id=self.id, channel_id=self.channel.id,
                                        fail_if_not_exists=fail_if_not_exists)

    async def delete(self):
        self.channel.journal.append(("delete", self.id))
        if self.channel.refuse_delete:
            raise discord.Forbidden(types.SimpleNamespace(status=403, reason="x"), "non")
        self.supprime = True
        self.channel.msgs = [m for m in self.channel.msgs if m.id != self.id]


BOT_USER = Auteur(999, bot=True, name="Ryuk")


class Salon:
    def __init__(self, name="id-fast-lien", limite=10 * 1024 * 1024):
        self.name, self.id = name, 55
        self.guild = types.SimpleNamespace(id=1, filesize_limit=limite, text_channels=[self])
        self.msgs, self.envois, self.journal = [], [], []
        self.refuse_delete = False
        self.refuse_send = False
        self._id = 1000

    def poste(self, auteur, content):
        self._id += 1
        m = Msg(self, self._id, auteur, content)
        self.msgs.append(m)
        return m

    async def send(self, content=None, files=None, reference=None,
                   mention_author=None, allowed_mentions=None, **kw):
        self.journal.append(("send", content))
        if self.refuse_send:
            raise discord.HTTPException(types.SimpleNamespace(status=500, reason="x"), "panne")
        tailles = []
        for f in files or []:
            f.fp.seek(0, 2)
            tailles.append((f.filename, f.fp.tell()))
        self._id += 1
        m = Msg(self, self._id, BOT_USER, content or "", reference=reference)
        self.msgs.append(m)
        self.envois.append({"content": content or "", "fichiers": tailles,
                            "reference": reference, "mentions": allowed_mentions,
                            "mention_author": mention_author, "id": m.id})
        return m

    async def fetch_message(self, mid):
        self.journal.append(("fetch", mid))
        for m in self.msgs:
            if m.id == mid:
                return m
        raise discord.NotFound(types.SimpleNamespace(status=404, reason="x"), "absent")

    def history(self, limit=100, after=None, oldest_first=True):
        self.journal.append(("history", limit, after, oldest_first))
        # comme Discord : les `limit` premiers d'après la borne si
        # oldest_first, sinon les `limit` derniers, le plus récent en tête
        tous = list(self.msgs)
        lot = tous[:limit] if oldest_first else tous[::-1][:limit]

        async def gen():
            for m in lot:
                yield m
        return gen()


# Le site n'est pas chargé : la garde « production » retombe sur la variable.
_sauve_wu = sys.modules.get("web_upload")
sys.modules["web_upload"] = types.SimpleNamespace(
    _machine_proprietaire=lambda quoi: os.environ.get("VA_MACHINE_PROD") == "1")
_sauve_env = os.environ.get("VA_MACHINE_PROD")

from cogs import fastlien as cog_mod                             # noqa: E402

VIDEO = TMP / "DdCaND8SSv9.mp4"
VIDEO.write_bytes(b"\0" * 4096)
APPELS = []          # shortcodes demandés à fl.fichiers
SUITE = []           # issues forcées, dans l'ordre ; vide = la vidéo


def _faux_fichiers(code, compteur=None):
    APPELS.append(code)
    if SUITE:
        x = SUITE.pop(0)
        if isinstance(x, Exception):
            raise x
        return x
    if compteur is not None:
        compteur.requetes += 1
    return [VIDEO], ""


fl.fichiers = _faux_fichiers
fl.resoudre_share = lambda url, timeout=20: (
    "DgkjHVSt6Z_", "https://www.instagram.com/reel/DgkjHVSt6Z_/", "")


def _neuf():
    """Un cog armé, un salon vide, un registre vide."""
    # Un fichier NEUF à chaque scénario : effacer le registre ne suffit pas,
    # safe_json le restaure depuis son « .prev » et le scénario suivant
    # (mêmes identifiants de message) héritait des fiches du précédent.
    _neuf.n = getattr(_neuf, "n", 0) + 1
    fl.REGISTRE = TMP / f"registre_{_neuf.n}.json"
    APPELS.clear()
    SUITE.clear()
    bot = types.SimpleNamespace(user=BOT_USER, guilds=[])
    os.environ["VA_MACHINE_PROD"] = "1"
    c = cog_mod.FastLien.__new__(cog_mod.FastLien)
    c.bot, c._verrou, c._arme, c._reserve_dite = bot, asyncio.Lock(), True, ""
    return c, Salon()


MOI = Auteur(42)


async def _scenarios():
    # ── 3. remplacé ──
    print("\n3. Un lien seul est remplacé par la vidéo + le lien propre")
    c, s = _neuf()
    m = s.poste(MOI, REEL)
    # la passerelle rend un message SANS texte : le cog doit le relire par REST
    signal = Msg(s, m.id, MOI, "")
    await c.on_message(signal)
    check("le texte est relu par REST (fetch_message)", ("fetch", m.id) in s.journal, s.journal)
    check("un seul message du bot", len(s.envois) == 1, s.envois)
    e = s.envois[0] if s.envois else {}
    check("il porte la vidéo", e.get("fichiers") == [("DdCaND8SSv9.mp4", 4096)], e.get("fichiers"))
    check("il porte le lien propre, sans aperçu Instagram, et qui l'a posé",
          e.get("content") == "<https://www.instagram.com/reel/DdCaND8SSv9/> · <@42>",
          e.get("content"))
    am = e.get("mentions")
    check("personne n'est notifié", am is not None and am.users is False
          and am.everyone is False and am.roles is False)
    check("message à part, pas une réponse (l'original disparaît)", e.get("reference") is None)
    check("l'original est supprimé", m.supprime)
    ordre = [x[0] for x in s.journal]
    check("supprimé APRÈS l'envoi, jamais avant",
          ordre.index("send") < ordre.index("delete"), ordre)
    f = fl.fiche(m.id)
    check("registre : fait, lien ok, original supprimé",
          f.get("fait") is True and f.get("liens") == {REEL: "ok"}
          and f.get("original") == "supprime" and f.get("auteur") == "yous1m", f)

    c, s = _neuf()
    m = s.poste(MOI, SHARE)
    await c.traiter(s, m.id)
    check("/share/ : résolu puis remplacé, avec le VRAI lien du reel",
          len(s.envois) == 1 and m.supprime
          and s.envois[0]["content"].startswith("<https://www.instagram.com/reel/DgkjHVSt6Z_/>"),
          s.envois)

    c, s = _neuf()
    m = s.poste(MOI, REEL)
    s.refuse_delete = True
    await c.traiter(s, m.id)
    check("suppression refusée par Discord : la vidéo est postée, l'original reste, c'est noté",
          len(s.envois) == 1 and not m.supprime and fl.fiche(m.id).get("original") == "garde",
          fl.fiche(m.id))

    c, s = _neuf()
    m = s.poste(Auteur(7, bot=True), REEL)
    await c.on_message(m)
    check("un message de bot n'est jamais repris", not s.envois and not APPELS)
    c, s = _neuf()
    autre = Salon(name="général")
    m = autre.poste(MOI, REEL)
    await c.on_message(m)
    check("un autre salon n'est pas suivi", not autre.envois and not APPELS)
    deco = Salon(name="🔗・id-fast-lien")
    check("le salon renommé avec un emoji reste reconnu", cog_mod.salon_suivi(deco))

    # ── 4. rien de perdu ──
    print("\n4. Quand ça rate, le lien n'est pas perdu")
    c, s = _neuf()
    m = s.poste(MOI, REEL)
    SUITE.extend([([], "publication introuvable")] * 3)
    await c.traiter(s, m.id)
    check("1er échec : rien posté, original gardé, à retenter",
          not s.envois and not m.supprime and fl.fiche(m.id).get("fait") is False
          and fl.fiche(m.id).get("essais") == 1, fl.fiche(m.id))
    await c.traiter(s, m.id)
    check("2e échec : toujours rien, essais = 2",
          not s.envois and fl.fiche(m.id).get("essais") == 2, fl.fiche(m.id))
    await c.traiter(s, m.id)
    e = s.envois[0] if s.envois else {}
    check("3e échec : un avertissement en RÉPONSE, avec le lien",
          len(s.envois) == 1 and "introuvable" in e.get("content", "")
          and "DdCaND8SSv9" in e.get("content", "") and e.get("reference") is not None
          and e["reference"].message_id == m.id, s.envois)
    check("l'original n'est PAS supprimé", not m.supprime and ("delete", m.id) not in s.journal)
    check("et on n'y revient plus", fl.fiche(m.id).get("fait") is True)
    await c.traiter(s, m.id)
    check("un 4e passage ne dépense rien", len(APPELS) == 3 and len(s.envois) == 1, APPELS)

    c, s = _neuf()
    m = s.poste(MOI, REEL)
    SUITE.append(([], "panne"))
    await c.traiter(s, m.id)
    await c.traiter(s, m.id)
    check("échec puis succès : remplacé au 2e passage",
          len(s.envois) == 1 and m.supprime and s.envois[0]["fichiers"], s.envois)

    c, s = _neuf()
    m = s.poste(MOI, REEL)
    SUITE.extend([hm.ReserveEpuisee("réserve atteinte (300/300)")] * 2)
    await c.traiter(s, m.id)
    await c.traiter(s, m.id)
    f = fl.fiche(m.id)
    check("réserve HikerAPI vide : pas compté comme un essai, original gardé",
          f.get("fait") is False and not f.get("essais") and not m.supprime, f)
    check("dit UNE fois dans le salon, pas à chaque passage",
          len(s.envois) == 1 and "attente" in s.envois[0]["content"], s.envois)
    await c.traiter(s, m.id)
    check("le lendemain (réserve revenue) : remplacé", m.supprime and len(s.envois) == 2)

    c, s = _neuf()
    m = s.poste(MOI, REEL)
    s.refuse_send = True
    await c.traiter(s, m.id)
    check("Discord refuse l'envoi : original gardé, repris plus tard",
          not m.supprime and fl.fiche(m.id).get("fait") is False, fl.fiche(m.id))
    s.refuse_send = False
    await c.traiter(s, m.id)
    check("… et remplacé une fois Discord revenu", m.supprime and len(s.envois) == 1)

    # ── 5. messages mêlés ──
    print("\n5. Un message qui porte autre chose n'est pas supprimé")
    c, s = _neuf()
    m = s.poste(MOI, "regarde celui-là " + REEL)
    await c.traiter(s, m.id)
    e = s.envois[0] if s.envois else {}
    check("phrase + lien : la vidéo part en RÉPONSE", len(s.envois) == 1
          and e.get("reference") is not None and e["reference"].message_id == m.id
          and e.get("fichiers"), s.envois)
    check("… sans mention de l'auteur (la réponse le montre déjà)",
          e.get("content") == "<https://www.instagram.com/reel/DdCaND8SSv9/>", e.get("content"))
    check("… et l'original reste", not m.supprime and ("delete", m.id) not in s.journal)

    c, s = _neuf()
    m = s.poste(MOI, PROFIL)
    await c.traiter(s, m.id)
    check("lien de profil seul : rien posté, rien supprimé, rien dépensé",
          not s.envois and not m.supprime and not APPELS)

    c, s = _neuf()
    m = s.poste(MOI, PROFIL + "\n" + REEL)
    await c.traiter(s, m.id)
    check("profil + reel : vidéo en réponse, original gardé (le profil serait perdu)",
          len(s.envois) == 1 and s.envois[0]["reference"] is not None and not m.supprime)

    c, s = _neuf()
    trop = "\n".join(f"https://www.instagram.com/reel/Dabcde{i:05d}/" for i in range(fl.MAX_LIENS + 2))
    m = s.poste(MOI, trop)
    await c.traiter(s, m.id)
    check("7 liens : 5 vidéos, et le reste est DIT, pas écarté en silence",
          len(APPELS) == fl.MAX_LIENS and not m.supprime
          and any("2 lien(s) de plus" in x["content"] for x in s.envois),
          [x["content"] for x in s.envois])

    # ── 6. jamais deux fois ──
    print("\n6. Jamais deux fois")
    c, s = _neuf()
    m = s.poste(MOI, REEL)
    await asyncio.gather(c.on_message(Msg(s, m.id, MOI, "")), c.traiter(s, m.id),
                         c.rattraper(s))
    check("l'arrivée et le rattrapage en même temps : une seule vidéo",
          len(s.envois) == 1 and len(APPELS) == 1, (len(s.envois), APPELS))

    c, s = _neuf()
    m = s.poste(MOI, REEL)
    m2 = s.poste(MOI, SHARE)
    n = await c.rattraper(s)
    check("rattrapage après un redémarrage : chaque message en attente est remplacé",
          n == 2 and m.supprime and m2.supprime and len(s.envois) == 2, (n, s.envois))
    n = await c.rattraper(s)
    check("le passage suivant ne fait rien", n == 0 and len(s.envois) == 2)

    # coupure entre l'envoi et l'écriture du registre : la vidéo est dans le
    # salon, le registre ne sait rien
    c, s = _neuf()
    m = s.poste(MOI, REEL)
    await s.send(content="<https://www.instagram.com/reel/DdCaND8SSv9/> · <@42>")
    avant = len(s.envois)
    await c.rattraper(s)
    check("registre perdu, vidéo déjà postée : pas de doublon, pas de requête",
          len(s.envois) == avant and not APPELS, (len(s.envois), APPELS))
    check("… et l'original est quand même retiré", m.supprime)

    # la même vidéo postée AVANT ne compte pas : quelqu'un la redépose
    c, s = _neuf()
    await s.send(content="<https://www.instagram.com/reel/DdCaND8SSv9/> · <@42>")
    m = s.poste(MOI, REEL)
    await c.rattraper(s)
    check("un lien redéposé plus tard est bien repris", m.supprime and len(APPELS) == 1)

    c, s = _neuf()
    m = s.poste(MOI, "mon avis " + REEL)
    await s.send(content="<…>", reference=m.to_reference())
    avant = len(s.envois)
    await c.rattraper(s)
    check("réponse du bot déjà accrochée (registre perdu) : tenu pour fait",
          len(s.envois) == avant and fl.fiche(m.id).get("retrouve") is True)

    c, s = _neuf()
    for i in range(cog_mod.HISTORIQUE + 40):
        s.poste(MOI, f"message {i}")
    m = s.poste(MOI, REEL)
    await c.rattraper(s)
    check("salon plus long que la fenêtre : le DERNIER lien posé est bien vu",
          m.supprime and len(s.envois) == 1, len(s.envois))
    h = [x for x in s.journal if x[0] == "history"][-1]
    check("le rattrapage part de la borne DEPUIS, les plus récents d'abord",
          h[2] == fl.DEPUIS and h[3] is False, h)
    c, s = _neuf()
    anciens = [s.poste(MOI, REEL), s.poste(Auteur(43, name="nourdine"), SHARE),
               s.poste(MOI, PROFIL)]
    await c.rattraper(s)
    check("anciens liens : repris dans l'ordre où ils ont été posés, le profil laissé",
          [x["content"].split(" · ")[1] for x in s.envois] == ["<@42>", "<@43>"]
          and anciens[0].supprime and anciens[1].supprime and not anciens[2].supprime,
          [x["content"] for x in s.envois])

    # ── 7. trop lourd ──
    print("\n7. Une vidéo trop lourde est allégée")
    c, s = _neuf()
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        lourde = TMP / "Dlourde12345.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=size=720x1280:rate=30:duration=6", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=6", "-c:v", "libx264", "-b:v", "4000k",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(lourde)],
                       check=True)
        taille = lourde.stat().st_size
        limite = 256 * 1024 + taille // 3          # plafond = un tiers du fichier
        s = Salon(limite=limite)
        m = s.poste(MOI, "https://www.instagram.com/reel/Dlourde12345/")
        SUITE.append(([lourde], ""))
        await c.traiter(s, m.id)
        e = s.envois[0] if s.envois else {}
        f = (e.get("fichiers") or [("", 0)])[0]
        check("la vidéo part allégée, sous la limite du serveur",
              len(s.envois) == 1 and 0 < f[1] <= taille // 3 and f[0].endswith(".mp4"),
              (taille, limite, e.get("fichiers")))
        check("l'original est remplacé comme les autres", m.supprime)
        check("la copie allégée est effacée après l'envoi, la vidéo d'origine reste",
              lourde.exists() and not list(fl.ALLEGES.glob("*")), list(fl.ALLEGES.glob("*")))
        c, _ = _neuf()
        s = Salon(limite=256 * 1024 + 20 * 1024)   # 20 Kio : impossible, même allégée
        m = s.poste(MOI, "https://www.instagram.com/reel/Dlourde12345/")
        SUITE.append(([lourde], ""))
        await c.traiter(s, m.id)
        e = s.envois[0] if s.envois else {}
        check("impossible à alléger : le lien est posté avec la raison, l'original reste",
              len(s.envois) == 1 and "Trop lourd" in e.get("content", "")
              and not e.get("fichiers") and not m.supprime, s.envois)
    else:
        check("ffmpeg présent pour l'essai d'allègement", False, "ffmpeg absent")

    # ── 8. le cog ──
    print("\n8. Le cog")
    os.environ.pop("VA_MACHINE_PROD", None)
    hors = cog_mod.FastLien(types.SimpleNamespace(user=BOT_USER, guilds=[]))
    s = Salon()
    m = s.poste(MOI, REEL)
    await hors.on_message(Msg(s, m.id, MOI, ""))
    check("hors production (Mac) : boucle non armée, aucun message, rien supprimé",
          not hors.boucle.is_running() and not s.envois and not m.supprime)
    os.environ["VA_MACHINE_PROD"] = "1"
    prod = cog_mod.FastLien(types.SimpleNamespace(user=BOT_USER, guilds=[]))
    arme = prod.boucle.is_running()
    prod.cog_unload()
    check("en production : boucle armée", arme)


try:
    asyncio.run(_scenarios())
finally:
    os.environ.pop("VA_MACHINE_PROD", None)
    if _sauve_env is not None:
        os.environ["VA_MACHINE_PROD"] = _sauve_env
    if _sauve_wu is None:
        sys.modules.pop("web_upload", None)
    else:
        sys.modules["web_upload"] = _sauve_wu

src = (BOT / "cogs" / "fastlien.py").read_text(encoding="utf-8")
check("zéro commande slash (le bot principal est à 100 sur 100)",
      "app_commands" not in src and "@commands.command" not in src)
arbre = ast.parse((BOT / "main.py").read_text(encoding="utf-8"))
listes = {n.targets[0].id: [e.value for e in n.value.elts] for n in arbre.body
          if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
          and n.targets[0].id in ("MAIN_COGS", "ADMIN_COGS")}
check("main.py : sur le bot principal, une seule fois, pas sur le bot admin",
      listes["MAIN_COGS"].count("fastlien") == 1 and "fastlien" not in listes["ADMIN_COGS"])
check("main.py : la fin de la liste reste celle sur laquelle s'appuie le patch du VPS",
      listes["MAIN_COGS"][-1] == "bases_identite")
_main = (BOT / "main.py").read_text(encoding="utf-8")
_bloc = _main.split('"pseudomodel",')[1].split('"fastlien",')[0]
check("main.py : le commentaire du cog ne nomme aucune des deux listes",
      "MAIN_COGS" not in _bloc and "ADMIN_COGS" not in _bloc and "]" not in _bloc, _bloc)
check("main.py ne demande pas message_content (le bot admin ne se connecterait plus)",
      "message_content" not in _main)

shutil.rmtree(TMP, ignore_errors=True)
print("=" * 70)
print(f"RESULTAT : {len(OKS)} OK / {len(FAILS)} ECHEC(S)")
print("=" * 70)
for x in FAILS:
    print("  - " + x)
sys.exit(1 if FAILS else 0)
