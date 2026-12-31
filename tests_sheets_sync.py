"""tests_sheets_sync.py — banc d'essai de la COURSE lecture/écriture de sheets_sync.

Lancer :  python tests_sheets_sync.py       (depuis le dossier bot/)

Ce banc reproduit le défaut B2 : le poller lit les classeurs Google HORS VERROU
(15 à 40 s observées), puis applique une photo déjà périmée. Une édition faite
sur le site pendant cette fenêtre était ré-écrasée par l'ancienne valeur, et un
compte créé pendant la fenêtre était purement supprimé.

100 % EN MÉMOIRE : aucun accès à data/, aucun accès réseau. Le module
`jailbreak` est remplacé par un faux dans sys.modules AVANT tout import, donc
le vrai jailbreak.json n'est jamais ni lu ni écrit.
"""
import sys, pathlib, json, types, tempfile
from contextlib import contextmanager

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

FAILS, OKS = [], []


def check(label, cond, detail=""):
    (OKS if cond else FAILS).append(label)
    print(("OK   " if cond else "FAIL ") + label + (f"  [{detail}]" if detail and not cond else ""))


# ---------------------------------------------------------------- faux jailbreak
class FauxJB(types.ModuleType):
    """Juste ce que sheets_sync attend d'un module `jailbreak`."""

    def __init__(self, state):
        super().__init__("jailbreak")
        self.state = state
        self.saves = 0

    @contextmanager
    def transaction(self):
        yield

    def _load(self):
        return json.loads(json.dumps(self.state))

    def _save(self, d):
        self.saves += 1
        self.state = json.loads(json.dumps(d))

    tombs = {"vas": {}, "accounts": {}}

    def tombstones(self):
        return json.loads(json.dumps(self.tombs))

    def tomb_clear(self, *a, **k):
        pass


def etat_depart():
    return {"lola": {"vas": [{"name": "Andry", "discord_username": ""},
                             {"name": "Bo7", "discord_username": ""}],
                     "accounts": [
                         {"id": 1, "username": "u1", "va": "Andry", "password": "MDP1",
                          "email": "a@x.io", "two_fa": "2FA1", "notes": "n1"},
                         {"id": 2, "username": "u2", "va": "Andry", "password": "MDP2",
                          "email": "b@x.io", "two_fa": "2FA2", "notes": "n2"}]}}


COLS = ["username", "password", "email", "two_fa", "va", "notes"]


def ligne(a, **over):
    d = {"username": a["username"], "password": a.get("password", ""),
         "email": a.get("email", ""), "two_fa": a.get("two_fa", ""),
         "va": a.get("va", ""), "notes": a.get("notes", ""), "__cols__": COLS}
    d.update(over)
    return d


def onglet_identite(state, identity="lola", **par_user):
    """Photo du Sheet telle qu'elle serait AVANT l'édition concurrente."""
    rows = []
    for a in state[identity]["accounts"]:
        rows.append(ligne(a, **(par_user.get(a["username"]) or {})))
    return {identity: rows}


def comptes(jb, identity="lola"):
    return {a["username"]: a for a in jb.state[identity]["accounts"]}


# On injecte le faux module AVANT d'importer sheets_sync : `import jailbreak`
# à l'intérieur de pull_and_merge résout alors sur sys.modules.
_JB = FauxJB(etat_depart())
sys.modules["jailbreak"] = _JB
import sheets_sync as ss                              # noqa: E402

ss.is_paused = lambda: False
ss.is_configured = lambda: True
ss.gspread_available = lambda: True


def pull(sheet_photo, pendant_la_lecture=None, force_delete=False):
    """Rejoue un cycle du poller.

    `sheet_photo` : ce que la lecture réseau finira par rendre (état du Sheet).
    `pendant_la_lecture` : callback exécuté PENDANT la lecture, c.-à-d. après la
    photo de référence et avant l'application — c'est exactement la fenêtre de
    course décrite par l'audit.
    """
    def _lecture():
        if pendant_la_lecture:
            pendant_la_lecture()
        return sheet_photo
    ss.pull_all = _lecture
    return ss.pull_and_merge(force_delete)


def vu_par_le_sheet():
    """Un premier pull où le Sheet montre TOUS les comptes de l'état courant.

    POURQUOI : depuis 66eb6ef (10/09/2026) le Sheet ne peut plus supprimer un
    compte qu'il n'a jamais vu — c'est ce pull-là qui pose la marque `vu_sheet`
    et la sauvegarde. Sans lui, les bancs de suppression ci-dessous partaient de
    comptes « jamais vus » : la règle les protégeait, et ils ne testaient plus
    la suppression (ni le garde anti-effacement, jamais atteint). Même parade
    que dans tests_jailbreak (« le Sheet voit d abord les comptes ») ; on passe
    par un vrai pull plutôt que par une marque posée à la main, pour que la
    sauvegarde de la marque soit vérifiée au passage."""
    pull(onglet_identite(_JB.state))


print("=" * 70)
print("1) Comportement NORMAL (aucune écriture concurrente) — non-régression")
print("=" * 70)

_JB.state = etat_depart()
sheet = onglet_identite(_JB.state, u1={"password": "NOUVEAU_DU_SHEET"})
ch, summ = pull(sheet)
check("édition faite dans le Sheet appliquée", comptes(_JB)["u1"]["password"] == "NOUVEAU_DU_SHEET",
      comptes(_JB)["u1"]["password"])

_JB.state = etat_depart()
vu_par_le_sheet()            # une suppression a une histoire : u2 ÉTAIT dans le Sheet (66eb6ef)
sheet = {"lola": [ligne(_JB.state["lola"]["accounts"][0])]}      # u2 effacé du Sheet
ch, summ = pull(sheet)
check("suppression faite dans le Sheet appliquée", sorted(comptes(_JB)) == ["u1"], sorted(comptes(_JB)))

_JB.state = etat_depart()
sheet = onglet_identite(_JB.state)
sheet["lola"].append({"username": "u3", "password": "P3", "email": "", "two_fa": "",
                      "va": "Bo7", "notes": "", "__cols__": COLS})
ch, summ = pull(sheet)
check("ajout fait dans le Sheet appliqué", "u3" in comptes(_JB), sorted(comptes(_JB)))

