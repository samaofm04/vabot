# -*- coding: utf-8 -*-
"""Un texte ecrit par quelqu'un d'autre (note d'un VA, surnom Discord, nom de
fichier du Drive, titre de groupe Telegram) reste du TEXTE sur le site.

    python tests_textes_pieges.py

Les vrais ecrans, rendus par create_app(), relus comme un navigateur : l'arbre
HTML d'abord, puis le JavaScript des boutons lance par node. Tout se passe dans
un dossier temporaire, et le reseau est coupe.
"""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.chdir(tempfile.mkdtemp())          # data/ est relatif : jamais le vrai


def _coupe(*a, **k):
    raise OSError("reseau coupe pendant ce test")


socket.create_connection = socket.getaddrinfo = _coupe

OK = KO = 0


def check(nom, cond):
    global OK, KO
    OK, KO = OK + bool(cond), KO + (not cond)
    print(("  ✅ " if cond else "  ❌ ") + nom)


class Arbre(HTMLParser):
    """Balises et attributs tels que le navigateur les lit (entites decodees)."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.balises, self.scripts, self._s = [], [], False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.balises.append((tag, dict(attrs)))
        self._s = tag == "script" and "json" not in (dict(attrs).get("type") or "")
        if self._s:
            self.scripts.append("")

    def handle_endtag(self, tag):
        self._s = False

    def handle_data(self, d):
        if self._s:
            self.scripts[-1] += d
        elif self.balises:
            a = self.balises[-1][1]
            a["_texte"] = a.get("_texte", "") + d

    def tous(self, **voulu):
        return [a for _t, a in self.balises
                if all((a.get(k.replace("_", "-").strip("-")) or "") == v for k, v in voulu.items())]


def node(js):
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {"erreur": r.stderr[-400:]}


def clic(attrs, evenement, noms, avant=""):
    """Joue l'attribut on… : les appels recus, et « PIEGE » si alert() part."""
    data = {re.sub(r"-(\w)", lambda m: m[1].upper(), k[5:]): v for k, v in attrs.items() if k.startswith("data-")}
    bouchons = "".join(f"function {n}(...a){{out.push([{json.dumps(n)}, ...a.filter(x => x !== moi)])}}" for n in noms)
    return node("const out=[]; const alert=()=>out.push(['PIEGE']);"
                f"const moi={{dataset:{json.dumps(data)}, checked:true, querySelector:()=>({{}})}};"
                f"const event={{stopPropagation(){{}}}};{avant}{bouchons}"
                f"new Function('event', 'alert', {json.dumps(','.join(noms) or '_')}, {json.dumps(attrs.get(evenement) or '')})"
                f".call(moi, event, alert{''.join(',' + n for n in noms)}); console.log(JSON.stringify(out))")


def fonction(code, nom):
    """La source d'une fonction JS de la page."""
    d = re.search(r"(async )?function " + nom + r"\b", code).start()
    i, n = code.index("{", d), 0
    for j in range(i, len(code)):
        n += {"{": 1, "}": -1}.get(code[j], 0)
        if not n:
            return code[d:j + 1]


def scripts_valides(arbre):
    for s in arbre.scripts:
        f = Path("rendu.js")
        f.write_text(s, encoding="utf-8")
        if subprocess.run(["node", "--check", str(f)], capture_output=True).returncode:
            return False
    return bool(arbre.scripts)


import chatting
import dashboard_cache
import jailbreak as jb
import planning_roles
# ce cache-la se range a cote du code, pas dans le dossier courant :
# le poser avant l'import de web_upload, qui sinon l'ouvre
dashboard_cache._STORE = dashboard_cache.SnapshotStore(Path("data/dashboard_snapshots"), "banc")
import web_upload as w

w._load_web_users = lambda: {"admin": {"role": "admin", "password": "x"}}
w._lancer_rangement_planning_en_fond = lambda *a, **k: None
dossier = w.IDENTITIES_DIR / "emma" / "posts"
dossier.mkdir(parents=True)
PIEGE_F = "x' onmouseover='alert(1)' y.jpg"
PIEGE_G = 'z"+alert(1)+".jpg'
PIEGE_B = "x'><img src=x onerror=alert(1)>.jpg"
NORMAL_F = "été à l’île #plage 😀.jpg"
APOS_F = "l'été & moi.jpg"
for n in (PIEGE_F, PIEGE_G, PIEGE_B, NORMAL_F, APOS_F):
    (dossier / n).write_bytes(b"\xff\xd8\xff")
app = w.create_app()
c = app.test_client()
with c.session_transaction() as se:
    se.update(auth=True, username="admin", role="admin")


