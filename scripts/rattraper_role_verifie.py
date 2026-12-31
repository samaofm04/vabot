# -*- coding: utf-8 -*-
"""Donne ✅ Vérifié aux recrues de TRUST Agency restées en attente depuis le 19/12/2026.

    python scripts/rattraper_role_verifie.py          # à blanc : liste, ne change rien
    python scripts/rattraper_role_verifie.py donner   # donne le rôle

Discord refusait le rôle au bot (voir entretien_ouvert). Le réglage corrigé
sur Discord, le bot rattrape TOUT LE MONDE tout seul en quelques minutes : ce
script sert surtout à voir AVANT qui recevrait le rôle, et si le réglage est
bon. « donner » ne sert que si le bot ne le fait pas.

- à blanc, il ne fait que lire (Discord et le registre) ;
- « donner » ne vise que les recrues en attente encore membres, et s'arrête au
  premier refus. Il n'essaie même pas si le réglage est encore mauvais ;
- il n'écrit aucun fichier : le registre appartient au bot
  (entretien_parrainage), qui compte la recrue dès qu'il lui voit le rôle.

Sur le VPS, à lancer sous l'utilisateur du bot, jamais en root.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

import entretien_ouvert as eo                                 # noqa: E402
from recrutement_confirme import PRIX_ARRIVEE, PRIX_CONFIRME, dollars   # noqa: E402

REGISTRE = RACINE / "data" / "entretien_parrainages.json"
MOT = "donner"


def _nom(m) -> str:
    u = m.get("user") or {}
    return str(m.get("nick") or u.get("global_name") or u.get("username") or u.get("id"))


def _preparer() -> None:
    """Ce que le bot a déjà chargé quand il tourne, et pas un script : son
    jeton s'il n'est que dans .env, et le rôle réglé dans verif_config.json.
    Le jeton seul : avec VA_MACHINE_PROD, ce processus se prendrait pour le bot."""
    import verif_discord as vd
    if not os.environ.get("SEVEN_BOT_TOKEN"):
        from dotenv import dotenv_values
        jeton = dotenv_values(RACINE / ".env").get("SEVEN_BOT_TOKEN")
        if jeton:
            os.environ["SEVEN_BOT_TOKEN"] = jeton
    vd.configure(eo.GID)


def main(args) -> int:
    if args not in ([], [MOT]):
        print(f"Mot inconnu : {' '.join(args)}. Rien n'est fait. Sans mot : la liste. « {MOT} » : donne le rôle.")
        return 2
    try:
        # json et pas safe_json : safe_json.load peut réécrire un fichier abîmé
        attente = json.loads(REGISTRE.read_text(encoding="utf-8")).get("en_attente") or {}
    except (OSError, ValueError) as e:
        print(f"Registre des recrues illisible ({type(e).__name__}) : {REGISTRE}. Rien n'est fait.")
        return 1
    import verif_discord as vd
    with vd.sur_serveur(eo.GID):
        return _rattraper(attente, bool(args))


def _rattraper(attente, agir: bool) -> int:
    role, membres = eo.role_verifie(), eo.lire_membres()
    if not role or membres is None:
        print("Rôle ✅ Vérifié inconnu ou membres illisibles : rien n'est fait.")
        return 1
    par_id = {str(m["user"]["id"]): m for m in membres}
    sans = {str(m["user"]["id"]) for m in eo.sans_role(membres, role)}
    a_servir = [u for u in attente if u in sans]
    deja = [u for u in attente if u in par_id and u not in sans]
    partis = [u for u in attente if u not in par_id]
    autres = len(sans) - len(a_servir)

    diag = eo.diagnostic()
    print("Réglage Discord : " + ("bon, le bot peut donner ✅ Vérifié." if not diag["cause"] else
                                  f"MAUVAIS, {diag['texte']}.\n  À faire : {diag['geste']}."))
    print(f"\n{len(attente)} recrue(s) en attente dans le registre : {len(a_servir) + len(deja)} encore membres, "
          f"{len(partis)} partie(s) du serveur (rien à leur donner).")
    if deja:
        print(f"{len(deja)} ont déjà le rôle : le bot les compte à son prochain passage.")
    print(f"\nRecevraient ✅ Vérifié ({len(a_servir)}) :")
    for u in a_servir:
        r = attente[u] or {}
        p = str(r.get("parrain") or "?")
        parrain = _nom(par_id[p]) if p in par_id else p
        print(f"  - {_nom(par_id[u])} ({u}), arrivé le {str(r.get('arrivee') or '?')[:10]}, invité par {parrain}")
    n = len(a_servir)
    print(f"\nCe que ça déclenche pour ces {n} :\n"
          f"  - prime d'arrivée : {dollars(PRIX_ARRIVEE)} chacune à son recruteur, {dollars(PRIX_ARRIVEE * n)} en tout, "
          "comptés dans la semaine EN COURS ;\n"
          f"  - {n} messages dans parrainage (la recrue et son recruteur y sont mentionnés), "
          f"et {n} lignes dans qui-t-a-invité ;\n"
          f"  - chacune passe en « à confirmer » si elle est vérifiée sur un TRUST ; "
          f"{dollars(PRIX_CONFIRME)} de plus seulement quand un BOSS confirme ;\n"
          "  - les salons réservés à ✅ Vérifié et le bouton « parler à un responsable » s'ouvrent. "
          "Aucun message privé.")
    print(f"\n{autres} autre(s) membre(s) sans le rôle, sans recruteur en attente : pas visés ici, "
          "le bot les sert tout seul dès que le réglage est bon.")
    if not agir:
        print(f"\nÀ blanc : rien n'a été fait. Pour donner le rôle : python scripts/{Path(__file__).name} {MOT}")
        return 0
    if diag["cause"]:
        print("\nRien n'a été donné : Discord refuserait. Corriger le réglage d'abord.")
        return 1
    donnes = partis_depuis = 0
    for u in a_servir:
        etat, code, corps = eo.poser_role(u, role)
        if etat == "refus":
            print(f"\nArrêt : Discord refuse (HTTP {code} {corps.get('message') or ''}). "
                  f"{donnes} donné(s), {n - donnes - partis_depuis} restant(s).")
            return 1
        donnes += etat == "ok"
        partis_depuis += etat == "parti"
        time.sleep(0.5)
    print(f"\nFait : {donnes} donné(s)" + (f", {partis_depuis} parti(s) entre-temps" if partis_depuis else "") + ".")
    return 0


if __name__ == "__main__":
    _preparer()
    sys.exit(main(sys.argv[1:]))
