# -*- coding: utf-8 -*-
"""tests_revenus_xss.py — rien de ce qui vient de l'exterieur ne devient du code
dans l'onglet Revenus ni dans les galeries.

Lancer :  python tests_revenus_xss.py

Audit du 31/12/2026, rejoue ici sur la page RENDUE :
  - une date de l'adresse (mp_start, mp_end, cloud_<dossier>_date) etait
    recopiee telle quelle : un lien piege agissait a la place de l'admin ;
  - l'adresse de paiement ecrite par le chatteur sortait du bouton Copier ;
  - le nom d'un fan, d'un chatteur ou d'une model etait pose sans protection.

La page est lue comme un navigateur la lit (html.parser) : on cherche une
balise ou un attribut on… venu de nos valeurs, pas un bout de texte.
AUCUN RESEAU, AUCUNE ECRITURE DANS data/ : MyPuls est bouchonne et tout se
passe dans un dossier temporaire.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser

ICI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
TMP = pathlib.Path(tempfile.mkdtemp(prefix="revenus_xss_"))
(TMP / "data").mkdir()
os.chdir(TMP)                       # AVANT les imports : tout part d'ici

import dashboard_cache              # noqa: E402
# Le cache du tableau de bord vise le data/ du depot, pas le dossier courant.
dashboard_cache._STORE = dashboard_cache.SnapshotStore(TMP / "data" / "dashboard_snapshots", "essai")

import mypuls                       # noqa: E402
import revenus_chatteurs as rc      # noqa: E402
import web_upload as w              # noqa: E402
import tests_revenus_chatteurs as jeu   # noqa: E402  (le bouchon de MyPuls)

OKS, FAILS = [], []


def check(nom, cond, detail=""):
    (OKS if cond else FAILS).append(nom)
    print(("OK   " if cond else "FAIL ") + nom + (("  [%s]" % (detail,)) if detail != "" and not cond else ""))


class Page(HTMLParser):
    """Les balises et leurs attributs, tels que le navigateur les verrait."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.balises, self.scripts, self._dans = [], [], False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.balises.append((tag, dict(attrs)))
        if tag == "script":
            self._dans = "src" not in dict(attrs)
            if self._dans:
                self.scripts.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._dans = False

    def handle_data(self, data):
        if self._dans:
            self.scripts[-1] += data

    def actives(self):
        """Balises ou attributs qui portent la marque PIEGE la ou elle s'execute."""
        r = [(t, k, v) for t, a in self.balises for k, v in a.items()
             if k.startswith("on") and k not in ("onclick", "onchange") and "PIEGE" in (v or "")]
        r += [(t, "src", a.get("src")) for t, a in self.balises if t in ("img", "script") and a.get("src") == "x"]
        return r

    def script(self, nom):
        s = [x for x in self.scripts if ("window.%s =" % nom) in x or ("window.%s=" % nom) in x]
        return s[0] if s else ""


NODE = shutil.which("node")


def node_ok(corps):
    f = TMP / "essai.js"
    f.write_text(corps, encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True)
    return r.returncode == 0, r.stderr[:300]


def lance_onclick(balise, attrs):
    """Joue un onclick dans node : rend ce que mpCopyAddr / mpToggleCreator /
    mpToggleEdit recoivent, et « PIEGE » si alert a ete appele."""
    data = {re.sub(r"-(\w)", lambda m: m.group(1).upper(), k[5:]): v for k, v in attrs.items() if k.startswith("data-")}
    f = TMP / "clic.js"
    f.write_text("let r=[];const alert=()=>r.push('PIEGE'),event={stopPropagation(){}};"
                 "const mpCopyAddr=a=>r.push(a),mpToggleCreator=mpCopyAddr,mpToggleEdit=mpCopyAddr;"
                 "try{(function(){%s}).call({dataset:%s})}catch(e){r.push('ERREUR '+e)}"
                 "console.log(JSON.stringify(r))" % (attrs["onclick"], json.dumps(data)), encoding="utf-8")
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return ["ERREUR " + r.stderr[:200]]


