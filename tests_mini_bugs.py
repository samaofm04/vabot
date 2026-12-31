"""Mini-bugs du passage du 31/12/2026 — un bloc par bug, dans l'ordre des commits.
Seuls les blocs des correctifs entrés dans cette sortie sont ici ; les numéros
sont ceux de la suite d'origine.

  M-02  web_upload._ventes_contexte : `mypuls` n'existait pas dans la fonction ;
        le classeur des ventes sortait à 1,14 et à 0 % de commission.

Rien de réel n'est touché : la suite se relance dans une copie du CODE seul (ni
data/, ni assets/, ni .env), effacée à la fin ; toute connexion réseau est refusée et fait échouer la suite. Chaque
bloc est indépendant : s'il plante, il le dit en une ligne et les suivants
tournent quand même. Lancée sur le code d'avant un correctif, la suite échoue
dans le bloc de ce correctif.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading

BOT = pathlib.Path(__file__).parent.resolve()


def _fichiers_du_code():
    """Ce que git suit, plus un module de la racine ou de cogs/ pas encore
    ajouté ; dans un export sans git, tout sauf les données et les caches."""
    def git(*a):
        r = subprocess.run(["git", "-C", str(BOT), "ls-files", "-z", *a], capture_output=True, text=True)
        return [x for x in r.stdout.split("\0") if x] if r.returncode == 0 else []
    suivis = git()
    if "web_upload.py" in suivis:
        neufs = git("--others", "--exclude-standard", "--", ":(glob)*.py", ":(glob)*.js", ":(glob)*.css",
                    ":(glob)cogs/*.py")
        return [x for x in suivis + neufs if (BOT / x).is_file()]
    out = []
    for dossier, sous, noms in os.walk(BOT):
        sous[:] = [d for d in sous if not d.startswith(".") and d not in
                   ("data", "assets", "downloads", "venv", "node_modules", "__pycache__")]
        out += [os.path.relpath(os.path.join(dossier, n), BOT) for n in noms if not n.startswith(".env")]
    return out


def _jouer_dans_une_copie():
    """Le site écrit à côté de ses fichiers : lancée sur place, la suite créait
    data/facture.json, identity_market.json, web_secret.txt, tg_perso.json… et
    lisait les vrais s'ils y étaient (vu à la relecture du 31/12/2026)."""
    copie = pathlib.Path(tempfile.mkdtemp(prefix="mini_bugs_")).resolve()
    avant = (BOT / "data").exists()
    try:
        for rel in _fichiers_du_code():
            (copie / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(BOT / rel, copie / rel)
        # aucune clé du poste ne suit : ni par .env (pas copié), ni par l'environnement
        env = {k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASS|COOKIE", k, re.I)}
        env.update(MINI_BUGS_COPIE=str(copie), MINI_BUGS_ORIGINE=str(BOT), VABOT_BANC_ESSAI="1")
        code = subprocess.run([sys.executable, str(copie / "tests_mini_bugs.py")], cwd=copie, env=env).returncode
    finally:
        shutil.rmtree(copie, ignore_errors=True)
    if not avant and (BOT / "data").exists():
        print("FAIL la suite a écrit dans le dossier où on la lance (data/ y est apparu)")
        code = 1
    sys.exit(code)


if os.environ.get("MINI_BUGS_COPIE") != str(BOT):
    _jouer_dans_une_copie()

os.environ["VABOT_BANC_ESSAI"] = "1"
sys.path.insert(0, str(BOT))
os.chdir(BOT)
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

OK, KO = [], []
SORTIES = []
_VRAIS_SOCKET = (socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo)


def _reseau_interdit(*a, **k):
    # l'adresse et le fil : le site lance des tâches de fond, il faut savoir qui a essayé
    cible = a[1:2] if isinstance(a[0], socket.socket) else a[:2]
    SORTIES.append(f"{threading.current_thread().name} : {cible}"[:120])
    raise OSError("réseau interdit dans tests_mini_bugs")


socket.socket.connect = socket.socket.connect_ex = _reseau_interdit
socket.getaddrinfo = _reseau_interdit


def check(label, cond, detail=""):
    (OK if cond else KO).append(label)
    print(("OK   " if cond else "FAIL ") + label + ("" if cond else f"  [{str(detail)[:400]}]"))


@contextlib.contextmanager
def journal():
    """Ce que le code écrit au journal (print) pendant le bloc."""
    tampon, vrai = io.StringIO(), sys.stdout
    sys.stdout = tampon
    try:
        yield tampon
    finally:
        sys.stdout = vrai


def bloc(titre, fonction):
    """Un bloc qui plante le dit (une ligne FAIL) au lieu d'arrêter la suite."""
    print(titre)
    try:
        fonction()
    except Exception as e:                                   # noqa: BLE001
        check(f"{titre.split('.')[0]} : le bloc va jusqu'au bout", False, f"{type(e).__name__}: {e}")


TMP = pathlib.Path(tempfile.mkdtemp(prefix="tmp_", dir=BOT))          # dans la copie, effacé avec elle

_APP = []


def application():
    """Le site, construit UNE fois pour toute la suite (plusieurs secondes)."""
    if not _APP:
        import web_upload
        with journal():
            _APP.append(web_upload.create_app())
    return _APP[0]


def client_admin():
    """Session du propriétaire. `legacy_owner` : dans une copie neuve le
    fichier des comptes n'existe pas, et is_auth() coupe toute session dont le
    nom n'y figure pas — sans lui, chaque page rendrait l'écran de connexion."""
    c = application().test_client()
    with c.session_transaction() as s:
        s["auth"], s["username"], s["legacy_owner"], s["role"] = True, "admin", True, "owner"
    return c


# ══ M-02 : le classeur des ventes, son taux et ses commissions ═════════════
def bloc_m02():
    import mypuls
    import ventes_export
    c = client_admin()
    recu = {}
    garde = (mypuls.fetch_team_stats, mypuls.get_eur_usd_rate, mypuls.get_chatter_meta,
             ventes_export.construire_xlsx)
    commissions = {"Alice": 12.5, "Bob": 8.0}

    def faux_xlsx(tx, **k):
        recu.update(k)
        return b"PK-faux-classeur"

    mypuls.fetch_team_stats = lambda *a, **k: {
        "ok": True, "totals": {}, "chatters": [], "diagnostic": {},
        "transactions": [{"chatter": "Alice", "montant": 10}, {"chatter": "Bob", "montant": 5},
                         {"chatter": " Alice ", "montant": 3}, {"chatter": "", "montant": 1}]}
    mypuls.get_eur_usd_rate = lambda *a, **k: {"rate": 1.0731}
    mypuls.get_chatter_meta = lambda nom: {"commission_pct": commissions[nom]}
    ventes_export.construire_xlsx = faux_xlsx
    try:
        with journal() as j:
            r = c.get("/chatters/ventes.xlsx?start=2026-12-01&end=2026-12-15")
        check("export Excel des ventes : la route répond 200", r.status_code == 200,
              (r.status_code, r.get_data(as_text=True)[:200]))
        check("… le classeur reçoit le taux EUR/USD du jour (avant : toujours 1,14)",
              recu.get("eur_usd") == 1.0731, recu.get("eur_usd"))
        check("… et la commission de CHAQUE chatteur (avant : aucune, donc 0 % pour tous)",
              recu.get("commissions") == commissions, recu.get("commissions"))
        check("… sans repli annoncé au journal", "[ventes]" not in j.getvalue(), j.getvalue()[:300])
        # un taux illisible ne passe plus en silence
        recu.clear()
        mypuls.get_eur_usd_rate = lambda *a, **k: {}
        with journal() as j:
            r = c.get("/chatters/ventes.xlsx?start=2026-12-01&end=2026-12-15")
        check("taux illisible : 1,14 par défaut, et c'est DIT au journal",
              r.status_code == 200 and recu.get("eur_usd") == 1.14 and "[ventes] taux EUR/USD illisible" in j.getvalue(),
              (r.status_code, recu.get("eur_usd"), j.getvalue()[:300]))
        check("… les commissions, elles, restent lues", recu.get("commissions") == commissions,
              recu.get("commissions"))
    finally:
        (mypuls.fetch_team_stats, mypuls.get_eur_usd_rate, mypuls.get_chatter_meta,
         ventes_export.construire_xlsx) = garde


bloc("M-02. Classeur des ventes : taux et commissions", bloc_m02)

socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = _VRAIS_SOCKET
check("aucune connexion réseau tentée pendant la suite", not SORTIES, SORTIES[:3])
_ORIGINE = os.environ.get("MINI_BUGS_ORIGINE") or "?"
_HORS = [f for f in (getattr(m, "__file__", None) or "" for m in list(sys.modules.values()))
         if f.startswith(_ORIGINE + os.sep) and "site-packages" not in f]
check("tout le code joué vient de la copie, rien du dossier de lancement", not _HORS, _HORS[:3])
print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
sys.exit(1 if KO else 0)
