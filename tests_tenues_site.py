# -*- coding: utf-8 -*-
"""Onglet « Tenues » du site (tenues_site.py), par le vrai create_app().

    python tests_tenues_site.py
"""
import io
import sys
import tempfile
from pathlib import Path

import safe_json
import tenues_drive as td
import tenues_site as ts

OK = KO = 0


def check(nom, cond):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom)


tmp = Path(tempfile.mkdtemp())
td.REGISTRE, ts.CACHE, ts.DESACTIVEES = tmp / "r.json", tmp / "vues", tmp / "desactivees.json"
# la table des créatrices (le « + ») : jamais celle du vrai data/. Deux
# créatrices US ajoutées comme par le « + » : Mia, dont le dossier Drive et les
# livraisons s'appellent « valeria », et Nina.
import json
import marche
import models_vault as mv
mv.FICHIER, mv.PHOTOS = tmp / "models_vault.json", tmp / "models_vault"
safe_json.write(mv.FICHIER, {"models": mv.BASE + [
    {"cle": "mia", "nom": "Mia", "livraisons": "valeria", "comptes": [{"plateforme": "onlyfans", "pseudo": "Mia", "mypuls": 5001}]},
    {"cle": "nina", "nom": "Nina", "comptes": [{"plateforme": "onlyfans", "pseudo": "Nina", "mypuls": 5002}]}]})
_mk = safe_json.load(marche.FICHIER, {}) or {}
marche.FICHIER = tmp / "identity_market.json"
safe_json.write(marche.FICHIER, {**_mk, "mia": "us", "nina": "us"})
marche._CACHE.update(sig=None, data={})
MODELS = tuple(e["livraisons"] for e in mv.toutes())
import web_upload as w
from PIL import Image

lus = []


def _jpg(cote):
    b = io.BytesIO()
    Image.new("RGB", (cote, cote), "red").save(b, "JPEG")
    return b.getvalue()


class Sess:
    def get(self, url, params=None, timeout=0):
        lus.append(url.rsplit("/", 1)[1])
        r = type("R", (), {})()
        r.status_code, r.content, r.text = 200, _jpg(900), ""
        r.json = lambda: {"id": "x", "name": "x.jpg", "mimeType": "image/jpeg", "size": "9"}
        return r


td.gdrive_sync._session_thread = lambda: Sess()


def s(cat, nom, tenue):
    return {"cat": cat, "recu": "2026-10-01", "nom": nom, "tenue": tenue, "copie": "copie-" + nom[:3]}


w._load_web_users = lambda: {"admin": {"role": "admin", "password": "x"}, "va1": {"role": "va", "password": "x"},
                             "chat1": {"role": "chatter", "password": "x"}}
w._load_role_definitions = lambda: {"va": {"permissions": {"tenues": {"enabled": True}}}}
app = w.create_app()


def client(nom=None, role="admin"):
    c = app.test_client()
    if nom:
        with c.session_transaction() as se:
            se["auth"] = True
            se["username"] = nom
            se["role"] = role
    return c


adm = client("admin")
lazy = lambda c: c.get("/?lazy=tenues", headers={"X-Tab-Ajax": "1"}).get_data(as_text=True)
check("sans registre : l'écran le dit", ts.T["en"]["vide"] in lazy(adm) or ts.T["fr"]["vide"] in lazy(adm))
safe_json.write(td.REGISTRE, {"emma": {"tenues": {}, "sources": {
    "idA": s("Feed", "Autre - Feed 01.jpg", "Autre"), "idB": s("Feed", "Rouge 1 - Feed 10.jpg", "Rouge 1"),
    "idC": s("Feed", "Rouge 1 - Feed 02.jpg", "Rouge 1"), "idD": s("Push", "Rouge 1 - Push 01.jpg", "Rouge 1"),
    "idE": {"cat": "Feed", "recu": "2026-10-01", "double": "idB"}}}})
h = lazy(adm)
check("quatre onglets, dans l'ordre, avec leur nombre",
      [x in h for x in ("Feed <span>3<", "Push <span>1<", "Stories <span>0<", "Día a día <span>0<")] == [True] * 4)
rang = [h.index(f"/tenues/photo/emma/{i}?") for i in ("idC", "idB", "idA", "idD")]
check("une tenue à la suite, 2 avant 10, « Autre » à la fin", rang == sorted(rang))
perso = h[h.index("Día a día <span>0<"):]
check("« Personnalisé » : Feed, Push et Stories ensemble", "<span>4</span></label>" in perso and h.count('name="tns-emma"') == 5)
bloc = h[h.rindex("<h3>Rouge 1"):]
check("une tenue y montre son Feed puis son Push, puis « Autre »",
      [bloc.index(f"emma/{i}?") for i in ("idC", "idB", "idD", "idA")] == sorted(bloc.index(f"emma/{i}?") for i in "idC idB idD idA".split())
      and "<h3>Rouge 1<span>3</span>" in bloc[:40])
