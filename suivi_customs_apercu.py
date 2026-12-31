# -*- coding: utf-8 -*-
"""suivi_customs_apercu.py — Voir le suivi des customs sans Discord.

    python suivi_customs_apercu.py [fichier.html]

Fausses demandes, faux Discord, dossier temporaire : rien ne part et data/
n'est ni lu ni ecrit. Les messages sortent du vrai code (suivi_customs), pour
qu'il juge ce qui sera en ligne et pas un dessin.
"""
import html
import re
import sys
import tempfile
import time
from pathlib import Path

import demandes_custom as dc
import pointage_discord as pt
import suivi_customs as sc
import verif_discord as vd

NOMS = {"1": "Manager A", "2": "Manager B"}
CSS = """body{background:#313338;color:#dbdee1;font:15px/1.4 system-ui,sans-serif;margin:0;padding:24px}
main{max-width:640px;margin:auto}h2{font-size:14px;color:#949ba4;margin:28px 0 8px}
.m{margin:0 0 18px;white-space:pre-wrap;overflow-wrap:anywhere}.e{background:#2b2d31;border-left:4px solid;border-radius:4px;padding:10px 14px;margin-top:6px}
.t{font-weight:600;color:#f2f3f5}small{color:#949ba4;font-size:12.5px}a{color:#00a8fc;text-decoration:none}
.b{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}.b span{background:#4e5058;color:#fff;border-radius:4px;padding:6px 14px;font-size:14px}.b .p{background:#5865f2}
i{font-style:normal;background:#3c4270;color:#c9cdfb;border-radius:3px;padding:0 3px}"""


def texte(t: str) -> str:
    t = html.escape(re.sub(r"\\(.)", r"\1", t))
    t = re.sub(r"&lt;@&amp;\w+&gt;", "<i>@Managers</i>", t)
    t = re.sub(r"&lt;@(\w+)&gt;", lambda m: f"<i>@{NOMS.get(m.group(1), '?')}</i>", t)
    t = re.sub(r"\[(.+?)\]\(.+?\)", r"<a>\1</a>", t)
    t = re.sub(r"^-# (.*)$", r"<small>\1</small>", t, flags=re.M)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)


def rendre(corps) -> str:
    x = texte(corps.get("content") or "")
    for e in corps.get("embeds") or []:
        x += (f'<div class="e" style="border-color:#{e["color"]:06x}"><div class="t">{texte(e["title"])}</div>{texte(e["description"])}'
              + (f'\n<small>{texte(e["footer"]["text"])}</small>' if e.get("footer") else "") + "</div>")
    for r in corps.get("components") or []:
        x += '<div class="b">' + "".join(f'<span{" class=p" if b["style"] == 1 else ""}>{b.get("label") or b["emoji"]["name"]}</span>'
                                         for b in r["components"]) + "</div>"
    return f'<div class="m">{x}</div>'


def page() -> str:
    d = Path(tempfile.mkdtemp())
    sc.ETAT, sc.REGLAGES, sc.JOURNAL, dc.FICHIER_ETAT = (d / f"{n}.json" for n in ("etat", "reglages", "essai", "dc"))
    sc.safe_json.write(str(dc.FICHIER_ETAT), {"salons": {"customs": "10", "cat_customs": "11"}, "messages": {}})
    pt.guilde, pt._id_role, vd._EN_FOND = (lambda: "42"), (lambda n: "7"), (lambda f: f())
    pt._api = lambda *a, **k: (0, None)                 # filet : meme une erreur ici ne parlerait a personne
    now, blocs = time.time(), []

    def demande(mid, modele, fan, paye, age, etapes):
        t = dc.texte(modele, {"fan": fan, "prix": "100", "paye": paye, "duree": "5 minutes", "details": "Exemple"})
        c = sc.depuis_message({"content": t}, "1")
        c["histo"][0]["ts"] = c["bouge"] = now - age * 86400
        sc._changer(lambda x: x["customs"].update({mid: c}))
        for i, e in enumerate(etapes):
            sc.traiter({"message": {"id": mid}, "member": {"user": {"id": "2"}}}, e)
            sc._changer(lambda x: x["customs"][mid]["histo"][-1].update(ts=now - (age - i - 1) * 86400))
            sc._changer(lambda x: x["customs"][mid].update(bouge=now - (age - i - 1) * 86400))
        return rendre({"content": t, **sc.message(sc.etat()["customs"][mid])})

    blocs.append(("‼️・customs, une demande qui arrive", demande("101", "Emma MYM", "Fan A @exemple1", "50", 0, ())))
    blocs.append(("Une autre, une fois reçue", demande("102", "Lola OF", "Fan B @exemple2", "100", 6, ("envoye", "recu"))))
    blocs.append(("Livrée", demande("103", "Emma MYM", "Fan C @exemple3", "0", 3, ("envoye", "recu", "livre"))))
    demande("104", "Alicia MYM", "Fan D @exemple4", "0", 5, ("envoye",))
    blocs.append(("📋・customs-en-cours", rendre(sc.composer(sc.etat(), now))))
    from datetime import datetime
    sc.rappeler(datetime.now(pt._zone()).replace(hour=15))
    j = sc.safe_json.load(str(sc.JOURNAL), default=[])
    blocs.append(("Message privé à celui qui a demandé, à « Reçu »", rendre(next(x["corps"] for x in j if x["quoi"].startswith("« Reçu »")))))
    blocs.append(("Rappels aux managers", "".join(rendre(x["corps"]) for x in j if x["quoi"].startswith("rappel"))))
    return (f'<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Suivi des customs</title>'
            f"<style>{CSS}</style><main>" + "".join(f"<h2>{html.escape(t)}</h2>{b}" for t, b in blocs) + "</main></html>")


if __name__ == "__main__":
    sortie = Path(sys.argv[1] if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / "suivi_customs.html")
    sortie.write_text(page(), encoding="utf-8")
    print(sortie)
