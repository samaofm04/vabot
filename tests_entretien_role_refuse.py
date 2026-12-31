"""tests_entretien_role_refuse.py — quand Discord refuse de donner ✅ Vérifié
sur TRUST Agency (entretien_ouvert.verifier_tous, scripts/rattraper_role_verifie).
Discord, l'alerte et l'horloge sont simulés ; l'état vit dans un dossier
temporaire : rien n'est écrit dans data/, rien ne part.

    python tests_entretien_role_refuse.py
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))

import entretien_ouvert as eo  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="eor_"))
eo.FICHIER = TMP / "entretien_ouvert.json"
OK, KO = [], []
G, BOT, V = eo.GID, "1552153790701117480", "1552167021037490306"
HORLOGE = [1_798_700_000.0]
eo.time = types.SimpleNamespace(time=lambda: HORLOGE[0], sleep=lambda s: None,
                                strftime=lambda *a: "31/12", localtime=lambda *a: None)


def check(nom, cond, detail=""):
    (OK if cond else KO).append(nom)
    print(("  ok  " if cond else "  KO  ") + nom + ("" if cond else f"  — {detail}"))


class Discord:
    """Les règles de Discord : « Gérer les rôles », et un rôle plus bas."""

    def __init__(self, n=60):
        self.membres = {str(1000 + i): [] for i in range(n)}
        self.pos_bot, self.pos_v, self.gerer = 1, 5, True
        self.role_existe, self.panne = True, 0
        self.partis, self.refuses = set(), set()
        self.puts, self.roles_lisibles = [], True

    def api(self, methode, chemin, **kw):
        if methode == "PUT":
            uid = chemin.split("/")[4]
            self.puts.append(uid)
            if self.panne:
                return self.panne, {"message": "panne"}
            if uid in self.partis:
                return 404, {"message": "Unknown Member", "code": 10007}
            if not self.role_existe:
                return 404, {"message": "Unknown Role", "code": 10011}
            if not self.gerer or self.pos_v >= self.pos_bot or uid in self.refuses:
                return 403, {"message": "Missing Permissions", "code": 50013}
            self.membres[uid].append(V)
            return 204, {}
        if chemin == f"/guilds/{G}/roles":
            if not self.roles_lisibles:
                return 500, {}
            roles = [{"id": G, "name": "@everyone", "position": 0, "permissions": "0"},
                     {"id": eo.ROLE_BOT, "name": "TRUST Agency", "position": self.pos_bot,
                      "permissions": str((1 << 28 if self.gerer else 0) | 1024)}]
            return 200, roles + ([{"id": V, "name": "✅ Vérifié", "position": self.pos_v, "permissions": "0"}]
                                 if self.role_existe else [])
        if chemin == f"/guilds/{G}/members/{BOT}":
            return 200, {"roles": [eo.ROLE_BOT]}
        if chemin.startswith(f"/guilds/{G}/members?"):
            return 200, [{"user": {"id": u, "username": f"u{u}"}, "roles": list(r)} for u, r in self.membres.items()]
        raise AssertionError((methode, chemin))


D = Discord()
ALERTES, LEVEES, REPONSE = [], [], ["envoye"]
sys.modules["verif_discord"] = types.SimpleNamespace(
    api=lambda m, c, **k: D.api(m, c, **k), bot_du_serveur=lambda gid=None: {"app_id": BOT},
    serveur=lambda gid=None: {"role_verifie": V}, sur_serveur=lambda gid: contextlib.nullcontext())
sys.modules["numgen"] = types.SimpleNamespace(
    alerter_staff=lambda cle, texte: (ALERTES.append((cle, texte)), REPONSE[0])[1],
    fin_alerte=lambda cle: LEVEES.append(cle) or True)
REGISTRE = {"en_attente": {"1000": {"parrain": "7"}, "1001": {"parrain": "7"}, "9999": {"parrain": "8"}}}
sys.modules["entretien_parrainage"] = types.SimpleNamespace(lire=lambda: REGISTRE)


def neuf(**kw):
    global D
    D = Discord()
    for k, v in kw.items():
        setattr(D, k, v)
    for f in TMP.iterdir():
        f.is_file() and f.unlink()
    for x in (ALERTES, LEVEES, eo._DIT, getattr(eo, "_REFUSES", {})):
        x.clear()
    REPONSE[0] = "envoye"


def tours(n, pas=60):
    for _ in range(n):
        HORLOGE[0] += pas
        r = eo.verifier_tous()
    return r


try:
    print("le défaut du 19 au 31/12/2026 : le rôle du bot est passé sous ✅ Vérifié")
    neuf()
    r = tours(10)
    check("dix minutes de refus : une seule demande, plus 40 par minute", len(D.puts) == 1, len(D.puts))
    check("le staff est prévenu", len(ALERTES) == 1, ALERTES)
    t = ALERTES[0][1] if ALERTES else ""
    check("l'alerte dit la cause : la place du rôle", "« ✅ Vérifié » est au-dessus du rôle « TRUST Agency »" in t, t)
    check("elle dit le geste à faire", "faire glisser « TRUST Agency » au-dessus de « ✅ Vérifié »" in t, t)
    check("elle compte les membres et les recrues bloquées",
          "60 membre(s)" in t and "2 recrue(s)" in t, t)
    check("elle garde la réponse de Discord", "HTTP 403, Missing Permissions" in t, t)
    e = eo._etat().get("roles_refus") or {}
    check("le refus reste noté dans l'état (un redémarrage ne l'oublie pas)",
          e.get("http") == 403 and e.get("code") == 50013 and e.get("cause") == "hierarchie"
          and e.get("en_attente") == 60, e)
    check("le bilan du tour le dit aussi", r.get("bloque") == "hierarchie" and r["en_attente"] == 60, r)
    tours(60 * 24)
    check("un jour de panne : une demande d'essai par demi-heure", len(D.puts) <= 50, len(D.puts))
    check("et une alerte par heure à alerter_staff, qui n'en poste qu'une par jour", 23 <= len(ALERTES) <= 26, len(ALERTES))

    print("le réglage corrigé sur Discord")
    D.pos_bot, avant = 9, len(D.puts)
    r = tours(1)
    check("les rôles repartent au tour suivant, sans rien faire", r["donnes"] == 40 and r.get("en_attente") == 20, r)
    check("l'alerte est levée et le refus effacé", LEVEES == ["entretien:role-verifie"] and "roles_refus" not in eo._etat(), LEVEES)
    r = tours(1)
    check("tout le monde l'a", r["donnes"] == 20 and all(V in x for x in D.membres.values()), r)
    check("rien de plus ensuite", tours(3)["donnes"] == 0 and len(D.puts) == avant + 60, len(D.puts))

    print("les autres causes")
    neuf(pos_bot=9, gerer=False)
    tours(1)
    check("« Gérer les rôles » retiré", "n'a plus la permission « Gérer les rôles »" in ALERTES[0][1], ALERTES)
    neuf(pos_bot=9, role_existe=False)
    tours(3)
    check("rôle supprimé ou recréé : dit, pas pris pour un membre parti",
          len(D.puts) == 1 and "n'existe plus" in ALERTES[0][1], (D.puts, ALERTES))
    neuf(roles_lisibles=False)
    tours(3)
    check("rôles illisibles : l'alerte part quand même", len(ALERTES) == 1 and "rôles illisibles" in ALERTES[0][1], ALERTES)
    check("double authentification exigée : reconnue à la réponse de Discord",
          eo.diagnostic({"code": 60003})["cause"] == "2fa")
    neuf(pos_bot=5)                      # même place : l'identifiant le plus petit est au-dessus
    check("même place que ✅ Vérifié : le plus ancien des deux est au-dessus", eo.diagnostic()["cause"] == "", eo.diagnostic())

    print("un cas isolé ne bloque pas les autres")
    neuf(pos_bot=9, partis={"1000"})
    r = tours(1)
    check("un membre parti entre-temps n'est pas un refus", r["partis"] == 1 and r["donnes"] == 39 and not ALERTES, r)
    neuf(pos_bot=9, refuses={"1000"})
    r = tours(4)
    check("un seul membre refusé passe en dernier, les autres sont servis",
          sum(V in x for x in D.membres.values()) == 59 and r["en_attente"] == 1, r)
    D.membres["5000"] = []
    tours(1)
    check("un nouvel arrivant n'attend pas la demi-heure", V in D.membres["5000"], D.membres["5000"])
    neuf(pos_bot=9, refuses={"1000"})
    tours(3)
    for i in range(12):                  # douze arrivées dans la journée
        D.membres[str(6000 + i)] = []
        tours(60)
    check("un seul membre refusé : chaque arrivée est servie, sans relancer l'alerte",
          all(V in D.membres[str(6000 + i)] for i in range(12)) and LEVEES == [], (len(ALERTES), LEVEES))
    del D.membres["1000"]
    tours(1)
    check("il quitte le serveur : la panne est levée", LEVEES == [eo.CLE_ALERTE] and "roles_refus" not in eo._etat(), LEVEES)
    neuf()
    tours(1)
    D.membres.clear()
    tours(2)
    check("plus personne en attente, réglage encore mauvais : la panne reste notée",
          LEVEES == [] and "roles_refus" in eo._etat(), LEVEES)
    neuf(pos_bot=9, panne=503)
    tours(5)
    check("Discord en panne : une demande par tour, pas d'alerte tout de suite",
          len(D.puts) == 5 and not ALERTES, (len(D.puts), ALERTES))
    tours(60)
    check("... dite si elle dure une heure", len(ALERTES) == 1, ALERTES)
    D.panne = 0
    check("... et tout repart avec Discord", tours(1)["donnes"] == 40)
    neuf()
    REPONSE[0] = "HTTP 500"
    tours(25)
    check("alerte non partie : réessayée toutes les 10 minutes", len(ALERTES) == 3, len(ALERTES))

    print("le script de rattrapage")
    chemin = ICI / "scripts" / "rattraper_role_verifie.py"
    spec = importlib.util.spec_from_file_location("rattraper", chemin)
    rat = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rat)
    rat.REGISTRE = TMP / "parrainages.json"

    def lancer(*args):
        rat.REGISTRE.write_text(json.dumps(REGISTRE), encoding="utf-8")
        avant = {f.name: f.read_bytes() for f in TMP.iterdir()}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = rat.main(list(args))
        apres = {f.name: f.read_bytes() for f in TMP.iterdir()}
        return code, out.getvalue(), avant == apres
    neuf(pos_bot=9)
    code, txt, intact = lancer()
    check("sans mot : il liste, il ne donne rien et n'écrit rien", code == 0 and D.puts == [] and intact, (code, D.puts))
    check("il compte présents, partis et hors recrutement", "2 encore membres" in txt and "1 partie" in txt
          and "58 autre(s) membre(s)" in txt and "u1000" in txt, txt)
    check("il dit ce que ça déclenche", "0,10 $" in txt and "2 messages" in txt, txt)
    code, txt, _ = lancer("oui")
    check("un mot de travers n'agit pas", code != 0 and D.puts == [], (code, D.puts))
    code, txt, _ = lancer("donner")
    check("« donner » : les recrues présentes, et elles seules", code == 0 and D.puts == ["1000", "1001"], D.puts)
    neuf()
    code, txt, _ = lancer("donner")
    check("réglage encore mauvais : aucune demande, la cause est dite",
          code == 1 and D.puts == [] and "faire glisser" in txt, (code, D.puts, txt))

    print("le script, avec le vrai verif_discord (Discord simulé à la requête)")
    # Un processus à part, dans une copie : ni le .env ni le data/ du dépôt.
    copie = TMP / "depot"
    (copie / "scripts").mkdir(parents=True)
    (copie / "data").mkdir()
    for f in ICI.glob("*.py"):
        if not f.name.startswith(("tests_", "web_upload")):
            shutil.copy(f, copie / f.name)
    shutil.copy(chemin, copie / "scripts" / chemin.name)
    (copie / ".env").write_text("SEVEN_BOT_TOKEN=jeton-essai\nVA_MACHINE_PROD=1\n", encoding="utf-8")
    (copie / "data" / "verif_config.json").write_text('{"role_verifie": "77"}', encoding="utf-8")
    (copie / "data" / "entretien_parrainages.json").write_text(json.dumps({"en_attente": {"1000": {"parrain": "7"}}}),
                                                               encoding="utf-8")
    (copie / "essai.py").write_text(f"""
