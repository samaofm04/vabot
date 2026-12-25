"""TRUST INSTAGRAM et ELITE INSTAGRAM : « 🔗 Tes liens » preess.me et ➕.

Ce qui doit tenir : rien ne change ailleurs que sur ces deux serveurs, rien de
« 📄 Tes pages » ne disparaît (sauf le ➕ qui passait par un manager), 20 liens
au plus, et le bot ne touche jamais OpenScale : il écrit une demande, le
service répond dans un fichier.

Rien n'est lu ni écrit dans data/ : le dossier est remplacé.
Lancer depuis la racine du dépôt : python tests_liens_preess.py
"""
import json
import sys
import tempfile
from pathlib import Path

OKS, FAILS = [], []


def check(nom, cond, detail=None):
    (OKS if cond else FAILS).append(nom)
    print(("OK   " if cond else "KO   ") + nom + ("" if cond or detail is None else f" -> {detail!r}"))


import tickets_discord as tk         # noqa: E402
import liens_preess as lp            # noqa: E402
import pages_va as pv                # noqa: E402

AG, TW, UID = tk.AGENCY_IG_ID, tk.TWITTER_ID, "111222333444555666"
EL = tk.ELITE_IG_ID
_vrai_en_service, _vraies_sections, _vraie_fiche = pv.en_service, tk._sections_page_sans_preess, tk._fiche
tmp = Path(tempfile.mkdtemp())
lp._data = lambda: tmp
URLS = [f"https://preess.me/lien{i}yy" for i in range(1, 4)]


def publier(liens=None, resultats=None, gid=AG):
    (tmp / "liens_openscale.json").write_text(json.dumps(
        {"liens": {f"{gid}:{UID}": liens if liens is not None else URLS}, "resultats": resultats or {}}))


AVANT = [{"type": 10, "content": "**📄 Tes pages**\nPage 1 · ton lien 🔗 (lilbloomyy)"},
         {"type": 1, "components": [{"type": 2, "label": "Page 1", "custom_id": f"page:o:{UID}"}]},
         {"type": 1, "components": [{"type": 2, "label": "Ajouter un lien", "custom_id": f"pgd:new:{UID}"}]}]
tk._sections_page_sans_preess = lambda g, u, compact=False: [dict(b) for b in AVANT]
tk._fiche = lambda g, u: {"salon": "9"}

print("1. Le module")
check("pas de fichier : aucun lien, aucune erreur", lp.liens(AG, UID) == [])
publier()
check("les adresses données au VA, dans l'ordre", lp.liens(AG, UID) == URLS)
check("rien hors de TRUST INSTAGRAM et d'ELITE INSTAGRAM", lp.liens(TW, UID) == [] and lp.SERVEURS == {AG, EL})
check("les liens d'un serveur ne sont pas ceux de l'autre", lp.liens(EL, UID) == [])
check("un autre VA n'a rien", lp.liens(AG, "999999") == [])
check("20 au plus, 5 sans demande", lp.MAX == 20 and lp.AUTO == 5)

print("2. Le menu")
s = tk._sections_page(AG, UID)
ids = [str(c.get("custom_id")) for b in s for c in b.get("components") or []]
textes = [b.get("content") for b in s if b.get("type") == 10]
check("« 📄 Tes pages » et son ✏️ restent", textes[0] == AVANT[0]["content"] and f"page:o:{UID}" in ids)
check("le ➕ par manager laisse la place au ➕ immédiat",
      f"pgd:new:{UID}" not in ids and ids[-1] == f"pgd:os:{UID}", ids)
check("les liens, numérotés, sans texte en plus",
      textes[-1] == "**🔗 Tes liens** · 3/5\n" + "\n".join(f"{i} · {u}" for i, u in enumerate(URLS, 1)), textes[-1])
check("sous 5 : « Ajouter un lien »", s[-1]["components"][0]["label"] == "Ajouter un lien")
publier(["https://preess.me/seulyy"])
s1 = tk._sections_page(AG, UID)
check("un seul lien au départ : 1/5 et ➕", s1[-3]["content"] == "**🔗 Tes liens** · 1/5\n1 · https://preess.me/seulyy"
      and s1[-1]["components"][0]["custom_id"] == f"pgd:os:{UID}")
publier([f"https://preess.me/l{i}yy" for i in range(5)])
s5 = tk._sections_page(AG, UID)
check("à 5 : le bouton devient « Demander un lien »", s5[-3]["content"].startswith("**🔗 Tes liens** · 5/20")
      and s5[-1]["components"][0]["label"] == "Demander un lien" and s5[-1]["components"][0]["custom_id"] == f"pgd:os:{UID}")
publier()
check("Twitter : le menu d'avant, tel quel", tk._sections_page(TW, UID) == AVANT)
check("un VA sans lien preess : le menu d'avant, tel quel", tk._sections_page(AG, "999999") == AVANT)
tk._fiche = lambda g, u: {"salon": "9", "parti": True}
check("un VA parti : le menu d'avant", tk._sections_page(AG, UID) == AVANT)
tk._fiche = lambda g, u: {"salon": "9"}
publier([f"https://preess.me/l{i}yy" for i in range(20)])
s20 = tk._sections_page(AG, UID)
check("à 20 liens : plus de ➕", not any(str(c.get("custom_id")).startswith("pgd:os:")
                                        for b in s20 for c in b.get("components") or [])
      and s20[-2]["content"].startswith("**🔗 Tes liens** · 20/20") and s20[-1]["components"][0]["type"] == 3)