# déplacement de ligne entre onglets VA (comportement FIX6 existant)
_JB.state = etat_depart()
sheet = {"lola": [ligne(a) for a in _JB.state["lola"]["accounts"]],
         "lola andry": [{"username": "u2", "__cols__": ["username"]}],
         "lola bo7": [{"username": "u1", "__cols__": ["username"]}]}
ch, summ = pull(sheet)
check("déplacement d'onglet VA : compte gardé", "u1" in comptes(_JB), sorted(comptes(_JB)))
check("déplacement d'onglet VA : VA réassigné", comptes(_JB).get("u1", {}).get("va") == "bo7",
      comptes(_JB).get("u1", {}).get("va"))
check("déplacement d'onglet VA : mot de passe intact",
      comptes(_JB).get("u1", {}).get("password") == "MDP1")


# doublons dans le Sheet -> un seul compte
_JB.state = etat_depart()
sheet = {"lola": [ligne(_JB.state["lola"]["accounts"][0]),
                  ligne(_JB.state["lola"]["accounts"][1]),
                  {"username": "dup", "password": "P", "email": "", "two_fa": "",
                   "va": "Bo7", "notes": "", "__cols__": COLS},
                  {"username": "DUP", "password": "P", "email": "", "two_fa": "",
                   "va": "Bo7", "notes": "", "__cols__": COLS}]}
ch, summ = pull(sheet)
check("doublons du Sheet -> 1 seul compte",
      sum(1 for u in comptes(_JB) if u.lower() == "dup") == 1, sorted(comptes(_JB)))

# anti-résurrection : compte supprimé sur le site AVANT le cycle (tombstone).
# La protection « photo » passe devant le test des tombstones : ce cas vérifie
# qu'elle ne l'a pas court-circuitée.
import time as _t                                     # noqa: E402
_JB.state = etat_depart()
_JB.tombs = {"vas": {}, "accounts": {"lola|fantome": _t.time()}}
sheet = onglet_identite(_JB.state)
sheet["lola"].append({"username": "fantome", "password": "P", "email": "", "two_fa": "",
                      "va": "Bo7", "notes": "", "__cols__": COLS})
ch, summ = pull(sheet)
check("anti-résurrection (tombstone) tient", "fantome" not in comptes(_JB), sorted(comptes(_JB)))
check("tombstone comptée et remontée", "bloqué" in summ, summ)
_JB.tombs = {"vas": {}, "accounts": {}}


print()
print("=" * 70)
print("2) COURSE : édition sur le site PENDANT la lecture des classeurs (B2)")
print("=" * 70)


def _edit_site(champ, valeur, user="u1"):
    def _f():
        d = _JB._load()
        for a in d["lola"]["accounts"]:
            if a["username"] == user:
                a[champ] = valeur
        _JB._save(d)
    return _f


_JB.state = etat_depart()
sheet = onglet_identite(_JB.state)          # photo du Sheet = ANCIEN mot de passe
ch, summ = pull(sheet, pendant_la_lecture=_edit_site("password", "CORRIGE_SUR_LE_SITE"))
check("mot de passe corrigé pendant la lecture : PAS revenu en arrière",
      comptes(_JB)["u1"]["password"] == "CORRIGE_SUR_LE_SITE", comptes(_JB)["u1"]["password"])

_JB.state = etat_depart()
sheet = onglet_identite(_JB.state)
ch, summ = pull(sheet, pendant_la_lecture=_edit_site("two_fa", "2FA_CORRIGE"))
check("secret 2FA corrigé pendant la lecture : PAS revenu en arrière",
      comptes(_JB)["u1"]["two_fa"] == "2FA_CORRIGE", comptes(_JB)["u1"]["two_fa"])

_JB.state = etat_depart()
sheet = onglet_identite(_JB.state)
ch, summ = pull(sheet, pendant_la_lecture=_edit_site("email", "corrige@x.io"))
check("email corrigé pendant la lecture : PAS revenu en arrière",
      comptes(_JB)["u1"]["email"] == "corrige@x.io", comptes(_JB)["u1"]["email"])

# le conflit doit être REMONTÉ, pas écarté en silence
check("conflit compté et remonté dans le résumé", "ignorée" in summ, summ)


def _cree_compte():
    d = _JB._load()
    d["lola"]["accounts"].append({"id": 99, "username": "tout_neuf", "va": "Bo7",
                                  "password": "P", "email": "", "two_fa": "", "notes": ""})
    _JB._save(d)


_JB.state = etat_depart()
sheet = onglet_identite(_JB.state)           # le Sheet ne connaît pas 'tout_neuf'
ch, summ = pull(sheet, pendant_la_lecture=_cree_compte)
check("compte CRÉÉ pendant la lecture : pas supprimé", "tout_neuf" in comptes(_JB),
      sorted(comptes(_JB)))
check("compte protégé compté et remonté", "protégé" in summ, summ)

# le compte créé pendant la fenêtre ne doit pas non plus voir ses champs écrasés
_JB.state = etat_depart()
sheet = onglet_identite(_JB.state)
sheet["lola"].append({"username": "tout_neuf", "password": "VIEUX", "email": "", "two_fa": "",
                      "va": "Andry", "notes": "", "__cols__": COLS})
ch, summ = pull(sheet, pendant_la_lecture=_cree_compte)
check("compte créé pendant la lecture : ses champs ne sont pas écrasés",
      comptes(_JB).get("tout_neuf", {}).get("password") == "P",
      comptes(_JB).get("tout_neuf", {}).get("password"))

# VA réassigné sur le site pendant la lecture : le déplacement lu (périmé) perd
_JB.state = etat_depart()
sheet = {"lola": [ligne(a) for a in _JB.state["lola"]["accounts"]],
         "lola andry": [{"username": "u2", "__cols__": ["username"]}],
         "lola bo7": [{"username": "u1", "__cols__": ["username"]}]}
ch, summ = pull(sheet, pendant_la_lecture=_edit_site("va", "Andry2"))
check("VA changé sur le site pendant la lecture : le site gagne",
      comptes(_JB).get("u1", {}).get("va") == "Andry2", comptes(_JB).get("u1", {}).get("va"))
check("VA changé sur le site pendant la lecture : compte pas supprimé", "u1" in comptes(_JB))

