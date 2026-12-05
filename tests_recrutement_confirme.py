"""tests_recrutement_confirme.py — la prime de recrutement en deux temps.

Discord et le registre d'entretien_parrainage sont simulés ; l'état vit dans
un dossier temporaire : rien n'est écrit dans data/, rien ne part sur Discord.

    python tests_recrutement_confirme.py
"""
from __future__ import annotations

import datetime as dt
import shutil
import sys
import tempfile
import threading
import types
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))

import recrutement_confirme as rc  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="recrutement_"))
rc.FICHIER = TMP / "recrutement_confirme.json"
rc.CLE_FICHIER = TMP / "recrutement_cle.json"
OK, KO = [], []


def check(nom, cond, detail=""):
    (OK if cond else KO).append(nom)
    print(("  ok  " if cond else "  KO  ") + nom + ("" if cond else f"  — {detail}"))


BOT = "1552153790701117480"
ROLES = {"twitter": "R-TW", "threads": "R-TH", "agency": "R-IG"}
GIDS = {gid: p for p, (gid, _n) in rc.TRUST.items()}
UTC = dt.timezone.utc


def iso(j, h=12):
    return dt.datetime(2026, 12, j, h, tzinfo=UTC).isoformat()


def membre(uid, joined, *roles, nom=""):
    return {"user": {"id": uid, "username": nom or f"nom{uid}"}, "joined_at": joined, "roles": list(roles)}


class Discord:
    def __init__(self):
        self.serveurs = {p: {} for p in rc.TRUST}
        self.accueil = {}
        self.panne = set()
        self.salons = []
        self.posts, self.patchs = [], []
        self.refus_salon = False

    def api(self, methode, chemin, gid=None, **kw):
        if methode == "GET" and chemin.endswith("/members"):
            g = chemin.split("/")[2]
            if g in self.panne:
                return 500, None
            liste = self.accueil if g == rc.GID else self.serveurs[GIDS[g]]
            return 200, list(liste.values())
        if methode == "GET" and chemin == f"/guilds/{rc.GID}/channels":
            return 200, list(self.salons)
        if methode == "POST" and chemin == f"/guilds/{rc.GID}/channels":
            if self.refus_salon:
                return 403, {}
            c = dict(kw["json"], id="SALON")
            self.salons.append(c)
            return 201, c
        if methode == "POST" and chemin.endswith("/messages"):
            self.posts.append(kw["json"])
            return 200, {"id": f"M{len(self.posts)}"}
        if methode == "PATCH" and "/messages/" in chemin:
            self.patchs.append((chemin.rsplit("/", 1)[1], kw["json"]))
            return 200, {"id": chemin.rsplit("/", 1)[1]}
        return 404, {}


D = Discord()
sys.modules["verif_discord"] = types.SimpleNamespace(
    api=D.api, bot_du_serveur=lambda gid=None: {"app_id": BOT},
    serveur=lambda gid=None: {"role_verifie": ROLES.get(GIDS.get(str(gid), ""), "")}, sur_serveur=None)

ENT = TMP / "entretien.json"
SEM = "2026-11-30"


def decl(parrain, jour, centimes=5):
    return {"filleul": "", "parrain": parrain, "date": iso(jour), "centimes": centimes, "semaine": SEM}


_ep = types.ModuleType("entretien_parrainage")
_ep.LOCK, _ep.TZ, _ep.FILE, _ep.PRIX_CENTIMES, _ep.PUBLIC = threading.RLock(), UTC, ENT, 20, "PUB"
_ep.lire = lambda: rc.safe_json.load(ENT, default={})
_ep.api = lambda m, c, **kw: D.api(m, c, **kw)
_ep.semaine = lambda now: (now.date() - dt.timedelta(days=now.weekday())).isoformat()
_ep.bilan_lignes = lambda rows, week: "ancien"
_ep.annoncer_en_attente = lambda: "ancien"
sys.modules["entretien_parrainage"] = _ep
_es = types.ModuleType("entretien_espaces")
_es.bilan = lambda uid, state, now=None: "ancien"
sys.modules["entretien_espaces"] = _es
sys.modules["journal_primes"] = types.SimpleNamespace(semaine=lambda t: SEM)