check("le bouton finit par l'id du VA (menu commun, _menu_v2_clique)", tk.LIEN_PREESS.startswith(tk.DEMANDE_PREFIXE))
publier()

print("3. Le clic")
suites, majs = [], []
tk._suite = lambda jeton, texte, p=None: suites.append(texte)
tk._maj_menu_v2 = lambda g, u, *a, **k: majs.append((g, u)) or 200
tk._droit_usdc = lambda g, u, p: True
pv.en_service = lambda g, u, **k: (True, "")
lances = []
tk._EN_FOND = lambda f: lances.append(f)


def clic(gid=AG, uid=UID, cid=None):
    return tk.traiter({"type": 3, "guild_id": gid, "token": "jeton", "member": {"user": {"id": uid}},
                       "data": {"custom_id": cid or f"pgd:os:{uid}"}})


r = clic()
demandes = sorted(p.name for p in (tmp / "liens_openscale_demandes").iterdir())
check("réponse différée, une demande écrite au nom du VA",
      r == {"type": 5, "data": {"flags": 64}} and len(demandes) == 1
      and demandes[0].startswith(f"{AG}_{UID}_") and demandes[0].endswith(".json"), (r, demandes))
check("aucun fichier à moitié écrit dans le dossier des demandes",
      all(lp._NOM_DEMANDE.match(n) for n in demandes) and not list(tmp.glob(".liens_openscale_demande_*")))
check("un 2e clic pendant l'attente n'écrit rien", "arrive" in json.dumps(clic(), ensure_ascii=False)
      and len(list((tmp / "liens_openscale_demandes").iterdir())) == 1)
did = demandes[0].rsplit("_", 1)[1][:-5]
lp.attendre.__defaults__ = (0.2, 0.05)
publier(URLS + ["https://preess.me/nouveauyy"], {did: {"ok": True, "url": "https://preess.me/nouveauyy"}})
lances.pop()()
check("le VA reçoit son lien, le menu est redessiné",
      suites[-1] == "🔗 Ton nouveau lien : https://preess.me/nouveauyy" and majs[-1] == (AG, UID), suites)
(tmp / "liens_openscale_demandes" / demandes[0]).unlink()
clic(); lances.pop()()
check("service muet : un message d'erreur, pas « réfléchit… » à vie", suites[-1].startswith("✕ "), suites[-1])
for f in (tmp / "liens_openscale_demandes").iterdir():
    f.unlink()
n = len(lances)
check("Twitter : le bouton ne fait rien", "inconnue" in json.dumps(clic(gid=TW), ensure_ascii=False) and len(lances) == n)
tk._droit_usdc = lambda g, u, p: False
check("un autre VA ne peut pas cliquer pour lui", "Seul ce VA" in json.dumps(clic(), ensure_ascii=False))
tk._droit_usdc = lambda g, u, p: True
pv.en_service = lambda g, u, **k: (False, "coupe")
check("lien coupé : refusé", clic().get("type") == 4 and len(lances) == n)
pv.en_service = lambda g, u, **k: (True, "")
publier([f"https://preess.me/l{i}yy" for i in range(20)])
check("à 20 : refusé", "déjà" in json.dumps(clic(), ensure_ascii=False) and len(lances) == n)
check("aucune demande écrite par un refus", not list((tmp / "liens_openscale_demandes").iterdir()))
autre = tk.traiter({"type": 3, "guild_id": AG, "data": {"custom_id": "inconnu:x"}})
check("les autres clics passent à la suite", autre is None or isinstance(autre, dict))

print("3 bis. À partir de 5 liens : une demande, tranchée par le staff")
for f in (tmp / "liens_openscale_demandes").iterdir():
    f.unlink()
CINQ = [f"https://preess.me/l{i}yy" for i in range(5)]
publier(CINQ)
envois, staff = [], {"ok": True}


def faux_reseau(methode, chemin, json=None, **k):
    envois.append((methode, chemin, json))
    return (200, {"id": str(1000 + len(envois))})


tk._api_reseau = faux_reseau
tk.salon_demandes = lambda g, creer=True: "777"
tk._manager_des_pages = lambda g, u, m: staff["ok"]
tk._fiche = lambda g, u: {"salon": "9"}
lances.clear(); suites.clear(); majs.clear()
r = clic()
check("➕ à 5 liens : aucune demande au service, réponse différée",
      r == {"type": 5, "data": {"flags": 64}} and not list((tmp / "liens_openscale_demandes").iterdir()))
lances.pop()()
did = lp.demande_en_attente(AG, UID)
posts = [e for e in envois if e[0] == "POST"]
check("la demande est posée dans le ticket ET dans le salon du staff, avec ✅ / ❌",
      bool(did) and [e[1] for e in posts] == ["/channels/9/messages", "/channels/777/messages"]
      and all([c["custom_id"] for c in e[2]["components"][0]["components"]]
              == [f"pgd:oso:{UID}:{did}", f"pgd:osn:{UID}:{did}"] for e in posts), posts)
