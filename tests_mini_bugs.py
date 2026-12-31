"""Mini-bugs du passage du 31/12/2026 — un bloc par bug, dans l'ordre des commits.
Seuls les blocs des correctifs entrés dans cette sortie sont ici ; les numéros
sont ceux de la suite d'origine.

  M-02  classeur des ventes (l'Excel, et le Google Sheet après un envoi à la
        main) : 1,14 et 0 % de commission pour tous. Le site calculait ça dans
        une copie où `mypuls` n'existait pas ; il n'y a plus qu'une fonction.
  M-03  deux écritures JSON directes restaient hors du contrôle de tests_site
        (alias `_j`, jailbreak.py exclu par son nom) : le fichier des
        suppressions (jb_tombstones.json) et le backup d'avant /jailbreakreset.
  M-04  Text Pool : le bouton « Copier » de chaque texte portait un JSON non
        échappé dans onclick="…" ; il ne copiait jamais rien.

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
    import ventes_sheet
    c = client_admin()
    recu = {}
    garde = (mypuls.fetch_team_stats, mypuls.get_eur_usd_rate, mypuls.get_chatter_meta,
             ventes_export.construire_xlsx)
    garde_sheet = {n: getattr(ventes_sheet, n) for n in ("sheet_id", "disponible", "pousser", "pousser_async",
                                                         "contexte_reel")}
    commissions = {"Alice": 12.5, "Bob": 8.0}

    def faux_xlsx(tx, **k):
        recu.update(k)
        return b"PK-faux-classeur"

    def sorties():
        """Les trois sorties du site : {nom: (code, ce que le classeur reçoit)} et le journal."""
        out, dit = {}, ""
        for nom, demande in (("Excel", lambda: c.get("/chatters/ventes.xlsx?start=2026-12-01&end=2026-12-15")),
                             ("bouton Google Sheets", lambda: c.post("/chatters/ventes_sheet", data={})),
                             ("adresse /ventes-sheet", lambda: c.get("/ventes-sheet"))):
            recu.clear()
            with journal() as j:
                code = demande().status_code
            out[nom], dit = (code, recu.get("commissions"), recu.get("eur_usd")), dit + j.getvalue()
        return out, dit

    mypuls.fetch_team_stats = lambda *a, **k: {
        "ok": True, "totals": {}, "chatters": [], "diagnostic": {},
        "transactions": [{"chatter": "Alice", "montant": 10}, {"chatter": "Bob", "montant": 5},
                         {"chatter": " Alice ", "montant": 3}, {"chatter": "", "montant": 1}]}
    mypuls.get_eur_usd_rate = lambda *a, **k: {"rate": 1.0731}
    mypuls.get_chatter_meta = lambda nom: {"commission_pct": commissions[nom]}
    ventes_export.construire_xlsx = faux_xlsx
    ventes_sheet.sheet_id, ventes_sheet.disponible = (lambda: "classeur-d-essai"), (lambda: True)
    ventes_sheet.pousser = lambda tx, *a, **k: recu.update(k) or {"ok": True, "lignes": len(tx)}
    ventes_sheet.pousser_async = lambda tx, *a, **k: recu.update(k) or True
    try:
        out, _ = sorties()
        for nom, (code, comm, taux) in out.items():
            check(f"ventes, {nom} : le taux du jour et la commission de CHAQUE chatteur (avant : 1,14 et 0 %)",
                  (code, comm, taux) == (200, commissions, 1.0731), (code, comm, taux))
        # un taux illisible ne passe plus en silence
        mypuls.get_eur_usd_rate = lambda *a, **k: {}
        out, dit = sorties()
        check("taux illisible : 1,14 par défaut, les commissions restent lues",
              all(v == (200, commissions, 1.14) for v in out.values()), out)
        check("… et c'est DIT au journal, à chaque sortie", dit.count("[ventes] taux EUR/USD illisible") == 3, dit[:300])
        # une seule fiche abîmée ne met pas les autres chatteurs à 0 %
        mypuls.get_eur_usd_rate = lambda *a, **k: {"rate": 1.0731}
        mypuls.get_chatter_meta = lambda nom: {"commission_pct": "?" if nom == "Alice" else commissions[nom]}
        out, dit = sorties()
        check("une commission illisible : les autres chatteurs gardent la leur",
              all(v == (200, {"Bob": 8.0}, 1.0731) for v in out.values()), out)
        check("… et le journal nomme celui qui sort à 0 %", dit.count("commission illisible, comptee 0 % : Alice") == 3,
              dit[:300])
        # un seul endroit décide : les trois sorties prennent ce que rend contexte_reel
        ventes_sheet.contexte_reel = lambda tx: ({"Alice": 1.0}, 9.99)
        out, _ = sorties()
        check("les trois sorties passent par ventes_sheet.contexte_reel, comme la boucle",
              all(v == (200, {"Alice": 1.0}, 9.99) for v in out.values()), out)
    finally:
        (mypuls.fetch_team_stats, mypuls.get_eur_usd_rate, mypuls.get_chatter_meta,
         ventes_export.construire_xlsx) = garde
        for n, v in garde_sheet.items():
            setattr(ventes_sheet, n, v)


# ══ M-03 : plus d'écriture JSON directe ════════════════════════════════════
def bloc_m03():
    import jailbreak as jb

    # 1) le fichier des suppressions : aller-retour, puis coupure simulée
    garde = (jb.TOMB_FILE, jb.DATA_DIR)
    jb.DATA_DIR = TMP / "jb"
    jb.TOMB_FILE = jb.DATA_DIR / "jb_tombstones.json"
    vrai_replace = os.replace

    def coupure(source, cible, *a, **k):
        # ce fichier seulement : des tâches de fond du site écrivent pendant la suite
        if pathlib.Path(cible) == jb.TOMB_FILE:
            raise OSError("coupure simulée")
        return vrai_replace(source, cible, *a, **k)

    try:
        jb.tomb_add("accounts", "emma", "compte_un")
        avant = jb.TOMB_FILE.read_text(encoding="utf-8")
        check("suppressions : aller-retour", "emma|compte_un" in jb.tombstones()["accounts"], avant[:120])
        check("… même texte qu'avant le correctif (JSON sur une ligne)",
              avant == json.dumps(json.loads(avant), ensure_ascii=False), avant[:120])
        check("… aucun fichier .tmp ni .prev laissé", [f.name for f in jb.DATA_DIR.iterdir()] == ["jb_tombstones.json"],
              [f.name for f in jb.DATA_DIR.iterdir()])
        os.replace = coupure
        with journal():
            jb.tomb_add("accounts", "emma", "compte_deux")
        os.replace = vrai_replace
        check("coupure au moment d'écrire : l'ancien fichier reste entier (avant : réécrit sur place)",
              jb.TOMB_FILE.read_text(encoding="utf-8") == avant
              and list(jb.tombstones()["accounts"]) == ["emma|compte_un"], jb.TOMB_FILE.read_text(encoding="utf-8")[:160])
    finally:
        os.replace = vrai_replace
        jb.TOMB_FILE, jb.DATA_DIR = garde

    # 2) plus aucune écriture JSON directe dans le code, QUEL QUE SOIT l'alias
    #    de json et la forme de ce qui précède « .write_text » (attribut,
    #    parenthèses). Le contrôle de tests_site ne connaît que quatre alias et
    #    un nom simple devant le point, et il saute jailbreak.py en entier.
    directe = re.compile(r"([\w.)\]\"']+)\.write_text\(\s*\w+\.dumps\(")
    temporaire = ("tmp", "temp", "part")          # le motif atomique lui-même : .tmp puis replace
    restants = []
    for f in sorted(BOT.rglob("*.py")):
        rel = f.relative_to(BOT)
        # data/ et assets/ ne sont pas du code : les scripts rangés dans data/ y seraient accusés
        if set(rel.parts) & {"__pycache__", "node_modules", "venv", "noctus", "data", "assets", TMP.name}:
            continue
        if rel.name.startswith("tests_") or rel.name == "safe_json.py" or "geelark" in rel.name:
            continue          # jeux d'essai en dossier temporaire ; GeeLark exclu à la demande du propriétaire
        txt = f.read_text(encoding="utf-8", errors="ignore")
        for m in directe.finditer(txt):
            if any(t in m.group(1).lower() for t in temporaire):
                continue
            restants.append(f"{rel.as_posix()}:{txt[:m.start()].count(chr(10)) + 1}")
    check("code du site et du bot : plus aucune écriture « .write_text(<json>.dumps(…)) » directe",
          not restants, ", ".join(restants[:6]))


# ══ M-04 : Text Pool, le bouton « Copier » ═════════════════════════════════
def attributs_on(page):
    """Les attributs on…= d'une page, DÉCODÉS comme le fait un navigateur
    (entités comprises) : c'est ce texte-là que le navigateur compile."""
    from html.parser import HTMLParser
    trouves = []

    class Lecteur(HTMLParser):
        def handle_starttag(self, tag, attrs):
            trouves.extend((nom, valeur or "") for nom, valeur in attrs if nom.startswith("on"))

    Lecteur(convert_charrefs=True).feed(page)
    return trouves


