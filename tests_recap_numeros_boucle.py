# -*- coding: utf-8 -*-
"""tests_recap_numeros_boucle.py — le récap des numéros ne fige plus les deux bots.

Audit du 31/12/2026 : 197 des 414 gels relevés sur le VPS passaient par
_boucle_recap. Ryuk et Rem partagent une boucle ; à chaque tour, le récap y
relisait les noms de tous les salons huit fois, l'historique (4,4 Mo) et sept
journées tenues ouvertes par un serveur sans « debrief-day ».

Rien ne part vers Discord : faux serveurs, faux salons, dossier temporaire.
"""
import asyncio
import logging
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.pop("VA_MACHINE_PROD", None)

import safe_json
from cogs import numeros as num
from cogs import welcome as wl

logging.getLogger("vabot.numeros").setLevel(logging.CRITICAL)
num.RECAP_IMAGE = False
OK, KO = [], []


def check(nom, cond, detail=""):
    (OK if cond else KO).append(nom)
    print(("OK   " if cond else "FAIL ") + nom + ("" if cond else f"  [{str(detail)[:400]}]"))


TMP = Path(tempfile.mkdtemp(prefix="recap_boucle_"))
MAINTENANT = 1798700000.0           # 31/12/2026, 09h53 au Bénin
JOUR = 86400


class Message:
    def __init__(self, mid, k):
        self.id, self.k, self.components, self.attachments = mid, k, [], []
        self.author = NS(id=1)

    @property
    def embeds(self):
        return [self.k["embed"]]

    async def edit(self, **k):
        self.k.update(k)
        return self


class Salon:
    def __init__(self, sid, nom, g):
        self.id, self.name, self.guild, self.msgs = sid, nom, g, {}
        g.text_channels.append(self)

    async def send(self, **k):
        m = Message(self.id * 100 + len(self.msgs), k)
        self.msgs[m.id] = m
        return m

    def get_partial_message(self, mid):
        return self.msgs[mid]

    async def history(self, **k):
        for m in reversed(list(self.msgs.values())):
            yield m


class Serveur:
    def __init__(self, gid, nom, debrief=True):
        self.id, self.name, self.text_channels, self.unavailable = gid, nom, [], False
        Salon(gid * 10 + 1, "💎・va%d-numero-mail" % gid, self)
        self.debrief = Salon(gid * 10 + 2, "📊・debrief-day", self) if debrief else None

    def get_member(self, uid):
        return NS(display_name="VA %d" % uid)


def bot_de(*gs):
    salons = {c.id: c for g in gs for c in g.text_channels}
    return NS(guilds=list(gs), user=NS(id=1), get_channel=salons.get, get_user=lambda i: None,
              get_guild=lambda i: next((g for g in gs if g.id == i), None))


def monde(nom, entrees):
    num.SALONS_FILE = TMP / nom / "salons.json"
    num.HISTO_FILE = TMP / nom / "historique.json"
    num.RECAP_FILE = TMP / nom / "recap.json"
    num.HISTO_FILE.parent.mkdir(parents=True)
    safe_json.write(num.HISTO_FILE, {"activations": entrees}, indent=None)
    # Registre déjà en service : toute la fenêtre de 7 jours est à voir.
    safe_json.write(num.RECAP_FILE, {"jours": {}, "depuis": "2026-01-01"})


def entree(i, gid, t, code=True, **k):
    e = dict(id=str(i), type="sms", service="ig", numero="+1", par=7, nom="VA 7", serveur=gid,
             pris_le=int(t), **k)
    if code:
        e["code_le"] = int(t + 60)
    return e


def prise(i, g, t):
    return num.histo_prise({"id": str(i), "kind": "sms", "valeur": "+1", "par": 7,
                            "pris_le": int(t)}, NS(id=g.id * 10 + 1, guild=g), None, maintenant=t)


def poser(module, nom, f):
    vrai = getattr(module, nom)
    setattr(module, nom, f(vrai))
    return lambda: setattr(module, nom, vrai)