check("seul le VA est mentionné, dans son ticket", posts[0][2]["allowed_mentions"] == {"parse": [], "users": [UID]}
      and posts[1][2]["allowed_mentions"] == {"parse": []} and "<#9>" in posts[1][2]["content"])
check("le VA est prévenu, son menu redessiné", suites[-1] == "🔗 Demande envoyée : réponse dans <#9>." and majs[-1] == (AG, UID))
att = tk._sections_page(AG, UID)[-1]["components"][0]
check("en attente : bouton grisé « Demande en attente »", att.get("disabled") and att["custom_id"] == f"pgd:osa:{UID}")
check("un 2e clic ne pose pas une 2e demande", "attente" in json.dumps(clic(), ensure_ascii=False) and len(lances) == 0)


def tranche(oui, qui="42"):
    return tk.traiter({"type": 3, "guild_id": AG, "token": "j2", "member": {"user": {"id": qui}},
                       "data": {"custom_id": f"pgd:{'oso' if oui else 'osn'}:{UID}:{did}"}})


staff["ok"] = False
check("un non-staff (ou le VA) ne peut pas accepter", "Seul le staff" in json.dumps(tranche(True), ensure_ascii=False)
      and lp.demande(did)["etat"] == "attente")
staff["ok"] = True
envois.clear()
r = tranche(True)
check("✅ du staff : réponse différée, demande notée acceptée", r == {"type": 5, "data": {"flags": 64}}
      and lp.demande(did)["etat"] == "acceptee" and lp.demande(did)["decide_par"] == "42")
check("un 2e ✅ en même temps ne crée rien", "déjà acceptée" in json.dumps(tranche(True), ensure_ascii=False) and len(lances) == 1)
service = sorted(p.name for p in (tmp / "liens_openscale_demandes").iterdir()) if (tmp / "liens_openscale_demandes").exists() else []
check("rien n'est demandé au service avant le travail de fond", service == [])
import threading                     # noqa: E402


def service_repond():
    import time as _t
    for _ in range(100):
        fs = list((tmp / "liens_openscale_demandes").iterdir())
        if fs:
            rid = fs[0].name.rsplit("_", 1)[1][:-5]
            fs[0].unlink()
            publier(CINQ + ["https://preess.me/sixiemeyy"], {rid: {"ok": True, "url": "https://preess.me/sixiemeyy"}})
            return
        _t.sleep(0.02)


lp.attendre.__defaults__ = (3.0, 0.05)
th = threading.Thread(target=service_repond); th.start()
lances.pop()(); th.join()
patchs = [e for e in envois if e[0] == "PATCH"]
check("accepté : les deux messages disent qui et donnent le lien, sans boutons",
      sorted(e[1] for e in patchs) == ["/channels/777/messages/1002", "/channels/9/messages/1001"]
      and all("✅ Acceptée par <@42> — https://preess.me/sixiemeyy" in e[2]["content"] and e[2]["components"] == []
              for e in patchs), patchs)
check("le staff a sa confirmation, le menu du VA est redessiné", suites[-1] == "✅ Lien donné : https://preess.me/sixiemeyy"
      and majs[-1] == (AG, UID))
check("à 6 liens : de nouveau « Demander un lien »",
      tk._sections_page(AG, UID)[-1]["components"][0]["label"] == "Demander un lien")
clic(); lances.pop()()
did = lp.demande_en_attente(AG, UID)
envois.clear(); tranche(False); lances.pop()()
check("❌ : refusée par, sans boutons, aucun lien demandé au service",
      lp.demande(did)["etat"] == "refusee" and all("❌ Refusée par <@42>" in e[2]["content"] and e[2]["components"] == []
                                                    for e in envois if e[0] == "PATCH")
      and not list((tmp / "liens_openscale_demandes").iterdir()) and suites[-1] == "❌ Demande refusée.")
clic(); lances.pop()()
did = lp.demande_en_attente(AG, UID)
lp.attendre.__defaults__ = (0.2, 0.05)
tranche(True); lances.pop()()
check("✅ mais service muet : la demande attend de nouveau, ses boutons servent encore",
      lp.demande(did)["etat"] == "attente" and suites[-1].startswith("✕ "), (lp.demande(did), suites[-1]))
for f in (tmp / "liens_openscale_demandes").iterdir():
    f.unlink()
lp.trancher(did, "annulee")
check("Twitter : ✅ ne fait rien", "inconnue" in json.dumps(tk.traiter({"type": 3, "guild_id": TW, "member": {"user": {"id": "42"}},
      "data": {"custom_id": f"pgd:oso:{UID}:{did}"}}), ensure_ascii=False))
check("rien écrit dans le vrai data/", lp._fichier_demandes().parent == tmp)
publier()
tk._fiche = lambda g, u: {"salon": "9"}