import json, os, runpy, sys, types
import requests
def req(methode, url, headers=None, **kw):
    assert headers["Authorization"] == "Bot jeton-essai"
    c = url.split("/v10", 1)[1]
    if methode == "PUT":
        print("PUT", c); r = {{}}
    elif c.endswith("/roles"):
        r = [{{"id": "{eo.ROLE_BOT}", "name": "bot", "position": 9, "permissions": "8"}},
             {{"id": "77", "name": "V", "position": 1, "permissions": "0"}}]
    elif "/members?" in c:
        r = [{{"user": {{"id": "1000", "username": "u"}}, "roles": []}}]
    else:
        r = {{"roles": ["{eo.ROLE_BOT}"]}}
    return types.SimpleNamespace(status_code=200, text="x", json=lambda: r)
requests.request = req
sys.argv = ["rattraper", "donner"]
try:
    runpy.run_path("scripts/{chemin.name}", run_name="__main__")
finally:
    print("PROD", os.environ.get("VA_MACHINE_PROD"))
""", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("SEVEN_BOT_TOKEN", "VA_MACHINE_PROD")}
    r = subprocess.run([sys.executable, "essai.py"], cwd=copie, env=env, capture_output=True, text=True, timeout=120)
    txt = r.stdout + r.stderr
    check("le jeton du bot est trouvé même s'il n'est que dans .env", "membres illisibles" not in txt, txt[-600:])
    check("il donne le rôle réglé dans verif_config.json, comme le bot",
          f"PUT /guilds/{G}/members/1000/roles/77" in txt, txt[-600:])
    check("il ne se fait pas passer pour la machine de production", "PROD None" in txt, txt[-600:])
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\n{len(OK)} ok, {len(KO)} échec(s)")
sys.exit(1 if KO else 0)
