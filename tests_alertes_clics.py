# -*- coding: utf-8 -*-
"""tests_alertes_clics.py — clics en chute, plus aucun clic, relevé arrêté.

Lancer :  python tests_alertes_clics.py

Autonome : data/ TEMPORAIRE, faux envoi qui enregistre. Aucun réseau, aucune
vraie donnée lue ni écrite.
"""
import asyncio
import json
import pathlib
import sys
import tempfile
import types
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import alertes_clics as ac

FAILS, OKS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("  OK   " if cond else "  ECHEC ") + label + ("" if cond else f"  -> {detail}"))


def ts(s):
    """« 2026-12-30 10:00 » en UTC (11 h à Paris) → epoch."""
    return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()


PAGES = {
    "a1": {"titre": "VA 1", "dossier": "TRUST / GROS", "statut": "active"},
    "a2": {"titre": "VA 2", "dossier": "TRUST / GROS", "statut": "paused"},
    "b1": {"titre": "VA 3", "dossier": "TRUST / STABLE", "statut": "active"},
    "c1": {"titre": "VA 4", "dossier": "PETIT", "statut": "active"},
}


class Monde:
    """Un data/ neuf, avec des clics réguliers du 20/12 au jour voulu."""

    def __init__(self, avec_mode=None):
        self.d = pathlib.Path(tempfile.mkdtemp(prefix="alertes_clics_"))
        ac.FICHIER = self.d / "alertes_clics.json"
        ac.JOURNAL_ESSAI = self.d / "essai.json"
        ac.REGLAGE = self.d / "reglage.json"
        ac.co.FICHIER = self.d / "clics.json"
        ac.co.FICHIER_PAGES = self.d / "pages.json"
        self.ok, self.envois = True, []
        if avec_mode is not None:
            ac.REGLAGE.write_text(avec_mode, encoding="utf-8")
        self.liens = {s: {} for s in PAGES}
        self.pages(PAGES)
        d = date(2026, 12, 20)
        while d <= date(2026, 12, 29):
            self.jour(d.isoformat(), 600, 400, 2000, 50)
            d += timedelta(days=1)

    def pages(self, p):
        ac.co.FICHIER_PAGES.write_text(json.dumps({"quand": 1, "pages": p}), encoding="utf-8")

    def jour(self, j, *n):
        for s, v in zip(PAGES, n):
            self.liens[s][j] = [v, {"US": v}]

    def envoyer(self, texte):
        self.envois.append(texte)
        return {"ok": self.ok, "error": "" if self.ok else "refusé"}

    def tour(self, quand, age=60, ecrire=True):
        t = ts(quand)
        if ecrire:
            ac.co.FICHIER.write_text(json.dumps({"quand": int(t - age), "liens": self.liens}),
                                     encoding="utf-8")
        return ac.tour(t, self.envoyer)

    def essai(self):
        return [x["texte"] for x in json.loads(ac.JOURNAL_ESSAI.read_text(encoding="utf-8"))] \
            if ac.JOURNAL_ESSAI.exists() else []

    def incidents(self):
        return json.loads(ac.FICHIER.read_text(encoding="utf-8"))["incidents"]


def test_mode():
    print("Essai / réel")
    m = Monde()
    check("fichier absent : essai", ac.mode() == "essai")
    for brut in ('{"mode": "essai"}', '{"mode": "REEL?"}', "[]", "{cassé"):
        Monde(brut)
        check(f"réglage {brut} : essai", ac.mode() == "essai")
    Monde()
    # L'interrupteur : la copie de secours dit « reel », le fichier ne le dit plus.
    # Lu DEUX fois : safe_json.load remettait la copie a la place du fichier.
    for cas, contenu in (("efface", None), ("abime", '{"mode": "reel"'), ("vide", ""), ("liste", '["reel"]'),
                         ("mode d'un autre type", '{"mode": ["reel"]}'), ("mot inconnu", '{"mode": "Reel"}')):
        for _ in range(2):
            ac.safe_json.write(ac.REGLAGE, {"mode": "reel"})
        ac.REGLAGE.unlink() if contenu is None else ac.REGLAGE.write_text(contenu, encoding="utf-8")
        lus = [ac.mode() for _ in range(2)]
        check(f"reglage {cas}, copie de secours allumee : essai", lus == ["essai"] * 2, lus)
    ac.safe_json.write(ac.REGLAGE, {"mode": "reel"})
    check("fichier sain qui dit reel : reel", ac.mode() == "reel")
    for f in ac.REGLAGE.parent.glob(ac.REGLAGE.name + "*"):
        f.unlink()
    m = Monde()
    m.jour("2026-12-29", 10, 10, 2000, 50)
    m.tour("2026-12-30 10:00")
    check("essai : rien ne part", m.envois == [], m.envois)
    j = json.loads(ac.JOURNAL_ESSAI.read_text(encoding="utf-8"))
    check("essai : destinataire et texte au journal",
          len(j) == 1 and "Telegram" in j[0]["destinataire"] and "GROS" in j[0]["texte"], j)
    ac.REGLAGE.write_text('{"mode": "reel"}', encoding="utf-8")
    m.tour("2026-12-30 10:15")
    check("passage en réel : l'incident encore ouvert est vraiment annoncé",
          len(m.envois) == 1 and "GROS" in m.envois[0], m.envois)
    m.tour("2026-12-30 10:30")
    check("puis plus rien", len(m.envois) == 1 and len(m.essai()) == 1)