print("4. Les menus déjà posés suivent le fichier des liens")
import contextlib                    # noqa: E402
tours, refaits, fonds = [], [], []
tk._couleurs_et_tri_sans_preess = lambda g, s: tours.append(g)
tk.rafraichir_menus = lambda g: refaits.append(g)
tk._en_fond = lambda f: fonds.append(f)
ici = contextlib.contextmanager(lambda g: (yield))
tk._PREESS_VU.clear()
tk._couleurs_et_tri(AG, ici)
[f() for f in fonds]; fonds.clear()
check("1er tour : les menus de TRUST INSTAGRAM sont recalculés, le tour d'avant est fait", refaits == [AG] and tours == [AG])
tk._couleurs_et_tri(AG, ici)
check("fichier inchangé : rien de plus", not fonds and refaits == [AG])
import os                            # noqa: E402
os.utime(tmp / "liens_openscale.json", (1, 1))
tk._couleurs_et_tri(AG, ici)
[f() for f in fonds]; fonds.clear()
check("fichier changé : recalculés une fois", refaits == [AG, AG])
tk.rafraichir_menus = lambda g: refaits.append(g) or {"rates": ["x (HTTP 429)"]}
os.utime(tmp / "liens_openscale.json", (2, 2))
tk._couleurs_et_tri(AG, ici)
[f() for f in fonds]; fonds.clear()
tk.rafraichir_menus = lambda g: refaits.append(g)
tk._couleurs_et_tri(AG, ici)
[f() for f in fonds]; fonds.clear()
check("passage coupé par Discord : repris au tour suivant", refaits == [AG, AG, AG, AG], refaits)
refaits[:] = [AG, AG]
tk._couleurs_et_tri(TW, ici)
check("Twitter : son tour d'avant, sans rien de plus", tours[-1] == TW and not fonds and refaits == [AG, AG])

print("5. ELITE INSTAGRAM : 5 liens d'office, le même ➕")
for f in (tmp / "liens_openscale_demandes").iterdir():
    f.unlink()
TA_PAGE = [{"type": 9, "components": [{"type": 10, "content": "**📄 Ta page**"}],
            "accessory": {"type": 2, "label": "Modifier", "custom_id": f"epg:o:{UID}"}}]
tk._sections_page_sans_preess = lambda g, u, compact=False: [dict(b) for b in (TA_PAGE if g == EL else AVANT)]
check("un VA d'élite sans lien preess : son menu d'avant, tel quel", tk._sections_page(EL, UID) == TA_PAGE)
publier(CINQ, gid=EL)
se = tk._sections_page(EL, UID)
check("« 📄 Ta page » reste, « 🔗 Tes liens » dessous : 5/20, les 5 adresses",
      se[0] == TA_PAGE[0] and se[1]["content"] == "**🔗 Tes liens** · 5/20\n" + "\n".join(
          f"{i} · {u}" for i, u in enumerate(CINQ, 1)), se)
check("à 5 d'office : « Demander un lien »", se[-1]["components"][0]["label"] == "Demander un lien"
      and se[-1]["components"][0]["custom_id"] == f"pgd:os:{UID}")
check("TRUST INSTAGRAM ne voit pas les liens d'ELITE", tk._sections_page(AG, UID) == AVANT)
lances.clear(); suites.clear(); majs.clear(); envois.clear()
r = clic(gid=EL)
check("➕ sur ELITE à 5 liens : une demande, rien au service",
      r == {"type": 5, "data": {"flags": 64}} and not list((tmp / "liens_openscale_demandes").iterdir()))
lances.pop()()
did = lp.demande_en_attente(EL, UID)
check("la demande est dans son -lien ET dans le salon du staff",
      bool(did) and [e[1] for e in envois if e[0] == "POST"] == ["/channels/9/messages", "/channels/777/messages"]
      and lp.demande(did)["gid"] == EL and majs[-1] == (EL, UID), envois)
check("la demande d'ELITE n'en est pas une sur TRUST INSTAGRAM", lp.demande_en_attente(AG, UID) == "")
r = tk.traiter({"type": 3, "guild_id": EL, "token": "j3", "member": {"user": {"id": "42"}},
                "data": {"custom_id": f"pgd:oso:{UID}:{did}"}})
check("✅ du staff sur ELITE : acceptée", r == {"type": 5, "data": {"flags": 64}} and lp.demande(did)["etat"] == "acceptee")
lp.attendre.__defaults__ = (0.2, 0.05)
lances.pop()()
demandes = sorted(p.name for p in (tmp / "liens_openscale_demandes").iterdir())
check("le lien est demandé au service au nom du serveur ELITE",
      len(demandes) == 1 and demandes[0].startswith(f"{EL}_{UID}_"), demandes)
for f in (tmp / "liens_openscale_demandes").iterdir():
    f.unlink()
lp.trancher(lp.demande_en_attente(EL, UID), "annulee")
publier(URLS, gid=EL)
lances.clear()
r = clic(gid=EL)
demandes = sorted(p.name for p in (tmp / "liens_openscale_demandes").iterdir())
check("sous 5 (lien retiré, VA repris à moitié) : ➕ donne tout de suite", r == {"type": 5, "data": {"flags": 64}}
      and len(demandes) == 1 and demandes[0].startswith(f"{EL}_{UID}_") and len(lances) == 1, demandes)
for f in (tmp / "liens_openscale_demandes").iterdir():
    f.unlink()
tours.clear(); fonds.clear(); refaits.clear()
tk._couleurs_et_tri(EL, ici)
check("le tour des couleurs ne recalcule rien sur ELITE (elite_ig.suivre s'en charge)", not fonds and not refaits)