def bloc_m04():
    import text_pool as tp
    textes = ["simple",
              "Je t'attends \"ici\" <3 & plus \\ fin",        # apostrophe, guillemets, <, &, antislash
              "ligne 1\nligne 2",
              "émoji 💋 et accents àéï"]
    garde = tp.POOL_FILE
    tp.POOL_FILE = TMP / "text_pool.json"
    try:
        for t in textes:
            tp.add_entry("bios", t)
        with journal():
            page = client_admin().get("/textpool/render").get_data(as_text=True)
    finally:
        tp.POOL_FILE = garde
    copier = [v for n, v in attributs_on(page) if n == "onclick" and v.startswith("tpCopy(")]
    check("Text Pool : un bouton « Copier » par texte", len(copier) == len(textes), (len(copier), page[:200]))
    # ce que le navigateur compile doit être « tpCopy(this, <chaîne JSON>) », entier
    lus = []
    for v in copier:
        try:
            lus.append(json.loads(v[len("tpCopy(this, "):-1]) if v.endswith(")") else None)
        except ValueError:
            lus.append(None)
    check("… chaque bouton porte son texte ENTIER (avant : « tpCopy(this, » coupé au premier guillemet)",
          sorted(map(str, lus)) == sorted(textes), copier[:2])
    node = shutil.which("node")
    if not node:
        check("(node absent : la syntaxe des boutons n'est pas compilée ici)", True)
        return
    programme = ("const recus=[];const tpCopy=(b,t)=>recus.push(t);"
                 "for(const c of JSON.parse(process.argv[process.argv.length-1])){"
                 "try{new Function('tpCopy','event',c).call({},tpCopy,{});}catch(e){recus.push('ERREUR '+e.message);}}"
                 "console.log(JSON.stringify(recus));")
    r = subprocess.run([node, "-e", programme, json.dumps(copier)], capture_output=True, text=True, timeout=60)
    recus = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else [r.stderr[:200]]
    check("… et au clic, node compile chaque bouton et copie le texte exact (retour à la ligne compris)",
          sorted(recus) == sorted(textes), recus)


bloc("M-02. Classeur des ventes : taux et commissions", bloc_m02)
bloc("M-03. Écritures JSON atomiques : suppressions et backup du reset", bloc_m03)
bloc("M-04. Text Pool : le bouton Copier", bloc_m04)

socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = _VRAIS_SOCKET
check("aucune connexion réseau tentée pendant la suite", not SORTIES, SORTIES[:3])
_ORIGINE = os.environ.get("MINI_BUGS_ORIGINE") or "?"
_HORS = [f for f in (getattr(m, "__file__", None) or "" for m in list(sys.modules.values()))
         if f.startswith(_ORIGINE + os.sep) and "site-packages" not in f]
check("tout le code joué vient de la copie, rien du dossier de lancement", not _HORS, _HORS[:3])
print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
sys.exit(1 if KO else 0)