def ecran(url):
    r = c.get(url, headers={"X-Tab-Ajax": "1"})
    assert r.status_code == 200, (url, r.status_code)
    return Arbre(r.get_data(as_text=True))


print("— Comptes : la note d'un VA")
NOTE = "'+alert('XSS note VA')+'"
NORMALE = "C'est l'été 😀 : dis \"oui\" & <rien> \\ &quot;fin&quot;\nligne 2"
jb.add_account("emma", "compte.piege", password=NOTE, email=NOTE, two_fa=NOTE, notes=NOTE, va="Rina")
jb.add_account("emma", "compte.normal", password="p'w\"d", email="a@b.fr", notes=NORMALE, va="Rina")
jb.add_account("emma", "o'pseudo", notes="", va="Rina")
VA_APOS, VA_PIEGE = "N'Dri", "x');alert(1);('"
jb.add_va("emma", VA_APOS)
jb.add_va("emma", VA_PIEGE)
page = ecran("/?lazy=jailbreak")
code = "\n".join(page.scripts)
check("les scripts de la page passent node --check", scripts_valides(page))
crayons = [a for a in page.tous(title="Editer") if "jbOpenEditModal" in (a.get("onclick") or "")]
check("un crayon par compte", len(crayons) == 3)
DOM = ("const champs={}; const document={getElementById:i=>champs[i]=champs[i]||{classList:{add(){}},focus(){}}};"
       "const setTimeout=()=>{}, console_=console, jbToggle2FAValidate=()=>{};")
vus = {}
for a in crayons:
    data = {"compte": a.get("data-compte")}
    r = node(DOM + "let piege=false; const alert=()=>{piege=true};" + fonction(code, "jbOpenEditModal")
             + f"const moi={{dataset:{json.dumps(data)}}}, event={{stopPropagation(){{}}}};"
             f"let faute=''; try{{ new Function('event','alert','jbOpenEditModal',{json.dumps(a['onclick'])}).call(moi,event,alert,jbOpenEditModal) }}catch(e){{faute=String(e)}}"
             "const v=i=>(champs['jb-modal-'+i]||{}).value;"
             "console.log(JSON.stringify({piege,faute,ident:v('identity'),u:v('username'),n:v('notes'),p:v('password'),m:v('email'),t:v('two-fa')}))")
    vus[r.get("u") or a["onclick"][:40]] = r
check("note piegee : rien ne s'execute au clic sur le crayon", len(vus) == 3 and not any(r.get("piege") or r.get("faute") or r.get("erreur") for r in vus.values()))
p = vus.get("compte.piege", {})
check("elle s'affiche telle quelle dans la fenetre", [p.get(k) for k in "nmpt"] == [NOTE] * 4)
n = vus.get("compte.normal", {})
check("note normale (apostrophe, emoji, guillemets, 2 lignes) : intacte",
      n.get("n") == NORMALE and n.get("p") == "p'w\"d" and n.get("m") == "a@b.fr" and n.get("ident") == "emma")
sup = [clic(a, "onclick", ["jbRemoveAccount"]) for _t, a in page.balises if (a.get("onclick") or "").startswith("jbRemoveAccount(")]
check("supprimer : le bon compte, apostrophe comprise",
      sorted(x[0][3] for x in sup if isinstance(x, list)) == ["compte.normal", "compte.piege", "o'pseudo"]
      and all(len(x) == 1 and x[0][1] == "emma" for x in sup))
GESTES_VA = ["jbScrapeScope", "jbOpenAddModal", "jbOpenBulkModal", "jbRemoveVa"]
faits = [clic(a, "onclick", GESTES_VA) for _t, a in page.balises if (a.get("onclick") or "").split("(")[0] in GESTES_VA]
check("les boutons d'un VA : le bon nom, apostrophe comprise, et rien d'autre",
      all(isinstance(x, list) and len(x) == 1 for x in faits)
      and all([g, "emma", v] in [x[0] for x in faits] for g in GESTES_VA for v in ("Rina", VA_APOS, VA_PIEGE)))

print("— Planning chatteurs")
SURNOM = "1'><img src=x onerror=alert(1)>"
check("le surnom piege tient dans Discord et n'est pas nettoye avant", len(SURNOM) <= 32 and planning_roles.nom_propre(SURNOM) == SURNOM)
NOM_EDT = 'MYM d\'été" onmouseover="alert(2)<img src=x onerror=alert(6)>'
edt = chatting.create_edt(NOM_EDT)
mgr = chatting.create_edt("Managers d'ici", kind="manager")