try:
    # ── la règle seule ───────────────────────────────────────────────────────
    check("0,05 $ à l'arrivée, 0,20 $ à la confirmation", (rc.PRIX_ARRIVEE, rc.PRIX_CONFIRME) == (5, 20)
          and rc.dollars(5) == "0,05 $" and rc.dollars(25) == "0,25 $")
    debut = dt.datetime(2026, 12, 1, tzinfo=UTC).timestamp()
    reg = {"declarations": {"1": decl("90", 2), "2": dict(decl("90", 2), date=iso(2).replace("2026-12", "2026-11")),
                            "3": {"parrain": "91", "centimes": 5, "semaine": SEM}, "4": decl("4", 2), "5": {"parrain": ""}}}
    r = rc.recrues_du_registre(reg, debut)
    check("registre : depuis la mise en route seulement ; sans date = comptée ; soi-même et sans parrain écartés",
          sorted(r) == ["1", "3"] and r["1"]["parrain"] == "90", r)

    recrues = {"1": {"parrain": "90", "arrivee": iso(2), "statut": rc.ATTENTE, "serveurs": {}},
               "2": {"parrain": "90", "arrivee": iso(2), "statut": rc.ATTENTE, "serveurs": {}}}
    n = rc.relever(recrues, {"twitter": {"1": membre("1", iso(3)), "2": membre("2", iso(3), "R-TW")},
                             "threads": {}, "agency": None}, ROLES)
    check("sur un TRUST sans le rôle : en attente ; avec ✅ Vérifié : à confirmer",
          recrues["1"]["statut"] == rc.ATTENTE and recrues["1"]["serveurs"]["twitter"]["verifie"] is False
          and recrues["2"]["statut"] == rc.A_CONFIRMER and n == 2, recrues)
    recrues["2"]["serveurs"]["agency"] = {"depuis": iso(3), "verifie": True}
    n = rc.relever(recrues, {"twitter": {"1": membre("1", iso(3))}, "threads": {}, "agency": None}, ROLES)
    check("un serveur illisible : son état d'avant est gardé (pas de départ conclu)",
          recrues["2"]["serveurs"]["agency"] == {"depuis": iso(3), "verifie": True}
          and recrues["2"]["serveurs"]["twitter"].get("parti") is True and recrues["2"]["statut"] == rc.A_CONFIRMER,
          recrues["2"])
    rc.relever(recrues, {"twitter": {}, "threads": {}, "agency": {}}, ROLES)
    check("repartie de partout : retour en attente, la trace reste",
          recrues["2"]["statut"] == rc.ATTENTE and recrues["2"]["serveurs"]["agency"]["parti"] is True, recrues["2"])

    # ── le branchement sur entretien_parrainage ──────────────────────────────
    rc.safe_json.write(ENT, {"declarations": {}})
    check("installer : prix de l'arrivée, annonce, bilans remplacés, début noté une fois",
          rc.installer() and _ep.PRIX_CENTIMES == 5 and _ep.bilan_lignes is rc.bilan_lignes
          and _ep.annoncer_en_attente is rc.annoncer_arrivees and _es.bilan is rc.bilan_recruteur
          and rc._etat().get("debut"))
    d0 = rc._etat()["debut"]
    _ep._recrutement_confirme = False
    rc.installer()
    check("installer deux fois : la date de mise en route ne bouge pas", rc._etat()["debut"] == d0)
    d = rc._etat()
    d["debut"] = dt.datetime(2026, 12, 1, tzinfo=UTC).isoformat()
    rc._ecrire(d)

    # ── un tour complet ──────────────────────────────────────────────────────
    rc.safe_json.write(ENT, {"declarations": {
        "100": dict(decl("90", 2), message_id="x"), "101": dict(decl("90", 2), message_id="x"),
        "102": dict(decl("91", 3), message_id="x"), "103": dict(decl("91", 3), message_id="x"),
        "50": dict(decl("90", 2, 20), date="2026-11-20T10:00:00+00:00", message_id="x")}})
    D.accueil = {u: membre(u, iso(2), nom=n_) for u, n_ in
                 (("100", "Malik"), ("101", "Sarah"), ("102", "Yanis"), ("103", "Kev"), ("90", "Abdoul"), ("91", "Fiable"))}
    D.serveurs["twitter"] = {"100": membre("100", iso(3), "R-TW"), "102": membre("102", iso(3))}
    D.serveurs["agency"] = {"101": membre("101", "2026-10-12T10:00:00+00:00", "R-IG")}
    b = rc.tour()
    e = rc._etat()
    check("tour : 4 recrues neuves (celle d'avant la mise en route ignorée), statuts justes",
          b["neuves"] == 4 and "50" not in e["recrues"]
          and [e["recrues"][u]["statut"] for u in ("100", "101", "102", "103")]
          == [rc.A_CONFIRMER, rc.A_CONFIRMER, rc.ATTENTE, rc.ATTENTE], (b, e["recrues"]))
    check("tour : le salon est créé caché à @everyone, vu du bot",
          D.salons and D.salons[0]["name"] == rc.NOM_SALON
          and {"id": rc.GID, "type": 0, "allow": "0", "deny": "1024"} in D.salons[0]["permission_overwrites"]
          and any(o["id"] == BOT for o in D.salons[0]["permission_overwrites"]), D.salons)
    check("tour : une carte par recrue vue sur un TRUST, aucune pour celle qui n'est nulle part",
          b["cartes"] == 3 and len(D.posts) == 3 and "message" not in e["recrues"]["103"], (b, len(D.posts)))
    c100 = next(p for p in D.posts if "Malik" in p["embeds"][0]["description"])
    check("carte à confirmer : qui, par qui, serveur vérifié, montants, deux boutons",
          c100["embeds"][0]["title"] == "🟡 Recrue à confirmer" and "**Abdoul**" in c100["embeds"][0]["description"]
          and "✅ **TRUST TWITTER** · vérifié · depuis le 03/12" in c100["embeds"][0]["description"]
          and "Déjà compté : 0,05 $ · reste à débloquer : **0,20 $**" in c100["embeds"][0]["description"]
          and [x.get("custom_id") for x in c100["components"][0]["components"]] == ["recrue:ok:100", "recrue:non:100", None]
          and c100["allowed_mentions"] == {"parse": []}, c100)
    check("carte : un bouton ouvre la page des BOSS sur trust-ofm.com",
          c100["components"][0]["components"][2] == {"type": 2, "style": 5, "url": rc.lien(), "label": "Ouvrir la page"}
          and rc.lien().startswith("https://trust-ofm.com/trust/recrutement?k="), c100["components"])
    c101 = next(p for p in D.posts if "Sarah" in p["embeds"][0]["description"])
    check("carte : une recrue déjà sur le TRUST avant son arrivée est signalée",
          "⚠️ avant son arrivée ici" in c101["embeds"][0]["description"], c101)
    c102 = next(p for p in D.posts if "Yanis" in p["embeds"][0]["description"])
    check("carte pas encore vérifiée : 0,20 $ bloqué, pas de bouton",
          c102["embeds"][0]["title"] == "⏳ Recrue pas encore vérifiée" and "bloqué : **0,20 $**"
          in c102["embeds"][0]["description"]
          and [x.get("custom_id") for x in c102["components"][0]["components"]] == [None], c102)
    b = rc.tour()
    check("tour suivant sans changement : rien de reposté ni réécrit",
          b["cartes"] == 0 and len(D.posts) == 3 and not D.patchs, (b, D.patchs))
    D.serveurs["twitter"]["102"] = membre("102", iso(3), "R-TW")
    b = rc.tour()
    check("la recrue se vérifie : sa carte est RÉÉCRITE (pas une seconde), avec les boutons",
          b["cartes"] == 1 and len(D.posts) == 3 and len(D.patchs) == 1
          and D.patchs[0][1]["embeds"][0]["title"] == "🟡 Recrue à confirmer" and D.patchs[0][1]["components"], D.patchs)
    D.panne = {rc.TRUST["twitter"][0]}
    rc.tour()
    check("TRUST TWITTER illisible : personne n'y est déclaré parti",
          rc._etat()["recrues"]["100"]["statut"] == rc.A_CONFIRMER and len(D.patchs) == 1)
    D.panne = set()

    # ── les boutons ──────────────────────────────────────────────────────────
    def clic(cid, roles=(), perms="0", guild=rc.GID, app=BOT, uid="7"):
        return rc.traiter({"type": 3, "guild_id": guild, "application_id": app, "data": {"custom_id": cid},
                           "member": {"user": {"id": uid, "global_name": "Sama"}, "roles": list(roles),
                                      "permissions": perms}})
    check("un autre bouton : pas le sien", rc.traiter({"data": {"custom_id": "qui-invite:ouvrir"}}) is None)
    r = clic("recrue:ok:100", roles=["1552167022324879422"])
    check("un manager clique : refusé, rien ne change",
          r["type"] == 4 and "BOSS" in r["data"]["content"] and r["data"]["flags"] == 64
          and rc._etat()["recrues"]["100"]["statut"] == rc.A_CONFIRMER, r)
    check("autre serveur ou autre application : refusé",
          "ne correspond pas" in clic("recrue:ok:100", perms="8", guild="1")["data"]["content"]
          and "ne correspond pas" in clic("recrue:ok:100", perms="8", app="2")["data"]["content"])
    r = clic("recrue:ok:100", roles=[rc.BOSS])
    e = rc._etat()["recrues"]["100"]
    check("un BOSS confirme : 0,20 $ dans la semaine de la confirmation, la carte se réécrit sans bouton",
          r["type"] == 7 and r["data"]["embeds"][0]["title"] == "✅ Recrue confirmée"
          and [x.get("custom_id") for x in r["data"]["components"][0]["components"]] == [None]
          and "0,05 $ + **0,20 $** · confirmée par Sama" in r["data"]["embeds"][0]["description"]
          and (e["statut"], e["centimes"], e["semaine"], e["decide_par"]) == (rc.CONFIRMEE, 20, SEM, "Sama"), (r, e))
    r = clic("recrue:non:100", perms="8")
    check("déjà confirmée : un refus ne la retire pas", rc._etat()["recrues"]["100"]["statut"] == rc.CONFIRMEE
          and r["data"]["embeds"][0]["title"] == "✅ Recrue confirmée", r)
    n_patchs = len(D.patchs)
    rc.tour()
    check("après le clic : la carte n'est pas réécrite une seconde fois par le tour", len(D.patchs) == n_patchs)
    r = clic("recrue:non:101", perms="8")
    check("un administrateur refuse : 0,05 $ seulement",
          rc._etat()["recrues"]["101"]["statut"] == rc.REFUSEE and "centimes" not in rc._etat()["recrues"]["101"]
          and "0,05 $ seulement · refusée par Sama" in r["data"]["embeds"][0]["description"], r)
    check("decider : pas vérifiée = rien à confirmer ; inconnue = dit",
          "Pas encore vérifiée" in rc.decider("103", True, "7", "Sama") and rc.decider("999", True, "7", "S") == "Recrue inconnue.")
    D.serveurs["twitter"].pop("100")
    rc.tour()
    check("une recrue confirmée qui repart reste confirmée", rc._etat()["recrues"]["100"]["statut"] == rc.CONFIRMEE)

    # ── l'argent ─────────────────────────────────────────────────────────────
    rows = rc.safe_json.load(ENT, default={})["declarations"]
    check("bilan du dimanche : arrivées de la semaine + confirmations de la semaine",
          rc.bilan_lignes(rows, SEM) == [("90", 3, 50), ("91", 2, 10)], rc.bilan_lignes(rows, SEM))
    check("bilan d'une autre semaine : la confirmation n'y est pas", rc.bilan_lignes(rows, "2026-11-23") == [])
    ev = rc.evenements()
    check("qui-t-a-invité : un événement par confirmation, sur le serveur où elle est vérifiée",
          len(ev) == 1 and ev[0]["cle"] == "conf:100" and ev[0]["type"] == "confirmation"
          and (ev[0]["parrain"], ev[0]["centimes"], ev[0]["semaine"], ev[0]["plateforme"]) == ("90", 20, SEM, "twitter"), ev)
    s = rc.resume("90", SEM)
    check("résumé du recruteur : à confirmer, confirmées, centimes",
          s == {"a_confirmer": 0, "confirmees": 1, "confirmees_semaine": 1, "centimes_semaine": 20, "centimes": 20}
          and rc.resume("91", SEM)["a_confirmer"] == 2, s)
    sem, emb = rc.bilan_recruteur("90", {"declarations": rows}, dt.datetime(2026, 12, 3, tzinfo=UTC))
    check("« Mon bilan » : arrivées, confirmées, total à payer, la règle dite",
          sem == SEM and "🚪 **3 arrivée(s)** · 0,30 $" in emb["description"]
          and "✅ **1 confirmée(s)** · 0,20 $" in emb["description"] and "💰 **0,50 $ à payer**" in emb["description"]
          and "confirmée par un BOSS" in emb["description"], emb)
    etat = rc.safe_json.load(ENT, default={})
    etat["declarations"]["104"] = decl("91", 3)
    rc.safe_json.write(ENT, etat)
    n0 = len(D.posts)
    rc.annoncer_arrivees()
    m = D.posts[-1]
    check("annonce d'une arrivée : +0,05 $ maintenant, +0,20 $ plus tard, total de la semaine, notée",
          len(D.posts) == n0 + 1 and "**+0,05 $** pour son parrain" in m["content"] and "**+0,20 $** de plus" in m["content"]
          and "Total de sa semaine : **0,15 $**" in m["content"] and m["allowed_mentions"]["users"] == ["104", "91"]
          and rc.safe_json.load(ENT, default={})["declarations"]["104"]["message_id"], m)
    rc.annoncer_arrivees()
    check("annonce : pas deux fois", len(D.posts) == n0 + 1)

    # ── la page ──────────────────────────────────────────────────────────────
    rc.tour()
    v = rc.donnees(rc.safe_json.load(ENT, default={}), SEM)
    page = rc.page_html(v)
    check("page : les quatre tuiles (arrivées, à confirmer, confirmées, dû)",
          v["arrivees"] == 6 and len(v["a_confirmer"]) == 1 and v["confirmees_semaine"] == 1 and v["du"] == 65
          and "0,65 $" in page, (v["arrivees"], v["du"]))
    check("page : la recrue à confirmer a ses deux formulaires",
          page.count('name="uid" value="102"') == 2 and "Confirmer 0,20 $" in page and ">Refuser<" in page)
    check("page : une refusée peut être confirmée quand même ; une confirmée n'a plus de bouton",
          "Confirmer quand même" in page and 'name="uid" value="100"' not in page and "par Sama" in page)
    check("page en lecture seule (rôle non admin) : aucun formulaire",
          "<form" not in rc.page_html(v, peut_decider=False) and "Malik" in rc.page_html(v, peut_decider=False))
    check("page : celles qui ne sont sur aucun TRUST sont comptées, pas cachées",
          "En attente, sur aucun des 3 serveurs · 2" in page and "Sur aucun des 3 serveurs" in page)
    check("page : par recruteur, arrivées et dû", "<b>Abdoul</b></td><td>3</td>" in page and "<b>Fiable</b>" in page)
    check("page : les noms sont échappés",
          "<script>" not in rc.page_html(dict(v, noms=dict(v["noms"], **{"102": "<script>x"}))))
    check("page hors VPS : les tuiles qui dépendent du registre disent « — »",
          rc.page_html(rc.donnees(None, SEM)).count('<div class="val">—</div>') == 2)
    # ── le lien des BOSS (trust-ofm.com) ─────────────────────────────────────
    k = rc.cle()
    check("clé : créée une fois, toujours la même, fichier à part",
          len(k) >= 20 and rc.cle() == k and rc.CLE_FICHIER.exists() and k not in rc.FICHIER.read_text("utf-8"))
    check("clé : la bonne ouvre ; une fausse, une vide, une tronquée n'ouvrent pas",
          rc.cle_ok(k) and not rc.cle_ok(k[:-1] + "x") and not rc.cle_ok("") and not rc.cle_ok(k[:10])
          and not rc.cle_ok(None))
    pk = rc.page_html(v, cle_=k)
    check("page par le lien : les boutons renvoient la clé à /trust/recrutement/decider",
          pk.count('action="/trust/recrutement/decider"') == pk.count("<form") > 0
          and pk.count(f'name="k" value="{k}"') == pk.count("<form") and 'action="/recrutement/decider"' not in pk)
    check("page par le lien : rien ne mène au dashboard, et le lien n'y est pas réaffiché",
          "Dashboard" not in pk and "lienmgr\">" not in pk and "Dashboard" in page)
    pa = rc.page_html(v, lien_boss=rc.lien())
    check("page de l'admin : montre le lien à donner aux BOSS", f"<code>{rc.lien()}</code>" in pa and k not in page)
    check("page : le look des liens TRUST (feuille de Tes stats, marque, tableaux en boîte)",
          "--acc:#f97341" in page and '<div class="marque">TRUST · Recrutement</div>' in page
          and page.count('<div class="boite"><table>') == page.count("</table></div>") == page.count("<table>") > 0)
    rc.decider("101", True, "site:admin", "admin")
    check("site : confirmer après un refus", rc._etat()["recrues"]["101"]["statut"] == rc.CONFIRMEE)

    # ── le salon refusé ──────────────────────────────────────────────────────
    d = rc._etat()
    d.pop("salon")
    d["recrues"]["102"]["carte"] = ""
    rc._ecrire(d)
    D.salons, D.refus_salon = [], True
    b = rc.tour()
    check("Discord refuse le salon : dit, aucune carte, la page marche toujours",
          b["cartes"] == 0 and rc._etat()["recrues"]["102"]["statut"] == rc.A_CONFIRMER and "salon" in rc._DIT)

    # ── le branchement dans le site ──────────────────────────────────────────
    src = (ICI / "web_upload.py").read_text(encoding="utf-8")
    check("web_upload : le prix est branché avant create_app, pas sous le banc d'essai",
          "_brancher_recrutement()\n    try:\n        app = _create_app_sans_protection()" in src)
    check("web_upload : le fil démarre sur la machine de production seulement, et il est surveillé",
          '_machine_proprietaire("recrutement-confirme")' in src and "_rc_boot.demarrer()" in src
          and '"recrutement_confirme": ("recrutement-confirme"' in src)
    check("web_upload : la route Discord passe les clics « recrue: » au module",
          "_rcf.traiter(charge)" in src and 'startswith("recrue:")' in src)
    check("web_upload : /recrutement déclarée dans l'éditeur de rôles, son POST réservé aux admins",
          src.count('@app.route("/recrutement') == 2 and '{"key": "recrutement"' in src
          and "peut_decider=_tabs is None" in src)
    check("écritures par safe_json seulement",
          "write_text" not in (ICI / "recrutement_confirme.py").read_text(encoding="utf-8"))
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\n{len(OK)} ok, {len(KO)} échec(s)")
sys.exit(1 if KO else 0)