# compte RENOMMÉ sur le site pendant la lecture : la ligne périmée du Sheet
# porte l'ancien pseudo. La ré-importer fabriquerait un doublon (update_account
# ne pose pas de tombstone, contrairement à remove_account).
_JB.state = etat_depart()
sheet = onglet_identite(_JB.state)


def _renomme():
    d = _JB._load()
    d["lola"]["accounts"][0]["username"] = "u1_renomme"
    _JB._save(d)


ch, summ = pull(sheet, pendant_la_lecture=_renomme)
check("compte renommé pendant la lecture : pas de doublon à l'ancien pseudo",
      sorted(comptes(_JB)) == ["u1_renomme", "u2"], sorted(comptes(_JB)))
check("ligne périmée non ré-ajoutée : comptée et remontée", "non ré-ajoutée" in summ, summ)

# une suppression VOULUE dans le Sheet reste appliquée même s'il y a eu une
# édition concurrente sur un AUTRE compte
_JB.state = etat_depart()
vu_par_le_sheet()            # u2 a d'abord été VU par le Sheet, sinon rien ne le supprime (66eb6ef)
sheet = {"lola": [ligne(_JB.state["lola"]["accounts"][0])]}      # u2 effacé du Sheet
ch, summ = pull(sheet, pendant_la_lecture=_edit_site("password", "X"))
check("suppression du Sheet toujours appliquée malgré une édition concurrente",
      sorted(comptes(_JB)) == ["u1"], sorted(comptes(_JB)))

# photo indisponible -> on n'applique RIEN, et on le dit
_JB.state = etat_depart()
_orig_load = _JB._load


def _load_ko():
    raise RuntimeError("fichier illisible")


_JB._load = _load_ko
ch, summ = ss.pull_and_merge()
_JB._load = _orig_load
check("état local illisible : pull annulé, rien appliqué", ch is False and "annulé" in summ, summ)


print()
print("=" * 70)
print("3) restore_from_single_sheet : lecture réseau puis application sous verrou")
print("=" * 70)


class FauxWS:
    def __init__(self, titre, values, avant_lecture=None):
        self.title = titre
        self._values = values
        self._avant = avant_lecture

    def get_all_values(self):
        if self._avant:            # simule le temps réseau : le site travaille
            self._avant()
            self._avant = None
        return self._values


class FauxBook:
    def __init__(self, ws):
        self._ws = ws

    def worksheets(self):
        return self._ws


_JB.state = etat_depart()


def _cree_pendant_restore():
    d = _JB._load()
    d["lola"]["accounts"].append({"id": 77, "username": "pendant_restore", "va": "Bo7",
                                  "password": "P77", "email": "", "two_fa": "", "notes": ""})
    _JB._save(d)


_tmp = pathlib.Path(tempfile.mkdtemp()) / "sa.json"
_tmp.write_text('{"client_email": "x@y.z"}', encoding="utf-8")
_orig_sa, _orig_cfg, _orig_client = ss.SA_FILE, ss.load_config, ss._client
ss.SA_FILE = _tmp
ss.load_config = lambda: {"sheets": {"lola": "SID"}}
ss._client = lambda: types.SimpleNamespace(open_by_key=lambda k: FauxBook([
    FauxWS("lola", [["username", "password", "email", "two_fa", "va", "notes"],
                    ["u1", "MDP1", "a@x.io", "2FA1", "Andry", "n1"],
                    ["u9", "MDP9", "c@x.io", "2FA9", "Bo7", "n9"]],
           avant_lecture=_cree_pendant_restore)]))
ok, msg = ss.restore_from_single_sheet()
_noms = sorted(comptes(_JB))
check("restore : compte manquant réimporté", ok and "u9" in _noms, msg)
check("restore : compte créé pendant la lecture PAS effacé", "pendant_restore" in _noms, _noms)
check("restore : comptes existants conservés", {"u1", "u2"} <= set(_noms), _noms)
ss.SA_FILE, ss.load_config, ss._client = _orig_sa, _orig_cfg, _orig_client

print()
print("=" * 70)
print("4) DOUBLONS de pseudo : la photo et le merge doivent viser la MÊME ligne")
print("=" * 70)


def etat_doublon():
    """Deux comptes locaux du MÊME pseudo — cas documenté (c'est la raison
    d'être de `_dedup_accounts`). La photo indexait « dernier gagnant » et le
    merge « premier gagnant » : la comparaison portait sur deux lignes
    différentes, donc disait « modifié sur le site » à chaque cycle et la
    ligne éditée dans le Sheet n'était plus JAMAIS appliquée."""
    st = etat_depart()
    st["lola"]["accounts"].append(
        {"id": 3, "username": "u1", "va": "Andry", "password": "MDP1_BIS",
         "email": "a2@x.io", "two_fa": "2FA1B", "notes": "n1b"})
    return st


_JB.state = etat_doublon()
sheet = {"lola": [ligne(_JB.state["lola"]["accounts"][0], password="EDITE_DANS_LE_SHEET"),
                  ligne(_JB.state["lola"]["accounts"][1])]}
res = pull(sheet)
_mdp = [a["password"] for a in _JB.state["lola"]["accounts"]]
check("doublon de pseudo : l'édition du Sheet est appliquée",
      _mdp[0] == "EDITE_DANS_LE_SHEET", _mdp)
check("doublon de pseudo : l'autre ligne n'est pas touchée",
      _mdp[1:] == ["MDP2", "MDP1_BIS"], _mdp)
check("doublon de pseudo : aucun conflit fantôme",
      res.compteurs.get("conflits", 0) == 0, res[1])
check("doublon de pseudo : le pull n'est plus bloqué en permanence", res[0] is True, res[1])

# ... et la protection anti-écrasement doit TENIR malgré le doublon
_JB.state = etat_doublon()
sheet = onglet_identite(_JB.state)
res = pull(sheet, pendant_la_lecture=_edit_site("password", "CORRIGE_SUR_LE_SITE"))
_mdp = [a["password"] for a in _JB.state["lola"]["accounts"]]
check("doublon + édition concurrente : le site gagne encore",
      _mdp[0] == "CORRIGE_SUR_LE_SITE", _mdp)
check("doublon + édition concurrente : conflit toujours remonté",
      res.compteurs.get("conflits", 0) >= 1, res[1])