noms = [h.index(f'id="tns-m-{m}"') for m in ("alicia", "amelia", "emma", "julia", "lola", "valeria", "nina", "sarah")]
check("un bouton par model, dans l'ordre des prénoms", noms == sorted(noms) and h.count('name="tns-model"') == 8)
check("Valeria des livraisons montrée Mia, son prénom",
      'onerror="this.remove()">Mia</label>' in h and ">Valeria</label>" not in h)
check("la tête et le prénom, sans cœur", 'onerror="this.remove()">Emma</label>' in h and not any(c in h for c in "💜💛💙🩵🧡🩷"))
check("la date de livraison sur chaque photo, comme dans la Bibliothèque",
      h.count('<span class="card-date-badge">1 oct.</span>') == 4 + 4 and "1 oct. 2026" in h)
check("sans date connue : rien d'inventé", [ts._date(x) for x in (None, "", "2026", "2026-13-01")] == [""] * 4)
check("avec la tête de chaque model", all(f'src="/identity/avatar/{m}"' in h for m in MODELS))
check("jamais de « All »", not __import__("re").search(r">\s*(All|Tous|Toutes|Tout)\s*<", h))
check("Emma ouverte d'office, les autres prêtes et vides",
      h.count('name="tns-model"') == 8 and 'id="tns-m-emma" checked' in h and h.count(" checked") == 2
      and h.count(ts.T["en"]["vide"]) + h.count(ts.T["fr"]["vide"]) == 7 + 2)
# le drapeau du haut du site (cookie va_market, celui de la Bibliothèque)
check("chaque bouton porte son marché : Mia et Nina US, les autres FR",
      {m: ts.marche_de(m) for m in MODELS} == {"alicia": "fr", "amelia": "fr", "emma": "fr", "julia": "fr", "nina": "us",
                                                  "lola": "fr", "valeria": "us", "sarah": "fr"}
      and 'for="tns-m-valeria" data-marche="us">' in h and 'for="tns-m-emma" data-marche="fr">' in h)
_cache = lambda x, m: f'for="tns-m-{m}" data-marche="{ts.marche_de(m)}" style="display:none">' in x
# set_cookie, pas un en-tête Cookie : celui-là remplaçait aussi la session
adm.set_cookie("va_market", "us")
hu = lazy(adm)
check("drapeau US : seulement Mia et Nina, la première ouverte",
      all(_cache(hu, m) for m in ("alicia", "amelia", "emma", "julia", "lola", "sarah"))
      and not _cache(hu, "valeria") and not _cache(hu, "nina") and 'id="tns-m-valeria" checked' in hu)
adm.set_cookie("va_market", "fr")
hf = lazy(adm)
adm.delete_cookie("va_market")
check("drapeau FR : plus de Mia ni de Nina, Emma (la seule avec des photos) ouverte",
      _cache(hf, "valeria") and _cache(hf, "nina") and not _cache(hf, "emma") and 'id="tns-m-emma" checked' in hf)
check("sans drapeau : toutes", not any(_cache(h, m) for m in MODELS) and h.count("data-marche=") == len(MODELS))
check("un doublon n'est pas montré", "idE" not in h)
check("aucune adresse du Drive", "google" not in h)
check("le rond de la Bibliothèque sur chaque photo, un « tout » par tenue",
      h.count('class="sel-cb"') == 4 + 4 and h.count('class="tns-t">') == h.count("<section data-tenue=") > 0)
check("glisser : chaque photo se prend, chaque tenue dit son nom, le lien et l'image ne se tirent pas seuls",
      h.count('class="tns-v" draggable="true"') == 4 + 4 and "<section>" not in h
      and h.count('draggable="false"><img') == h.count('draggable="false" loading') == 4 + 4)
check("glisser : rien pour les autres rôles", 'draggable="true"' not in ts.rendu_html("fr") and 'data-tenue="' not in ts.rendu_html("fr"))
check("un « tout » par partie, seulement là où la tenue en a plusieurs",
      h.count('class="tns-t" data-cat="Feed"') == h.count('class="tns-t" data-cat="Push"') == 1
      and h.count('class="tns-v" draggable="true" data-cat="Push"') == 2)
r = adm.get("/tenues/mypuls/dossiers?model=emma")
# les créatrices ajoutées par le « + » reçoivent aussi les envois, vers leur compte
check("MyPuls pas branché : le bouton se montre, rien ne part, et il sait quoi dire", '"envoi": ["alicia", "amelia", "emma", "julia", "lola", "nina", "valeria"]' in h
      and r.status_code == 503 and r.json["bloque"] in ("code", "essai")
      and adm.post("/tenues/mypuls/envoyer", json={"model": "emma", "photos": ["idB"], "nouveau": "X"}).status_code == 503)
