# -*- coding: utf-8 -*-
"""Essais de proxy_plein : l'alerte « plus de 4 VA sur un proxy ». Hors ligne :
ni Discord ni Telegram, état dans un dossier temporaire."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proxy_plein as pp  # noqa: E402

TMP = Path(tempfile.mkdtemp())
pp.ETAT = TMP / "proxy_plein.json"
pp.serveur = lambda g: getattr(g, "id", 0) == 1
OK, KO = [], []


def check(nom, cond, detail=""):
    (OK if cond else KO).append(nom)
    print(("OK   " if cond else "FAIL ") + nom + ("" if cond else f"  [{detail}]"))


R1, R2, AM = ns(id=11, name="Proxy 1"), ns(id=12, name="proxy 2"), ns(id=13, name="Amelia")


def guilde(n1, n2=0, gid=1):
    ms = [ns(id=100 + i, name=f"va{i}", bot=False, roles=[R1, AM]) for i in range(n1)]
    ms += [ns(id=200 + i, name=f"vb{i}", bot=False, roles=[R2]) for i in range(n2)]
    ms.append(ns(id=999, name="Ryuk", bot=True, roles=[R1]))
    return ns(id=gid, name="POLE", roles=[R1, R2, AM, ns(id=14, name="Proxy staff")], members=ms)


envois = []


def env(t):
    envois.append(t)
    return {"ok": True}


p = pp.porteurs(guilde(2, 1))
check("porteurs par numéro, bot exclu, « Proxy staff » ignoré",
      [len(p[1]), len(p[2])] == [2, 1] and set(p) == {1, 2}, p)
b = pp.passer(guilde(4, 4), env)
check("4 VA : rien", not envois and not b["alertes"], b)
b = pp.passer(guilde(5, 4), env)
check("5 VA : une alerte, avec les noms et le nombre à retirer",
      b["alertes"] == [1] and len(envois) == 1 and "Proxy 1 : 5 VA" in envois[0]
      and "va4" in envois[0] and "à 1." in envois[0], envois)
b = pp.passer(guilde(5, 4), env)
check("même dépassement : pas redit", len(envois) == 1 and not b["alertes"], b)
b = pp.passer(guilde(6, 5), env)
check("un 6e, et le proxy 2 à 5 : deux alertes", b["alertes"] == [1, 2] and len(envois) == 3, b)
b = pp.passer(guilde(4, 5), env)
check("revenu à 4 : levé, sans message", b["leves"] == [1] and len(envois) == 3, b)
b = pp.passer(guilde(5, 5), env)
check("dépasse de nouveau : redit", b["alertes"] == [1] and len(envois) == 4, b)
b = pp.passer(guilde(4, 4), env)
b = pp.passer(guilde(5, 4), lambda t: {"ok": False, "error": "refus"})
b2 = pp.passer(guilde(5, 4), env)
check("Telegram refusé : rien noté, retenté au passage suivant",
      b["rates"] and not b["alertes"] and b2["alertes"] == [1], (b, b2))
n = len(envois)
check("autre serveur : rien", not pp.passer(guilde(9, 9, gid=2), env)["alertes"] and len(envois) == n)

print(f"\n{len(OK)} OK, {len(KO)} FAIL")
sys.exit(1 if KO else 0)