print()
print("=" * 70)
print("5) Contrat de retour : un pull sans écriture n'est pas un pull sans histoire")
print("=" * 70)


def etat_gros(n=25):
    return {"lola": {"vas": [{"name": "Andry", "discord_username": ""}],
                     "accounts": [{"id": i, "username": f"a{i}", "va": "Andry",
                                   "password": f"P{i}", "email": "", "two_fa": "",
                                   "notes": ""} for i in range(n)]}}


# a) cycle vraiment calme
_JB.state = etat_depart()
res = pull(onglet_identite(_JB.state))
_ch, _summ = res                       # le couple historique doit survivre
check("résultat toujours un couple (changed, summary)",
      len(res) == 2 and _ch is False and isinstance(_summ, str), repr(res))
check("cycle calme : motif 'rien'", res.outcome == ss.PULL_RIEN, res.outcome)
check("cycle calme : écran 'rien de nouveau'",
      "Rien de nouveau" in ss.pull_message(res), ss.pull_message(res))

# b) valeur du Sheet ignorée (conflit)
_JB.state = etat_depart()
res = pull(onglet_identite(_JB.state),
           pendant_la_lecture=_edit_site("password", "CORRIGE_SUR_LE_SITE"))
_m = ss.pull_message(res)
check("conflit : rien d'écrit mais motif 'signale'",
      res[0] is False and res.outcome == ss.PULL_SIGNALE, f"{res[0]} {res.outcome}")
check("conflit : compteur porté par le résultat", res.compteurs.get("conflits") == 1,
      res.compteurs)
check("conflit : l'écran ne dit PAS 'rien de nouveau'", "Rien de nouveau" not in _m, _m)
check("conflit : l'écran dit ce qui a été ignoré", "ignorée" in _m, _m)

# c) compte protégé de la suppression
_JB.state = etat_depart()
res = pull(onglet_identite(_JB.state), pendant_la_lecture=_cree_compte)
_m = ss.pull_message(res)
check("compte protégé : motif 'signale'", res.outcome == ss.PULL_SIGNALE, res.outcome)
# Depuis 66eb6ef (10/09/2026), un compte créé pendant la lecture est d'abord un
# compte que le Sheet n'a JAMAIS VU : c'est ce garde-là, placé avant celui de la
# photo, qui le sauve et qui le compte (`jamais_vus`, et plus `proteges`).
check("compte protégé : compteur porté", res.compteurs.get("jamais_vus") == 1, res.compteurs)
check("compte protégé : remonté à l'écran", "protégé" in _m and "Rien de nouveau" not in _m, _m)
# Le garde « photo » (`proteges`) agit toujours là où « jamais vu » s'efface :
# le pull FORCÉ (/sheetsync pull force:True). Même forcé, un compte créé
# pendant la lecture n'est pas supprimé ; c'est là que le compteur et la
# phrase d'origine se vérifient encore.
_JB.state = etat_depart()
_resF = pull(onglet_identite(_JB.state), pendant_la_lecture=_cree_compte, force_delete=True)
check("compte protégé (pull forcé) : gardé, compteur `proteges` porté, dit à l'écran",
      "tout_neuf" in comptes(_JB) and _resF.compteurs.get("proteges") == 1
      and "protégé" in ss.pull_message(_resF), (sorted(comptes(_JB)), _resF.compteurs))

# d) ligne périmée non ré-ajoutée (compte renommé pendant la lecture)
_JB.state = etat_depart()
res = pull(onglet_identite(_JB.state), pendant_la_lecture=_renomme)
_m = ss.pull_message(res)
check("ligne périmée : compteur porté", res.compteurs.get("disparus") == 1, res.compteurs)
check("ligne périmée : remontée à l'écran", "non ré-ajoutée" in _m, _m)

# e) suppressions retenues par le garde anti-effacement, sans aucune écriture
_JB.state = etat_gros()
# Les 25 comptes ont d'abord été VUS par le Sheet : sans ça (66eb6ef), « jamais
# vu » les sauvait un par un AVANT le garde anti-effacement, qui n'avait plus
# rien à retenir — le banc passait à côté de ce qu'il teste.
vu_par_le_sheet()
res = pull({"lola": [ligne(_JB.state["lola"]["accounts"][0])]})
_m = ss.pull_message(res)
check("anti-effacement : aucune suppression appliquée",
      len(_JB.state["lola"]["accounts"]) == 25, len(_JB.state["lola"]["accounts"]))
check("anti-effacement : motif 'signale'", res.outcome == ss.PULL_SIGNALE, res.outcome)
check("anti-effacement : compteur porté", res.compteurs.get("retenues") == 24, res.compteurs)
check("anti-effacement : remonté à l'écran", "RETENUES" in _m, _m)

# f) PULL ANNULÉ (état local illisible) — le pire cas : il s'annonçait « rien de nouveau »
_JB.state = etat_depart()
_orig_load = _JB._load
_JB._load = _load_ko
res = ss.pull_and_merge()
_JB._load = _orig_load
_m = ss.pull_message(res)
check("pull annulé : motif dédié", res.outcome == ss.PULL_ANNULE, res.outcome)
check("pull annulé : l'écran le DIT", "ANNULÉ" in _m, _m)
check("pull annulé : jamais confondu avec un pull sans nouveauté",
      "Rien de nouveau" not in _m, _m)

# g) Sheet illisible
_JB.state = etat_depart()
ss.pull_all = lambda: None
res = ss.pull_and_merge()
check("Sheet illisible : motif dédié", res.outcome == ss.PULL_INDISPO, res.outcome)
check("Sheet illisible : l'écran le DIT", "ILLISIBLE" in ss.pull_message(res),
      ss.pull_message(res))

# h) sync en pause
ss.is_paused = lambda: True
res = ss.pull_and_merge()
ss.is_paused = lambda: False
check("pause : motif dédié", res.outcome == ss.PULL_PAUSE, res.outcome)
check("pause : l'écran le DIT", "PAUSE" in ss.pull_message(res), ss.pull_message(res))

# i) un vrai changement reste un vrai changement
_JB.state = etat_depart()
res = pull(onglet_identite(_JB.state, u1={"password": "NOUVEAU"}))
check("changement réel : motif 'applique'", res.outcome == ss.PULL_APPLIQUE, res.outcome)
check("changement réel : écran d'import", "Importé" in ss.pull_message(res),
      ss.pull_message(res))


