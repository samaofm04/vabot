"""ELITE INSTAGRAM : le « 📋 Ton menu » de TRUST dans le <pseudo>-lien.

Ce qui doit tenir : le serveur a le menu et rien du reste de TRUST (ni ticket,
ni niveau, ni classement), aucun lien ne peut naître dans l'équipe d'un autre
serveur, et la paie est LUE chez TRUST INSTAGRAM.

Rien n'est lu ni écrit dans data/ : l'état et la config sont remplacés.
Lancer depuis la racine du dépôt : python tests_elite_ig.py
"""
import sys
import types

OKS, FAILS = [], []


def check(nom, cond, detail=None):
    (OKS if cond else FAILS).append(nom)
    print(("OK   " if cond else "KO   ") + nom + ("" if cond or detail is None else f" -> {detail!r}"))


import guild_features as gf          # noqa: E402
import tickets_discord as tk         # noqa: E402
import liens_va as lv                # noqa: E402
import stats_va as sv                # noqa: E402
import subs_va                       # noqa: E402
import podium_discord as pod         # noqa: E402
import verif_discord as vd           # noqa: E402
import elite_ig                      # noqa: E402

E = gf.ELITE_IG_GUILD_ID
AG = tk.AGENCY_IG_ID

print("1. Un seul id, partout")
check("le même id dans les six modules",
      {E} == {tk.ELITE_IG_ID, lv.ELITE_IG_ID, sv.ELITE_IG_ID, subs_va.ELITE_IG_ID, pod.ELITE_IG_ID})
check("salon -lien : ELITE seul", gf.SALON_LIEN == {E} and gf.salon_lien(E)
      and not gf.salon_lien(gf.YOUL4B_GUILD_ID) and not gf.salon_lien(None))

print("2. Le menu, et rien du reste de TRUST")
check("menu en blocs, fixe, USDC à réseaux",
      E in tk.MENU_V2 and E in tk.MENU_FIXE and E in tk.USDC_RESEAUX_ICI)
check("hors des tickets, niveaux, numéros, tris, outils, contenu, comptes",
      not any(E in s for s in (tk.SERVEURS_TICKETS, tk.NUMERO_DANS_MENU, tk.NIVEAUX_ICI,
                               tk.MENUS_HEURE_ICI, tk.TRI_SALONS, tk.COULEUR_DANS_SALON,
                               tk.NUMERO_DANS_SALON, tk.OUTILS_DANS_MENU, tk.CONTENU_DANS_MENU,
                               tk.COMPTES_DANS_MENU, tk.SYNCHRO_LIENS_ICI, tk.RANGE_PAR_MODEL,
                               tk.TICKET_SANS)))
check("hors de la vérification et du podium (rien n'est posté sur ce serveur)",
      E not in vd.SERVEURS_EXTRA and E not in pod.SERVEURS)
check("servi par le bot par défaut (Nasse), pas par Wario",
      vd.bot_du_serveur(E)["id"] == "siri")

_vrai_lien, _vrai_actif = lv.lien_de, lv.est_actif
try:
    lv.lien_de = lambda g, u: {}
    lv.est_actif = lambda g, u: True
    ids = [str(b.get("custom_id") or "") for r in tk.boutons_va("7", confirme=True, gid=E)
           for b in r.get("components") or []]
    check("sans lien : Créer son lien, 💳, 📈 — et rien d'autre",
          sorted(i.split(":")[0] + ":" + i.split(":")[1] for i in ids)
          == ["lien:new", "subs:total", "usdc:set"], ids)
    lv.lien_de = lambda g, u: {"public_url": "https://getmysocial.com/x", "numero": 3, "pseudo": "bob"}
    ids = [str(b.get("custom_id") or "") for r in tk.boutons_va("7", confirme=True, gid=E)
           for b in r.get("components") or []]
    check("avec lien : Désactiver à la place de Créer", any(i.startswith("lien:off:") for i in ids)
          and not any(i.startswith("lien:new:") for i in ids), ids)
    corps = tk._corps_menu(E, "7", tk.boutons_va("7", confirme=True, gid=E))
    plat = str(corps)
    check("en-tête « Elite VA 3 · @bob », lien et paiement dans le menu",
          "Elite VA 3 · @bob" in plat and "getmysocial.com/x" in plat and "💳 Paiement" in plat, plat[:300])
    ids_ag = [str(b.get("custom_id") or "") for r in tk.boutons_va("7", confirme=True, gid=AG)
              for b in r.get("components") or []]
    check("TRUST INSTAGRAM : ses boutons ne bougent pas (un seul 📈 au plus)",
          sum(i.startswith("subs:total:") for i in ids_ag) <= 1, ids_ag)