def ligne(e, **champs):
    r = chatting.add_row(e["id"])
    for k, v in champs.items():
        rep = c.post("/chatting/update_cell", data={"edt_id": e["id"], "row_id": r["id"], "field": k, "value": v})
        assert rep.status_code == 200
    return r["id"]


MODELE = "<img src=x onerror=alert(3)>"
l1 = ligne(edt, pseudo=SURNOM, discord_username="d'><img src=x onerror=alert(4)>", modele=MODELE)
l2 = ligne(edt, pseudo="D'Angelo « Zoé » 😀", modele="Emma+Lola")
l3 = ligne(mgr, pseudo=SURNOM, creneau="9h'><img src=x onerror=alert(5)>", modele=MODELE)
l4 = ligne(mgr, pseudo="N'Dri", creneau="9h-18h d'hiver")
for nom, e, piege, bon, pseudo in (("chatteurs", edt, l1, l2, "D'Angelo « Zoé » 😀"), ("managers", mgr, l3, l4, "N'Dri")):
    page = ecran(f"/?lazy=chatplanning&edt_id={e['id']}")
    check(f"{nom} : aucune balise ajoutee", not [a for t, a in page.balises if "alert(" in (a.get("onerror") or "") or "alert(" in (a.get("onmouseover") or "")])
    case = lambda rid, champ: [a.get("value") for a in page.tous(data_row=rid, data_field=champ)]
    check(f"{nom} : le surnom piege reste ecrit en entier dans sa case", case(piege, "pseudo") == [SURNOM])
    check(f"{nom} : un nom avec apostrophe, accents et emoji s'affiche exact", case(bon, "pseudo") == [pseudo])
    b = [a.get("_texte") for a in page.tous(data_row=piege, class_="mod-trigger")]
    check(f"{nom} : la case modele montre le texte", b == [MODELE + " ▾"])
    check(f"{nom} : les scripts passent node --check", scripts_valides(page))
    f = [a for a in page.tous(action="/chatting/rename_edt")]
    dits = clic(f[0], "onsubmit", ["prompt"])
    check(f"{nom} : Renommer propose le nom exact", dits == [["prompt", "Nouveau nom ?", e["name"]]])
    if e is edt:
        check("chatteurs : la case Discord reste du texte", case(piege, "discord_username") == ["d'><img src=x onerror=alert(4)>"])
        check("chatteurs : modele normal comme avant", [a.get("_texte") for a in page.tous(data_row=bon, class_="mod-trigger")] == ["Emma+Lola ▾"])
    else:
        check("managers : l'horaire reste du texte, piege ou non",
              case(piege, "creneau") == ["9h'><img src=x onerror=alert(5)>"] and case(bon, "creneau") == ["9h-18h d'hiver"])

print("— Galerie : le nom d'un fichier venu du Drive")
JS_PAGE = Arbre(c.get("/").get_data(as_text=True))
code = "\n".join(JS_PAGE.scripts)
check("les scripts du site passent node --check", scripts_valides(JS_PAGE))
for nom, url in (("Bibliotheque", "/?lazy=cloudposts&cloud_posts_ident=emma"), ("vue Drive", "/?lazy=clouddrive&cloud_drive_ident=emma")):
    page = ecran(url)
    cartes = [a for _t, a in page.balises if (a.get("onclick") or "").startswith("openLightbox(")]
    check(f"{nom} : une carte par photo, titre exact",
          sorted(a.get("title") or "" for a in cartes) == sorted((PIEGE_F, PIEGE_G, PIEGE_B, NORMAL_F, APOS_F)))
    check(f"{nom} : aucune balise ni evenement ajoute",
          not [1 for t, a in page.balises if a.get("onmouseover") == "alert(1)" or a.get("onerror", "").startswith("alert(1)")])
    dits = [clic(a, "onclick", ["openLightbox"]) for a in cartes]
    check(f"{nom} : le clic ouvre la bonne photo, sans rien d'autre",
          all(isinstance(d, list) and len(d) == 1 and d[0][3] == a.get("title") for d, a in zip(dits, cartes)))
    # la visionneuse relit les onclick de la grille (precedent / suivant)
    r = node("let lbGallery=[]; const cartes=" + json.dumps([a["onclick"] for a in cartes]) + ".map(o=>({offsetParent:1,"
             "querySelector:()=>({getAttribute:()=>o})})); const document={querySelectorAll:s=>s==='.cloud-card'?cartes:[]};"
             + fonction(code, "lbCollectGallery") + "lbCollectGallery(); console.log(JSON.stringify(lbGallery))")
    check(f"{nom} : precedent / suivant retrouve chaque photo",
          isinstance(r, list) and [(x["name"], x["fileId"]) for x in r] == [(a.get("title"), a.get("data-fid") or "") for a in cartes])
    if nom == "Bibliotheque":
        check("data-fid : l'identifiant exact, celui que le serveur connait",
              sorted(a.get("data-fid") or "" for a in cartes) == sorted(f"emma|posts|{n}" for n in (PIEGE_F, PIEGE_G, PIEGE_B, NORMAL_F, APOS_F)))