def test_chute():
    print("Chute d'un dossier")
    m = Monde('{"mode": "reel"}')
    m.tour("2026-12-30 10:00")
    check("jours réguliers : rien", m.envois == [], m.envois)
    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-29", 200, 40, 2000, 0)
    m.tour("2026-12-30 10:00")
    t = m.envois[0] if m.envois else ""
    check("un message, avec la date, le chiffre et l'habitude", len(m.envois) == 1
          and "29/12" in t and "TRUST › GROS : 240 clics, d'habitude 1 000" in t, m.envois)
    check("les pages en cause, et celle qui est en pause",
          "VA 1 (-400), VA 2 (-360, en pause)" in t, t)
    check("petit dossier à zéro : pas d'alerte", "PETIT" not in t, t)
    check("dossier stable et ensemble : pas cités", "STABLE" not in t and "Tous" not in t, t)
    m.jour("2026-12-30", 0, 0, 1, 0)
    m.tour("2026-12-30 14:00")
    check("même jour : pas répété", len(m.envois) == 1)
    m.jour("2026-12-30", 250, 200, 2000, 50)       # 450 : au-dessus de 35 %, sous 60 %
    m.tour("2026-12-31 10:00")
    check("à mi-chemin : ni alerte ni rétabli", len(m.envois) == 1, m.envois)
    m.jour("2026-12-31", 400, 300, 2000, 50)
    m.tour("2027-01-01 10:00")
    check("remonté : un seul « remontés »", len(m.envois) == 2 and m.envois[1].startswith("✅")
          and "GROS : 700 clics" in m.envois[1], m.envois)
    check("incident fermé", m.incidents() == {}, m.incidents())


def test_reste_bas():
    print("Dossier qui ne remonte pas")
    m = Monde('{"mode": "reel"}')
    d = date(2026, 12, 29)
    for i in range(12):
        j = d + timedelta(days=i)
        m.jour(j.isoformat(), 100, 50, 2000, 50)
        m.tour((j + timedelta(days=1)).isoformat() + " 10:00")
    check("une alerte, jamais de faux « remontés » quand la médiane suit",
          len(m.envois) == 1, m.envois)
    check("refermé au bout d'une semaine", m.incidents() == {}, m.incidents())


def test_groupe():
    print("Tout tombe d'un coup")
    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-29", 1, 1, 1, 1)
    m.tour("2026-12-30 10:00")
    t = m.envois[0] if m.envois else ""
    check("un seul message, l'ensemble en premier", len(m.envois) == 1
          and 0 < t.find("Tous les liens") < t.find("STABLE") < t.find("GROS"), m.envois)


def test_releve():
    print("Relevé arrêté")
    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-29", 1, 1, 1, 1)
    m.tour("2026-12-30 10:00", age=29 * 60)
    check("29 min : le relevé est bon, la chute est jugée", "chute" in m.envois[0], m.envois)
    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-29", 1, 1, 1, 1)
    m.tour("2026-12-30 10:00", age=31 * 60)
    check("31 min : « relevé arrêté », pas « chute »",
          len(m.envois) == 1 and "Relevé des clics arrêté" in m.envois[0]
          and "30/12 à 10:29" in m.envois[0], m.envois)
    m.tour("2026-12-30 10:15", ecrire=False)
    check("pas répété", len(m.envois) == 1)
    m.jour("2026-12-29", 600, 400, 2000, 50)
    m.tour("2026-12-30 13:00")
    check("reparti : dit une fois, sans faux « plus aucun clic »",
          len(m.envois) == 2 and "reparti" in m.envois[1], m.envois)
    m = Monde('{"mode": "reel"}')
    m.tour("2026-12-30 10:00", ecrire=False)
    check("fichier absent : dit", len(m.envois) == 1 and "introuvable" in m.envois[0], m.envois)