print()
print("=" * 70)
print("6) Journal du poller : ce qui est retenu doit laisser une trace")
print("=" * 70)

import io, contextlib                                 # noqa: E402

try:
    from cogs.sheetssync import SheetsSync as _Cog    # noqa: E402

    class _FauxCog:
        """Juste ce que `_journal` lit de `self` — ni bot, ni boucle discord."""
        _RELOG_S = _Cog._RELOG_S

        def __init__(self):
            self._dernier_log = ("", 0.0)

    def _journal(res, cog=None, **kw):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            _Cog._journal(cog or _FauxCog(), res, **kw)
        return buf.getvalue()

    _JB.state = etat_depart()
    _calme = pull(onglet_identite(_JB.state))
    check("journal : cycle calme = aucune ligne", _journal(_calme) == "", _journal(_calme))

    _JB.state = etat_depart()
    _conflit = pull(onglet_identite(_JB.state),
                    pendant_la_lecture=_edit_site("password", "CORRIGE_SUR_LE_SITE"))
    _l = _journal(_conflit)
    check("journal : conflit écrit au journal", "ignorée" in _l, _l.strip() or "(rien)")

    _JB.state = etat_depart()
    _prot = pull(onglet_identite(_JB.state), pendant_la_lecture=_cree_compte)
    check("journal : compte protégé écrit au journal", "protégé" in _journal(_prot),
          _journal(_prot).strip() or "(rien)")

    _JB._load = _load_ko
    _annule = ss.pull_and_merge()
    _JB._load = _orig_load
    _l = _journal(_annule)
    check("journal : pull annulé écrit au journal", "annulé" in _l and "annule" in _l,
          _l.strip() or "(rien)")

    # Anti-noyade : le poller tourne toutes les 5 min. Un état qui DURE ne doit
    # pas écrire 288 lignes/jour (un journal noyé cache autant que le silence),
    # mais un pull demandé À LA MAIN garde toujours sa ligne.
    _c = _FauxCog()
    _un = _journal(_annule, cog=_c)
    _deux = _journal(_annule, cog=_c)
    check("journal : état qui dure = pas de répétition immédiate",
          _un != "" and _deux == "", repr(_deux))
    check("journal : pull manuel toujours écrit",
          _journal(_annule, cog=_c, toujours=True) != "")
except Exception as _e:                                # pragma: no cover
    check("journal du poller : testable", False, repr(_e)[:120])


print()
print("=" * 70)
print("7) Lecture des classeurs : en lot, et jamais sur un classeur en retard")
print("=" * 70)
# 14 au 21/10/2026 : chaque pull finissait en 429 (« Read requests per minute
# per user ») : ~86 lectures par cycle pour une limite de 60. Puis, faute de
# lecture, le push prenait un 429 pour un classeur disparu et tentait d'en
# CRÉER un, refusé (« Drive storage quota exceeded », le compte de service n'a
# aucun stockage).


class _Err429(Exception):
    def __init__(self):
        super().__init__("APIError: [429]: Quota exceeded for quota metric 'Read requests'")
        self.response = types.SimpleNamespace(status_code=429)


class _FauxHttp:
    """Le client HTTP de gspread : compte les lectures, sert des onglets."""

    def __init__(self, livres, erreurs=None):
        self.livres = livres            # sid -> {titre: values}
        self.erreurs = erreurs or {}    # sid -> exception levée à la 1re lecture
        self.lectures = []

    def fetch_sheet_metadata(self, sid, params=None):
        self.lectures.append(("meta", sid))
        if sid in self.erreurs:
            raise self.erreurs[sid]
        return {"sheets": [{"properties": {"title": t}} for t in self.livres[sid]]}

    def values_batch_get(self, sid, ranges, params=None):
        self.lectures.append(("valeurs", sid, tuple(ranges)))
        vals = self.livres[sid]
        return {"valueRanges": [{"range": r, **({"values": vals[t]} if vals[t] else {})}
                                for r, t in zip(ranges, vals)]}


