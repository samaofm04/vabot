# -*- coding: utf-8 -*-
"""Un interrupteur coupe reste coupe, dans tous les modules qui ecrivent a des
personnes. Le 31/12/2026 : effacer ou abimer le reglage RALLUMAIT la fonction,
la copie de secours (.prev) disait encore « allume » et safe_json.load la
remettait meme sur le disque. Rien ici ne touche data/ ni le reseau.
    python tests_interrupteurs.py
"""
import json
import sys
import tempfile
from pathlib import Path

import safe_json

TMP = Path(tempfile.mkdtemp())
OK, KO = 0, []


def verifier(nom, cond, detail=""):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(f"{nom} {detail}")


def essayer(lire):
    try:
        return lire()
    except Exception as e:                                # noqa: BLE001
        return f"plante ({type(e).__name__})"


def cas(module, fichier, allume, lire, eteint, faux_types=(), sans=None):
    """`allume` / `eteint` : le contenu des deux etats ; `lire()` -> allume ?
    `faux_types` : des valeurs qui ne doivent pas allumer ; `sans` : ce que la
    fonction doit dire quand rien n'a jamais ete regle."""
    fichier = Path(fichier)
    fichier.parent.mkdir(parents=True, exist_ok=True)
    prev = fichier.with_suffix(fichier.suffix + ".prev")

    def poser(contenu, copie):
        for _ in range(2):
            safe_json.write(fichier, copie, backup=True)
        fichier.unlink() if contenu is None else fichier.write_text(contenu, encoding="utf-8")

    casses = [("efface", None), ("abime", json.dumps(allume)[:-1]), ("vide", ""), ("liste", json.dumps([allume]))]
    casses += [(f"mauvais type {i + 1}", json.dumps(x)) for i, x in enumerate(faux_types)]
    for nom, contenu in casses:
        poser(contenu, allume)
        # Lu DEUX fois : la premiere lecture remettait la copie a la place du fichier.
        lus = [essayer(lire), essayer(lire)]
        verifier(f"{module}, reglage {nom}, copie allumee : coupe", lus == [False, False], lus)
        verifier(f"{module}, reglage {nom} : la lecture ne recree ni ne reecrit rien",
                 not fichier.exists() if contenu is None else fichier.read_text(encoding="utf-8") == contenu)
    poser(json.dumps(allume), eteint)
    verifier(f"{module}, fichier sain allume : allume", lire() is True)
    poser(json.dumps(eteint), allume)
    verifier(f"{module}, fichier sain coupe : coupe", lire() is False)
    if sans is not None:
        fichier.unlink()
        prev.unlink()
        verifier(f"{module}, jamais regle : {'allume' if sans else 'coupe'}", lire() is sans)
    return poser


# ─── proxeasy : les logins des proxys, dans les salons des VA ───
import proxeasy
proxeasy.ETAT = TMP / "proxeasy_salons.json"
P_ON = {"mode": "tous", "salons": {"101": {"messages": ["1"]}}, "alertes": {}}
P_OFF = {**P_ON, "mode": "arret"}
poser = cas("proxeasy", proxeasy.ETAT, P_ON, lambda: proxeasy.etat()["mode"] != "arret", P_OFF,
            ({**P_ON, "mode": ["tous"]}, {**P_ON, "mode": "Tous"}), sans=False)
poser(None, P_ON)
verifier("proxeasy efface : les messages deja postes sont repris de la copie", proxeasy.etat()["salons"] == P_ON["salons"])
VU = []
proxeasy.cle, proxeasy.services = lambda: "k", lambda k: VU.append("lu") or []
proxeasy.noter_test = lambda *a: None


def parcourir(d, bilan, servs, k):
    VU.append(d["mode"])
    proxeasy.ETAT.unlink(missing_ok=True)                 # il efface pendant le releve
    proxeasy._discord = lambda m, c, j=None, **k: {"id": "77", "content": (j or {}).get("content")}
    proxeasy._tenir(d, "102", 2529, ["hote", "port", "nom", "mdp"])   # le salon suivant se poste


PARCOURIR = proxeasy._parcourir
proxeasy._parcourir = parcourir
poser(json.dumps(P_ON), P_ON)
proxeasy.synchroniser()
verifier("proxeasy efface pendant un releve : la fin du releve ne rallume pas",
         VU == ["lu", "tous"] and proxeasy.etat()["mode"] == "arret", VU)


def parcourir_vrai(couper):
    """Trois salons ; le reglage est coupe pendant que le premier se poste."""
    POSTS = []

    def discord(m, c, j=None, **k):
        if c.endswith("/roles"):
            return []
        if c.endswith(f"/guilds/{proxeasy.SERVEUR}/channels"):
            return [{"id": str(200 + i), "type": 0, "name": f"proxyeasy-{i}-pe-{i}000"} for i in (1, 2, 3)]
        if m == "POST":
            POSTS.append(c)
            if couper:
                proxeasy.ETAT.unlink(missing_ok=True)
        return {"id": str(900 + len(POSTS))}
    proxeasy._discord = discord
    poser(json.dumps({**P_ON, "salons": {}}), {**P_ON, "salons": {}})
    proxeasy.synchroniser()
    return {c.split("/")[2] for c in POSTS}