finally:
    lv.lien_de, lv.est_actif = _vrai_lien, _vrai_actif

print("3. Les liens : jamais dans l'équipe d'un autre")
_vraie_config = lv.config
try:
    lv.config = lambda: {"creator_id": 3992, "mypuls_actif": True,
                         "equipe": "tm_twitter", "gabarit": "lnk_twitter"}
    e = lv.espace(E)
    check("sans clé « elite_ig » : ni équipe ni gabarit, surtout pas ceux de Twitter",
          e["equipe"] == "" and e["gabarit"] == "" and e["plateforme"] == "Elite", e)
    check("… et rien ne se crée", "elite_ig" in lv.manque(E), lv.manque(E))
    lv.config = lambda: {"creator_id": 3992, "mypuls_actif": True,
                         "elite_ig": {"equipe": "tm_elite", "gabarit": "lnk_elite"}}
    e = lv.espace(E)
    check("avec la clé : son équipe, une page, tracking, ni Seren ni marge",
          e["equipe"] == "tm_elite" and e["gabarit"] == "lnk_elite" and e["landing"]
          and e["tracking"] and e["variante"] is None and "base_seule" not in e
          and lv.manque(E) == "", e)
    check("nom du tracking distinct de TRUST INSTAGRAM (pas de tracking repris)",
          lv.espace(E)["plateforme"] != lv.espace(AG)["plateforme"])
    check("TRUST INSTAGRAM garde son équipe", lv.espace(AG)["equipe"] == lv.ESPACE_AGENCY_IG["equipe"])
finally:
    lv.config = _vraie_config
check("Seren jamais posée, marge sans tracking non plus",
      E in lv.LIA_SEULE_SERVEURS and E not in lv.MARGE_SERVEURS and E in lv.SERVEURS)

print("4. Stats et paie")
check("page de stats ouverte, bandeau ELITE INSTAGRAM",
      E in sv.SERVEURS and sv.MARQUES[E][0] == "ELITE INSTAGRAM")
check("prix du sub LU chez TRUST INSTAGRAM, quinzaine à prix unique comprise",
      all(sv.prix_du_sub(n, E, q) == sv.prix_du_sub(n, AG, q)
          for n in (0, 10, 600, 1300, 1600, 3000) for q in list(sv.PRIX_UNIQUE) + ["2020-01-01", "2026-12-16"])
      and sv.prix_du_sub(10, E, "2026-12-16") == 1.00 and sv.prix_du_sub(1600, E, "2026-12-16") == 1.50)
check("subs comptés sur les trackings de sa fiche", subs_va.disponible(E))
_vrai = lv.lien_de
try:
    lv.lien_de = lambda g, u: ({"pseudo": "bob", "tracking": "https://onlyfans.com/lia/c9"}
                               if g == E else {})
    check("trackings et pseudo lus dans la fiche ELITE",
          subs_va.trackings_du_va(E, "7") == [("of", "https://onlyfans.com/lia/c9")]
          and subs_va.pseudo_du_va(E, "7") == "bob", subs_va.trackings_du_va(E, "7"))
    lv.lien_de = lambda g, u: {"numero": 3, "link_id": ""}
    check("clics : sans lien noté, rien — jamais ceux du « Twitter VA 3 »",
          pod.clics_du_va(E, "7", []) is None)
finally:
    lv.lien_de = _vrai

print("5. Le pont elite_ig")
etat = {"tickets": {}}
faux = types.SimpleNamespace(
    _VERROU=tk._VERROU, _etat=lambda: etat, _ecrire_etat=lambda d: etat.update(d),
    BOUTONS_VERSION=tk.BOUTONS_VERSION)
check("fiche neuve : salon, confirmé (pas de « Confirmer le VA »), sans manager",
      elite_ig._noter(faux, E, "7", "100") and etat["tickets"][f"{E}:7"]["salon"] == "100"
      and etat["tickets"][f"{E}:7"]["confirme"] and "manager" not in etat["tickets"][f"{E}:7"])
check("même salon : rien de réécrit", elite_ig._noter(faux, E, "7", "100") is False)
etat["tickets"][f"{E}:7"].update(menu="55", menu_v2=1, menu_empreinte="x")
check("salon refait : l'ancien menu est oublié",
      elite_ig._noter(faux, E, "7", "200") and "menu" not in etat["tickets"][f"{E}:7"]
      and etat["tickets"][f"{E}:7"]["salon"] == "200")