async def tours():
    # A a un debrief-day, ELITE non : sept journées ouvertes en permanence.
    A, E = Serveur(11, "A"), Serveur(12, "ELITE", debrief=False)
    monde("tours", [entree(n * 10 + g.id, g.id, MAINTENANT - n * JOUR)
                    for n in range(0, 8) for g in (A, E)])
    cog = num.NumerosCog(bot_de(A, E))
    fils, vus = {}, []

    def espion(nom):
        def fab(vrai):
            def f(*a, **k):
                fils.setdefault(nom, set()).add(threading.current_thread())
                return vrai(*a, **k)
            return f
        return fab

    def compter(vrai):
        def f(g):
            vus.append(g.id)
            return vrai(g)
        return f
    remettre = [poser(num, n, espion(n)) for n in ("_histo_lire", "agreger")]
    remettre.append(poser(num, "serveur_du_recap", compter))
    try:
        await cog.recap_tour(maintenant=MAINTENANT)
        jours = (safe_json.load(num.RECAP_FILE) or {}).get("jours") or {}
        ouvertes = [c for c, v in jours.items() if "12" in v and not num._jour_fini(v)]
        check("banc : ELITE sans debrief-day tient ses journées ouvertes", len(ouvertes) == 8,
              ouvertes)
        moi = threading.main_thread()
        for n in ("_histo_lire", "agreger"):
            check(f"tour du récap : {n} tourne hors de la boucle des bots",
                  fils.get(n) and moi not in fils[n], fils.get(n))
        check("tour du récap : chaque serveur est lu UNE fois, pas une fois par journée ouverte",
              sorted(vus) == [11, 12], vus)
        vus.clear()
        await cog.recap_tour(maintenant=MAINTENANT + 120)
        check("tour calme : une seule lecture des serveurs aussi", sorted(vus) == [11, 12], vus)
        titres = [m.k["embed"].title for m in A.debrief.msgs.values()]
        check("A reçoit ses sept journées figées et le jour en direct", len(titres) == 8
              and sum("en direct" in t for t in titres) == 1, titres)

        # Un debrief-day créé entre deux tours est vu au tour suivant.
        E.debrief = Salon(122, "📊-debrief-day", E)
        cog.bot.get_channel = {c.id: c for g in (A, E) for c in g.text_channels}.get
        await cog.recap_tour(maintenant=MAINTENANT + 240)
        check("debrief-day créé sur ELITE : ses journées en retard partent au tour suivant",
              len(E.debrief.msgs) >= 7, len(E.debrief.msgs))
        await cog.recap_tour(maintenant=MAINTENANT + 360)
        jours = (safe_json.load(num.RECAP_FILE) or {}).get("jours") or {}
        auj = num.jour_benin(MAINTENANT).isoformat()
        check("et plus aucune journée finie ne reste ouverte",
              all(num._jour_fini(v) for c, v in jours.items() if c < auj), jours)
    finally:
        for r in remettre:
            r()

    # Un serveur qui revient PENDANT le tour n'échappe pas à la liste.
    cog._recap_serveurs = None
    lire = getattr(cog, "_serveurs_du_tour", cog._serveurs_du_recap)
    A.unavailable = True
    avant = lire()
    A.unavailable = False
    check("serveur revenu en cours de tour : la liste est refaite",
          avant == {"12"} and lire() == {"11", "12"}, avant)


async def boucle_libre():
    """La boucle avance pendant une lecture lente de l'historique."""
    A = Serveur(21, "A")
    monde("libre", [entree(1, 21, MAINTENANT)])
    cog = num.NumerosCog(bot_de(A))

    def lent(vrai):
        def f(*a, **k):
            time.sleep(0.3)
            return vrai(*a, **k)
        return f
    remettre = [poser(num, "_histo_lire", lent), poser(num, "agreger", lent)]
    ecarts, fini = [], []

    async def battre():
        d = time.perf_counter()
        while not fini:
            await asyncio.sleep(0.005)
            n = time.perf_counter()
            ecarts.append(n - d)
            d = n
    t = asyncio.create_task(battre())
    await asyncio.sleep(0.02)           # il bat AVANT le tour, sinon il ne mesure rien
    try:
        await cog.recap_tour(maintenant=MAINTENANT)
        await asyncio.sleep(0.02)
    finally:
        fini.append(1)
        await t
        for r in remettre:
            r()
    check("disque et calcul lents (0,3 s chacun) : la boucle des bots n'attend pas",
          max(ecarts) < 0.2, max(ecarts))
    check("et le récap est bien parti", len(A.debrief.msgs) == 1, A.debrief.msgs)


def prise_pendant_cloture():
    """Un numéro noté pendant que le récap écrit les expirations n'est pas perdu."""
    A = Serveur(31, "A")
    monde("course", [entree(1, 31, MAINTENANT - 7200, code=False)])
    lu, note = threading.Event(), threading.Event()

    def entre_deux(vrai):
        def f(e, maintenant):
            r = vrai(e, maintenant)
            if not lu.is_set():         # le récap a lu, n'a pas encore écrit
                lu.set()
                note.wait(5)
            return r
        return f
    remettre = poser(num, "_issue", entre_deux)
    out = []
    try:
        fil = threading.Thread(target=lambda: out.append(num._histo_cloturer(MAINTENANT)))
        fil.start()
        lu.wait(5)
        d = time.perf_counter()
        fait = prise(2, A, MAINTENANT)
        attendu = time.perf_counter() - d
        note.set()
        fil.join(10)
    finally:
        note.set()
        remettre()
    acts = {a["id"]: a for a in num._histo_lire()}
    check("numéro pris pendant la clôture : il reste à l'historique", fait and set(acts) == {"1", "2"},
          acts)
    check("et l'expiration est notée aussi", acts.get("1", {}).get("expire") is True, acts)
    check("et la prise n'a pas attendu le parcours", attendu < 1, attendu)
    check("et le récap reçoit les deux", out and {a["id"] for a in out[0]} == {"1", "2"}, out)


def prises_en_parallele():
    A = Serveur(41, "A")
    monde("parallele", [])
    fils = [threading.Thread(target=lambda n=n: [prise(n * 100 + i, A, MAINTENANT)
                                                 for i in range(10)]) for n in range(4)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    check("40 prises depuis 4 fils : 40 à l'historique", len(num._histo_lire()) == 40,
          len(num._histo_lire()))


def noms():
    check("noms de salons : calcul gardé en mémoire",
          hasattr(wl._us_norm, "cache_info") and hasattr(wl.nom_sans_decor, "cache_info"))
    check("noms de salons : mêmes réponses",
          [wl.nom_sans_decor(x) for x in ("📊・Debrief‑Day", "📊-debrief-day", "", None)] * 2
          == ["debrief-day", "-debrief-day", "", ""] * 2)


if __name__ == "__main__":
    asyncio.run(tours())
    asyncio.run(boucle_libre())
    prise_pendant_cloture()
    prises_en_parallele()
    noms()
    print(f"\n{len(OK)} OK, {len(KO)} en échec")
    for n in KO:
        print("  -", n)
    sys.exit(1 if KO else 0)
