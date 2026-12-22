# -*- coding: utf-8 -*-
"""Onglet « Tenues » du site (tenues_site.py), par le vrai create_app().

    python tests_tenues_site.py
"""
import io
import sys
import tempfile
import zipfile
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
td.REGISTRE, ts.CACHE = tmp / "r.json", tmp / "vues"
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
noms = [h.index(f'id="tns-m-{m}"') for m in ("alicia", "amelia", "emma", "julia", "lola", "sarah")]
check("un bouton par model, dans l'ordre", noms == sorted(noms) and h.count('name="tns-model"') == 6)
check("la tête et le prénom, sans cœur", 'onerror="this.remove()">Emma</label>' in h and not any(c in h for c in "💜💛💙🩵🧡🩷"))
check("la date de livraison sur chaque photo, comme dans la Bibliothèque",
      h.count('<span class="card-date-badge">1 oct.</span>') == 4 + 4 and "1 oct. 2026" in h)
check("sans date connue : rien d'inventé", [ts._date(x) for x in (None, "", "2026", "2026-13-01")] == [""] * 4)
check("avec la tête de chaque model", all(f'src="/identity/avatar/{m}"' in h for m in ts.MODELS))
check("jamais de « All »", not __import__("re").search(r">\s*(All|Tous|Toutes|Tout)\s*<", h))
check("Emma ouverte d'office, les autres prêtes et vides",
      h.count('name="tns-model"') == 6 and 'id="tns-m-emma" checked' in h and h.count(" checked") == 2
      and h.count(ts.T["en"]["vide"]) + h.count(ts.T["fr"]["vide"]) == 5 + 2)
check("un doublon n'est pas montré", "idE" not in h)
check("aucune adresse du Drive", "google" not in h)
check("le rond de la Bibliothèque sur chaque photo, un « tout » par tenue",
      h.count('class="sel-cb"') == 4 + 4 and h.count('class="tns-t"') == h.count("<section>") > 0)
check("l'envoi vers MyPuls ne se montre pas et ne répond pas", '"envoi": []' in h
      and adm.get("/tenues/mypuls/dossiers?model=emma").status_code == 503
      and adm.post("/tenues/mypuls/envoyer", json={"model": "emma", "photos": ["idB"], "nouveau": "X"}).status_code == 503)
js = adm.get("/tenues/app.js")
check("le script est servi", js.status_code == 200)
import re
cles = set(re.findall(r"\bT\.(\w+)", js.get_data(as_text=True)))
check("chaque texte du script existe dans les deux langues", cles and all(cles <= set(ts.T_JS[x]) for x in ("fr", "en")))
v = lazy(client("va1", "va"))
check("un rôle restreint regarde seulement : ni rond ni script", "/tenues/photo/emma/idB" in v and "sel-cb" not in v and "<script" not in v)
page = adm.get("/").get_data(as_text=True)
check("l'entrée est dans le menu, une fois", page.count('id="tab-tenues"') == 1)
pos = [page.find(x) for x in ('id="grp-cloud"', 'id="tab-clouddrive"', '<div class="group" id="grp-vault">', 'id="tab-tenues"', 'id="grp-provault"')]
check("dans « Vault », juste sous la Bibliothèque", -1 not in pos and pos == sorted(pos)
      and page[pos[1]:pos[2]].count('class="group"') == 0 and page.count('id="grp-vault"') == 1)
menu = page[page.index('id="grp-cloud"'):page.index('id="grp-provault"')]
check("le menu reste bien fermé (autant de <div> que de </div>)",
      menu.count("<div") == menu.count("</div>"))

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

check("la lecture d'avance (HEAD) ne descend rien", adm.head("/tenues/photo/emma/idC").data == b"" and (ts.CACHE / "idC").is_file())
zip_ = lambda c, *ids: c.post("/tenues/telecharger", data={"model": "emma", "photo": list(ids)})
r = zip_(adm, "idC", "idB", "idD", "idB")
z = zipfile.ZipFile(io.BytesIO(r.data))
check("les photos cochées en un .zip, dans l'ordre affiché, sans double",
      z.namelist() == ["Rouge 1 - Feed 02.jpg", "Rouge 1 - Feed 10.jpg", "Rouge 1 - Push 01.jpg"] and z.testzip() is None)
check("ce sont les originaux", z.read("Rouge 1 - Feed 10.jpg") == _jpg(900))
check("le .zip porte un nom clair", "Emma - 3 photos.zip" in r.headers["Content-Disposition"])
check("photo inconnue, doublon écarté ou rien de coché : refusé",
      [zip_(adm, *i).status_code for i in (("idB", "autre"), ("idE",), ())] == [404] * 3)
check("rôle restreint : pas de .zip", zip_(client("va1", "va"), "idB").status_code == 403)
check("sans session : pas de .zip", zip_(client(), "idB").status_code in (302, 401, 403))

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.exit(1 if KO else 0)