print("6. Chaque lien se modifie — ✏️, les trois templates, la fenêtre")
for f in (tmp / "liens_openscale_demandes").iterdir():
    f.unlink()
se = tk._sections_page(EL, UID)
r_el = tk.traiter({"type": 3, "guild_id": EL, "token": "j", "member": {"user": {"id": UID}},
                   "data": {"custom_id": f"lpe:o:2:{UID}"}})
check("ELITE aussi : « 📄 Ta page » intacte, un ✏️ par lien sous « 🔗 Tes liens », le même choix au clic",
      se[0] == TA_PAGE[0] and se[1]["content"].startswith("**🔗 Tes liens**")
      and [str(c.get("custom_id")) for c in se[2]["components"]] == [f"lpe:o:{i}:{UID}" for i in (1, 2, 3)]
      and r_el["type"] == 4 and r_el["data"]["content"] == "**🎨 Lien 2** · preess.me/lien2yy"
      and len(r_el["data"]["components"][0]["components"]) == 4, (se, r_el))
tk._sections_page_sans_preess = lambda g, u, compact=False: [dict(b) for b in AVANT]
lances.clear(); suites.clear(); majs.clear()
tk._fiche = lambda g, u: {"salon": "9"}
tk._droit_usdc = lambda g, u, p: True
pv.en_service = lambda g, u, **k: (True, "")
BASE = {"look": "general", "nom": "Lia ♡", "bio": "Come chat with me ↓ ↓", "bouton": "MY FREE 0F 🔗"}


def publier5(liens=None, details=None, resultats=None):
    liens = liens if liens is not None else URLS
    (tmp / "liens_openscale.json").write_text(json.dumps(
        {"liens": {f"{AG}:{UID}": liens}, "resultats": resultats or {},
         "details": {f"{AG}:{UID}": details if details is not None else [dict(BASE) for _ in liens]}}))


def cids(blocs):
    return [str(c.get("custom_id")) for b in blocs for c in b.get("components") or []]


publier5()
s = tk._sections_page(AG, UID)
check("sous « 🔗 Tes liens » : un ✏️ par lien, puis le ➕ en dernier",
      cids(s)[-4:] == [f"lpe:o:1:{UID}", f"lpe:o:2:{UID}", f"lpe:o:3:{UID}", f"pgd:os:{UID}"]
      and s[-3]["content"].startswith("**🔗 Tes liens**")
      and [c["label"] for c in s[-2]["components"]] == ["1", "2", "3"], s[-3:])
check("aucun texte ajouté au menu", [b.get("content") for b in s if b.get("type") == 10]
      == [AVANT[0]["content"], "**🔗 Tes liens** · 3/5\n" + "\n".join(f"{i} · {u}" for i, u in enumerate(URLS, 1))])
publier5(["https://preess.me/seulyy"])
s = tk._sections_page(AG, UID)
check("un seul lien : « ✏️ Modifier »", [(c["label"], c["custom_id"]) for c in s[-2]["components"]]
      == [("Modifier", f"lpe:o:1:{UID}")], s[-2])
publier5([f"https://preess.me/l{i}yy" for i in range(7)])
s = tk._sections_page(AG, UID)
liste = s[-2]["components"][0]
check("au-delà de 5 liens : une liste, une ligne par lien", len(s[-2]["components"]) == 1 and liste["type"] == 3
      and liste["custom_id"] == f"lpe:s:{UID}" and [o["value"] for o in liste["options"]] == [str(i) for i in range(1, 8)]
      and liste["options"][6]["label"] == "7 · preess.me/l6yy", liste)
publier5()
check("Twitter : le menu d'avant, tel quel", tk._sections_page(TW, UID) == AVANT)
check("un VA sans lien preess : le menu d'avant, tel quel", tk._sections_page(AG, "999999") == AVANT)
check("les détails suivent les liens, {} si le service n'a rien publié",
      lp.details(AG, UID) == [BASE, BASE, BASE] and lp.details(TW, UID) == [] and lp.details(AG, "999999") == [])
publier()
check("fichier d'avant (sans détails) : aucune erreur", lp.details(AG, UID) == [{}, {}, {}])
publier5(details=[dict(BASE), dict(BASE, look="blonde"), dict(BASE, look="", nom="Bunny")])


def clic5(cid, gid=AG, typ=3, valeurs=None, comps=None, qui=UID):
    data = {"custom_id": cid}
    if valeurs is not None:
        data["values"] = valeurs
    if comps is not None:
        data["components"] = comps
    return tk.traiter({"type": typ, "guild_id": gid, "token": "jeton", "member": {"user": {"id": qui}}, "data": data})


r = clic5(f"lpe:o:2:{UID}")
bts = r["data"]["components"][0]["components"]
check("✏️ : en privé, les trois templates puis « Modifier moi-même », sans notice",
      r["type"] == 4 and r["data"]["flags"] == 64 and r["data"]["content"] == "**🎨 Lien 2** · preess.me/lien2yy"
      and [(b["label"], b["custom_id"]) for b in bts] == [
          ("Général", f"lpe:lgeneral:2:{UID}"), ("Blonde", f"lpe:lblonde:2:{UID}"), ("Brune", f"lpe:lbrune:2:{UID}"),
          ("Modifier moi-même", f"lpe:m:2:{UID}")], r)