proxeasy._parcourir, proxeasy._visibilite = PARCOURIR, lambda *a: (False, [])
proxeasy._lisible, proxeasy.identifiants = lambda s: True, lambda sid, k: ["h", "p", "n", "m"]
proxeasy.services = lambda k: [{"id": i * 1000, "status": "active"} for i in (1, 2, 3)]
verifier("proxeasy jamais coupe : les trois salons sont servis", parcourir_vrai(False) == {"201", "202", "203"})
servis = parcourir_vrai(True)
verifier("proxeasy coupe pendant le releve : les salons suivants ne recoivent rien", servis == {"201"}, servis)

# ─── recrutement_tg : reponses Telegram aux candidats, annonces a l'equipe ───
import recrutement_tg as rt
rt.DATA_DIR = TMP
rt.F_REGLAGES, rt.F_DISCORD, rt.F_TELEGRAM = TMP / "r.json", TMP / "d.json", TMP / "t.json"
R_ON = {"actif": True, "token": "123456:" + "x" * 35, "lien": "https://discord.gg/abc", "accueil": "Salut"}
R_OFF = {**R_ON, "actif": False}
VU = []
rt._tg = lambda *a, **k: VU.append(a[1]) or {}
rt._api = lambda *a, **k: VU.append(a) or (200, [])
rt._guilde = lambda: VU.append("guilde") or None


def r_lire():
    VU.clear()
    for f in (rt.tour_telegram, rt.tour_discord):
        try:
            f()
        except Exception:                                 # noqa: BLE001  le faux serveur ne va pas plus loin
            pass
    return bool(VU)


poser = cas("recrutement_tg", rt.F_REGLAGES, R_ON, r_lire, R_OFF, ({**R_ON, "actif": "oui"},), sans=False)
poser(None, R_ON)
verifier("recrutement_tg efface : le token et l'accueil sont repris de la copie",
         rt._lire(rt.F_REGLAGES) == {k: v for k, v in R_ON.items() if k != "actif"})
verifier("recrutement_tg efface : la page dit en pause", "Activer" in rt.page_html() and "Mettre en pause" not in rt.page_html())

# ─── watchdog_web : alertes en prive aux chatteurs, salons des managers ───
import watchdog_web as ww
ww.DOSSIER, ww.ENVOI, ww.DISCORD = TMP, TMP / "envoi.json", TMP / "bot.json"
W_ON = {"mode": "reel", "salon": "1" * 18, "envois": True}
W_BOT = {"token": "faux"}
poser = cas("watchdog", ww.ENVOI, W_ON, lambda: ww._mode_applique(ww._envoi(), W_BOT) == "reel", {**W_ON, "mode": "simulation"},
            ({**W_ON, "mode": ["reel"]}, {**W_ON, "mode": "Reel"}), sans=False)
poser(None, {**W_ON, "envois": False})
verifier("watchdog efface : le coupe-circuit coupe reste coupe, le salon est repris",
         ww._envoi()["envois"] is False and ww._envoi()["salon"] == "1" * 18)
poser(None, W_ON)
ww._ecrire_envoi(test="2" * 18)
verifier("watchdog efface, puis un autre reglage enregistre sur la page : toujours en simulation",
         ww._envoi()["mode"] == "simulation" and ww._envoi()["test"] == "2" * 18)

# ─── multi_appareils : coupe le chat des chatteurs, message a la direction ───
import multi_appareils as ma
ma.ETAT, ma.CONNUS = TMP / "multi.json", TMP / "connus.json"
M_ON = {**ma._etat_vide(), "couper": True, "tolerances": {"7": {"cles": ["a"], "jusqua": 9e12}}}
M_OFF = {**M_ON, "couper": False}
COUPES = []
ma.acces.equipe = lambda force=False: {10: {"name": "Un", "admin": False, "api": False, "accounts": {3106: ["MESSAGING"]}}}
ma.acces.couper = lambda uid, *a, **k: COUPES.append(uid) or {"faits": [3106], "echecs": []}
DEUX = {"ok": True, "membres": [{"userId": 10, "name": "Un", "role": "team", "devices": [
    {"key": "a", "ip": "1.1.1.1"}, {"key": "b", "ip": "2.2.2.2"}]}]}
ma.lire_direct = lambda frais=False: DEUX
poser = cas("multi_appareils", ma.ETAT, M_ON, lambda: bool(ma.charger()["couper"]), M_OFF, ({**M_ON, "couper": "non"},), sans=False)
poser(None, M_ON)
msgs = ma.tour(1000.0)
verifier("multi_appareils efface : un tour entier ne coupe personne", COUPES == [] and [m["genre"] for m in msgs] == ["signale"], (COUPES, msgs))
verifier("multi_appareils efface : les appareils toleres sont repris de la copie", "7" in ma.charger()["tolerances"])
poser(json.dumps(M_ON), M_ON)


