# -*- coding: utf-8 -*-
"""tests_mail_x.py — « Mail X » : un mail SMSBower et son code, sous le panneau
Numéro X de TRUST TWITTER et POLE TWITTER FR (mail_x_discord, 11/12/2026).

Rien ne part ni vers Discord ni vers SMSBower : verif_discord.api et les
appels de numgen sont remplacés, le travail « en fond » tourne tout de suite,
l'état vit dans un dossier temporaire.
"""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numgen
import mail_x_discord as mx
import numeros_x_discord as nx
import pole_twitter_fr as ptf
import verif_discord as vd

OK, KO = [], []


def check(nom, cond, detail=""):
    (OK if cond else KO).append(nom)
    print(("OK   " if cond else "FAIL ") + nom + ("" if cond else f"  [{str(detail)[:500]}]"))


GID, SALON, APP = vd.TWITTER_ID, "1568052482217869447", "1552153790701117480"
VA, VA2 = "111111111111111111", "222222222222222222"
APPELS, ACHATS, ANNULES, FINIS, ALERTES, CODES = [], [], [], [], [], []
REGLE = {"achat": True, "staff": False}


def faux_api(methode, chemin, **kw):
    APPELS.append((methode, chemin, kw))
    return (204, {}) if methode == "DELETE" else (200, {})


def faux_mail(service="ig", domain="gmail.com"):
    ACHATS.append((service, domain))
    if REGLE["achat"] is not True:
        return False, REGLE["achat"]
    n = len(ACHATS)
    return True, {"id": f"m{n}", "mail": f"va_test{n}@gmail.com", "stale": ""}


def faux_code(mail_id, stale=""):
    VUS.append((mail_id, stale))
    return CODES.pop(0) if CODES else ("wait", "")


def clic(cid, uid=VA, ephemere=False, gid=GID, jeton="tok"):
    return {"type": 3, "guild_id": gid, "channel_id": SALON, "application_id": APP, "token": jeton,
            "data": {"custom_id": cid},
            "member": {"user": {"id": uid, "username": "va" + uid[:2]}, "roles": [], "permissions": "0"},
            "message": {"flags": (64 | nx.V2) if ephemere else nx.V2}}


def textes(comps):
    out = []
    for c in comps or []:
        if c.get("type") == 10:
            out.append(c["content"])
        out += textes(c.get("components"))
    return out


def dernier_patch():
    for m, ch, kw in reversed(APPELS):
        if m == "PATCH" and "/messages/@original" in ch:
            return (kw.get("json") or {}).get("components") or []
    return []


VUS = []


def remise_a_zero():
    for l in (APPELS, ACHATS, ANNULES, FINIS, ALERTES, CODES, VUS):
        l.clear()
    REGLE.update(achat=True, staff=False)
    mx._ACHATS.clear()
    mx._ECOUTES.clear()
    mx._REPRIS[0] = True
    d = Path(tempfile.mkdtemp(prefix="mailx_"))
    mx.FICHIER = d / "mail_x.json"
    numgen.ALERTES_FICHIER = d / "numgen_alertes.json"


class _Stop(Exception):
    pass


def dormir(_s):
    if not CODES:
        raise _Stop()


def direct(f):
    try:
        f()
    except _Stop:
        pass


SAV = (vd.api, vd._EN_FOND, mx.FICHIER, mx._dormir, nx._staff, numgen.get_mail, numgen.get_mail_code,
       numgen.mail_cancel, numgen.mail_finish, numgen.smsbower_key, numgen.ALERTES_FICHIER,
       numgen.alerter_staff, numgen.fin_alerte)