check("le template en place est en vert, lui seul", [b["style"] for b in bts] == [2, 3, 2, 1], bts)
check("une page aux images du VA : aucun template en vert",
      [b["style"] for b in clic5(f"lpe:o:3:{UID}")["data"]["components"][0]["components"]] == [2, 2, 2, 1])
r = clic5(f"lpe:s:{UID}", valeurs=["1"])
check("la liste mène au même choix", r["type"] == 4 and r["data"]["content"] == "**🎨 Lien 1** · preess.me/lien1yy", r)
check("la liste sans choix lisible : refusée", "inconnue" in json.dumps(clic5(f"lpe:s:{UID}", valeurs=["x"]), ensure_ascii=False))

n = len(lances)
r = clic5(f"lpe:lblonde:2:{UID}")
dem = sorted((tmp / "liens_openscale_demandes").iterdir())
corps = json.loads(dem[0].read_text()) if dem else {}
check("un template : réponse différée, une demande « look » au nom du VA",
      r == {"type": 5, "data": {"flags": 64}} and len(dem) == 1 and lp._NOM_DEMANDE.match(dem[0].name)
      and {k: corps.get(k) for k in ("action", "n", "look", "cle", "par")}
      == {"action": "look", "n": 2, "look": "blonde", "cle": f"{AG}:{UID}", "par": UID}, corps)
check("un 2e clic pendant l'attente n'écrit rien", "se termine" in json.dumps(clic5(f"lpe:lbrune:2:{UID}"), ensure_ascii=False)
      and len(list((tmp / "liens_openscale_demandes").iterdir())) == 1)
did = dem[0].name.rsplit("_", 1)[1][:-5]
publier5(details=[dict(BASE), dict(BASE, look="blonde"), dict(BASE)],
         resultats={did: {"ok": True, "url": URLS[1], "look": "blonde"}})
majs.clear()
lances.pop()()
check("le VA lit le template posé et son lien ; le menu n'a pas à bouger",
      suites[-1] == "✅ 🟡 Blonde · preess.me/lien2yy" and not majs, suites[-1])
dem[0].unlink()
clic5(f"lpe:lgeneral:1:{UID}"); lances.pop()()
check("service muet : un message d'erreur", suites[-1].startswith("✕ "), suites[-1])
for f in (tmp / "liens_openscale_demandes").iterdir():
    f.unlink()
n = len(lances)
check("template inconnu : refusé", "Template inconnu" in json.dumps(clic5(f"lpe:lrousse:1:{UID}"), ensure_ascii=False))
check("lien qu'il n'a pas : refusé", "Lien inconnu" in json.dumps(clic5(f"lpe:lblonde:4:{UID}"), ensure_ascii=False)
      and "Lien inconnu" in json.dumps(clic5(f"lpe:o:0:{UID}"), ensure_ascii=False))
check("Twitter : rien", "inconnue" in json.dumps(clic5(f"lpe:o:1:{UID}", gid=TW), ensure_ascii=False))
check("identifiant tordu : refusé, jamais d'erreur", all(
    "inconnue" in json.dumps(clic5(c), ensure_ascii=False)
    for c in ("lpe:", f"lpe:o:{UID}", f"lpe:l:1:{UID}", f"lpe:o:1:{UID}:x", "lpe:o:1:../x", f"lpe:f:1:{UID}")))
tk._droit_usdc = lambda g, u, p: False
check("un autre VA ne touche pas à ses liens", all("Seul ce VA" in json.dumps(clic5(c), ensure_ascii=False)
      for c in (f"lpe:o:1:{UID}", f"lpe:lblonde:1:{UID}", f"lpe:m:1:{UID}")))
tk._droit_usdc = lambda g, u, p: True
pv.en_service = lambda g, u, **k: (False, "coupe")
check("lien coupé : refusé", clic5(f"lpe:lblonde:1:{UID}").get("type") == 4 and clic5(f"lpe:m:1:{UID}").get("type") == 4)
pv.en_service = lambda g, u, **k: (True, "")
check("aucune demande écrite par un refus", len(lances) == n and not list((tmp / "liens_openscale_demandes").iterdir()))

publier5(details=[dict(BASE), dict(BASE, look="blonde"), dict(BASE, look="", nom="Bunny")])
r = clic5(f"lpe:m:3:{UID}")
champs = {c["component"]["custom_id"]: c["component"] for c in r["data"]["components"]}
check("« Modifier moi-même » : la fenêtre du lien, préremplie de ce que la page porte",
      r["type"] == 9 and r["data"]["custom_id"] == f"lpe:f:3:{UID}" and r["data"]["title"] == "Lien 3"
      and list(champs) == ["photo", "nom", "bio", "bouton", "fond"] and champs["nom"].get("value") == "Bunny"
      and champs["bio"].get("value") == BASE["bio"] and champs["bouton"].get("value") == BASE["bouton"], r)


def fen(nom="", bio="", bouton="", photo=None):
    return [{"type": 18, "component": {"type": 19, "custom_id": "photo", "values": photo or []}},
            {"type": 18, "component": {"type": 4, "custom_id": "nom", "value": nom}},
            {"type": 18, "component": {"type": 4, "custom_id": "bio", "value": bio}},
            {"type": 18, "component": {"type": 4, "custom_id": "bouton", "value": bouton}},
            {"type": 18, "component": {"type": 19, "custom_id": "fond", "values": []}}]


