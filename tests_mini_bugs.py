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
  M-05  thème clair : l'alerte « Relevé il y a 9 h » (Trends Instagram) restait
        ambre sur la page claire, contraste 1,6.
  M-06  thème clair : la croix d'un toast devenait blanche au survol, sur un
        toast clair.
  M-09  deux listes déroulantes s'affichaient vides : les marges générales des
        champs mangeaient leur hauteur (nombre de bios, ancien pool de PP).
  M-10  l'icône des « Générateurs SMS » avait un tracé cassé (espace perdue).
  M-11  accueil en attente (« Actualisation… ») : fxApplyCur plantait sur des
        lignes sans montant, à chaque période pas encore calculée.
  M-19  thème Claude : un bout de commentaire parmi les sélecteurs faisait jeter
        toute la règle qui met les cartes en crème.
  M-21  menu : « Jailbreak 2 » décalé à droite et bleu comme un lien, « Le parc »
        bleu aussi ; accueil : « All » gris sur bleu dans les thèmes clairs.
  M-07  onboarding sur Drive : une lecture ratée (HTTP 500, 403…) était prise
        pour un dossier vide ; chaque étape recevait un second dossier.
  M-08  onglets Bios et CTA : chaque survol ou clic d'identité envoyait la page
        entière (1,5 Mo) au lieu de la section (~12 Ko).
  M-34  Bios, CTA, captions : un texte coché chez une model restait retenu, invisible,
        chez la suivante, et « Supprimer » l'emportait avec les siens. Douze textes
        supprimés d'un coup : onze revenaient.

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


# ══ Thèmes — la couleur et le fond qui GAGNENT, calculés ════════════════════
# CLAUDE.md : « calculer la spécificité, ne pas l'estimer ». Petit moteur de
# cascade : importance, puis spécificité, puis ordre dans la page, héritage et
# variables CSS. Il lit les sélecteurs que le site emploie (balise, .classe,
# #id, [attribut], :état, :not(), :where(), descendant, enfant direct) ; tout
# sélecteur qu'il ne sait pas lire et qui cite une classe de l'élément visé est
# REMONTÉ, jamais ignoré. Le 31/12/2026, ses résultats ont été comparés à ceux
# d'un vrai navigateur (getComputedStyle) sur tous les styles en ligne du code
# et dans les quatre thèmes proposés : voir la note mini-bugs.md.
_VIDES = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
          "param", "source", "track", "wbr"}
_JETON = re.compile(r"""\.([\w-]+)|\#([\w-]+)
    |\[\s*([\w-]+)\s*(?:([*^$~|]?=)\s*(?:"([^"]*)"|'([^']*)'|([^\]\s]+))\s*)?\]
    |(::?[\w-]+)(\()?|([a-zA-Z][\w-]*|\*)""", re.X)


def _couper(t, seps):
    """Coupe `t` sur un caractère de `seps`, hors guillemets, crochets et parenthèses."""
    out, prof, guil, depuis = [], 0, "", 0
    for i, ch in enumerate(t):
        if guil:
            guil = "" if ch == guil else guil
        elif ch in "\"'":
            guil = ch
        elif ch in seps and not prof:                         # d'abord : « ) » peut être le séparateur
            out.append(t[depuis:i])
            depuis = i + 1
        elif ch in "([":
            prof += 1
        elif ch in ")]":
            prof -= 1
    return out + [t[depuis:]]


def _compose(t):
    """Un sélecteur composé (sans espace), ou None s'il n'est pas lu ici."""
    c, i = {"balise": None, "classes": set(), "ids": set(), "attrs": [], "etats": [], "listes": []}, 0
    while i < len(t):
        m = _JETON.match(t, i)
        if not m:
            return None
        i = m.end()
        if m.group(1):
            c["classes"].add(m.group(1))
        elif m.group(2):
            c["ids"].add(m.group(2))
        elif m.group(3):
            c["attrs"].append((m.group(3), m.group(4), next((g for g in m.group(5, 6, 7) if g is not None), None)))
        elif m.group(8) and m.group(9):
            dedans = _couper(t[i:], ")")[0]                   # la parenthèse qui ferme celle-ci
            i += len(dedans) + 1
            if m.group(8) in (":not", ":where", ":is"):
                liste = [_compose(x.strip()) for x in _couper(dedans, ",")]
                if None in liste:
                    return None
                c["listes"].append((m.group(8), liste))
            else:
                c["etats"].append(f"{m.group(8)}({dedans})")
        elif m.group(8):
            c["etats"].append(m.group(8))
        else:
            c["balise"] = None if m.group(10) == "*" else m.group(10).lower()
    return c


def _poids(c):
    a, b, d = len(c["ids"]), len(c["classes"]) + len(c["attrs"]), int(bool(c["balise"]))
    for e in c["etats"]:
        a, b, d = (a, b, d + 1) if e.startswith("::") else (a, b + 1, d)
    for nom, liste in c["listes"]:
        if nom != ":where":                                  # :where() ne pèse rien
            x = max(_poids(y) for y in liste)
            a, b, d = a + x[0], b + x[1], d + x[2]
    return a, b, d


def _va(c, e):
    if (c["balise"] and c["balise"] != e["balise"]) or not c["classes"] <= e["classes"] \
            or not c["ids"] <= {e.get("id")} or any(x not in e.get("etats", ()) for x in c["etats"]):
        return False                                          # ::before, :focus… : non
    for nom, op, val in c["attrs"]:
        v = e.get("attrs", {}).get(nom)
        if v is None or (op and not {"=": v == val, "*=": val in v, "^=": v.startswith(val),
                                     "$=": v.endswith(val), "~=": val in v.split(),
                                     "|=": (v + "-").startswith(val + "-")}[op]):
            return False
    return all(any(_va(x, e) for x in liste) != (nom == ":not") for nom, liste in c["listes"])


def _declarations(corps):
    d = {}
    for morceau in _couper(corps, ";"):
        nom, deux, valeur = morceau.partition(":")
        if deux and nom.strip():
            nom = nom.strip() if nom.strip().startswith("--") else nom.strip().lower()
            important = bool(re.search(r"!\s*important\s*$", valeur, re.I))
            valeur = re.sub(r"!\s*important\s*$", "", valeur, flags=re.I).strip()
            nom = "fond" if nom in ("background", "background-color") else nom
            if nom not in d or important or not d[nom][1]:
                d[nom] = (valeur, important)
    return d


def regles_css(page):
    """([(ordre, sélecteur, maillons lus ou None, déclarations)], [texte des blocs @media…])."""
    css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", page, re.S))
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    regles, conditionnels, i, n = [], [], 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            break
        prelude, prof, k = css[i:j].strip(), 1, j + 1
        while k < n and prof:
            prof += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        corps, i = css[j + 1:k - 1], k
        if prelude.startswith("@"):
            if not prelude.startswith(("@keyframes", "@-webkit-keyframes", "@font-face")):
                conditionnels.append(corps)
            continue
        d = _declarations(corps)
        if not any(x in ("color", "fond") or x.startswith("--") for x in d):
            continue
        nu = re.sub(r"\"[^\"]*\"|'[^']*'", "", prelude)       # hors guillemets : [style*="rgba("] est valide
        if "*/" in nu or nu.count("(") != nu.count(")"):
            continue                  # un seul sélecteur cassé : le navigateur jette toute la règle (M-19)
        for sel in _couper(prelude, ","):
            sel = " ".join(sel.split())
            if sel:
                parts = [x for x in _couper(re.sub(r"\s*([>+~])\s*(?![^\[]*\])", r" \1 ", sel), " ") if x]
                maillons, lien = [], " "
                for x in parts:
                    if x in (">", "+", "~"):
                        lien = x
                        continue
                    maillons.append((lien, _compose(x)))
                    lien = " "
                lisible = all(c is not None and li in " >" for li, c in maillons)
                regles.append((len(regles), sel, maillons if lisible else None, d))
    return regles, conditionnels