check("un autre serveur : refusé", elite_ig.salon_pret(AG, "7", "1") == "echec")

print("6. « 📄 Ta page · ✏️ Modifier »")
import gms                           # noqa: E402
import pages_va as pv                # noqa: E402
import tempfile, pathlib             # noqa: E402,E401
_vrais6 = (lv.lien_de, gms.get_link, gms.update_link, pv.envoyer_images, elite_ig._fichier_pages,
           tk._droit_usdc)
_tmp6 = pathlib.Path(tempfile.mkdtemp()) / "elite_pages.json"
_page6 = {"display_name": "Elite VA 3 @bob", "name_user": "{{color:#ffffff}}*Lia  ♡*{{/color}}",
          "bio": "{{color:#ffffff}}Come chat{{/color}}",
          "buttons": [{"label": "MY FREE 0F 🔗", "url": "https://onlyfans.com/liasxcret/c9"},
                      {"label": "MY TELEGRAM", "url": "https://t.me/m/x"}]}
_ecrits6 = []


def _maj6(lid, champs):
    _ecrits6.append((lid, champs))
    _page6.update(champs)
    return {"ok": True}


try:
    elite_ig._fichier_pages = lambda: _tmp6
    gms.get_link = lambda lid: {"ok": True, "link": dict(_page6)}
    gms.update_link = _maj6
    pv.envoyer_images = lambda equipe, photo=None, fond=None: {"ok": True, "photo": "", "fond": ""}
    lv.lien_de = lambda g, u: {}
    check("sans lien : pas de ligne « Ta page », et la modification est refusée",
          tk._sections_page(E, "7") == [] and not elite_ig.modifier_ma_page("7", nom="x")["ok"])
    lv.lien_de = lambda g, u: ({"link_id": "lnk_1", "public_url": "https://getmysocial.com/x",
                                "numero": 3, "pseudo": "bob"} if g == E else {})
    sec = tk._sections_page(E, "7")
    check("avec lien : une ligne « 📄 Ta page » et son ✏️ Modifier",
          len(sec) == 1 and sec[0]["accessory"]["custom_id"] == "epg:o:7"
          and "Ta page" in str(tk._corps_menu(E, "7", tk.boutons_va("7", confirme=True, gid=E))), sec)
    check("TRUST INSTAGRAM : sa ligne de page ne passe pas par ici",
          "epg:" not in str(tk._sections_page(AG, "7")))
    tk._droit_usdc = lambda g, u, p: True
    f = tk.traiter({"type": 3, "guild_id": E, "data": {"custom_id": "epg:o:7"}})
    check("✏️ ouvre la fenêtre « Ma page » (5 cases), à renvoyer sur epg:f",
          f and f["type"] == 9 and f["data"]["custom_id"] == "epg:f:7"
          and len(f["data"]["components"]) == 5, f)
    check("un autre serveur ne peut pas s'en servir",
          "inconnue" in str(tk.traiter({"type": 3, "guild_id": AG, "data": {"custom_id": "epg:o:7"}})))
    r = elite_ig.modifier_ma_page("7", nom="Mia", bouton="CLICK HERE")
    b6 = _ecrits6[-1][1]["buttons"]
    check("nom et bouton changés ; tracking et Telegram intacts, couleur du modèle gardée",
          r["ok"] and b6[0]["label"] == "CLICK HERE" and b6[0]["url"].endswith("/c9")
          and b6[1] == {"label": "MY TELEGRAM", "url": "https://t.me/m/x"}
          and "Mia" in _ecrits6[-1][1]["name_user"] and "#ffffff" in _ecrits6[-1][1]["name_user"], _ecrits6)
    check("ce qu'il a écrit préremplit la fenêtre suivante",
          elite_ig.champs_de_page("7") == {"nom": "Mia", "bouton": "CLICK HERE"})
    gms.update_link = lambda lid, champs: {"ok": True}      # GetMySocial dit oui mais n'écrit rien
    check("écriture non relue chez GetMySocial : dit, pas passé sous silence",
          not elite_ig.modifier_ma_page("7", nom="Zoé")["ok"])
finally:
    (lv.lien_de, gms.get_link, gms.update_link, pv.envoyer_images, elite_ig._fichier_pages,
     tk._droit_usdc) = _vrais6

print("=" * 70)
print(f"RESULTAT : {len(OKS)} OK / {len(FAILS)} ECHEC(S)")
if FAILS:
    print("ECHECS :")
    for f in FAILS:
        print("  - " + f)
    sys.exit(1)