def test_silence():
    print("Plus aucun clic")
    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-30", 100, 50, 300, 5)
    m.tour("2026-12-30 10:00")
    m.tour("2026-12-30 10:45")
    check("45 min sans clic : rien", m.envois == [], m.envois)
    m.tour("2026-12-30 11:00")
    check("1 h sans clic : alerte", len(m.envois) == 1 and "Plus aucun clic" in m.envois[0], m.envois)
    m.tour("2026-12-30 11:15")
    check("pas répété", len(m.envois) == 1)
    m.jour("2026-12-30", 101, 50, 300, 5)
    m.tour("2026-12-30 11:30")
    check("un clic de plus : revenus", len(m.envois) == 2 and "revenus" in m.envois[1], m.envois)

    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-30", 100, 50, 300, 5)
    m.tour("2026-12-30 10:00")
    m.jour("2026-12-30", 200, 50, 300, 5)
    m.tour("2026-12-30 14:00")                     # bot arrêté 4 h, clics continus
    check("bot arrêté 4 h : pas de fausse alerte", m.envois == [], m.envois)


def test_nuit_et_refus():
    print("Nuit, envoi refusé, redémarrage")
    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-29", 1, 1, 2000, 50)
    b = m.tour("2026-12-30 02:00")
    check("la nuit : gardé", m.envois == [] and b["gardes"] == ["chute:TRUST / GROS"], b)
    m.ok = False
    m.jour("2026-12-30", 90, 50, 300, 5)           # les clics continuent
    b = m.tour("2026-12-30 08:05")
    check("refus : noté en erreur, pas « dit »", b["erreurs"] and not b["dits"], b)
    m.ok = True
    m.tour("2026-12-30 08:20")
    check("réessayé au tour suivant", len(m.envois) == 2)
    m = Monde('{"mode": "reel"}')
    m.tour("2026-12-30 02:00", age=3600)
    m.tour("2026-12-30 03:00")
    m.jour("2026-12-30", 90, 50, 300, 5)           # les clics continuent
    m.tour("2026-12-30 09:00")
    check("arrêté puis reparti dans la nuit : aucun message", m.envois == [], m.envois)
    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-29", 1, 1, 2000, 50)
    vrai, ac._ecrire = ac._ecrire, lambda *a: False
    try:
        b = m.tour("2026-12-30 10:00")
    finally:
        ac._ecrire = vrai
    check("état impossible à écrire : rien n'est envoyé (sinon toutes les 15 min)",
          m.envois == [] and b["erreurs"], b)


def test_donnees():
    print("Données incomplètes")
    m = Monde('{"mode": "reel"}')
    m.liens = {"a1": {"2026-12-28": [900, {}], "2026-12-29": [1, {}]}}
    m.tour("2026-12-30 10:00")
    dt = json.loads(ac.FICHIER.read_text(encoding="utf-8"))["dernier_tour"]
    check("trop peu de jours : rien, mais dit", m.envois == [] and dt["avertissements"], dt)
    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-29", 1, 1, 2000, 50)
    m.tour("2026-12-30 10:00")
    ac.co.FICHIER_PAGES.unlink()
    b = m.tour("2026-12-30 10:15")
    check("liste des pages absente : incident gardé, dit au journal",
          "chute:TRUST / GROS" in m.incidents() and len(m.envois) == 1, b)
    m.pages({s: dict(p, dossier="AILLEURS") for s, p in PAGES.items()})
    m.tour("2026-12-30 10:30")
    check("dossier renommé : l'ancien se ferme sans message",
          "chute:TRUST / GROS" not in m.incidents() and len(m.envois) == 1, m.envois)
    m = Monde('{"mode": "reel"}')
    for js in m.liens.values():
        for j in ("2026-12-24", "2026-12-25"):
            del js[j]
    check("jours perdus par le service : hors de la référence",
          ac._jours_ref(m.liens, "2026-12-29") == ["2026-12-28", "2026-12-27", "2026-12-26",
                                                    "2026-12-23", "2026-12-22"])