ADR_PIEGE = "x\"onmouseover=alert('PIEGE')<!--"
FAN = "<img src=x onerror=alert('PIEGE')>"
CHAT_SCRIPT = "Bob</script><script>alert('PIEGE')</script>"
CHAT_ATTR = "l'o'onmouseover=alert('PIEGE') &quot;);alert('PIEGE')//"
MODEL = "Lo'la\" onmouseover=\"alert('PIEGE')<img src=x>&quot;"


def ventes_piegees():
    v = [dict(x) for x in jeu.VENTES["2026-11-01"]]
    for x in v:
        if x["creator"] == "Lola ღ":
            x["creator"] = MODEL
        if x["attributed_user"] == "mazid":
            x["attributed_user"] = CHAT_SCRIPT
        if x["attributed_user"] == "Ivan":
            x["attributed_user"] = CHAT_ATTR
    v[0]["fan"] = FAN
    return v


def _table_tx(html):
    return html.split("id='mp-tab-tx'", 1)[1].split("</table>", 1)[0]


def test_dates(c):
    print("\n--- le lien piege : dates de l'onglet Revenus ---")
    piege = "2026-09-01';alert('PIEGE');//"
    demandes = []
    vrai = rc.stats_equipe
    rc.stats_equipe = lambda a, b, **k: (demandes.append((a, b)), vrai("2026-11-01", "2026-11-15", **k))[1]
    try:
        for nom, a, b in (("mp_start", piege, "2026-12-31"),
                          ("mp_end", "2026-09-01", "2026-12-31'><img src=x onerror=alert('PIEGE')>"),
                          ("mp_start qui ferme le script", "2026-09-01</script><script>alert('PIEGE')</script>", "2026-12-31")):
            r = c.get("/", query_string={"lazy": "revenus", "mp_start": a, "mp_end": b})
            html = r.get_data(as_text=True)
            check(nom + " piege : la page s'affiche, sans la valeur du lien",
                  r.status_code == 200 and "mypuls-section" in html and "PIEGE" not in html,
                  html[max(0, html.find("PIEGE") - 80):html.find("PIEGE") + 20])
            check(nom + " piege : periode par defaut (30 jours), sans erreur",
                  "Sync MyPuls — Erreur" not in html
                  and re.fullmatch(r"\d{4}-\d\d-\d\d", demandes[-1][0] or "") and demandes[-1][0] < demandes[-1][1]
                  and demandes[-1][0] not in ("2026-09-01",), demandes[-1])
        html = c.get("/", query_string={"tab": "revenus", "mp_start": piege, "mp_end": "2026-12-31"}).get_data(as_text=True)
        check("la page entiere non plus ne recopie pas la date piegee", "PIEGE" not in html)
        html = c.get("/", query_string={"lazy": "revenus", "mp_start": "", "mp_end": ""}).get_data(as_text=True)
        check("dates vides : periode par defaut", "window.__mpPeriodId = '_'" not in html and demandes[-1][0] != "", demandes[-1])

        html = c.get("/", query_string={"lazy": "revenus", "mp_start": "2026-11-01", "mp_end": "2026-11-15"}).get_data(as_text=True)
        check("dates normales : gardees telles quelles partout",
              demandes[-1] == ("2026-11-01", "2026-11-15")
              and "window.__mpPeriodId = '2026-11-01_2026-11-15'" in html
              and "complement.json?start=2026-11-01&end=2026-11-15" in html
              and "name='mp_start' value='2026-11-01'" in html and "name='mp_end' value='2026-11-15'" in html, demandes[-1])
        html = c.get("/", query_string={"lazy": "revenus", "mp_start": "1970-01-01", "mp_end": "2026-11-15"}).get_data(as_text=True)
        check("« Tout » (depuis 1970) passe toujours", demandes[-1] == ("1970-01-01", "2026-11-15"), demandes[-1])
        html = c.get("/", query_string={"lazy": "revenus"}).get_data(as_text=True)
        check("aucune date : 30 jours, comme avant", "mypuls-section" in html and demandes[-1][0] < demandes[-1][1])
    finally:
        rc.stats_equipe = vrai

    print("\n--- la periode retenue par le navigateur ---")
    page = c.get("/").get_data(as_text=True)
    tete = next((s for s in Page(page).scripts if "mpRevenusPeriod" in s and "__initial-tab-css" in s), "")
    f = TMP / "tete.js"

    def joue(recherche, memoire):
        """Le script de tete, tel que rendu : [periode retenue, redirection]."""
        f.write_text("let L=%s, R=null;const window={location:{search:%s}},document={createElement(){return {}},"
                     "head:{appendChild(){}},documentElement:{setAttribute(){},classList:{add(){},remove(){},toggle(){}}},cookie:'',"
                     "getElementById(){return null},querySelector(){return null},addEventListener(){}},"
                     "location={search:window.location.search,replace(u){R=u}},"
                     "localStorage={getItem(k){return k==='mpRevenusPeriod'?L:null},setItem(k,v){if(k==='mpRevenusPeriod')L=v}};\n%s\n"
                     "console.log(JSON.stringify([L,R]))" % (json.dumps(memoire), json.dumps(recherche),
                                                             tete[tete.index("window.__TAB_ALIAS = "):]), encoding="utf-8")
        r = subprocess.run([NODE, str(f)], capture_output=True, text=True)
        return json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else r.stderr[-300:]
    r = joue("?tab=revenus&mp_start=2026-09-01%27%3Balert(1)&mp_end=2026-12-31", "")
    check("une date piegee n'est pas retenue", r == ["", None], r)
    r = joue("?tab=revenus", "2026-09-01';alert(1)|2026-12-31")
    check("une date piegee deja retenue n'est pas rejouee", isinstance(r, list) and r[1] is None, r)
    r = joue("?tab=revenus&mp_start=2026-11-01&mp_end=2026-11-15", "")
    check("une vraie periode est retenue", r == ["2026-11-01|2026-11-15", None], r)
    r = joue("?tab=revenus", "2026-11-01|2026-11-15")
    check("... et remise au retour", isinstance(r, list) and r[1] == "?tab=revenus&mp_start=2026-11-01&mp_end=2026-11-15", r)