js = adm.get("/tenues/app.js")
check("le script est servi", js.status_code == 200)
import re
cles = set(re.findall(r"\bT\.(\w+)", js.get_data(as_text=True)))
check("chaque texte du script existe dans les deux langues", cles and all(cles <= set(ts.T_JS[x]) for x in ("fr", "en")))
v = lazy(client("va1", "va"))
check("un rôle restreint regarde seulement : la vue en grand, ni rond ni envoi", "/tenues/photo/emma/idB" in v
      and "sel-cb" not in v and '"envoi": []' in v and client("va1", "va").get("/tenues/app.js").status_code == 200)
check("un clic n'ouvre jamais un autre onglet", 'target="_blank"' not in h + v)
page = adm.get("/").get_data(as_text=True)
check("l'entrée est dans le menu, une fois", page.count('id="tab-tenues"') == 1)
pos = [page.find(x) for x in ('id="grp-cloud"', 'id="tab-clouddrive"', '<div class="group" id="grp-vault">', 'id="tab-tenues"', 'id="grp-provault"')]
check("dans « Vault », juste sous la Bibliothèque", -1 not in pos and pos == sorted(pos)
      and page[pos[1]:pos[2]].count('class="group"') == 0 and page.count('id="grp-vault"') == 1)
menu = page[page.index('id="grp-cloud"'):page.index('id="grp-provault"')]
check("le menu reste bien fermé (autant de <div> que de </div>)",
      menu.count("<div") == menu.count("</div>"))

# les personnes sur chaque photo (personnes_photos.py), avant l'envoi au vault
import personnes_photos as pp
pp.FICHIER = tmp / "personnes.json"
check("chaque photo porte son id, pour l'avertissement « 2 personnes »", all(f'data-id="{i}">' in h for i in ("idA", "idB", "idC", "idD")))
pp._CACHE = {"idB": {"v": pp.VERSION, "md5": "", "n": 2}, "idC": {"v": pp.VERSION, "md5": "", "n": 1},
             "idA": {"v": pp.VERSION, "md5": "", "essais": pp.ESSAIS_MAX, "raison": "illisible (OSError)"}}
r = adm.get("/tenues/personnes?model=emma")
check("les personnes de chaque photo : 2, 1, non analysée, et celle pas encore vue",
      r.status_code == 200 and r.json["p"]["idB"] == 2 and r.json["p"]["idC"] == 1 and r.json["p"]["idA"].startswith("illisible")
      and "idD" in r.json["p"] and not isinstance(r.json["p"]["idD"], int) and r.json["alerte"] == 2 and "idE" not in r.json["p"])
check("celle pas encore vue est mise en tête de la file, sans rien lancer sur une copie", list(pp._FILE)[:1] == ["idD"] and pp._FIL is None)
check("les personnes : un rôle sans l'onglet est refusé", client("chat1", "chatter").get("/tenues/personnes?model=emma").status_code == 403)
pp._FILE.clear()

r = adm.get("/tenues/photo/emma/idB?vignette=1")
check("vignette réduite", r.status_code == 200 and max(Image.open(io.BytesIO(r.data)).size) == ts.COTE)
n = len(lus)
adm.get("/tenues/photo/emma/idB?vignette=1")
check("lue une seule fois sur le Drive", len(lus) == n)
r = adm.get("/tenues/photo/emma/idB")
check("la photo entière est l'original, octet pour octet", r.data == _jpg(900) and r.mimetype == "image/jpeg")
n = len(lus)
check("hors du registre : refusé sans toucher au Drive",
      [adm.get(u).status_code for u in ("/tenues/photo/emma/autre", "/tenues/photo/lola/idB", "/tenues/photo/emma/idE")]
      == [404] * 3 and len(lus) == n)
check("sans session : refusé", client().get("/tenues/photo/emma/idB").status_code in (302, 401, 403))

check("rôle sans l'onglet : refusé", client("chat1", "chatter").get("/tenues/photo/emma/idB").status_code == 403)
check("rôle avec l'onglet : permis", client("va1", "va").get("/tenues/photo/emma/idB").status_code == 200)

check("plus de téléchargement", adm.post("/tenues/telecharger", data={"model": "emma", "photo": "idB"}).status_code in (404, 405)
      and "telecharger" not in js.get_data(as_text=True))

# --- déplacer des photos cochées vers une autre tenue (tenues_fusion)
import tenues_fusion as tf
tf.DEPLACEMENTS = tmp / "deplacements.json"
check("chaque model a ses tenues de destination, Autre et Sans tenue à la fin",
      '"cibles": {"emma": ["Rouge 1", "Autre", "Sans tenue"]' in lazy(adm))