# tous les boutons d'une carte (etoile, montage, crayon, selection…)
NOMS = ["openLightbox", "toggleBanger", "toggleFavBrute", "toggleTrashTrend", "toggleFlashTrend", "nxMontageOpen",
        "openCaptionEditor", "toggleReelDisabled", "storyTypeBasculer", "toggleSelect"]
for sorte in ("videos", "templates"):
    for f in (PIEGE_F, PIEGE_G, PIEGE_B, APOS_F, NORMAL_F):
        fid = f"emma|{sorte}|{f}"
        carte = Arbre(w._preview_card("/m/" + w._url_nom(f), "/t/" + w._url_nom(f) + "?c=1", dossier / f, True, fid,
                                      example_url="/e/x.mp4", can_montage=True, story_type="life"))
        dits = [clic(a, ev, NOMS) for _t, a in carte.balises for ev in ("onclick", "onchange") if a.get(ev)]
        recus = [d[0] for d in dits if isinstance(d, list) and len(d) == 1]
        check(f"boutons d'une carte {sorte} : {f}",
              len(recus) == len([d for d in dits if d != []]) >= 6 and all(fid in x for x in recus))
simple = w._preview_card("/m/a.jpg", "/t/a.jpg", dossier / "a b-1.jpg", False, "emma|posts|a b-1.jpg")
check("nom ordinaire : la carte est ecrite comme avant",
      """onclick='openLightbox("/m/a.jpg",false,"a b-1.jpg","emma|posts|a b-1.jpg","")' title='a b-1.jpg'""" in simple
      and """toggleSelect("emma|posts|a b-1.jpg", this.checked)""" in simple)
# le rapport « texte dans les brutes » est ecrit par le navigateur, pas par Flask
r = node("const boite={}; const document={getElementById:i=>i==='scantexte-rapport'?boite:null, querySelectorAll:()=>[], querySelector:()=>null};"
         "const window={}, vaultVuesAppliquer=()=>{};" + fonction(code, "nxMEsc") + fonction(code, "scanTexteAfficher")
         + "try{ scanTexteAfficher(" + json.dumps({"identite": "emma", "total_examine": 2, "total_brutes": 2, "avec_texte": [
             {"fichier": PIEGE_B, "extraits": ["<img src=x onerror=alert(7)>"]}, {"fichier": APOS_F, "extraits": ["l'été & toi"]}]})
         + ") }catch(e){} console.log(JSON.stringify({h:boite.innerHTML||''}))")
rapport = Arbre(r.get("h", ""))
check("rapport des brutes : noms de fichiers et texte lu restent du texte",
      [a.get("_texte") for t, a in rapport.balises if t == "code"] == [PIEGE_B, APOS_F]
      and not [1 for t, _a in rapport.balises if t == "img"] and "« l'été & toi »" in [a.get("_texte") for _t, a in rapport.balises])

print("— Telegram : « Detecter »")
page = ecran("/?lazy=vtg")
check("les scripts passent node --check", scripts_valides(page))
code = "\n".join(page.scripts)
TITRES = ["<img src=x onerror=alert(1)>", "L'équipe « été » & co 😀"]
r = node("const els={}; const document={getElementById:i=>els[i]=els[i]||{value:'x',focus(){}}}; const alert=()=>{};"
         "class FormData{set(){}}; const fetch=async()=>({json:async()=>({ok:true,chats:"
         + json.dumps([{"id": -i, "type": "group", "title": t, "username": ""} for i, t in enumerate(TITRES, 1)]) + "})});"
         + fonction(code, "vtgDetectChatId") + "vtgDetectChatId().then(()=>console.log(JSON.stringify({h:els['vtg-chats-list'].innerHTML})))")
liste = Arbre(r.get("h", ""))
textes = [a.get("_texte") for t, a in liste.balises if t == "span"]
check("titre piege : aucune image ajoutee, le titre se lit", not [1 for t, _a in liste.balises if t == "img"] and TITRES[0] in textes)
check("titre normal : exact, et un clic par groupe", TITRES[1] in textes and len(liste.tous(class_="vtg-chat-item")) == 2)

print(f"\n{OK} OK / {KO} ECHEC(S)")
sys.stdout.flush()
os._exit(1 if KO else 0)          # les fils de fond du site ne rendent pas la main