def test_galerie(app):
    print("\n--- le lien piege : date des galeries ---")
    d = w.IDENTITIES_DIR / "essai"
    for sous in ("videos", "stories"):
        (d / sous).mkdir(parents=True, exist_ok=True)
    (d / "stories" / "a.jpg").write_bytes(b"x")
    (d / "stories" / "b.jpg").write_bytes(b"x")
    os.utime(d / "stories" / "b.jpg", (1760000000, 1760000000))
    vrai = w._list_content_identities
    w._list_content_identities = lambda *a, **k: ["essai"]

    def rendu(**q):
        with app.test_request_context("/", query_string=q):
            return w._render_cloud_content_html("stories", {".jpg"})
    try:
        for champ in ("date", "type", "sort"):
            h = rendu(**{"cloud_stories_" + champ: "'><img src=x onerror=alert('PIEGE')>"})
            check("cloud_stories_%s piege : rien dans la page" % champ, "PIEGE" not in h.upper(),
                  h.upper().count("PIEGE"))
            check("... et la galerie montre ses fichiers", "a.jpg" in h and "b.jpg" in h)
        # Trouve a la relecture : une galerie VIDE gardait l'identite du lien.
        for sous in ("templates", "stories"):
            with app.test_request_context("/", query_string={"cloud_%s_ident" % sous: "'><img src=x onerror=alert('PIEGE')>"}):
                h = w._render_cloud_content_html(sous, {".jpg"})
            check("cloud_%s_ident piege : la premiere identite, rien du lien" % sous,
                  "PIEGE" not in h.upper() and "data-vault-header-name" in h and ">@essai<" in h.lower(), h.upper().count("PIEGE"))
        import datetime
        jour = datetime.date.fromtimestamp(1760000000).isoformat()
        h = rendu(cloud_stories_date=jour, cloud_stories_type="photo", cloud_stories_sort="asc")
        check("une vraie date filtre toujours", "b.jpg" in h and "a.jpg" not in h and "filtré au " + jour in h)
        check("... et les liens gardent date, type et tri",
              "cloud_stories_date=" + jour in h and "cloud_stories_type=photo" in h and "cloud_stories_sort=asc" in h)
    finally:
        w._list_content_identities = vrai


