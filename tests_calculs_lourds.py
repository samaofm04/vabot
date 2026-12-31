# -*- coding: utf-8 -*-
"""tests_calculs_lourds.py — Facture, Paie équipes et Revenus ne sont lus
qu'à l'ouverture de leur onglet.

Audit du 31/12/2026 (vitesse-mesures-02) : tous les onglets sont dans la même
page, et chaque ouverture du site lançait cinq lectures MyPuls (8 à 60 s
chacune) même sur l'accueil : 295 lectures de la Facture en 7 jours pour
7 ouvertures de son onglet.

Ce que ce fichier prouve, sans réseau et sans rien écrire dans data/ — les
VRAIS scripts tournent dans node, avec une page minuscule qui compte les
requêtes :
  1. accueil : aucune des cinq lectures ne part ;
  2. un onglet ouvert lance les siennes, une seule fois ;
  3. arrivée ou rafraîchissement sur l'onglet (?tab=) : elles partent seules ;
  4. changement de période : relues avec les nouvelles dates ; si on a quitté
     l'onglet entre-temps, seules les dernières dates sont lues au retour ;
  5. le Bilan crée lui-même le mois en cours : il comptait sur la lecture de
     la Facture lancée par n'importe quelle page du site.

Lancement : python tests_calculs_lourds.py
"""
from __future__ import annotations

import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

BOT = pathlib.Path(__file__).parent.resolve()
sys.path.insert(0, str(BOT))
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

FAILS = []
OK = 0


def check(name, cond, detail=""):
    global OK
    if cond:
        OK += 1
        print(f"  ok   {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL {name} : {str(detail)[:400]}")


def lire(nom):
    return (BOT / nom).read_text(encoding="utf-8")


def morceau(texte, debuts, fin):
    """Du premier des `debuts` trouvés jusqu'à `fin`."""
    for d in debuts:
        i = texte.find(d)
        if i >= 0:
            return texte[i:texte.index(fin, i)]
    raise SystemExit("repère introuvable : %r" % (debuts,))


# Une page réduite à ce que les scripts touchent : quatre sections, showTab.
PAGE = r"""
var journal = [];
function noeud(id, visible) {
  var attr = {};
  return {id: id, style: {display: visible ? 'block' : 'none'}, dataset: {}, children: [], childNodes: [],
    classList: {add: function () {}, remove: function () {}, contains: function () { return true; }},
    getAttribute: function (k) { return attr[k] || null; }, setAttribute: function (k, v) { attr[k] = v; },
    addEventListener: function () {}, appendChild: function () {}, remove: function () {},
    querySelector: function () { return null; }, querySelectorAll: function () { return []; }, innerHTML: '', textContent: ''};
}
global.window = global;
global.location = {search: DEPART === 'home' ? '' : '?tab=' + DEPART, pathname: '/'};
var noeuds = {}, sections = ['home', 'facture', 'paieequipe', 'revenus'].map(function (n) {
  return noeuds['form-' + n] = noeud('form-' + n, n === DEPART);
});
['facture-root', 'pe-root', 'mp-tab-tx', 'page-title', 'page-subtitle'].forEach(function (n) { noeuds[n] = noeud(n, true); });
var barre = noeud('barre', true);
global.document = {readyState: 'complete', head: noeud('head', true), body: noeud('body', true),
  getElementById: function (i) { return noeuds[i] || null; }, createElement: function () { return noeud('', true); },
  querySelector: function (s) { return s === '.mypuls-tabs' ? barre : null; },
  querySelectorAll: function (s) { return s === '.form-section' ? sections : []; },
  addEventListener: function () {}, dispatchEvent: function () {}};
global.getComputedStyle = function (n) { return {display: n.style.display}; };
global.fetch = function (u) { journal.push(String(u)); return Promise.resolve({ok: true, status: 200, json: function () { return Promise.resolve({ok: false, error: 'essai'}); }}); };
global.requestAnimationFrame = function (f) { f(); };
function chargerOngletDiffere() {}
"""

SCENARIO = r"""
function pas() { return new Promise(function (r) { setTimeout(r, 20); }); }
function section(d) {       // ce que fait la section Revenus, a la page comme au changement de periode
  window.__mpComplementUrl = '/mypuls/chatters/complement.json?' + d;
  window.__mpPostsUrl = '/mypuls/chatters/posts.json?' + d;
  window.__mpManagersUrl = '/mypuls/managers.json?' + d;
  revenusUi(); (0, eval)(MANAGERS);
}
(async function () {
  var out = {};
  function releve(nom) { out[nom] = journal.slice().sort(); journal.length = 0; }
  section('p=1'); (0, eval)(FACTURE); (0, eval)(PAIE);
  await pas(); releve('chargement');
  if (DEPART !== 'home') { console.log(JSON.stringify(out)); return; }
  showTab('finances', 'facture'); await pas(); releve('facture');
  showTab('finances', 'paieequipe'); await pas(); releve('paieequipe');
  showTab('finances', 'facture'); await pas(); releve('facture_encore');
  section('p=2'); await pas(); releve('refaite_cachee');
  showTab('chatteurs', 'revenus'); await pas(); releve('revenus');
  section('p=3'); await pas(); releve('periode_visible');
  console.log(JSON.stringify(out));
})();
"""