r = clic5(f"lpe:f:3:{UID}", typ=5, comps=fen(nom="Bunny", bio=BASE["bio"], bouton=BASE["bouton"]))
check("fenêtre renvoyée telle quelle : « Rien n'a changé. », rien d'écrit", r["type"] == 4
      and r["data"]["content"] == "Rien n'a changé." and not list((tmp / "liens_openscale_demandes").iterdir()), r)
check("la fenêtre ne s'envoie pas par un clic, ni un clic par une fenêtre",
      "inconnue" in json.dumps(clic5(f"lpe:f:3:{UID}"), ensure_ascii=False)
      and "inconnue" in json.dumps(clic5(f"lpe:m:3:{UID}", typ=5, comps=fen(nom="X")), ensure_ascii=False))
tk._images_de_la_fenetre = lambda pieces: ({"photo": b"\xff\xd8photo" if "photo" in pieces else None, "fond": None}, "")
p5 = {"type": 5, "guild_id": AG, "token": "jeton", "member": {"user": {"id": UID}},
      "data": {"custom_id": f"lpe:f:3:{UID}", "components": fen(nom="Kitty {city}", bio="", bouton=BASE["bouton"], photo=["77"]),
               "resolved": {"attachments": {"77": {"url": "https://cdn.discordapp.com/x.jpg", "content_type": "image/jpeg",
                                                   "size": 1000}}}}}
r = tk.traiter(p5)
check("fenêtre remplie : réponse différée, rien d'écrit avant le travail de fond",
      r == {"type": 5, "data": {"flags": 64}} and not list((tmp / "liens_openscale_demandes").iterdir()), r)
lances.pop()()
dem = sorted((tmp / "liens_openscale_demandes").iterdir())
corps = json.loads(dem[0].read_text()) if dem else {}
did = dem[0].name.rsplit("_", 1)[1][:-5] if dem else ""
check("la demande « modifier » : le nom nettoyé, la bio effacée, le bouton inchangé absent, la photo annoncée",
      {k: v for k, v in corps.items() if k not in ("quand",)}
      == {"cle": f"{AG}:{UID}", "par": UID, "action": "modifier", "n": 3, "nom": "Kitty city", "bio": "", "photo": True}, corps)
images = sorted(f.name for f in (tmp / "liens_openscale_images").iterdir())
check("l'image est déposée sous l'identifiant de la demande, entière, avant la demande",
      images == [f"{did}_photo"] and (tmp / "liens_openscale_images" / images[0]).read_bytes() == b"\xff\xd8photo"
      and not list(tmp.glob(".liens_openscale_image_*")), images)
check("service muet : un message d'erreur, pas « réfléchit… » à vie", suites[-1].startswith("✕ "), suites[-1])
dem[0].unlink()
tk._images_de_la_fenetre = lambda pieces: ({"photo": None, "fond": None}, "✕ Photo : image illisible.")
tk.traiter(p5); lances.pop()()
check("image illisible : dite au VA, aucune demande", suites[-1] == "✕ Photo : image illisible."
      and not list((tmp / "liens_openscale_demandes").iterdir()), suites[-1])
tk._images_de_la_fenetre = lambda pieces: ({"photo": None, "fond": None}, "")
clic5(f"lpe:f:1:{UID}", typ=5, comps=fen(nom="Mimi", bio=BASE["bio"], bouton=BASE["bouton"]))
dem = sorted((tmp / "liens_openscale_demandes").iterdir())
check("rien n'est écrit tant que le fond n'a pas tourné", not dem)
lp.attendre.__defaults__ = (0.0, 0.01)
_demander = lp.demander
vus = []
lp.demander = lambda *a, **k: vus.append(_demander(*a, **k)) or vus[-1]
_resultat = lp.resultat
lp.resultat = lambda d: {"ok": True, "url": URLS[0], "look": "general"}
lances.pop()()
lp.demander, lp.resultat = _demander, _resultat
check("le service a répondu : « ✅ Lien 1 à jour » et son adresse", suites[-1] == "✅ Lien 1 à jour · preess.me/lien1yy", suites[-1])
try:
    lp.demander_look(AG, UID, 1, "rousse")
    refuse = False
except ValueError:
    refuse = True
check("le module refuse un template inconnu et une demande trop longue", refuse and lp.DEMANDE_OCTETS_MAX <= 4096)
check("les trois templates, le général d'abord", [c for c, _e, _l in lp.LOOKS] == ["general", "blonde", "brune"])

print("6. Un VA dont le lien est né dans OpenScale (VA 456, 25/12/2026 : « Il te faut d'abord ton lien »)")
import liens_va as lv                # noqa: E402
FICHES = {}
_lien_de, _etat_lv, _ecrire_lv = lv.lien_de, lv._etat, lv._ecrire
lv.lien_de = lambda g, u: dict(FICHES.get(f"{g}:{u}") or {})
lv._etat = lambda: {"liens": {k: dict(v) for k, v in FICHES.items()}}
lv._ecrire = lambda d: (FICHES.clear(), FICHES.update(d["liens"]))
NEUF = {"numero": 456, "pseudo": "ya_mi09", "link_id": "", "sans_gms": True, "shortcode": "dollyy",
        "public_url": "https://preess.me/dollyy", "tracking": "https://onlyfans.com/liasxcret/c1"}