def test_noms(c):
    print("\n--- noms et adresse de paiement ---")
    sauve = jeu.VENTES["2026-11-01"]
    jeu.VENTES["2026-11-01"] = ventes_piegees()
    mypuls.set_crypto_address("Tsiry", "USDC", "Solana", ADR_PIEGE)
    mypuls.set_crypto_address("Baadooo", "USDC", "Solana", "7Yk3mPq9RtVbN2cXhG5sLwE8dFzA4jUv")
    w._render_mypuls_section_html.invalidate()
    try:
        html = c.get("/", query_string={"lazy": "revenus", "mp_start": "2026-11-01", "mp_end": "2026-11-15"}).get_data(as_text=True)
    finally:
        jeu.VENTES["2026-11-01"] = sauve
    p = Page(html)
    check("la page est rendue avec ses lignes", "mp-tab-tx" in html and len(p.balises) > 100)
    check("aucune balise, aucun attribut on… venu d'un nom ou d'une adresse", p.actives() == [], p.actives()[:4])
    check("aucun script ajoute par un nom", not [s for s in p.scripts if s.strip().startswith("alert(")])
    tx = _table_tx(html)
    check("tableau : le nom du fan s'ecrit en toutes lettres", "&lt;img src=x onerror=" in tx and "<img" not in tx)
    check("tableau : chatteur et model aussi", "Bob&lt;/script&gt;" in tx and "<script" not in tx)

    lignes = [a.get("data-chatter") for t, a in p.balises if t == "tr" and "mp-chatter-row" in (a.get("class") or "")]
    check("chaque ligne porte le vrai nom (paie et filtres le cherchent)",
          CHAT_SCRIPT in lignes and CHAT_ATTR in lignes and "Tsiry" in lignes, lignes)
    noms = [a.get("value") for t, a in p.balises if t == "input" and a.get("name") == "name"]
    check("les formulaires envoient le vrai nom", CHAT_SCRIPT in noms and CHAT_ATTR in noms)
    for bloc in ("__mpCryptoData", "__mpChattersBase", "__mpPerfCa"):
        s = p.script(bloc)
        try:
            v = json.loads(s.split("=", 1)[1].strip().rstrip(";"))
            v = [x["name"] for x in v] if isinstance(v, list) else list(v)
        except Exception as e:                                          # noqa: BLE001
            v = ["%s: %s" % (type(e).__name__, s[-80:])]
        check("%s : lisible, avec les vrais noms" % bloc, CHAT_SCRIPT in v and CHAT_ATTR in v, v)

    copies = [a for t, a in p.balises if t == "button" and "mpCopyAddr" in (a.get("onclick") or "")]
    recus = [lance_onclick("button", a) for a in copies]
    check("quatre boutons Copier (deux par adresse)", len(copies) == 4, len(copies))
    check("Copier rend l'adresse exacte, piegee ou non",
          recus.count([ADR_PIEGE]) == 2 and recus.count(["7Yk3mPq9RtVbN2cXhG5sLwE8dFzA4jUv"]) == 2, recus)
    champs = [a.get("value") for t, a in p.balises if t == "input" and a.get("name") == "crypto_address"]
    check("le champ a modifier porte l'adresse exacte", ADR_PIEGE in champs, champs)
    editer = [lance_onclick("button", a) for t, a in p.balises if t == "button" and "mpToggleEdit" in (a.get("onclick") or "")]
    check("le crayon ouvre la bonne fiche", [CHAT_ATTR] in editer and [CHAT_SCRIPT] in editer and ["Tsiry"] in editer, editer)
    legende = [lance_onclick(t, a) for t, a in p.balises if "mpToggleCreator" in (a.get("onclick") or "")]
    check("la legende du graphique filtre la bonne model", [MODEL] in legende and ["Lolatacrush"] in legende
          and not [x for x in legende if "PIEGE" in x or str(x[0]).startswith("ERREUR")], legende)
    mauvais = [e for ok, e in (node_ok(s) for s in p.scripts if s.strip()) if not ok]
    check("tout le JavaScript rendu passe node --check", not mauvais, mauvais[:2])