def jouer(depart):
    web = lire("web_upload.py")
    onglets = morceau(web, ["window.__ongletAttend = ", "function showTab(group"], "// ===== Loading bar style jeu video")
    ui = lire("revenus_ui.js")
    fin = morceau(ui, ["  var adresseComplement = ", "  if (window.__mpComplementUrl) {"], "\n})();")
    js = ("var DEPART = %s, FACTURE = %s, PAIE = %s, MANAGERS = %s;\n" % tuple(
              json.dumps(x) for x in (depart, lire("facture_app.js"), lire("paie_equipe_app.js"), lire("revenus_managers.js")))
          + PAGE
          # comme un <script> de la page : ses fonctions deviennent celles de window
          + "global.chargerOngletDiffere = chargerOngletDiffere; (0, eval)(" + json.dumps(onglets) + ");"
          + "\nfunction revenusUi() { var complement, complementErreur, posts, postsPartiel, postsErreur, postsLus,"
            " discord = {}, entries = []; function refresh() {} function peindreSousLigne() {} function peindrePhoto() {}\n"
          + fin + "\n}\n" + SCENARIO)
    f = pathlib.Path(tempfile.mkdtemp(prefix="calculs_lourds_")) / "page.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise SystemExit("le banc node est tombé : " + r.stderr[-1500:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def revenus(p):
    return ["/mypuls/chatters/complement.json?p=%d" % p, "/mypuls/chatters/posts.json?p=%d" % p,
            "/mypuls/managers.json?p=%d" % p]


if not shutil.which("node"):
    check("node absent : rien n'a pu être vérifié", False)
else:
    print("1. La page d'accueil")
    a = jouer("home")
    check("aucune des cinq lectures ne part à l'ouverture de l'accueil", a["chargement"] == [],
          "%d parties : %s" % (len(a["chargement"]), a["chargement"]))
    print("2. L'ouverture d'un onglet")
    check("Facture : son état est lu, et rien d'autre", a["facture"] == ["/facture/state"], a["facture"])
    check("Paie équipes : son état est lu, et rien d'autre", a["paieequipe"] == ["/paieequipe/state"], a["paieequipe"])
    check("revenir sur la Facture ne relit rien (comme avant)", a["facture_encore"] == [], a["facture_encore"])
    print("3. Arrivée ou rafraîchissement directement sur l'onglet")
    for onglet, attendu in (("facture", ["/facture/state"]), ("paieequipe", ["/paieequipe/state"]), ("revenus", revenus(1))):
        v = jouer(onglet)["chargement"]
        check("?tab=%s : ses lectures partent seules" % onglet, v == attendu, v)
    print("4. Changement de période des Revenus")
    check("section refaite pendant qu'on est ailleurs : rien ne part", a["refaite_cachee"] == [], a["refaite_cachee"])
    check("au retour, seules les dernières dates sont lues, une fois chacune", a["revenus"] == revenus(2), a["revenus"])
    check("onglet ouvert : la nouvelle période est lue tout de suite", a["periode_visible"] == revenus(3), a["periode_visible"])

print("5. Le Bilan sans passer par la Facture")
import facture_web as F                                    # noqa: E402

_TMP = pathlib.Path(tempfile.mkdtemp(prefix="calculs_lourds_"))
F.FACTURE_FILE = _TMP / "facture.json"
F._MYPULS_CACHE_FILE = _TMP / "facture_mypuls_cache.json"
F._live_eur_usd_src = lambda: (1.1, "essai")
F._cur_month = lambda: "2027-01"
F._save({"settings": {"eur_usd": 1.1}, "months": {"2026-12": {"lines": [
    {"id": "a", "label": "Loyer", "type": "exp", "form": "fixed", "amount": 100, "currency": "USD", "freq": "monthly"}]}}})
b = F.compute_bilan()
check("le 1er du mois, le Bilan compte déjà les charges du mois nouveau",
      [(r["month"], r["exp"]) for r in b["rows"]] == [("2026-12", 100.0), ("2027-01", 100.0)], b["rows"])

print("=" * 70)
print(f"RESULTAT : {OK} OK / {len(FAILS)} ECHEC(S)")
for f in FAILS:
    print("  - " + f)
sys.exit(1 if FAILS else 0)