def test_relecture():
    print("Relecture : ce qui cassait")
    m = Monde('{"mode": "reel"}')
    m.jour("2026-12-30", 500, 400, 1900, 40)
    m.tour("2026-12-30 20:30")                     # 21 h 30 à Paris, dernier clic
    m.tour("2026-12-30 22:50")
    m.tour("2026-12-30 23:05")                     # minuit passé, compteur à zéro
    m.tour("2026-12-31 08:05")
    check("panne du soir : datée du soir, pas de minuit",
          len(m.envois) == 1 and "30/12 à 21:29" in m.envois[0], m.envois)
    m = Monde('{"mode": "reel"}')
    m.tour("2026-12-30 10:00")
    ac.co.FICHIER.write_text("{cass", encoding="utf-8")
    m.tour("2026-12-30 10:15", ecrire=False)
    m.tour("2026-12-30 10:25")
    check("fichier illisible une fois : aucun message", m.envois == [], m.envois)
    ac.co.FICHIER.unlink()
    m.tour("2026-12-30 11:00", ecrire=False)
    check("illisible plus de 30 min : dit, avec l'heure du dernier relevé",
          len(m.envois) == 1 and "30/12 à 11:24" in m.envois[0], m.envois)
    m = Monde('{"mode": "reel"}')
    m.liens = {}
    m.tour("2026-12-30 10:00")
    check("relevé sans aucun lien : dit", len(m.envois) == 1 and "vide" in m.envois[0], m.envois)
    for brut in ('{"incidents": {"releve": null}}', '{"incidents": {"chute:X": {"annonce": ""}}}',
                 '{"cumul": {"valeur": ["2026-12-30", 0]}}', "[]", '{"inc'):
        m = Monde('{"mode": "reel"}')
        ac.FICHIER.write_text(brut, encoding="utf-8")
        m.jour("2026-12-29", 1, 1, 1, 1)
        try:
            m.tour("2026-12-30 10:00")
        except Exception as e:                               # noqa: BLE001
            m.envois = [repr(e)]
        check(f"état abîmé {brut} : l'alerte part quand même",
              len(m.envois) == 1 and "chute" in m.envois[0], m.envois)
    m = Monde('{"mode": "reel"}')
    p = {f"p{i}": {"titre": f"VA numéro {i} avec un nom long et détaillé, compte {i}",
                   "dossier": f"TRUST TWITTER / EQUIPE DU MANAGEUR {i // 3}"} for i in range(114)}
    m.pages(p)
    m.liens = {s: {f"2026-12-{d}": [1 if d == 29 else 300, {}] for d in range(20, 30)} for s in p}
    m.tour("2026-12-30 10:00")
    check("38 dossiers d'un coup : un message sous 4 000 signes, le reste compté",
          len(m.envois) == 1 and len(m.envois[0]) < 4000
          and "et 29 autres dossiers" in m.envois[0], [len(x) for x in m.envois])
    m = Monde()
    m.liens["sans"] = None
    m.tour("2026-12-30 10:00")
    n = json.loads(ac.FICHIER.read_text(encoding="utf-8"))["non_suivis"]
    check("ce qui n'est pas suivi est compté", n == {
        "dossiers_sous_le_volume": 1, "pages_sans_dossier": 1, "liens_illisibles": 1}, n)


def test_rejouer():
    print("Rejouer")
    m = Monde()
    m.jour("2026-12-28", 100, 50, 2000, 50)
    m.jour("2026-12-30", 1, 1, 1, 1)
    r = ac.rejouer({"quand": 1, "liens": m.liens}, PAGES)
    check("la chute du 28, puis la remontée du 29",
          [j for j, _ in r] == ["2026-12-29", "2026-12-30"] and r[1][1].startswith("✅"), r)
    check("n'écrit rien", not ac.FICHIER.exists() and not ac.JOURNAL_ESSAI.exists())


def test_cog():
    print("Branchement (cogs/alertes.py)")
    # discord n'est pas installé partout : seul le corps de la boucle est joué
    if "discord" not in sys.modules:
        try:
            import discord  # noqa: F401
        except ImportError:
            check("discord disponible pour jouer le branchement", False, "lancer avec le venv du bot")
            return
    import cogs.alertes as ca
    appels = []
    faux = types.SimpleNamespace(mesurer=lambda: 1 / 0, _dits=set())
    vrai, ac.tour = ac.tour, lambda: appels.append(1)
    err, sys.stderr = sys.stderr, open("/dev/null", "w")
    try:
        asyncio.run(ca.Alertes.boucle.coro(faux))
    finally:
        sys.stderr.close()
        sys.stderr, ac.tour = err, vrai
    check("les clics sont jugés même si la mesure Discord plante", appels == [1], appels)


def main():
    for t in (test_mode, test_chute, test_reste_bas, test_groupe, test_releve, test_silence,
              test_nuit_et_refus, test_donnees, test_relecture, test_rejouer, test_cog):
        t()
    print("=" * 70)
    print(f"RESULTAT : {len(OKS)} OK / {len(FAILS)} ECHEC(S)")
    for f in FAILS:
        print("  - " + f)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