_ENT = ["username", "password", "email", "two_fa", "va", "notes"]
_LIVRES = {
    "S_LOLA": {"lola": [_ENT, ["u1", "MDP1", "a@x.io", "2FA1", "Andry", "n1"],
                        ["u2", "MDP2"]],                      # ligne courte : l'API rogne
               "lola Andry": [_ENT[:4] + ["notes"], ["u1", "MDP1", "a@x.io", "2FA1", "n1"]],
               "Feuille 3": []},
    "S_EMMA": {"emma": [_ENT, ["e1", "P"]]},
}
_orig = (ss.load_config, ss._client, dict(ss._last_hash))
try:
    _JB.state = etat_depart()
    _JB.state["emma"] = {"vas": [], "accounts": [{"id": 9, "username": "e1", "va": "", "password": "P"}]}
    ss.load_config = lambda: {"folder_id": "F", "sheets": {"lola": "S_LOLA", "emma": "S_EMMA"}}
    for _i, _e in _JB.state.items():                   # les deux classeurs sont à jour
        ss._last_hash[_i] = ss._entry_hash(_e)
    _http = _FauxHttp(_LIVRES)
    ss._client = lambda: types.SimpleNamespace(http_client=_http)
    _lu = ss._pull_all_folder()
    check("lot : deux lectures par classeur, quel que soit le nombre d'onglets",
          len(_http.lectures) == 4 and [x[0] for x in _http.lectures] == ["meta", "valeurs"] * 2,
          _http.lectures)
    check("lot : chaque onglet lu sous son titre exact, guillemets compris",
          ("valeurs", "S_LOLA", ("'lola'", "'lola Andry'", "'Feuille 3'")) in _http.lectures,
          _http.lectures)
    check("lot : même résultat que la lecture onglet par onglet",
          [r["username"] for r in _lu.get("lola", [])] == ["u1", "u2"]
          and _lu["lola"][1]["password"] == "MDP2" and _lu["lola"][1]["va"] == ""
          and _lu["lola Andry"][0]["password"] == "MDP1" and _lu["Feuille 3"] == []
          and _lu["lola"][0]["__cols__"] == _ENT and [r["username"] for r in _lu["emma"]] == ["e1"],
          _lu)
    _ref = ss._parse_ws(type("W", (), {"get_all_values": lambda s: _LIVRES["S_LOLA"]["lola"]})())
    check("lot : _parse_ws (restauration) rend toujours la même chose",
          _ref == _lu["lola"], _ref)

    # Un 429 : pas de photo partielle, tout le pull attend (le poller recule).
    _http = _FauxHttp(_LIVRES, erreurs={"S_EMMA": _Err429()})
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _lu = ss._pull_all_folder()
    check("429 : le pull rend None (Sheet indisponible), jamais une photo partielle",
          _lu is None and "429" in _buf.getvalue(), (_lu, _buf.getvalue()))

    # Un classeur fermé au compte de service : ignoré, MAIS dit.
    _http = _FauxHttp(_LIVRES, erreurs={"S_EMMA": PermissionError()})
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _lu = ss._pull_all_folder()
    check("classeur inaccessible : les autres sont lus, et le journal le nomme",
          _lu is not None and "lola" in _lu and "emma" not in _lu
          and "illisible" in _buf.getvalue() and "emma" in _buf.getvalue(), (_lu, _buf.getvalue()))

    # Le site a changé depuis le dernier push réussi de lola : son classeur est
    # périmé, ses vieilles valeurs ne doivent pas revenir sur le site.
    _JB.state["lola"]["accounts"][0]["password"] = "CORRIGE_SUR_LE_SITE"
    check("en retard : lola détectée, emma non", ss.classeurs_en_retard() == ["lola"],
          ss.classeurs_en_retard())
    _http = _FauxHttp(_LIVRES)
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _lu = ss._pull_all_folder()
    check("en retard : classeur sauté (aucune lecture), dit au journal",
          "lola" not in _lu and "emma" in _lu
          and not [x for x in _http.lectures if x[1] == "S_LOLA"]
          and "push en retard : lola" in _buf.getvalue(), (_lu, _http.lectures, _buf.getvalue()))
    ss.pull_all = ss._pull_all_folder
    with contextlib.redirect_stdout(io.StringIO()):
        ss.pull_and_merge()
    check("en retard : le mot de passe corrigé sur le site n'est pas écrasé",
          comptes(_JB)["u1"]["password"] == "CORRIGE_SUR_LE_SITE", comptes(_JB)["u1"])
    # Depuis qu'une case vidée n'efface plus rien, c'est sur le site qu'on efface
    # un mot de passe, et le message le dit : le Sheet ne doit pas le remettre.
    _JB.state["lola"]["accounts"][0]["password"] = ""
    with contextlib.redirect_stdout(io.StringIO()):
        ss.pull_and_merge()
    check("en retard : le mot de passe EFFACÉ sur le site n'est pas remis par l'ancien Sheet",
          comptes(_JB)["u1"]["password"] == "", comptes(_JB)["u1"])
    _JB.state["lola"]["accounts"][0]["password"] = "CORRIGE_SUR_LE_SITE"
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        ss._pull_all_folder()
    check("en retard : la ligne ne se répète pas à chaque passage", _buf.getvalue() == "",
          _buf.getvalue())

    # Push : un 429 à l'ouverture n'est PAS un classeur disparu.
    _appels = []

    def _ouvre_429(k):
        _appels.append("open_by_key")
        raise _Err429()

    _gc = types.SimpleNamespace(
        open_by_key=_ouvre_429,
        open=lambda t: _appels.append("open") or (_ for _ in ()).throw(Exception("introuvable")),
        list_spreadsheet_files=lambda folder_id=None: _appels.append("list") or [],
        create=lambda *a, **k: _appels.append("create") or (_ for _ in ()).throw(
            Exception("[403]: The user's Drive storage quota has been exceeded.")))
    _cfg = {"folder_id": "F", "sheets": {"lola": "S_LOLA"}}
    try:
        ss._ensure_identity_sheet(_gc, "lola", _cfg)
        _leve = None
    except Exception as _x:
        _leve = _x
    check("push : 429 à l'ouverture -> l'erreur remonte, aucune création tentée",
          isinstance(_leve, _Err429) and _appels == ["open_by_key"]
          and _cfg["sheets"]["lola"] == "S_LOLA", (_leve, _appels))
    _appels.clear()
    _gc.open_by_key = lambda k: _appels.append("open_by_key") or (_ for _ in ()).throw(
        PermissionError())
    try:
        ss._ensure_identity_sheet(_gc, "lola", _cfg)
    except Exception:
        pass
    check("push : classeur vraiment inaccessible -> on le cherche encore (comportement gardé)",
          _appels[:1] == ["open_by_key"] and "list" in _appels, _appels)
    check("_erreur_passagere : 429, 503, coupure oui ; 403/404 non",
          ss._erreur_passagere(_Err429())
          and ss._erreur_passagere(types.SimpleNamespace(response=types.SimpleNamespace(status_code=503)))
          and ss._erreur_passagere(ConnectionError("reset"))
          and not ss._erreur_passagere(PermissionError())
          and not ss._erreur_passagere(types.SimpleNamespace(response=types.SimpleNamespace(status_code=404))))
finally:
    ss.load_config, ss._client = _orig[0], _orig[1]
    ss._last_hash.clear()
    ss._last_hash.update(_orig[2])

# Le poller : 5 min, et il recule après un Sheet indisponible.
try:
    from cogs.sheetssync import SheetsSync as _Cog2    # noqa: E402
    check("poller : toutes les 5 min", _Cog2.poll.minutes == 5, _Cog2.poll.minutes)
    _r = types.SimpleNamespace(_echecs=0, _a_sauter=0, _RECUL_MAX=_Cog2._RECUL_MAX)
    _suite = []
    for _ in range(6):
        _Cog2._reculer(_r, True)
        _suite.append(_r._a_sauter)
    check("poller : recule 1, 2, 4, 8 passages puis plafonne à 1 h",
          _suite == [1, 2, 4, 8, 12, 12], _suite)
    _Cog2._reculer(_r, False)
    check("poller : une lecture réussie remet le compteur à zéro", _r._echecs == 0)

    # Un passage : les classeurs en retard sont repoussés AVANT la lecture.
    _ordre = []
    _o = (ss.classeurs_en_retard, ss.push_all, ss.pull_and_merge)
    ss.classeurs_en_retard = lambda: ["lola"]
    ss.push_all = lambda d, force=False: _ordre.append(("push", force)) or True
    ss.pull_and_merge = lambda *a: _ordre.append("pull") or "res"
    _rc = _Cog2._cycle()
    ss.classeurs_en_retard = lambda: []
    _Cog2._cycle()
    ss.classeurs_en_retard, ss.push_all, ss.pull_and_merge = _o
    check("passage : push des classeurs en retard (sans forcer) puis lecture ; rien à repousser = lecture seule",
          _rc == "res" and _ordre == [("push", False), "pull", "pull"], _ordre)
