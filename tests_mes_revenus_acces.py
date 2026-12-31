"""Mes revenus : le lien de connexion, le niveau direction, la page anonyme.

Trois defauts de l'audit du 31/12/2026, rejoues tels quels :

  - une demande de lien faite avec un autre nom de site (en-tete Host) : le bot
    envoyait un lien de connexion VERS CE SITE, jeton compris ;
  - une personne retiree de la direction gardait son niveau dans son cookie,
    et pouvait encore changer l'adresse de paiement d'un chatteur ;
  - la page publique donnait les identifiants Discord des chatteurs.

Vrai serveur Flask, dossier temporaire, Discord double, reseau interdit.

    /Users/sama/vabot/venv/bin/python tests_mes_revenus_acces.py
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import socket
import sys
import tempfile

os.environ["VABOT_BANC_ESSAI"] = "1"
ICI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
TMP = pathlib.Path(tempfile.mkdtemp(prefix="mes_revenus_acces_"))
(TMP / "data").mkdir()
os.chdir(TMP)                       # avant tout import : data/ est relatif


def _reseau_interdit(*a, **k):
    raise OSError("reseau interdit dans tests_mes_revenus_acces")


socket.socket.connect = socket.socket.connect_ex = _reseau_interdit
socket.getaddrinfo = _reseau_interdit

import mes_revenus as mr            # noqa: E402
import mypuls                       # noqa: E402
import revenus_chatteurs as rc      # noqa: E402
import safe_json                    # noqa: E402
import verif_discord as vd          # noqa: E402
import web_upload as w              # noqa: E402

OK, KO = [], []


def check(nom, cond, detail=""):
    (OK if cond else KO).append(nom)
    print(("OK   " if cond else "ECHEC ") + nom + ("" if cond else f"  [{str(detail)[:300]}]"))


# ── Le decor : un chatteur relie, une direction, un manager par role ──
U_CHAT, U_BOSS, U_VOIR, U_MAN = ("100000000000000001", "100000000000000002",
                                 "100000000000000003", "100000000000000004")
PROPRIO = "100000000000000009"
AVANT, APRES = "0x" + "a1" * 20, "0x" + "b2" * 20
FICHIER_ACCES = TMP / "data" / "mes_revenus_acces.json"


def poser_acces(modifier=(), voir=()):
    # sans copie .prev : la partie 4 retire le fichier, la copie serait relue
    safe_json.write(FICHIER_ACCES, {"proprietaire": PROPRIO, "modifier": list(modifier), "voir": list(voir)},
                    backup=False)


def poser_fiches():
    mypuls.CHATTERS_FILE.write_text(json.dumps({
        "chatteur@essai.test": {"original_name": "chatteur@essai.test", "discord": "chatteur_un", "discord_nom": "Chatteur Un",
                                "discord_avatar": f"https://cdn.discordapp.com/avatars/{U_CHAT}/abc.png",
                                "crypto_type": "USDC", "crypto_network": "Ethereum", "crypto_address": AVANT},
        "autre@essai.test": {"original_name": "autre@essai.test", "discord": "chatteur_deux", "discord_nom": "Chatteur Deux"}}))


def adresse():
    return json.loads(mypuls.CHATTERS_FILE.read_text())["chatteur@essai.test"].get("crypto_address")


ROLES = [{"id": "r1", "name": "MANAGER OF"}]
MEMBRES = [{"id": U_CHAT, "username": "chatteur_un", "roles": []},
           {"id": U_BOSS, "username": "dir_modif", "roles": []},
           {"id": U_VOIR, "username": "dir_voir", "roles": []},
           {"id": U_MAN, "username": "man_role", "affiche": "Man", "roles": ["r1"]}]
ETAT = {"membres": MEMBRES, "roles": ROLES}
MP = []                             # (destinataire, texte)


def _http(bot, methode, chemin, json=None, **k):
    if chemin == "/users/@me/channels":
        return 200, {"id": "c" + json["recipient_id"]}
    m = re.match(r"/channels/c(\d+)/messages$", chemin)
    if m:
        MP.append((m.group(1), json["content"]))
        return 200, {}
    return 404, None


vd._http = _http
vd.DATA_DIR = TMP / "data"
w._chatting_par_rest = lambda: {"bot": {"id": "1"}, "gid": "1", "nom": "essai"}
w._membres_chatting_par_rest = lambda age_max=600: ETAT["membres"]
w._roles_chatting_par_rest = lambda frais=False: ETAT["roles"]
w._lancer_rangement_planning_en_fond = lambda *a, **k: None
rc.stats_equipe = lambda *a, **k: {"ok": False}
app = w.create_app()
app.config["TESTING"] = True
w._load_web_users = lambda: {"boss": {"role": "owner", "password": "x"}}


def demander(pseudo, **k):
    """Les liens que le bot envoie pour cette demande : [(destinataire, lien)]."""
    mr._DERNIER_MP.clear()
    mr._PAR_IP.clear()
    MP.clear()
    r = app.test_client().post("/mes-revenus/connexion", data={"discord": pseudo}, **k)
    return r, [(d, l) for d, t in MP for l in re.findall(r"https?://[^\s<>]+", t) if "/entrer/" in l]


def entrer(pseudo):
    r, liens = demander(pseudo, base_url="https://youl4b.com")
    c = app.test_client()
    c.get("/mes-revenus/entrer/" + liens[0][1].rsplit("/", 1)[1])
    return c


def choix(c, nom):
    """L'identifiant opaque d'un chatteur, lu dans la liste de la direction."""
    m = re.search(r"<option value='([0-9a-f]{12})'[^>]*>" + nom, c.get("/mes-revenus").get_data(as_text=True))
    return m.group(1) if m else ""


def payer(c, voir="", vers=APRES):
    return c.post("/mes-revenus/paiement", data={"voir": voir, "crypto_type": "USDC", "crypto_network": "Ethereum",
                                                 "crypto_address": vers})


def niveau_cookie(c):
    with c.session_transaction() as s:
        return s.get("mr_staff")


try:
    print("\n1) Le lien de connexion")
    poser_fiches()
    poser_acces(modifier=["dir_modif"], voir=["dir_voir"])
    for pseudo, qui in (("chatteur_un", {U_CHAT, PROPRIO}), ("dir_modif", {U_BOSS})):
        r, liens = demander(pseudo, headers={"Host": "exemple-attaquant.test"})
        check(f"{pseudo} : les liens partent aux bonnes personnes", {d for d, _l in liens} == qui, liens)
        check(f"{pseudo} : aucun lien ne suit le nom de site de l'appelant",
              bool(liens) and all(l.startswith("https://youl4b.com/mes-revenus/entrer/") for _d, l in liens),
              [l[:45] for _d, l in liens])
        r, liens = demander(pseudo, base_url="https://youl4b.com")
        check(f"{pseudo} : demande normale, lien vers youl4b.com",
              r.status_code == 200 and all(l.startswith("https://youl4b.com/mes-revenus/entrer/") for _d, l in liens))
    c = entrer("chatteur_un")
    r = c.get("/mes-revenus").get_data(as_text=True)
    check("le lien normal fait entrer le chatteur sur sa page", "Chatteur Un" in r and "Recevoir le lien" not in r)
    check("le chatteur change sa propre adresse", payer(c).status_code == 200 and adresse() == APRES, adresse())

    print("\n2) Le niveau direction, relu a chaque demande")
    poser_fiches()
    c = entrer("dir_modif")
    ident = choix(c, "Chatteur Un")
    check("modifier : voit la liste des chatteurs", bool(ident))
    check("modifier : change l'adresse d'un chatteur", payer(c, ident).status_code == 200 and adresse() == APRES)
    check("modifier : ouvre le rapport", c.get("/rapport-managers").status_code == 200)

    # baisse de niveau : « modifier » devient « voir »
    poser_fiches()
    poser_acces(voir=["dir_modif"])
    check("passe en « voir » : n'ecrit plus", payer(c, ident).status_code == 401 and adresse() == AVANT, adresse())
    check("passe en « voir » : voit encore", bool(choix(c, "Chatteur Un")))

    # retire de la liste, cookie toujours ouvert
    for depart in ("paiement", "page", "rapport"):
        poser_fiches()
        poser_acces(modifier=["dir_modif"])
        c = entrer("dir_modif")
        poser_acces()
        if depart == "paiement":
            r = payer(c, ident)
            check("retire : l'adresse du chatteur ne bouge pas", r.status_code == 401 and adresse() == AVANT,
                  (r.status_code, adresse()))
            r = c.post("/mes-revenus/capture", data={"voir": ident})
            check("retire : ni par une capture", r.status_code == 401, r.status_code)
        elif depart == "page":
            h = c.get("/mes-revenus?voir=" + ident).get_data(as_text=True)
            check("retire : la page redemande la connexion", "Recevoir le lien" in h and "Direction" not in h)
        else:
            check("retire : le rapport est ferme aussi, sans passer par Mes revenus",
                  c.get("/rapport-managers").status_code == 401)
        check(f"retire ({depart}) : le niveau quitte le cookie", not niveau_cookie(c), niveau_cookie(c))

    print("\n3) Le manager par son role Discord")
    c = entrer("man_role")
    check("manager : entre et voit", bool(choix(c, "Chatteur Un")) and c.get("/rapport-managers").status_code == 200)
    check("manager : ne modifie pas", payer(c, ident).status_code == 401 and adresse() == AVANT)
    for panne in ("membres", "roles"):
        garde, ETAT[panne] = ETAT[panne], None
        check(f"Discord illisible ({panne}) : le manager garde son acces",
              c.get("/rapport-managers").status_code == 200 and niveau_cookie(c) == "voir")
        ETAT[panne] = garde
    poser_acces(modifier=["dir_modif"])
    c2 = entrer("dir_modif")
    poser_acces()
    ETAT["membres"] = None
    check("Discord illisible : un « modifier » retire n'ecrit pas",
          payer(c2, ident).status_code == 401 and adresse() == AVANT)
    ETAT["membres"] = [dict(m, roles=[]) for m in MEMBRES]
    check("role retire : le manager perd le rapport", c.get("/rapport-managers").status_code == 401)
    check("role retire : et la liste", not choix(c, "Chatteur Un"))
    ETAT["membres"] = MEMBRES

    print("\n4) La liste du code, sans fichier")
    FICHIER_ACCES.unlink()
    check("kiah0569 (parti le 22/12) n'a plus de niveau", mr.niveau_staff("kiah0569") == "")
    check("les trois autres modifient toujours",
          all(mr.niveau_staff(p) == "modifier" for p in ("yous1m", "boya02_0", "andeye7")))
    check("un « voir » du code voit toujours", mr.niveau_staff("ozen2.8") == "voir")

    print("\n5) La page sans connexion")
    h = app.test_client().get("/mes-revenus").get_data(as_text=True)
    check("anonyme : aucun identifiant Discord", U_CHAT not in h and "cdn.discordapp.com" not in h)
    check("anonyme : une ligne grisee par chatteur, et le formulaire",
          h.count("<span class='photo'></span>") == 2 and "Recevoir le lien" in h, h.count("<span class='photo'>"))
    admin = app.test_client()
    with admin.session_transaction() as s:
        s["auth"], s["username"], s["role"] = True, "boss", "owner"
    h = admin.get("/mes-revenus").get_data(as_text=True)
    check("admin du site : liste et photos comme avant", "cdn.discordapp.com" in h and "Chatteur Un" in h)
    check("admin du site : modifie toujours",
          payer(admin, ident).status_code == 200 and adresse() == APRES)
finally:
    os.chdir(ICI)
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\n{len(OK)} OK / {len(KO)} ECHEC(S)")
sys.exit(1 if KO else 0)
