"""Mail Instagram : Gmail en rupture chez SMSBower -> Outlook, puis iCloud.

Aucun appel au fournisseur : numgen._mail est remplace.  python tests_mail_repli.py
"""
import sys

import numgen

ECHECS = []


def check(quoi, ok, detail=""):
    print(("  ok   " if ok else "  ECHEC ") + quoi + ("" if ok else f" -> {detail}"))
    if not ok:
        ECHECS.append(quoi)


def essai(reponses, *args):
    """reponses : domaine -> message d'erreur, ou None si l'adresse est vendue."""
    vus = []

    def faux(endpoint, **p):
        if endpoint == "getActivation":
            vus.append(p["domain"])
            e = reponses.get(p["domain"], "No mails yet")
            return {"status": 0, "error": e} if e else {"status": 1, "mailId": "m1", "mail": "va@" + p["domain"]}
        return {"status": 0, "error": "no mails yet"}
    vrai, numgen._mail = numgen._mail, faux
    try:
        return numgen.get_mail(*args), vus
    finally:
        numgen._mail = vrai


(ok, r), v = essai({"gmail.com": None}, "ig")
check("Gmail en stock : Gmail, un seul achat", ok and r["mail"] == "va@gmail.com" and v == ["gmail.com"], (r, v))
(ok, r), v = essai({"outlook.com": None}, "ig")
check("Gmail en rupture : Outlook", ok and r["mail"] == "va@outlook.com" and v == ["gmail.com", "outlook.com"], (r, v))
(ok, r), v = essai({"icloud.com": None}, "ig")
check("Gmail et Outlook en rupture : iCloud", ok and r["mail"] == "va@icloud.com" and len(v) == 3, (r, v))
(ok, r), v = essai({}, "ig")
check("tout en rupture : dit en francais", not ok and r == numgen.MAIL_RUPTURE and len(v) == 3, (r, v))
check("... et pas pris pour un solde vide", not numgen.sans_credit(numgen.MAIL_RUPTURE))
for e in ("Insufficient balance", "ERR:ReadTimeout: delai", "Invalid api key"):
    (ok, r), v = essai({"gmail.com": e, "outlook.com": None}, "ig")
    check(f"« {e} » : aucun autre achat", not ok and r == e and v == ["gmail.com"], (r, v))
(ok, r), v = essai({"outlook.com": None}, "tw", "gmail.com")
check("domaine demande (Mail X) : pas de repli", not ok and v == ["gmail.com"], (r, v))
(ok, r), v = essai({"outlook.com": None}, "tt")
check("service sans repli : Gmail seul", not ok and v == ["gmail.com"], (r, v))

print(f"\n{len(ECHECS)} echec(s)")
sys.exit(1 if ECHECS else 0)