def _accorde(maillons, chaine):
    def aller(k, j):
        if not _va(maillons[k][1], chaine[j]):
            return False
        if k == 0:
            return True
        if maillons[k][0] == ">":
            return j > 0 and aller(k - 1, j - 1)
        return any(aller(k - 1, x) for x in range(j - 1, -1, -1))
    return aller(len(maillons) - 1, len(chaine) - 1)


def gagnante(regles, chaine, propriete):
    """(valeur, sélecteur gagnant, sélecteurs non lus qui citent une classe de l'élément)."""
    cible, candidats, non_lus = chaine[-1], [], []
    for ordre, sel, maillons, d in regles:
        if propriete not in d:
            continue
        if maillons is None:
            if any(re.search(r"\." + re.escape(c) + r"(?![\w-])", sel) for c in cible["classes"]):
                non_lus.append(sel)
        elif _accorde(maillons, chaine):
            poids = tuple(map(sum, zip(*(_poids(c) for _, c in maillons))))
            candidats.append(((d[propriete][1], poids, ordre), d[propriete][0], sel))
    en_ligne = _declarations(cible.get("attrs", {}).get("style", ""))
    if propriete in en_ligne:
        candidats.append(((en_ligne[propriete][1], (9, 9, 9), 10 ** 9), en_ligne[propriete][0], "(style en ligne)"))
    if not candidats:
        return None, None, non_lus
    _, valeur, sel = max(candidats, key=lambda c: c[0])
    return valeur, sel, non_lus


def valeur_de(regles, chaine, propriete, herite):
    """La valeur gagnante, héritée du parent s'il le faut, variables CSS résolues."""
    for k in range(len(chaine), 0, -1):
        v = gagnante(regles, chaine[:k], propriete)[0]
        if v is not None and v.lower() not in ("inherit", "unset"):
            m = re.fullmatch(r"var\(\s*(--[\w-]+)\s*(?:,\s*(.+))?\)", v)
            if m:
                return valeur_de(regles, chaine[:k], m.group(1), True) or (m.group(2) or "").strip() or None
            return v
        if v is None and not herite:
            return None
    return None


_NOMMEES = {"white": (255, 255, 255, 1), "black": (0, 0, 0, 1), "transparent": (0, 0, 0, 0), "none": (0, 0, 0, 0),
            "initial": (0, 0, 0, 0), "red": (255, 0, 0, 1)}


def teintes(v):
    """[(r, g, b, a)] : une teinte, ou les étapes d'un dégradé. [] si illisible ici."""
    out = []
    for m in re.finditer(r"#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b|rgba?\(([^()]*)\)|\b(%s)\b"
                         % "|".join(_NOMMEES), v or ""):
        if m.group(1):
            h = m.group(1) if len(m.group(1)) > 4 else "".join(x * 2 for x in m.group(1))
            out.append((*(int(h[k:k + 2], 16) for k in (0, 2, 4)), int(h[6:8], 16) / 255 if len(h) == 8 else 1))
        elif m.group(2):
            x = [float(y) for y in re.split(r"[\s,/]+", m.group(2).strip()) if re.fullmatch(r"-?[\d.]+", y)]
            if len(x) < 3:                                    # rgba(var(--…),.1) ou style à trous
                continue
            out.append((*x[:3], x[3] if len(x) > 3 else 1))
        else:
            out.append(_NOMMEES[m.group(3)])
        if "gradient" not in v:
            break
    return out


def poser(dessus, dessous):
    a = dessus[3]
    return (*(dessus[k] * a + dessous[k] * (1 - a) for k in range(3)), 1)