try:
    vd._charger_config()
    vd.api = faux_api
    vd._EN_FOND = direct
    mx._dormir = dormir
    nx._staff = lambda membre, gid: REGLE["staff"]
    numgen.get_mail = faux_mail
    numgen.get_mail_code = faux_code
    numgen.mail_cancel = lambda mid: ANNULES.append(mid) or {"status": 1}
    numgen.mail_finish = lambda mid: FINIS.append(mid) or {"status": 1}
    numgen.smsbower_key = lambda: "cle-bower"
    numgen.alerter_staff = lambda cle, texte: ALERTES.append((cle, texte)) or "envoye"
    numgen.fin_alerte = lambda cle: ALERTES.append(("fin", cle)) or False
    remise_a_zero()

    # 1. ce qui n'est pas pour nous
    check("autre bouton : rendu au module suivant", mx.traiter(clic("numx:prendre")) is None)
    check("le bouton d'Outlook (mailx:) n'est pas pris pour le nôtre", mx.traiter(clic("mailx:prendre")) is None)
    r = mx.traiter(clic("mailsb:prendre", gid="1505418484052394004"))
    check("autre serveur : refus éphémère, rien d'acheté", r["type"] == 4 and r["data"]["flags"] == 64 and not ACHATS, r)
    check("les deux serveurs Twitter, et eux seuls",
          set(mx.SERVEURS) == {vd.TWITTER_ID, ptf.POLE_ID}, list(mx.SERVEURS))

    # 2. le panneau : le formulaire aux cases vides, un seul bouton
    t = textes(mx.vue_panneau())
    check("panneau : titre, case mail vide, case code vide, aucun texte en plus",
          t == ["## Mail X", "📧 " + mx.BLANC, "🔐 " + mx.BLANC_CODE] and nx._ids(mx.vue_panneau()) == ["mailsb:prendre"], t)

    # 3. sans clé
    numgen.smsbower_key = lambda: ""
    r = mx.traiter(clic("mailsb:prendre"))
    check("sans clé SMSBower : refus qui le dit, rien d'acheté",
          any("clé SMSBower" in x for x in textes(r["data"]["components"])) and not ACHATS, r)
    numgen.smsbower_key = lambda: "cle-bower"

    # 4. le parcours : prendre, attendre, code
    remise_a_zero()
    CODES.extend([("wait", ""), ("code", "482913")])
    r = mx.traiter(clic("mailsb:prendre"))
    check("clic sur le panneau : un NOUVEAU message éphémère en V2, « Recherche d'un mail… »",
          r["type"] == 4 and r["data"]["flags"] == nx.V2 | 64
          and any("Recherche" in x for x in textes(r["data"]["components"])), r)
    check("achat : un mail gmail.com pour X (service tw)", ACHATS == [("tw", "gmail.com")], ACHATS)
    patches = [kw["json"]["components"] for m, ch, kw in APPELS if m == "PATCH"]
    check("deux éditions : le mail en attente, puis le code", len(patches) == 2, patches)
    check("1re édition : l'adresse en code, « En attente du code… », Autre / Annuler",
          "📧 `va_test1@gmail.com`" in textes(patches[0]) and any("En attente" in x for x in textes(patches[0]))
          and nx._ids(patches[0]) == ["mailsb:autre:m1", "mailsb:annuler:m1"], patches[0])
    check("2e édition : 🔐 **482913**, C'est bon / Nouveau code / Autre",
          "🔐 **482913**" in textes(patches[1])
          and nx._ids(patches[1]) == ["mailsb:fini:m1", "mailsb:retry:m1", "mailsb:autre:m1"], patches[1])
    check("le quota du jour : ce mail compte (il a son code)", mx.mails_du_jour(VA, GID) == 1)
    check("le service marche : l'alerte « sans crédit » des mails est levée", ("fin", "credit:mail") in ALERTES, ALERTES)

    # 5. second clic sur le panneau : le même mail, sans rachat
    APPELS.clear()
    r = mx.traiter(clic("mailsb:prendre", jeton="tok2"))
    check("second clic : le même mail avec son code, rien de racheté, l'ancien message effacé",
          len(ACHATS) == 1 and "🔐 **482913**" in textes(r["data"]["components"])
          and [m for m, ch, kw in APPELS if m == "DELETE"] == ["DELETE"], (r, APPELS))

    # 6. Nouveau code : l'ancien code devient « stale », le suivant s'affiche
    VUS.clear()
    CODES.extend([("wait", ""), ("code", "777000")])
    r = mx.traiter(clic("mailsb:retry:m1", ephemere=True, jeton="tok2"))
    check("Nouveau code : changé sur place (type 7), en attente",
          r["type"] == 7 and any("En attente" in x for x in textes(r["data"]["components"])), r)
    check("Nouveau code : l'ancien code est donné à SMSBower comme déjà vu",
          VUS and all(v == ("m1", "482913") for v in VUS), VUS)
    check("Nouveau code : le nouveau s'affiche", "🔐 **777000**" in textes(dernier_patch()), dernier_patch())
    check("Nouveau code : toujours UN mail au quota", mx.mails_du_jour(VA, GID) == 1)

    # 7. C'est bon
    r = mx.traiter(clic("mailsb:fini:m1", ephemere=True, jeton="tok2"))
    check("C'est bon : mail clos chez SMSBower, formulaire vide rendu",
          FINIS == ["m1"] and any("C'est bon" in x for x in textes(r["data"]["components"]))
          and nx._ids(r["data"]["components"]) == ["mailsb:prendre"], (FINIS, r))
    r = mx.traiter(clic("mailsb:fini:m1", ephemere=True, jeton="tok2"))
    check("bouton d'un mail clos : « n'est plus actif », rien de plus chez SMSBower",
          FINIS == ["m1"] and any("plus actif" in x for x in textes(r["data"]["components"])), r)

    # 8. Annuler sans code : rendu, ne compte pas
    remise_a_zero()
    mx.traiter(clic("mailsb:prendre"))
    r = mx.traiter(clic("mailsb:annuler:m1", ephemere=True))
    check("Annuler sans code : rendu à SMSBower, « ne compte pas dans tes 3 du jour »",
          ANNULES == ["m1"] and any("ne compte pas dans tes 3" in x for x in textes(dernier_patch()))
          and mx.mails_du_jour(VA, GID) == 0, (ANNULES, dernier_patch()))

    # 9. Autre : l'ancien rendu, un nouveau acheté
    remise_a_zero()
    mx.traiter(clic("mailsb:prendre"))
    mx.traiter(clic("mailsb:autre:m1", ephemere=True))
    check("Autre : l'ancien rendu, un second mail acheté et affiché",
          ANNULES == ["m1"] and len(ACHATS) == 2 and "📧 `va_test2@gmail.com`" in textes(dernier_patch()),
          (ANNULES, ACHATS, dernier_patch()))

    # 10. quota : 3 codes par jour, le staff n'est pas bridé, chacun le sien
    remise_a_zero()
    for i in range(3):
        CODES.append(("code", f"00000{i}"))
        mx.traiter(clic("mailsb:prendre"))
        mx.traiter(clic(f"mailsb:fini:m{i + 1}", ephemere=True))
    check("trois mails avec code : trois au compte du jour", mx.mails_du_jour(VA, GID) == 3)
    r = mx.traiter(clic("mailsb:prendre"))
    check("le 4e est refusé : « 3 codes reçus aujourd'hui », rien d'acheté",
          len(ACHATS) == 3 and any("3 codes reçus" in x for x in textes(r["data"]["components"])), r)
    mx.traiter(clic("mailsb:prendre", uid=VA2))
    check("un autre VA : son propre compte", len(ACHATS) == 4 and mx.mails_du_jour(VA2, GID) == 1)
    REGLE["staff"] = True
    mx.traiter(clic("mailsb:prendre"))
    check("le staff n'est pas bridé", len(ACHATS) == 5, ACHATS)
    REGLE["staff"] = False
    check("hier ne compte pas aujourd'hui",
          mx.mails_du_jour(VA, GID, maintenant=time.time() + 86400 + 3600) == 0)
    check("un autre serveur : son propre compte", mx.mails_du_jour(VA, ptf.POLE_ID) == 0)

    # 11. solde vide : dit en clair, le staff prévenu ; autre refus : la raison
    remise_a_zero()
    REGLE["achat"] = "Insufficient balance"
    mx.traiter(clic("mailsb:prendre"))
    check("solde vide : « sans crédit, le staff est prévenu », avec le bouton ; alerte « credit:mail »",
          any("sans crédit" in x and "staff est prévenu" in x for x in textes(dernier_patch()))
          and nx._ids(dernier_patch()) == ["mailsb:prendre"]
          and [a[0] for a in ALERTES] == ["credit:mail"] and mx._actif(f"{GID}:{VA}") is None,
          (dernier_patch(), ALERTES))
    REGLE["achat"] = "pas de mail dispo"
    mx.traiter(clic("mailsb:prendre"))
    check("autre refus : la raison telle quelle, pas d'alerte de plus",
          any("pas de mail dispo" in x for x in textes(dernier_patch())) and len(ALERTES) == 1, dernier_patch())
    REGLE["achat"] = True
    mx.traiter(clic("mailsb:prendre"))
    check("après un refus, l'achat suivant passe (rien ne reste bloqué)",
          (mx._actif(f"{GID}:{VA}") or {}).get("valeur") == "va_test3@gmail.com" and not mx._ACHATS)

    # 12. expiré sans code : rendu, ne compte pas
    remise_a_zero()
    mx.traiter(clic("mailsb:prendre"))
    d = mx._lire()
    d["actifs"][f"{GID}:{VA}"]["pris_le"] -= mx.DUREE_MAIL_SEC + 5
    d["prises"][0]["le"] -= mx.DUREE_MAIL_SEC + 5
    mx._ecrire(d)
    check("un mail de plus de 20 min n'est plus vivant", not mx._vivant(mx._actif(f"{GID}:{VA}")))
    mx._ecouter(f"{GID}:{VA}", "m1")
    check("écoute d'un mail expiré : rendu à SMSBower, dit au VA, hors quota",
          ANNULES == ["m1"] and any("Aucun code en 20 min" in x for x in textes(dernier_patch()))
          and mx._actif(f"{GID}:{VA}").get("clos") == "expire" and mx.mails_du_jour(VA, GID) == 0,
          (ANNULES, dernier_patch()))

    # 13. jeton de plus de 15 min : rien n'est édité, le prochain clic montre le code
    remise_a_zero()
    mx.traiter(clic("mailsb:prendre"))
    d = mx._lire()
    d["messages"][f"{GID}:{VA}"]["le"] -= mx.JETON_SEC + 5
    mx._ecrire(d)
    APPELS.clear()
    CODES.append(("code", "999111"))
    mx._ecouter(f"{GID}:{VA}", "m1")
    check("jeton expiré : le code est gardé, aucune édition tentée",
          mx._actif(f"{GID}:{VA}").get("code") == "999111" and not [a for a in APPELS if a[0] == "PATCH"], APPELS)
    r = mx.traiter(clic("mailsb:prendre", jeton="tok9"))
    check("… et le clic suivant sur le panneau montre le mail avec son code",
          "🔐 **999111**" in textes(r["data"]["components"]) and len(ACHATS) == 1, r)

    # 14. reprise après redémarrage
    remise_a_zero()
    mx.traiter(clic("mailsb:prendre"))
    mx._ECOUTES.clear()
    mx._REPRIS[0] = False
    CODES.append(("code", "135790"))
    mx._reprendre_ecoutes()
    check("redémarrage : un mail en attente est réécouté, son code s'affiche",
          mx._actif(f"{GID}:{VA}").get("code") == "135790", mx._actif(f"{GID}:{VA}"))

    # 15. branché sur le site et posé sous le Numéro X
    racine = Path(__file__).resolve().parent
    src = (racine / "web_upload.py").read_text(encoding="utf-8")
    check("le site passe les clics « mailsb: » au module et le relance au démarrage",
          "_mx.traiter(charge)" in src and "_mx_boot.demarrer()" in src)
    import outils_tickets as ot
    check("le panneau Mail X n'est PAS dans la liste « un salon par panneau » (il prendrait le salon du numéro)",
          all(c != "mail" for g in ot.COMME_TWITTER for c, _n, _m, _f in ot._panneaux(g))
          and ot.MAIL_X_BOUTON == mx.PREFIXE + "prendre")
finally:
    (vd.api, vd._EN_FOND, mx.FICHIER, mx._dormir, nx._staff, numgen.get_mail, numgen.get_mail_code,
     numgen.mail_cancel, numgen.mail_finish, numgen.smsbower_key, numgen.ALERTES_FICHIER,
     numgen.alerter_staff, numgen.fin_alerte) = SAV

print(f"RESULTAT : {len(OK)} OK / {len(KO)} ECHEC(S)")
sys.exit(1 if KO else 0)