def eteindre_pendant(frais=False):
    ma.ETAT.unlink()
    return {"ok": True, "membres": []}


ma.lire_direct = eteindre_pendant
ma.tour(2000.0)
verifier("multi_appareils efface pendant un tour : la fin du tour ne rallume pas", not ma.charger()["couper"])

COUPES.clear()
ma.lire_direct = lambda frais=False: ma.ETAT.unlink() or DEUX
poser(json.dumps({**M_ON, "tolerances": {}}), M_ON)
msgs = ma.tour(3000.0)
verifier("multi_appareils efface pendant la lecture de MyPuls : personne n'est coupe", COUPES == [], COUPES)

# ─── onboarding_discord : le plan d'arrivee, dans le salon des VA ───
import onboarding_discord as od
od.CONFIG_FICHIER, od.ETAT_FICHIER = TMP / "onb.json", TMP / "onb_etat.json"
O_ON = {"actif": True, "salon": "123"}
poser = cas("onboarding_discord", od.CONFIG_FICHIER, O_ON, od.actif, {**O_ON, "actif": False}, ({**O_ON, "actif": "non"},), sans=False)
poser(None, O_ON)
verifier("onboarding_discord efface : rien n'est publie", od.publier()["rates"] == ["pont désactivé (data/onboarding_discord.json)"])

# ─── infloww_liens : le tableau des liens, dans son salon Discord ───
import infloww_liens as il
il.CONFIG_FICHIER, il.ETAT_FICHIER = TMP / "il.json", TMP / "il_etat.json"
I_ON = {"discord_actif": True}
cas("infloww_liens", il.CONFIG_FICHIER, I_ON, il.discord_actif, {"discord_actif": False}, ({"discord_actif": "true"},), sans=False)

# ─── noms_equipe : la liste des VA, dans le salon du POLE IG ───
import noms_equipe as ne
ne.ETAT = TMP / "noms.json"
N_ON = {"racines": {"5": "Odin"}, "pole": {"ouvert": True, "salon": "9", "noms": {"5": True}}}
N_OFF = {**N_ON, "pole": {**N_ON["pole"], "ouvert": False}}
poser = cas("noms_equipe", ne.ETAT, N_ON, lambda: bool(ne.etat()["pole"].get("ouvert")), N_OFF, ({**N_ON, "pole": {**N_ON["pole"], "ouvert": "non"}},), sans=False)
poser(None, N_ON)
verifier("noms_equipe efface : les noms et le salon sont repris de la copie", ne.nom_pole("5") == "Odin" and ne.etat()["pole"]["salon"] == "9")
ne.noter_proposes({"6": "Paul"})
verifier("noms_equipe : le bot reecrit le fichier, la liste reste coupee", not ne.etat()["pole"].get("ouvert") and ne.ETAT.exists())

# ─── cogs/clickrecap : le recap des clics de chaque nuit, chez chaque VA ───
from cogs import clickrecap as cr
cr._CFG_FILE = TMP / "clickrecap.json"
cas("clickrecap", cr._CFG_FILE, {"auto": True}, cr._auto_enabled, {"auto": False}, ({"auto": "false"},), sans=True)

for f in (cr._CFG_FILE, cr._CFG_FILE.with_suffix(".json.prev")):
    f.unlink(missing_ok=True)
cr._set_auto(False)
cr._CFG_FILE.unlink()
verifier("clickrecap coupe UNE seule fois, puis efface : reste coupe", cr._auto_enabled() is False)

# ─── sessions_voc : bilan et session en direct, dans leurs salons ───
import sessions_voc as sv
sv.FICHIER_CFG = TMP / "sessions_cfg.json"
S_ON = {"sessions": [], "categorie": "vocal", "direct_actif": True, "resume_actif": True}


def s_lire():
    sv._CACHE.update(sig=None, data=None)
    c = sv.config()
    return c["direct_actif"] or c["resume_actif"]


poser = cas("sessions_voc", sv.FICHIER_CFG, S_ON, s_lire, {**S_ON, "direct_actif": False, "resume_actif": False},
            ({**S_ON, "direct_actif": "false", "resume_actif": "false"},), sans=True)
poser(None, S_ON)
verifier("sessions_voc efface : les autres reglages sont repris de la copie", not s_lire() and sv.config()["categorie"] == "vocal")

for f in (sv.FICHIER_CFG, sv.FICHIER_CFG.with_suffix(".json.prev")):
    f.unlink(missing_ok=True)
sv.ecrire_config({**S_ON, "direct_actif": False, "resume_actif": False})
sv.FICHIER_CFG.unlink()
verifier("sessions_voc coupe UNE seule fois, puis efface : reste coupe", s_lire() is False)

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