def contraste(c1, c2):
    def lum(c):
        c = teintes(c)[0] if isinstance(c, str) else c
        v = [x / 255 for x in c[:3]]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    a, b = sorted((lum(c1), lum(c2)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def rendu(regles, chaine, base):
    """(contraste moyen texte / fond, texte, fonds) de l'élément posé sur `base`, ou None."""
    texte = teintes(valeur_de(regles, chaine, "color", True))
    fonds = teintes(valeur_de(regles, chaine, "fond", False)) or [(0, 0, 0, 0)]
    if not texte:
        return None
    fonds = [poser(f, base) for f in fonds]
    k = [contraste(poser(texte[0], f), f) for f in fonds]
    return sum(k) / len(k), texte[0], fonds


def chaine_de(page, identifiant):
    """Les ancêtres réels (balise, classes, id) de l'élément #identifiant, du <body> à lui."""
    from html.parser import HTMLParser
    trouve = []

    class Lecteur(HTMLParser):
        pile = []

        def handle_starttag(self, tag, attrs):
            if trouve:
                return
            d = dict(attrs)
            el = {"balise": tag, "classes": set((d.get("class") or "").split()), "id": d.get("id"),
                  "attrs": {k: v or "" for k, v in attrs}}
            if tag not in _VIDES:
                self.pile.append(el)
            if d.get("id") == identifiant:
                trouve.extend(self.pile if tag not in _VIDES else self.pile + [el])

        def handle_endtag(self, tag):
            if trouve:
                return
            for k in range(len(self.pile) - 1, -1, -1):
                if self.pile[k]["balise"] == tag:
                    del self.pile[k:]
                    break

    Lecteur(convert_charrefs=True).feed(page)
    depuis = next((k for k, e in enumerate(trouve) if e["balise"] == "body"), 0)
    return [dict(e, classes=set(e["classes"])) for e in trouve[depuis:]]


# Les quatre thèmes clairs du site (classes posées sur <body> par setTheme) et
# le fond de page mesuré dans un navigateur pour chacun.
THEMES_CLAIRS = {"clair": ({"light"}, "#f9fafb"), "Apple": ({"light", "apple"}, "#f2f2f7"),
                 "Claude": ({"light", "claude"}, "#f4f2ea"),
                 "Infloww clair": ({"light", "inflowwlight"}, "#f5f5f5")}
_PAGE = []


def page_proprietaire():
    """Le tableau de bord rendu pour le propriétaire, une fois pour la suite."""
    if not _PAGE:
        # Le relevé de l'accueil se calcule dans un fil de fond et y demande
        # le taux EUR/USD au réseau (api.frankfurter.dev). Doublé pour le reste
        # de la suite : ce fil peut tourner après la réponse, et une suite qui
        # interdit le réseau ne doit pas le voir essayer.
        import mypuls
        mypuls.get_eur_usd_rate = lambda *a, **k: {"rate": 1.14, "date": "", "cached_age_h": 0.0,
                                                   "source": "banc d'essai"}
        with journal():
            _PAGE.append(client_admin().get("/?tab=home").get_data(as_text=True))
    return _PAGE[0]


# ══ M-05, M-06 : thème clair, l'alerte du relevé et la croix des toasts ════
def bloc_m05():
    page = page_proprietaire()
    regles, conditionnels = regles_css(page)
    check("thème clair : la page rendue est bien le tableau de bord, avec son CSS",
          len(page) > 100_000 and len(regles) > 500, (len(page), len(regles)))
    chaine = chaine_de(page, "ig-releve-info")
    check("relevé Instagram : l'élément est sur la page, dans son vrai contexte",
          len(chaine) >= 2 and chaine[0]["balise"] == "body" and chaine[-1]["balise"] == "span",
          [(e["balise"], sorted(e["classes"])) for e in chaine][-4:])
    if len(chaine) < 2:
        return

    def couleur(classes_body, retard):
        c = [dict(e) for e in chaine]
        c[0] = dict(c[0], classes=set(classes_body))
        c[-1] = dict(c[-1], classes={"ig-releve-info"} | ({"retard"} if retard else set()))
        return gagnante(regles, c, "color")

    sombre, _, non_lus = couleur({"infloww"}, True)
    check("relevé Instagram : aucune règle illisible pour ce contrôle ne vise l'élément",
          not non_lus and not any("ig-releve-info" in c for c in conditionnels), non_lus[:3])
    check("relevé Instagram : en thème sombre l'alerte reste ambre", sombre == "#fbbf24", sombre)
    for nom, (classes, fond) in THEMES_CLAIRS.items():
        alerte, sel, _ = couleur(classes, True)
        normal, _, _ = couleur(classes, False)
        check("relevé Instagram, thème %s : l'alerte est lisible (avant : ambre #fbbf24, contraste 1,6)" % nom,
              bool(alerte) and alerte.startswith("#") and contraste(alerte, fond) >= 4,
              "%s par « %s », contraste %.2f sur %s" % (alerte, sel, contraste(alerte, fond) if alerte and alerte.startswith("#") else 0, fond))
        check("relevé Instagram, thème %s : … et se distingue encore du texte normal" % nom,
              bool(alerte) and alerte != normal and bool(normal) and contraste(normal, fond) >= 4,
              (alerte, normal))


def bloc_m06():
    page = page_proprietaire()
    regles, conditionnels = regles_css(page)

    def couleur(classes_body, survol):
        chaine = [{"balise": "body", "classes": set(classes_body), "id": None},
                  {"balise": "div", "classes": {"toast-container"}, "id": "toast-container"},
                  {"balise": "div", "classes": {"toast", "success"}, "id": None},
                  {"balise": "button", "classes": {"toast-close"}, "id": None,
                   "etats": {":hover"} if survol else set()}]
        return gagnante(regles, chaine, "color")

    sombre, _, non_lus = couleur({"infloww"}, True)
    check("toast : aucune règle illisible pour ce contrôle ne vise la croix",
          not non_lus and not any(re.search(r"toast-close[^{}]*\{[^}]*(?<!-)color", c) for c in conditionnels),
          non_lus[:3])
    check("toast : en thème sombre la croix survolée reste blanche", sombre == "#fff", sombre)
    for nom, (classes, _fond) in THEMES_CLAIRS.items():
        survol, sel, _ = couleur(classes, True)
        # le toast clair est presque blanc (rgba(250,250,252,.8)) : on mesure sur du blanc
        check("toast, thème %s : la croix survolée se voit (avant : blanche sur toast clair)" % nom,
              bool(survol) and survol.startswith("#") and contraste(survol, "#ffffff") >= 4.5,
              "%s par « %s »" % (survol, sel))


# ══ M-09 : listes déroulantes de la Bibliothèque ═══════════════════════════
@contextlib.contextmanager
def bibliotheque_d_essai():
    """Deux identités et leurs textes, dans des dossiers temporaires."""
    import text_pool as tp
    import web_upload as w
    garde = (w.IDENTITIES_DIR, w.PROFILE_PICS_DIR, tp.POOL_FILE)
    racine = pathlib.Path(tempfile.mkdtemp(prefix="biblio_", dir=TMP))
    w.IDENTITIES_DIR, w.PROFILE_PICS_DIR = racine / "identities", racine / "profile_pics"
    tp.POOL_FILE = racine / "text_pool.json"
    for nom in ("tst_essai_a", "tst_essai_b"):
        (w.IDENTITIES_DIR / nom).mkdir(parents=True)
    w.PROFILE_PICS_DIR.mkdir()
    (w.PROFILE_PICS_DIR / "reste.jpg").write_bytes(b"\xff\xd8essai")
    w._oublier_identites()
    try:
        for cat in ("bios", "ctas"):
            for nom in ("tst_essai_a", "tst_essai_b"):
                tp.add_entry(cat, f"{cat} pour {nom}", identity=nom)
        yield
    finally:
        w.IDENTITIES_DIR, w.PROFILE_PICS_DIR, tp.POOL_FILE = garde
        w._oublier_identites()


def fragment(client, tab, **args):
    """Ce que demande la page au survol / au clic d'une identité (vaultGoTo)."""
    q = "".join(f"&{k}={v}" for k, v in args.items())
    r = client.get(f"/?tab={tab}{q}&frag=1", headers={"X-Tab-Ajax": "1"})
    return r.status_code, r.get_data(as_text=True)


def bloc_m09():
    page = page_proprietaire()
    m = re.search(r"(?m)^input,select,textarea\{([^}]*)\}", page)
    marge = int(re.search(r"padding:\s*(\d+)px", m.group(1)).group(1)) if m else -1
    check("la règle générale des champs est lue dans la page servie (marge intérieure)", marge > 0, marge)

    def place(style):
        """Hauteur laissée au texte : celle imposée, moins les marges et la bordure."""
        h = re.search(r"(?<![-\w])height:\s*(\d+)px", style)
        if not h:
            return None                                       # hauteur libre : jamais écrasée
        p_ = re.search(r"(?<![-\w])padding:\s*(\d+)(?:px)?", style)
        return int(h.group(1)) - 2 * (int(p_.group(1)) if p_ else marge) - 2

    c = client_admin()
    with bibliotheque_d_essai(), journal():
        ecrans = {"bios": fragment(c, "cloudbios")[1], "photos de profil": fragment(c, "cloudpps")[1]}
    for ecran, repere, quoi in (("bios", "id='txtAiCount'", "nombre de bios à générer"),
                                ("photos de profil", "name='identity'", "identité où déplacer l'ancien pool")):
        balises = [b for b in re.findall(r"<select\b[^>]*>", ecrans[ecran]) if repere in b]
        style = re.search(r"style='([^']*)'", balises[0]).group(1) if balises else ""
        police = float((re.search(r"font-size:\s*([\d.]+)px", style) or [0, 0])[1])
        reste = place(style)
        check(f"{ecran} : la liste « {quoi} » montre son choix (avant : vide à l'écran)",
              bool(balises) and reste is not None and reste >= police > 0,
              f"{len(balises)} liste(s), {reste} px pour un texte de {police} px")
    # et partout dans le code du site : une liste à hauteur imposée dit ses marges
    fautives = []
    for f in sorted(BOT.glob("*.py")) + sorted(BOT.glob("*.js")):
        if f.name.startswith("tests_"):
            continue
        t = f.read_text(encoding="utf-8", errors="ignore")
        for b in re.finditer(r"<select\b[^<>]*?style=\\?([\"'])(.*?)\\?\1", t, re.S):
            if re.search(r"(?<![-\w])height:\s*\d+px", b.group(2)) and "padding" not in b.group(2):
                fautives.append(f"{f.name}:{t[:b.start()].count(chr(10)) + 1}")
    check("code du site : aucune liste déroulante à hauteur imposée sans marge dite", not fautives, fautives)


# ══ M-10 : tracés SVG ══════════════════════════════════════════════════════
def defaut_de_trace(d):
    """None si l'attribut d="…" suit la grammaire SVG, sinon ce qui cloche.
    Un navigateur s'arrête au premier défaut : l'icône sort tronquée, sans rien
    dire d'autre qu'une ligne dans la console."""
    besoin = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "q": 4, "t": 2, "a": 7, "z": 0}
    nombre = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
    i, n, debut = 0, len(d), True
    while i < n:
        if d[i] in " ,\t\r\n":
            i += 1
            continue
        cmd = d[i].lower()
        if cmd not in besoin or (debut and cmd != "m"):
            return f"« {d[i]} » inattendu à {i}"
        debut, i, k = False, i + 1, 0
        while i < n:
            while i < n and d[i] in " ,\t\r\n":
                i += 1
            if i >= n or d[i].isalpha():
                break
            if cmd == "a" and k % 7 in (3, 4):                # drapeaux d'arc : 0 ou 1, souvent collés
                if d[i] not in "01":
                    return f"drapeau d'arc « {d[i]} » à {i}"
                i, k = i + 1, k + 1
                continue
            m = nombre.match(d, i)
            if not m:
                return f"nombre attendu à {i}"
            i, k = m.end(), k + 1
        if (k if besoin[cmd] == 0 else (k == 0 or k % besoin[cmd])):
            return f"commande {cmd} : {k} nombre(s)"
    return None


def bloc_m10():
    check("contrôle des tracés : il reconnaît un tracé juste et un tracé cassé",
          defaut_de_trace("M12 5v14M5 12h14") is None and defaut_de_trace("M4 5a2 2 0 01-2 2h3.5.5z") is None
          and defaut_de_trace("M1 1c1 1 2 2 3 3 4.50-3 1 1 2z") is not None)
    page = page_proprietaire()
    traces = [m.group(2) for m in re.finditer(r"<path\b[^<>]*?\bd=([\"'])(.*?)\1", page, re.S)]
    fixes = [d for d in traces if not re.search(r"[{}$\\+]", d)]     # sans ceux que le JS fabrique
    casses = [(defaut_de_trace(d), d[:60]) for d in fixes if defaut_de_trace(d)]
    check("icônes de la page : aucun tracé SVG cassé (avant : la bulle des « Générateurs SMS »)",
          len(fixes) > 150 and not casses, (len(fixes), casses[:3]))


# ══ M-11 : accueil en attente ══════════════════════════════════════════════
# Un DOM minuscule, juste ce que fxApplyCur appelle, monté sur le HTML que le
# serveur produit vraiment : la fonction testée est celle de la page servie.
_MINI_DOM = """
class El{constructor(n){this.attrs=n.a;this.style={};this.enfants=n.c.map(c=>typeof c==='string'?c:new El(c));
 this.dataset={};for(const k in n.a)if(k.startsWith('data-'))this.dataset[k.slice(5).replace(/-(.)/g,(_,x)=>x.toUpperCase())]=n.a[k];}
 _va(s){return [...s.matchAll(/\\.([\\w-]+)|#([\\w-]+)|\\[([\\w-]+)(?:="([^"]*)")?\\]/g)].every(m=>
  m[1]?(this.attrs.class||'').split(/\\s+/).includes(m[1]):m[2]?this.attrs.id===m[2]:m[4]===undefined?m[3] in this.attrs:this.attrs[m[3]]===m[4]);}
 querySelectorAll(s){const o=[],v=e=>{for(const c of e.enfants)if(typeof c!=='string'){if(c._va(s))o.push(c);v(c);}};v(this);return o;}
 querySelector(s){return this.querySelectorAll(s)[0]||null;}
 getElementById(i){return this.querySelector('#'+i);}
 get textContent(){return this.enfants.map(c=>typeof c==='string'?c:c.textContent).join('');}
 set textContent(v){this.enfants=[String(v)];}
 set innerHTML(v){this.enfants=[String(v)];}
 setAttribute(k,v){this.attrs[k]=v;}}
const [arbre,source,mode]=JSON.parse(require('fs').readFileSync(0,'utf8'));
const document=new El(arbre),localStorage={getItem:k=>k==='vabot_dash_mode'?mode:null};
let erreur=null;try{new Function('document','localStorage',source+';fxApplyCur();')(document,localStorage);}catch(e){erreur=String(e.message);}
console.log(JSON.stringify({erreur,parts:document.querySelectorAll('.hpb-percentage').map(e=>e.textContent),
 axe:document.querySelectorAll('.hsc-ylab').map(e=>e.textContent)}));
"""


def _arbre(html):
    """{t, a, c} imbriqués, à partir du HTML."""
    from html.parser import HTMLParser
    racine = {"t": "#racine", "a": {}, "c": []}
    pile = [racine]

    class Lecteur(HTMLParser):
        def handle_starttag(self, tag, attrs):
            n = {"t": tag, "a": {k: v or "" for k, v in attrs}, "c": []}
            pile[-1]["c"].append(n)
            if tag not in _VIDES:
                pile.append(n)

        def handle_endtag(self, tag):
            for k in range(len(pile) - 1, 0, -1):
                if pile[k]["t"] == tag:
                    del pile[k:]
                    break

        def handle_data(self, texte):
            pile[-1]["c"].append(texte)

    Lecteur(convert_charrefs=True).feed(html)
    return racine


def bloc_m11():
    import dashboard_layout as dl
    import dashboard_platforms as dp
    node = shutil.which("node")
    if not node:
        print("     (node absent : rien à exécuter, bloc sauté)")
        return
    page = page_proprietaire()
    debut = page.find("function fxApplyCur(){")
    source = page[debut:page.find("function fxToggleCur(", debut)]
    check("accueil : la fonction des montants est dans la page servie", debut > 0 and len(source) > 1500, len(source))

    def passer(html, mode=None):
        # un libellé d'axe APRÈS la répartition : il dit si la fonction va au bout
        html += "<text class='hsc-ylab' data-usd='1200'></text>"
        r = subprocess.run([node, "-e", _MINI_DOM], input=json.dumps([_arbre(html), source, mode]),
                           capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout) if r.stdout.strip() else {"erreur": r.stderr[:300], "parts": [], "axe": []}

    attente = passer(dl.render_pending("week", "all"))
    check("accueil en attente : aucune erreur (avant : « Cannot read properties of null (reading 'dataset') »)",
          attente["erreur"] is None, attente["erreur"])
    check("… les trois plateformes gardent leur « — », et la suite de la fonction s'exécute",
          attente["parts"] == ["—"] * 3 and attente["axe"] == ["$1,200"], attente)
    # et le vrai calcul n'a pas bougé
    bouton = "<button id='fx-cur-toggle' data-rate='1.14'></button>"
    segments = {"mym": 100, "of_fr": 50, "of_us": 50}
    net = passer(bouton + dp.render_breakdown(segments, .26, .20))
    brut = passer(bouton + dp.render_breakdown(segments, .26, .20), "gross")
    check("accueil calculé : la répartition sort juste, en net", net["erreur"] is None
          and net["parts"] == ["50,0 %", "25,0 %", "25,0 %"], net)
    check("… et en brut (100 / 0,74 = 135,14 contre deux fois 50 / 0,80 = 62,50)", brut["erreur"] is None
          and brut["parts"] == ["51,9 %", "24,0 %", "24,0 %"], brut)


# ══ M-19 : thème Claude, une règle entière jetée par le navigateur ═════════
def selecteurs_casses(page):
    """Les sélecteurs qu'aucun navigateur ne lit, dans le CSS servi (pas celui des chaînes JavaScript)."""
    css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", re.sub(r"<script\b.*?</script>", "", page, flags=re.S), re.S))
    casses = []
    for m in re.finditer(r"([^{}]+)\{", re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
        prelude = m.group(1).strip()
        if prelude.startswith("@") or re.fullmatch(r"(?:(?:from|to|[\d.]+%)\s*,?\s*)+", prelude):
            continue                                          # @media, étapes d'une animation
        for sel in _couper(prelude, ","):
            parts = [x for x in _couper(re.sub(r"\s*([>+~])\s*(?![^\[]*\])", r" \1 ", " ".join(sel.split())), " ")
                     if x and x not in (">", "+", "~")]
            if not parts or any(_compose(x) is None for x in parts):
                casses.append(" ".join(sel.split())[:120])
    return casses


def bloc_m19():
    page = page_proprietaire()
    casses = selecteurs_casses(page)
    check("CSS servi : tous les sélecteurs se lisent (avant : un seul cassé, et 181 éléments sans leur règle)",
          not casses, casses[:3])
    regles, _ = regles_css(page)

    def voir(propriete, classes="", style="", etats=(), theme=("light", "claude")):
        return valeur_de(regles, [
            {"balise": "body", "classes": set(theme), "id": None},
            {"balise": "div", "classes": set(classes.split()), "id": None, "etats": set(etats),
             "attrs": {"style": style, "class": classes}}], propriete, propriete == "color")

    cartes = ("jb-section", "kpi", "up-card", "vault-gallery", "mpl-stat-num", "home-card", "va-section")
    fonds = {c: voir("fond", c) for c in cartes}
    check("thème Claude : les cartes sont crème, comme demandé le 11/09 (avant : blanches)",
          set(fonds.values()) == {"#fffdf9"}, fonds)
    # Les états et les cadres des médias gardent leur fond : la règle, réparée
    # sans précaution, aurait mis du crème sous leur texte blanc.
    for nom, classes, etats in (("pastille choisie", "vlm-pill active", ()), ("bouton survolé", "vim-open-btn", (":hover",))):
        fond, texte = voir("fond", classes, etats=etats), voir("color", classes, etats=etats)
        check("… %s : garde sa couleur et son texte lisible" % nom,
              fond != "#fffdf9" and bool(teintes(fond)) and contraste(texte, fond) > 3, (fond, texte))
    check("… carte choisie : garde son fond", voir("fond", "vt-card on") not in ("#fffdf9", voir("fond", "vt-card")),
          voir("fond", "vt-card on"))
    check("… cadre d'une vidéo : reste noir", voir("fond", style="background:#000;border-radius:8px") == "#000",
          voir("fond", style="background:#000;border-radius:8px"))
    check("… barre latérale : garde son dégradé", "gradient" in (voir("fond", "sidebar") or ""), voir("fond", "sidebar"))
    autres = {t[-1]: voir("fond", "kpi", theme=t) for t in (("light",), ("light", "apple"), ("light", "inflowwlight"))}
    check("… les autres thèmes clairs ne bougent pas", "#fffdf9" not in autres.values(), autres)


# ══ M-21 : entrées du menu qui sont des liens, et « All » de l'accueil ══════
# Les quatre thèmes proposés dans les réglages, et la carte sur laquelle un
# bouton est posé dans chacun (mesurée dans un navigateur).
THEMES = {"Infloww (par défaut)": ({"infloww"}, (31, 31, 31, 1)),
          "Infloww clair": ({"light", "inflowwlight"}, (255, 255, 255, 1)),
          "Apple": ({"light", "apple"}, (255, 255, 255, 1)),
          "Claude": ({"light", "claude"}, (255, 255, 255, 1))}


def bloc_m21():
    import dashboard_platforms
    page = page_proprietaire()
    regles, _ = regles_css(page + dashboard_platforms.render_selector("all", "today"))
    modele = "tab-svideo"                                     # une entrée seule, écrite en <button>
    for ident, nom in (("tab-jb2", "Jailbreak 2"), ("lien-parc", "Le parc")):
        ecarts = {}
        for theme, (classes_body, carte) in THEMES.items():
            vu = []
            for i in (ident, modele):
                chaine = chaine_de(page, i)
                chaine[0] = {"balise": "body", "classes": set(classes_body), "id": None}
                r = rendu(regles, chaine, carte)
                vu.append((r[1][:3], valeur_de(regles, chaine, "justify-content", False),
                           valeur_de(regles, chaine, "font-size", False)))
            if vu[0] != vu[1]:
                ecarts[theme] = vu
        check(f"menu : « {nom} » a la couleur, la taille et la place des autres entrées", not ecarts, ecarts)
    for theme, (classes_body, carte) in THEMES.items():
        r = rendu(regles, [{"balise": "body", "classes": set(classes_body), "id": None},
                           {"balise": "div", "classes": {"home-overview"}, "id": None},
                           {"balise": "a", "classes": {"home-platform-btn"}, "id": None, "attrs": {"aria-pressed": "true"}}], carte)
        check(f"accueil, thème {theme} : « All » choisi se lit", bool(r) and r[0] > 3, r)


# ══ M-07 : onboarding sur Drive — « pas lu » n'est pas « vide » ═════════════
def bloc_m07():
    import tempfile
    import gdrive_sync as g
    import onboarding as ob
    import onboarding_discord as od2
    import onboarding_drive as odr

    garde = (g._session, ob.list_steps, ob.get_step, ob.add_media_link, od2.publier,
             odr.ETAT_FICHIER, odr.actif, odr.racine)

    def essai(dossiers, pannes):
        """Un tour de ramassage sur un faux Drive. `pannes` : dossier -> code HTTP."""
        vus = {"dossiers": [], "docs": [], "ajouts": [], "lectures": []}
        etapes = [{"id": "s0", "title": "Bienvenue", "media": []},
                  {"id": "s1", "title": "JOUR 0", "media": []}]

        class Rep:
            def __init__(self, code, charge):
                self.status_code, self._charge, self.content = code, charge, b""

            def json(self):
                return self._charge

        class Faux:
            def get(self, url, params=None, timeout=None, **kw):
                m = re.search(r"'([^']+)' in parents", (params or {}).get("q", ""))
                if not m:                       # lecture d'un doc : pas le sujet ici
                    return Rep(200, {})
                vus["lectures"].append(m.group(1))
                if m.group(1) in pannes:
                    return Rep(pannes[m.group(1)], {"error": "panne"})
                return Rep(200, {"files": dossiers.get(m.group(1), [])})

            def post(self, url, params=None, json=None, timeout=None, **kw):
                (vus["dossiers"] if json is not None else vus["docs"]).append(
                    json.get("name") if json is not None else (params or {}).get("uploadType"))
                return Rep(200, {"id": "neuf"})

            def patch(self, *a, **k):
                return Rep(200, {})

        def ajouter(sid, url, nom=""):
            vus["ajouts"].append((sid, nom))
            next(e for e in etapes if e["id"] == sid)["media"].append({"url": url, "name": nom})
            return {"ok": True}

        odr.ETAT_FICHIER = pathlib.Path(tempfile.mkdtemp(prefix="m07_", dir=TMP)) / "etat.json"
        odr.actif, odr.racine = (lambda: True), (lambda: "RACINE")
        g._session = lambda: Faux()
        ob.list_steps = lambda: etapes
        ob.get_step = lambda sid: next((e for e in etapes if e["id"] == sid), None)
        ob.add_media_link = ajouter
        od2.publier = lambda force=False: {"crees": [], "corriges": []}
        with journal() as sortie:
            bilan = odr.scanner()
        return bilan, vus, sortie.getvalue()

    # Le Drive tel qu'il est vraiment : un dossier par étape, une vidéo dans le second.
    drive = {"RACINE": [{"id": "d0", "name": "00 - Bienvenue", "mimeType": "x.folder"},
                        {"id": "d1", "name": "01 - JOUR 0", "mimeType": "x.folder"}],
             "d0": [], "d1": [{"id": "v1", "name": "rotate.mp4", "mimeType": "video/mp4"}]}
    try:
        bilan, vus, _ = essai(drive, {})
        check("onboarding Drive : tout se lit, rien n'est créé en double et la vidéo rejoint son étape",
              vus["dossiers"] == [] and vus["ajouts"] == [("s1", "rotate.mp4")] and not bilan["rates"],
              (vus["dossiers"], vus["ajouts"], bilan["rates"]))

        bilan, vus, _ = essai(drive, {"RACINE": 500})
        check("racine illisible (HTTP 500) : AUCUN dossier n'est recréé (avant : un second par étape)",
              vus["dossiers"] == [], vus["dossiers"])
        check("… rien n'est rattaché à l'aveugle, et c'est DIT dans le bilan",
              vus["ajouts"] == [] and any("HTTP 500" in x for x in bilan["rates"]), bilan["rates"])

        bilan, vus, _ = essai(drive, {"d1": 403})
        check("dossier d'une étape illisible (HTTP 403) : pas de second Google Doc dans ce dossier",
              vus["docs"] == ["multipart"] and bilan["textes"] == ["Bienvenue : doc cree"],
              (vus["docs"], bilan["textes"]))
        check("… l'étape concernée est nommée dans le bilan, l'autre est traitée normalement",
              sum("JOUR 0" in x and "403" in x for x in bilan["rates"]) >= 1
              and not any("Bienvenue" in x for x in bilan["rates"]), bilan["rates"])

        bilan, vus, _ = essai({"RACINE": []}, {})
        check("Drive vraiment vide (réponse 200, aucun dossier) : là, les dossiers sont bien créés",
              vus["dossiers"] == ["00 - Bienvenue", "01 - JOUR 0"] and not bilan["rates"],
              (vus["dossiers"], bilan["rates"]))
    finally:
        (g._session, ob.list_steps, ob.get_step, ob.add_media_link, od2.publier,
         odr.ETAT_FICHIER, odr.actif, odr.racine) = garde


# ══ M-08 : galeries de la Bibliothèque ═══════════════════════════════
def bloc_m08():
    page = page_proprietaire()
    c = client_admin()
    with bibliotheque_d_essai(), journal():
        lus = {}
        for tab, cle in (("cloudbios", "cloud_bios_ident"), ("cloudctas", "cloud_ctas_ident")):
            lus[tab] = fragment(c, tab, **{cle: "tst_essai_b"})
        # toute la famille : une galerie dont la barre latérale appelle vaultGoTo
        # doit avoir SON fragment, sinon chaque survol recharge tout le site
        trop_gros, vues = [], 0
        for tab in sorted(set(re.findall(r"id=[\"']form-((?:cloud|provault|v2|perfect)[a-z0-9_]*)[\"']", page))):
            code, corps = fragment(c, tab)
            if len(corps) < 300_000:
                vues += 'vaultGoTo(event' in corps
                continue
            seul = c.get(f"/?lazy={tab}&tab={tab}", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
            if "vaultGoTo(event" in seul:
                trop_gros.append(f"{tab} : {len(corps)} octets")
    for tab, cat in (("cloudbios", "bios"), ("cloudctas", "ctas")):
        code, corps = lus[tab]
        check(f"onglet {tab} : changer d'identité ne renvoie que sa section (avant : la page entière, 1,5 Mo)",
              code == 200 and len(corps) < 60_000, f"HTTP {code}, {len(corps)} octets")
        check(f"onglet {tab} : … la bonne section, avec les textes de l'identité demandée et d'elle seule",
              f"id='form-{tab}'" in corps and f"{cat} pour tst_essai_b" in corps
              and f"{cat} pour tst_essai_a" not in corps and "</body>" not in corps, corps[:160])
    check("galeries : aucune autre ne recharge la page entière au survol d'une identité",
          not trop_gros and vues >= 15, (vues, trop_gros))
    # le nouveau fragment passe APRÈS le contrôle des droits, comme les autres
    import web_upload as w
    garde = w._role_allowed_tabs
    w._role_allowed_tabs = lambda role: {"saccount", "sprefs"}
    try:
        codes = [fragment(c, t)[0] for t in ("cloudbios", "cloudctas")]
    finally:
        w._role_allowed_tabs = garde
    check("onglets Bios et CTA : un rôle sans ce droit n'obtient pas le fragment (403)",
          codes == [403, 403], codes)


# ══ M-34 : la sélection ne suit pas quand on change de model ═══════════════
# Un petit navigateur : les VRAIES fonctions de la page servie, sur le HTML que
# le serveur rend, et chaque `fetch` va au vrai serveur (celui de l'essai).
_NAVIGATEUR = r"""
const rl=require('readline').createInterface({input:process.stdin}),attentes={};let num=0,depart=null;
const dire=o=>process.stdout.write(JSON.stringify(o)+'\n');
rl.on('line',l=>{const j=JSON.parse(l);if(j.id)attentes[j.id](j);else depart(j);});
class El{
 constructor(n,p){this.tagName=(n.t||'div').toUpperCase();this.attrs=Object.assign({},n.a);this.parentNode=p||null;this.checked=false;
  const d=/(?:^|;)\s*display:\s*([\w-]+)/.exec(this.attrs.style||'');this.style=d?{display:d[1]}:{};this.dataset={};
  this.enfants=(n.c||[]).map(c=>typeof c==='string'?c:new El(c,this));}
 get id(){return this.attrs.id||'';} get href(){return this.attrs.href;}
 get children(){return this.enfants.filter(e=>typeof e!=='string');}
 get attributes(){return Object.entries(this.attrs).map(([name,value])=>({name,value}));}
 getAttribute(k){return k in this.attrs?this.attrs[k]:null;} setAttribute(k,v){this.attrs[k]=String(v);}
 get classList(){const e=this,l=()=>(e.attrs.class||'').split(/\s+/).filter(Boolean);
  return {contains:c=>l().includes(c),toggle(c,on){const r=l().filter(x=>x!==c);if(on===undefined?!l().includes(c):on)r.push(c);e.attrs.class=r.join(' ');},
   add(c){this.toggle(c,true);},remove(c){this.toggle(c,false);}};}
 _un(s){return [...s.matchAll(/^([\w-]+)|\.([\w-]+)|#([\w-]+)|\[([\w-]+)(?:([\^*]?)="([^"]*)")?\]/g)].every(m=>{
  if(m[1])return this.tagName===m[1].toUpperCase();if(m[2])return this.classList.contains(m[2]);if(m[3])return this.id===m[3];
  const v=this.getAttribute(m[4]);if(v===null)return false;if(m[6]===undefined)return true;
  return m[5]==='^'?v.startsWith(m[6]):m[5]==='*'?v.includes(m[6]):v===m[6];});}
 _suite(m){if(!this._un(m[m.length-1]))return false;if(m.length===1)return true;
  for(let p=this.parentNode;p;p=p.parentNode)if(p._suite(m.slice(0,-1)))return true;return false;}
 matches(s){return s.split(',').some(x=>this._suite(x.trim().split(/\s+/)));}
 closest(s){for(let e=this;e;e=e.parentNode)if(e.matches(s))return e;return null;}
 querySelectorAll(s){const o=[],v=e=>e.children.forEach(c=>{if(c.matches(s))o.push(c);v(c);});v(this);return o;}
 querySelector(s){return this.querySelectorAll(s)[0]||null;} getElementById(i){return this.querySelector('#'+i);}
 get offsetParent(){for(let e=this;e;e=e.parentNode)if(e.style.display==='none')return null;return document;}
 get textContent(){return this.enfants.map(c=>typeof c==='string'?c:c.textContent).join('');} set textContent(v){this.enfants=[String(v)];}
 get innerHTML(){return this;} set innerHTML(v){this.enfants=v instanceof El?v.enfants:[String(v)];this.children.forEach(c=>{c.parentNode=this;});}
 appendChild(e){this.enfants.push(e);e.parentNode=this;return e;} remove(){const p=this.parentNode;if(p)p.enfants=p.enfants.filter(e=>e!==this);}
 replaceChild(n,o){this.enfants[this.enfants.indexOf(o)]=n;n.parentNode=this;} cloneNode(){return new El({t:this.tagName,a:this.attrs,c:[]});}
}
let document=null;
depart=async j=>{
 const arbres=new Map(),ecoutes={},questions=[],messages=[],erreurs=[];
 document=new El(j.arbre);document.body=document;document.createElement=t=>new El({t});
 document.addEventListener=(q,f)=>(ecoutes[q]=ecoutes[q]||[]).push(f);
 const w={document,console,setTimeout,encodeURIComponent,requestAnimationFrame:f=>f(),
  history:{pushState(){},replaceState(){}},location:{pathname:'/',search:''},addEventListener(){},
  localStorage:{getItem:()=>null,setItem(){}},confirm:q=>{questions.push(q);return true;},showToast:m=>messages.push(m),chargerOngletDiffere(){},
  FormData:class{constructor(){this.d={};}set(k,v){this.d[k]=String(v);}},DOMParser:class{parseFromString(h){return new El(arbres.get(h));}},
  fetch:(url,o)=>new Promise(ok=>{const id=++num;o=o||{};
   attentes[id]=r=>{delete attentes[id];arbres.set(r.texte,r.arbre);ok({ok:r.statut<400,status:r.statut,text:async()=>r.texte,json:async()=>JSON.parse(r.texte)});};
   dire({id,url,methode:o.method||'GET',corps:o.body?o.body.d:{},entetes:o.headers||{}});})};
 w.window=w;const vm=require('vm');vm.createContext(w);
 j.sources.forEach(s=>vm.runInContext(s,w));
 const repos=async()=>{let avant=-1;while(avant!==num||Object.keys(attentes).length){avant=num;await new Promise(r=>setTimeout(r,25));}};
 const evt=(q,t)=>(ecoutes[q]||[]).forEach(f=>f({target:t,preventDefault(){},stopPropagation(){}}));
 const nav={
  coche(attr,id){const c=document.querySelector('['+attr+'="'+id+'"]');c.checked=true;evt('change',c);},
  async model(tab,nom){const a=document.querySelector('#form-'+tab+' .vault-item[data-ident="'+nom+'"]');
   w.vaultGoTo({preventDefault(){}},a.getAttribute('href'));await repos();},
  async clic(sel){evt('click',document.querySelector(sel));await repos();},
  // sans attendre la réponse : ce qu'il fait pendant que la liste charge
  part(tab,nom){w.vaultGoTo({preventDefault(){}},document.querySelector('#form-'+tab+' .vault-item[data-ident="'+nom+'"]').getAttribute('href'));},
  declenche(sel){evt('click',document.querySelector(sel));},
  async repos(){await repos();},
  async appel(nom,...a){w[nom](...a);await repos();},
  code(s){vm.runInContext(s,w);},
  etat(){const b=i=>{const e=document.getElementById(i);return e&&e.style.display!=='none';},
   vis=document.querySelectorAll('.form-section').filter(s=>s.offsetParent)[0];
   return {textes:w.txtSelIds(),captions:Object.keys(w.capSelSet).filter(k=>w.capSelSet[k]),medias:[...w.selectedFiles],
    barres:['action-bar','txt-action-bar','cap-action-bar'].filter(b),compte:document.getElementById('txt-sel-count').textContent,
    entete:vis&&vis.querySelector('[data-vault-header-count]')?vis.querySelector('[data-vault-header-count]').textContent:null,
    cartes:vis?vis.querySelectorAll('.txt-card').map(c=>c.getAttribute('data-eid')):[],
    questions:questions.splice(0),messages:messages.splice(0)};}};
 const releves=[];
 for(const [quoi,...a] of j.scenario){try{if(quoi==='etat')releves.push(nav.etat());else await nav[quoi](...a);}catch(e){releves.push({erreur:quoi+' '+a+' : '+e.stack.slice(0,300)});}}
 dire({fin:releves});process.exit(0);
};
"""


def naviguer(client, page, html, scenario):
    """Joue `scenario` dans la page et rend un relevé par étape « etat »."""
    def morceau(debut, fin):
        i = page.find(debut)
        k = page.find(fin, i)
        return page[i:k] if 0 <= i < k else ""
    sources = ["var selectedFiles=new Set();" + morceau("function updateActionBar(){", "// ★ Étoile banger"),
               morceau("// ==================== Bios / CTA (", "function txtAddSubmit(){"),
               morceau("var capSelSet={};", "// Les ids des captions AFFICHEES"),
               morceau("function showTab(group,name,title,subtitle){", "// ===== Loading bar style jeu video"),
               morceau("window.__vaultPrefetchCache = window.__vaultPrefetchCache || {};", "window.addEventListener('popstate'")]
    if not all(sources):
        return [{"erreur": "un morceau de la page manque : %s" % [len(x) for x in sources]}]
    # Posé juste avant showTab, qui l'appelle, par la branche « lectures lourdes à
    # l'ouverture de l'onglet » (sortie 1) : absent ici, présent une fois réunies.
    sources.append(morceau("window.__ongletAttend = window.__ongletAttend || {};",
                           "function showTab(group,name,title,subtitle){"))
    p = subprocess.Popen([shutil.which("node"), "-e", _NAVIGATEUR], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True)
    try:
        def donner(o):
            p.stdin.write(json.dumps(o) + "\n")
            p.stdin.flush()
        donner({"arbre": _arbre(html), "sources": sources, "scenario": scenario})
        for ligne in p.stdout:
            d = json.loads(ligne)
            if "fin" in d:
                return d["fin"]
            r = client.open("/" + d["url"].lstrip("/"), method=d["methode"], data=d["corps"] or None, headers=d["entetes"])
            texte = r.get_data(as_text=True)
            donner({"id": d["id"], "statut": r.status_code, "texte": texte,
                    "arbre": _arbre(texte) if "<div" in texte[:200] else None})
        return [{"erreur": p.stderr.read()[-600:]}]
    finally:
        p.kill()
        p.communicate()


def bloc_m34():
    import text_pool as tp
    if not shutil.which("node"):
        print("     (node absent : rien à exécuter, bloc sauté)")
        return
    page, c = page_proprietaire(), client_admin()
    A, B = "tst_essai_a", "tst_essai_b"
    barres = ("<div id='action-bar' style='display:none'></div><span id='sel-count'></span>"
              "<div id='txt-action-bar' style='display:none'><span id='txt-sel-count'>0</span></div>"
              "<div id='cap-action-bar' style='display:none'><span id='cap-sel-count'>0</span></div>"
              "<h1 id='page-title'></h1><p id='page-subtitle'></p>")
    captions = ("<div class='form-section' id='form-cloudcaption' style='display:none'><div id='capCards'>"
                "<input class='sel-cb' data-capsel='c1'></div></div>")

    def monter(ouvert="cloudbios"):
        html = barres + captions
        for tab, cle in (("cloudbios", "cloud_bios_ident"), ("cloudctas", "cloud_ctas_ident")):
            corps = fragment(c, tab, **{cle: B})[1]
            montre = "display:block" if tab == ouvert else "display:none"
            html += re.sub(r"(id='form-%s' style=)'[^']*'" % tab, r"\1'%s'" % montre, corps, count=1)
        return html

    def ids(cat, nom):
        return [e["id"] for e in tp.list_entries(cat) if e.get("identity") == nom]

    with bibliotheque_d_essai(), journal():
        a1, b1 = ids("bios", A)[0], ids("bios", B)[0]
        avant, apres, fin = (naviguer(c, page, monter(), [
            ["coche", "data-txtsel", b1], ["etat"], ["model", "cloudbios", A], ["etat"],
            ["coche", "data-txtsel", a1], ["appel", "txtSelDelete"], ["etat"]]) + [{}] * 3)[:3]
        reste_a, reste_b = ids("bios", A), ids("bios", B)
    check("Bios : un texte coché chez une model est bien retenu (l'essai clique pour de vrai)",
          avant.get("textes") == [b1] and avant.get("barres") == ["txt-action-bar"] and avant.get("compte") == "1", avant)
    check("… passer à une autre model vide la sélection et cache la barre (avant : « 1 Sélectionné », rien de coché)",
          apres.get("textes") == [] and apres.get("barres") == [] and apres.get("cartes") == [a1], apres)
    check("… « Supprimer » chez elle n'emporte QUE son texte (avant : aussi celui de l'autre model, sans corbeille)",
          reste_a == [] and reste_b == [b1] and fin.get("questions") == ["Supprimer 1 texte ?"], (reste_a, reste_b, fin))

    with bibliotheque_d_essai(), journal():
        tp.add_entry("bios", "une seconde bio", identity=B)
        b1, b2 = ids("bios", B)
        avant, apres = (naviguer(c, page, monter(), [
            ["etat"], ["clic", '.txt-card[data-eid="%s"] [data-txtact="del"]' % b1], ["etat"]]) + [{}] * 2)[:2]
        reste_b = ids("bios", B)
    check("Bios : après une suppression, le compteur suit (avant : il gardait l'ancien nombre)",
          reste_b == [b2] and avant.get("entete") == "2 bios" and apres.get("entete") == "1 bio"
          and apres.get("cartes") == [b2], (avant.get("entete"), apres))

    # la page envoie une demande par texte coché, toutes en même temps
    with bibliotheque_d_essai(), journal():
        import threading
        lot = [tp.add_entry("bios", f"texte numero {i}", identity=B)["entry"]["id"] for i in range(12)]
        gardes = [i for i in ids("bios", B) if i not in lot]
        dits = []
        fils = [threading.Thread(target=lambda i=i: dits.append(tp.delete_entry("bios", i))) for i in lot]
        fils += [threading.Thread(target=lambda i=i: tp.add_entry("ctas", f"cta numero {i}", identity=B)) for i in range(12)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        bios, ctas = ids("bios", B), ids("ctas", B)
    check("douze textes supprimés d'un coup, pendant douze ajouts : aucun ne revient, aucun ne manque (avant : 11 revenaient)",
          dits == [True] * 12 and bios == gardes and len(ctas) == 13, (len(bios) - len(gardes), len(ctas)))

    with bibliotheque_d_essai(), journal():
        b1, x1 = ids("bios", B)[0], ids("ctas", B)[0]
        rel = (naviguer(c, page, monter(), [
            ["coche", "data-txtsel", b1], ["appel", "showTab", "perfect", "cloudctas", "", ""], ["etat"],
            ["appel", "txtSelAll"], ["etat"]]) + [{}] * 2)[:2]
        cap = (naviguer(c, page, monter("cloudcaption").replace("form-cloudcaption' style='display:none'", "form-cloudcaption'"), [
            ["code", "capSelSet.c1=true;selectedFiles.add('m1');capSelUpdateBar()"], ["etat"],
            ["appel", "showTab", "perfect", "cloudbios", "", ""], ["etat"]]) + [{}] * 2)[:2]
    check("changer d'onglet vide aussi les textes cochés (les médias l'étaient déjà)",
          rel[0].get("textes") == [] and rel[0].get("barres") == [], rel[0])
    check("« ☑ Tout » ne prend que l'onglet affiché (avant : les Bios cachées avec les CTA)",
          rel[1].get("textes") == [x1] and rel[1].get("compte") == "1", rel[1])
    check("… les captions cochées aussi (avant : la barre restait, et « Supprimer » les emportait sans qu'on les voie cochées)",
          cap[0].get("captions") == ["c1"] and cap[1].get("captions") == [] and cap[1].get("medias") == []
          and cap[1].get("barres") == [], cap)

    # coché pendant que la liste charge : les cartes d'avant sont encore cliquables
    with bibliotheque_d_essai(), journal():
        tp.add_entry("bios", "une seconde bio", identity=B)
        a1, (b1, b2) = ids("bios", A)[0], ids("bios", B)
        pendant = (naviguer(c, page, monter(), [
            ["part", "cloudbios", A], ["coche", "data-txtsel", b1], ["repos"], ["etat"]]) + [{}])[0]
        corbeille = (naviguer(c, page, monter(), [
            ["declenche", '.txt-card[data-eid="%s"] [data-txtact="del"]' % b1], ["coche", "data-txtsel", b2],
            ["repos"], ["etat"]]) + [{}])[0]
    check("un texte coché PENDANT que l'autre liste charge ne reste pas retenu (avant : « Supprimer » l'emportait)",
          pendant.get("textes") == [] and pendant.get("barres") == [] and pendant.get("cartes") == [a1], pendant)
    check("… ni celui coché pendant que la liste se refait après une corbeille",
          corbeille.get("textes") == [] and corbeille.get("barres") == [] and corbeille.get("cartes") == [b2], corbeille)

    with bibliotheque_d_essai(), journal():
        tp.add_entry("bios", "une seconde bio", identity=B)
        b1, b2 = ids("bios", B)
        garde = tp.delete_entry
        tp.delete_entry = lambda cat, eid: eid != b1 and garde(cat, eid)
        try:
            seul, lot = (naviguer(c, page, monter(), [
                ["clic", '.txt-card[data-eid="%s"] [data-txtact="del"]' % b1], ["etat"],
                ["appel", "txtSelAll"], ["appel", "txtSelDelete"], ["etat"]]) + [{}] * 2)[:2]
        finally:
            tp.delete_entry = garde
    check("une suppression refusée se dit, seule ou dans un lot (avant : un lot se taisait), et le texte reste à l'écran",
          len(seul.get("messages") or []) == 1 and b1 in seul.get("cartes", []) and lot.get("cartes") == [b1]
          and any("1 texte" in m for m in lot.get("messages") or []), (seul, lot))


bloc("M-02. Classeur des ventes : taux et commissions", bloc_m02)
bloc("M-03. Écritures JSON atomiques : suppressions et backup du reset", bloc_m03)
bloc("M-04. Text Pool : le bouton Copier", bloc_m04)
bloc("M-05. Thème clair : l'alerte du relevé Instagram", bloc_m05)
bloc("M-06. Thème clair : la croix des toasts", bloc_m06)
bloc("M-09. Listes déroulantes vides à l'écran", bloc_m09)
bloc("M-10. Icônes : tracés SVG bien formés", bloc_m10)
bloc("M-11. Accueil en attente : la répartition par plateforme", bloc_m11)
bloc("M-19. Thème Claude : la règle des cartes, jetée en entier par le navigateur", bloc_m19)
bloc("M-21. Menu et accueil : liens et choix lisibles", bloc_m21)
bloc("M-07. Onboarding sur Drive : une lecture ratée n'est pas un dossier vide", bloc_m07)
bloc("M-08. Bios et CTA : le fragment, pas la page entière", bloc_m08)
bloc("M-34. Bios, CTA et captions : la sélection ne suit pas quand on change de model", bloc_m34)

socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = _VRAIS_SOCKET
check("aucune connexion réseau tentée pendant la suite", not SORTIES, SORTIES[:3])
_ORIGINE = os.environ.get("MINI_BUGS_ORIGINE") or "?"
_HORS = [f for f in (getattr(m, "__file__", None) or "" for m in list(sys.modules.values()))
         if f.startswith(_ORIGINE + os.sep) and "site-packages" not in f]
check("tout le code joué vient de la copie, rien du dossier de lancement", not _HORS, _HORS[:3])
print("=" * 70)
print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
sys.exit(1 if KO else 0)