ANCIEN = {**NEUF, "link_id": "lnk_1", "sans_gms": False, "public_url": "https://getmysocial.com/dollyy"}
CLE = f"{AG}:{UID}"
pv.en_service, tk._sections_page_sans_preess = _vrai_en_service, _vraies_sections
tk._fiche = lambda g, u: {"salon": "9", "pseudo": "ya_mi09"}
tk._droit_usdc = lambda g, u, p: True
tk._EN_FOND = lambda f: lances.append(f)
pv._lire = lambda: {}
for f in (tmp / "liens_openscale_demandes").iterdir():
    f.unlink()
publier(["https://preess.me/dollyy"])
FICHES[CLE] = dict(NEUF)
m6 = tk._sections_page(AG, UID)
check("son menu : « Tes liens », ✏️ Modifier et ➕, plus de « Tes pages » GetMySocial",
      [b["content"].split(" · ")[0] for b in m6 if b.get("type") == 10] == ["**🔗 Tes liens**"]
      and [str(c.get("custom_id")) for b in m6 for c in b.get("components") or []] == [f"lpe:o:1:{UID}", f"pgd:os:{UID}"], m6)
r = clic5(f"lpe:o:1:{UID}")
check("✏️ Modifier : les templates s'ouvrent", "🎨 Lien 1" in json.dumps(r, ensure_ascii=False), r)
r = clic5(f"page:o:{UID}")
check("« ✏️ Page 1 » d'un menu pas encore redessiné : le même choix", "🎨 Lien 1" in json.dumps(r, ensure_ascii=False), r)
r = clic()
check("➕ : la demande part", r == {"type": 5, "data": {"flags": 64}}
      and len(list((tmp / "liens_openscale_demandes").iterdir())) == 1, r)
FICHES[CLE] = dict(NEUF, actif=False)
check("coupé : ➕ et ✏️ toujours refusés", "désactivé" in json.dumps([clic(), clic5(f"lpe:o:1:{UID}")], ensure_ascii=False)
      and clic5(f"lpe:o:1:{UID}")["type"] == 4)
FICHES[CLE] = dict(ANCIEN)
m6 = tk._sections_page(AG, UID)
check("un VA avec un ancien lien GetMySocial garde « Tes pages »", str(m6[0].get("content")).startswith("**📄 Tes pages**"), m6)

print("7. « 🚫 Désactiver le lien » coupe dans OpenScale")
gms_vus, os_vus = [], []
lv._basculer_chez_gms = lambda g, u, a: gms_vus.append(a) or {"ok": True, "url": "https://getmysocial.com/dollyy", "actif": a, "erreur": ""}
_demander7, _attendre7 = lp.demander, lp.attendre
REP = {"ok": True}
lp.demander = lambda g, u, par="", corps=None, images=None: os_vus.append(corps) or "ab" * 8
lp.attendre = lambda did, secondes=60.0, pas=1.0: REP
FICHES[CLE] = dict(NEUF)
r = lv.basculer(AG, UID, False)
check("lien né dans OpenScale : pages en pause, noté coupé, rien chez GetMySocial",
      r["ok"] and os_vus == [{"action": "statut", "actif": False}] and not gms_vus and FICHES[CLE]["actif"] is False, (r, os_vus, gms_vus))
r = lv.basculer(AG, UID, True)
check("✅ Réactiver : rallumé", r["ok"] and os_vus[-1] == {"action": "statut", "actif": True} and FICHES[CLE]["actif"] is True, r)
FICHES[CLE] = dict(ANCIEN)
r = lv.basculer(AG, UID, False)
check("ancien lien : OpenScale ET GetMySocial coupés, l'adresse dite est celle du menu",
      r["ok"] and gms_vus == [False] and r["url"] == "https://preess.me/dollyy", (r, gms_vus))
FICHES[CLE], REP, gms_vus[:] = dict(NEUF), None, []
r = lv.basculer(AG, UID, False)
check("OpenScale muet : dit, et rien n'est noté coupé", not r["ok"] and "actif" not in FICHES[CLE] and "GetMySocial" not in r["erreur"], r)
n = len(os_vus)
lv.basculer(TW, UID, False)
check("Twitter : GetMySocial seul, comme avant", len(os_vus) == n and gms_vus == [False])
REP = {"ok": True}
tk._marquer_lien_dans_accueil = lambda *a: None
nl = len(lances)
r = tk._basculer_lien(AG, UID, {"token": "jeton", "message": {}}, False)
check("le clic répond tout de suite, la suite arrive en privé", r == {"type": 5, "data": {"flags": 64}} and len(lances) == nl + 1, r)
lances.pop()()
check("« 🚫 Lien coupé » avec l'adresse preess.me", suites[-1].startswith("🚫 Lien coupé : https://preess.me/dollyy"), suites[-1])
lp.demander, lp.attendre = _demander7, _attendre7
lv.lien_de, lv._etat, lv._ecrire = _lien_de, _etat_lv, _ecrire_lv

print(f"\n{len(OKS)} OK, {len(FAILS)} KO")
sys.exit(1 if FAILS else 0)