def test_paiement(app):
    print("\n--- le chatteur ecrit son adresse ---")
    fiches = mypuls._load_chatters()
    fiches.setdefault("tsiry", {}).update(original_name="Tsiry", discord="tsiry.r", crypto_address="", crypto_type="")
    mypuls._save_chatters(fiches)
    c = app.test_client()
    with c.session_transaction() as s:
        s["mr_fiches"], s["mr_discord"], s["mr_uid"] = {"tsiry": "tsiry.r"}, "tsiry.r", ""
    lit = lambda: mypuls.get_chatter_meta("Tsiry")["crypto_address"]        # noqa: E731

    def envoie(t, r, a):
        return c.post("/mes-revenus/paiement", data={"crypto_type": t, "crypto_network": r, "crypto_address": a})
    r = envoie("USDC", "Solana", ADR_PIEGE)
    check("adresse piegee : refusee, rien n'est ecrit", r.status_code == 400 and lit() == "", (r.status_code, lit()))
    for t, res, a, attendu in (("USDC", "Solana", " 7Yk3mPq9RtVbN2cXhG5sLwE8dFzA4jUv ", "7Yk3mPq9RtVbN2cXhG5sLwE8dFzA4jUv"),
                               ("ETH", "Ethereum", "ethereum:0x52908400098527886E0F7030069857D2E4169EE7@1", "0x52908400098527886E0F7030069857D2E4169EE7"),
                               ("MOMO", "MVola", "+261 34 12 345 67", "+261 34 12 345 67")):
        r = envoie(t, res, a)
        check("%s normale : enregistree" % t, r.status_code == 200 and lit() == attendu, (r.status_code, lit()))


def main():
    if not NODE:
        check("node est installe (les boutons sont joues pour de vrai)", False)
        return
    mypuls.DATA_DIR = TMP / "data"
    mypuls.CHATTERS_FILE = mypuls.DATA_DIR / "mypuls_chatters.json"
    w.IDENTITIES_DIR = TMP / "data" / "identities"
    w._discord_observable = lambda: False
    w._load_web_users = lambda: {"admin": {"role": "owner", "password": "x"}}
    app = w.create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.environ_base["HTTP_X_TAB_AJAX"] = "1"          # le fragment ?lazy=<onglet>
    with c.session_transaction() as s:
        s["auth"], s["username"], s["role"] = True, "admin", "owner"
    with jeu.Bouchon():
        test_dates(c)
        test_noms(c)
    test_galerie(app)
    test_paiement(app)


if __name__ == "__main__":
    try:
        main()
    finally:
        os.chdir(ICI)
        shutil.rmtree(TMP, ignore_errors=True)
    print("\n%d OK / %d ECHEC(S)" % (len(OKS), len(FAILS)))
    for f in FAILS:
        print("  - " + f)
    sys.stdout.flush()
    os._exit(1 if FAILS else 0)