except Exception as _e:                                # pragma: no cover
    check("poller : testable", False, repr(_e)[:160])


print()
print("=" * 70)
print("8) Une case vidée n'efface plus un accès ; une ligne sans pseudo ne supprime personne")
print("=" * 70)
# 31/12/2026, relecture : vider par erreur la case mot de passe ou 2FA effaçait
# la valeur du site, annoncée « 1 modif(s) ». Vider la case pseudo faisait
# sauter la ligne sans un mot, donc SUPPRIMER le compte : « -1 suppr. », sans nom.
_ENT8 = ["username", "password", "email", "two_fa", "va", "notes", "statut"]
_U1, _U2 = ["u1", "MDP1", "a@x.io", "2FA1", "Andry", "n1", ""], ["u2", "MDP2", "b@x.io", "2FA2", "Andry", "n2", ""]
_VUE = lambda l: l[:4] + l[5:]                        # onglet d'un VA : sans la colonne va
_acces = lambda u: tuple(comptes(_JB).get(u, {}).get(k) for k in ("password", "email", "two_fa"))


def _feuille(*lignes, entete=_ENT8):
    return ss._parse_values([entete, *lignes])


_ENVOIS = []                                          # les demandes d'envoi vers le Sheet
_pousse8, ss.push_all_async = ss.push_all_async, lambda *a, **k: _ENVOIS.append(1)


def _depart8():
    """L'état de départ, déjà vu par le Sheet et déjà poussé."""
    _ENVOIS.clear()
    _JB.state = etat_depart()
    vu_par_le_sheet()
    ss._last_hash.clear()
    ss._last_hash.update({"lola": "poussé", "lola Andry": "poussé", "lola Bo7": "poussé", "emma": "poussé"})