corps = {"model": "emma", "photos": ["idA"], "vers": "Rouge 1"}
check("déplacer : accès complet seulement", client("va1", "va").post("/tenues/deplacer", json=corps).status_code == 403
      and client().post("/tenues/deplacer", json=corps).status_code == 401)
r = adm.post("/tenues/deplacer", json=corps)
check("copie du site sans tri : refusé, rien en file", r.status_code == 503 and "tri" in r.json["erreur"]
      and not tf.DEPLACEMENTS.exists())
td._FIL = type("Fil", (), {"is_alive": lambda self: True})()
vrai_resultat, tf.resultat = tf.resultat, lambda d: {"ok": True, "vers": "Rouge 1", "renommées": 1}
r = adm.post("/tenues/deplacer", json=corps)
f = safe_json.load(tf.DEPLACEMENTS)
check("la demande part au tri, avec qui l'a faite", r.status_code == 200 and r.json["fait"]["renommées"] == 1
      and [(x["photos"], x["vers"], x["par"]) for x in f["file"]] == [(["idA"], "Rouge 1", "admin")] and tf.REVEIL.is_set())
for faux, quoi in (({**corps, "vers": "Bleu 9"}, "tenue inconnue"), ({**corps, "photos": ["idE"]}, "doublon non montré"),
                   ({**corps, "photos": ["idB"]}, "déjà dans la tenue"), ({**corps, "photos": []}, "rien de coché")):
    r = adm.post("/tenues/deplacer", json=faux)
    check(f"refusé avec une phrase : {quoi}", r.status_code == 400 and r.json["erreur"])
check("une nouvelle tenue est permise", adm.post("/tenues/deplacer", json={**corps, "vers": "+"}).status_code == 200)
# --- l'ordre dans une tenue, en glissant (tenues_fusion.demander_ordre)
ordre = {"model": "emma", "photos": ["idB", "idC", "idD"]}
check("ordre : accès complet seulement", client("va1", "va").post("/tenues/ordre", json=ordre).status_code == 403
      and client().post("/tenues/ordre", json=ordre).status_code == 401)
tf.resultat = lambda d: {"ok": True, "ordre": True, "vers": "Rouge 1", "renommées": 2}
r = adm.post("/tenues/ordre", json=ordre)
f = safe_json.load(tf.DEPLACEMENTS)
dem = r.json["demande"]
tf.resultat = vrai_resultat
r2 = adm.get("/tenues/fait?demande=" + dem)
check("suivi d'une demande : connue tant qu'elle attend, refusé aux autres rôles",
      r2.status_code == 200 and r2.json["fait"] is None and r2.json["connue"] is True
      and adm.get("/tenues/fait?demande=zzz").json["connue"] is False
      and client("va1", "va").get("/tenues/fait?demande=" + dem).status_code == 403)
f0 = safe_json.load(tf.DEPLACEMENTS)
f0.setdefault("faits", {})[dem] = {"ok": True, "ordre": True, "renommées": 2, "noms": {"idB": "Rouge 1 - Feed 01.jpg"}}
safe_json.write(tf.DEPLACEMENTS, f0)
check("suivi d'une demande : ce que le tri a fait, avec les nouveaux noms", adm.get("/tenues/fait?demande=" + dem).json["fait"]["noms"] == {"idB": "Rouge 1 - Feed 01.jpg"})
tf.resultat = lambda d: {"ok": True, "ordre": True, "vers": "Rouge 1", "renommées": 2}
check("ordre : la demande part au tri, dans son ordre", r.status_code == 200 and r.json["fait"]["renommées"] == 2
      and f["file"][-1]["photos"] == ["idB", "idC", "idD"] and f["file"][-1]["ordre"] is True and f["file"][-1]["par"] == "admin")
for faux, quoi in (({**ordre, "photos": ["idB"]}, "une seule photo"), ({**ordre, "photos": ["idA", "idB"]}, "deux tenues"),
                   ({**ordre, "photos": ["idB", "idE"]}, "doublon non montré")):
    r = adm.post("/tenues/ordre", json=faux)
    check(f"ordre refusé avec une phrase : {quoi}", r.status_code == 400 and r.json["erreur"])
check("rien n'est réordonné d'office : le registre n'a aucune place choisie",
      not any("rang" in x for x in (safe_json.load(td.REGISTRE)["emma"]["sources"]).values()))
tf.resultat, td._FIL = vrai_resultat, None
r = adm.post("/tenues/deplacer", json=corps)
check("le serveur ne dit jamais « fait » à tort", r.status_code == 503 and adm.post("/tenues/ordre", json=ordre).status_code == 503)

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