try:
    _depart8()
    res = pull({"lola": _feuille(["u1", "", "", "", "Andry", "n1"], _U2)})
    _m = ss.pull_message(res)
    check("case vidée : le mot de passe, l'e-mail et la 2FA restent sur le site",
          _acces("u1") == ("MDP1", "a@x.io", "2FA1"), _acces("u1"))
    check("case vidée : c'est dit, avec le compte et la case (avant : « 1 modif(s) »)",
          res[0] is False and res.outcome == ss.PULL_SIGNALE and res.compteurs.get("vides") == 3
          and "@u1" in _m and "mot de passe" in _m and "2FA" in _m and "MDP1" not in _m, _m)
    check("case vidée : le classeur est à repousser, le Sheet retrouvera la valeur",
          "lola" not in ss._last_hash and ss._last_hash.get("emma") == "poussé"
          and ss._last_hash.get("lola Andry") == "poussé", dict(ss._last_hash))
    # Tout de suite, comme pour une modification : cinq minutes plus tard,
    # l'envoi écraserait ce qui a été tapé entre-temps dans ce classeur.
    check("case vidée : l'envoi part tout de suite, pas au passage suivant",
          len(_ENVOIS) == 1, _ENVOIS)

    _depart8()
    res = pull({"lola": _feuille(_U1, _U2),
                "lola Andry": _feuille(_VUE(["u1", "", "a@x.io", "2FA1", "", "n1", ""]), _VUE(_U2), entete=_VUE(_ENT8))})
    check("case vidée dans l'onglet d'un VA : gardée aussi, et cet onglet-là est réécrit (lui seul)",
          _acces("u1")[0] == "MDP1" and res.compteurs.get("vides") == 1
          and sorted(ss._last_hash) == ["emma", "lola Bo7"], (_acces("u1"), dict(ss._last_hash)))

    # Google rend « » pour une valeur faite d'espaces : la remettre n'y changerait
    # rien, et le classeur serait réécrit à chaque passage, toute la journée.
    _depart8()
    _JB.state["lola"]["accounts"][0]["two_fa"] = "  "
    res = pull({"lola": _feuille(_U1[:3] + [""] + _U1[4:], _U2)})
    check("valeur du site faite d'espaces : vidée une fois, pas renvoyée en boucle",
          _acces("u1") == ("MDP1", "a@x.io", "") and not res.compteurs.get("vides") and not _ENVOIS,
          (_acces("u1"), res.compteurs, _ENVOIS))

    _depart8()
    ss._last_hash["Lola  Andry"] = ss._last_hash.pop("lola Andry")      # deux espaces dans le nom du VA
    pull({"lola": _feuille(_U1, _U2),
          "Lola  Andry": _feuille(_VUE(["u1", "", "a@x.io", "2FA1", "", "n1", ""]), _VUE(_U2), entete=_VUE(_ENT8))})
    check("onglet écrit avec une majuscule ou deux espaces : réécrit quand même",
          sorted(ss._last_hash) == ["emma", "lola Bo7"], dict(ss._last_hash))

    _depart8()
    _JB.state["lola"]["accounts"][0]["password"] = ""
    res = pull({"lola": _feuille([_U1[0], ""] + _U1[2:], _U2)})
    check("mot de passe effacé sur le site, puis écrit vide dans le Sheet : il reste effacé, rien à dire",
          _acces("u1") == ("", "a@x.io", "2FA1") and not res.compteurs.get("vides") and not _ENVOIS
          and res.outcome == ss.PULL_RIEN, (_acces("u1"), res.compteurs, res.outcome, _ENVOIS))

    _depart8()
    res = pull({"lola": _feuille(["u1", "NEUF", "a@x.io", "2FA1", "Andry", ""], _U2)})
    check("un mot de passe changé et une note vidée s'appliquent toujours",
          _acces("u1")[0] == "NEUF" and comptes(_JB)["u1"]["notes"] == "" and res.outcome == ss.PULL_APPLIQUE
          and not res.compteurs.get("vides"), (comptes(_JB)["u1"], res.compteurs))

    _depart8()
    res = pull({"lola": _feuille(_U1, [""] + _U2[1:])})
    _m = ss.pull_message(res)
    check("pseudo vidé : le compte n'est PAS supprimé du site (avant : supprimé)",
          sorted(comptes(_JB)) == ["u1", "u2"], sorted(comptes(_JB)))
    check("pseudo vidé : c'est dit, avec l'onglet, la ligne et le compte gardé",
          res.outcome == ss.PULL_SIGNALE and res.compteurs.get("sans_pseudo") == 1
          and "« lola » ligne 3" in _m and "@u2" in _m, _m)
    check("pseudo vidé : même un pull forcé ne supprime personne",
          pull({"lola": _feuille(_U1, [""] + _U2[1:])}, force_delete=True) and sorted(comptes(_JB)) == ["u1", "u2"],
          sorted(comptes(_JB)))
    res = pull({"lola": _feuille(["u1", ""] + _U1[2:], [""] + _U2[1:])})
    check("… et le classeur n'est pas réécrit : la ligne est peut-être en train d'être tapée",
          res.compteurs.get("vides") == 1 and ss._last_hash.get("lola") == "poussé" and not _ENVOIS,
          (res.compteurs, dict(ss._last_hash), _ENVOIS))
    res = pull({"lola": _feuille(_U1)})
    check("la ligne retirée pour de bon : la suppression s'applique, et le message NOMME le compte",
          sorted(comptes(_JB)) == ["u1"] and "-1 suppr. (@u2)" in ss.pull_message(res), ss.pull_message(res))

    # Un VA : sa feuille a un trou, celle d'à côté non.
    _JB.state = etat_depart()
    _JB.state["lola"]["accounts"].append({"id": 3, "username": "u3", "va": "Bo7", "password": "MDP3",
                                          "email": "", "two_fa": "", "notes": ""})
    vu_par_le_sheet()
    res = pull({"lola Andry": _feuille(_VUE(_U1), _VUE([""] + _U2[1:]), entete=_VUE(_ENT8)),
                "lola Bo7": _feuille(["u9", "P9"], entete=_VUE(_ENT8))})
    check("trou dans l'onglet d'un VA : ses comptes sont gardés, ceux de l'autre VA suivent la règle",
          sorted(comptes(_JB)) == ["u1", "u2", "u9"] and "« lola Andry » ligne 3" in ss.pull_message(res)
          and "(@u3)" in ss.pull_message(res), (sorted(comptes(_JB)), ss.pull_message(res)))

    # Ce qui n'est pas un trou.
    _depart8()
    res = pull({"lola": _feuille(_U1, [], ["", "", "", "", "", "", ""], ["", "", "", "", "", "", "🚫 BANNI"], _U2)})
    check("lignes vides (ou au seul statut) : pas des trous, aucun message",
          res.outcome == ss.PULL_RIEN and not res.compteurs and not _ENVOIS, (res.outcome, res.compteurs, _ENVOIS))

    # Ce qui était ignoré sans un mot : « Rien de nouveau ».
    _depart8()
    res = pull({"lola": _feuille(_U1, _U2, ["U1", "AUTRE"] + _U1[2:], _U2)})
    _m = ss.pull_message(res)
    check("même pseudo écrit deux fois avec deux mots de passe : la première ligne compte, et c'est dit",
          _acces("u1")[0] == "MDP1" and res.outcome == ss.PULL_SIGNALE and res.compteurs.get("doubles") == 1
          and "@U1" in _m and "« lola »" in _m and "AUTRE" not in _m and "@u2" not in _m, _m)
    res = pull({"lola": _feuille(_U1, _U2), "lolla": _feuille(_U1, _U2), "Mes notes": _feuille(["x"], entete=["rappel"])})
    _m = ss.pull_message(res)
    check("onglet de comptes au nom inconnu : dit, avec son nom ; un onglet de notes, non",
          res.outcome == ss.PULL_SIGNALE and res.compteurs.get("inconnus") == 1
          and "« lolla » (2)" in _m and "Mes notes" not in _m, _m)

    # /sheetsync coupe son message à 1990 caractères (limite de Discord).
    _JB.state = etat_gros(40)
    vu_par_le_sheet()
    _long = lambda i: f"compte.au.nom.tres.long.{i:05d}"
    res = pull({"lola": _feuille(["a0", "", "", "", "Andry"], *[[_long(i), "P", "", "", "Andry"] for i in range(12)],
                                 *[[_long(i), "Q", "", "", "Andry"] for i in range(12)]),
                **{f"onglet au nom vraiment très long, numéro {i}": _feuille(_U1) for i in range(12)}})
    _m = ss.pull_message(res)
    check("message coupé par Discord : l'alerte « suppressions RETENUES » passe avant les listes de noms",
          res.compteurs.get("retenues") == 39 and "RETENUES" in _m[:700] and "force:True" in _m[:700], (len(_m), _m))
    check("… et les listes restent courtes : le tout tient dans un message",
          len(_m) <= 1990 and "+7" in _m, len(_m))

    # Un seul classeur (l'ancien réglage) : la même lecture, pas une copie.
    _o8 = ss._open_sheet
    ss._open_sheet = lambda: types.SimpleNamespace(worksheets=lambda: [
        types.SimpleNamespace(title=" lola ", get_all_values=lambda: [_ENT8, _U1, [""] + _U2[1:]]),
        types.SimpleNamespace(title="vide", get_all_values=lambda: [])])
    try:
        _lu8 = ss._pull_all_single()
    finally:
        ss._open_sheet = _o8
    check("un seul classeur : la ligne sans pseudo y est vue aussi",
          sorted(_lu8) == ["lola", "vide"] and [r["username"] for r in _lu8["lola"]] == ["u1"]
          and tuple(_lu8["lola"].sans_pseudo) == (3,) and _lu8["vide"] == [], _lu8)
except Exception as _e:                                # pragma: no cover
    import traceback
    check("cases vidées et lignes sans pseudo : testable", False, traceback.format_exc()[-400:])
finally:
    ss.push_all_async = _pousse8


print()
print("=" * 70)
print(f"{len(OKS)} OK · {len(FAILS)} FAIL")
if FAILS:
    for f in FAILS:
        print("  FAIL " + f)
print("=" * 70)
sys.exit(1 if FAILS else 0)
