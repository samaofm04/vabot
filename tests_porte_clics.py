# -*- coding: utf-8 -*-
"""La porte des clics Discord (/discord/interactions) : la signature se verifie
sans lire le disque, sinon un site charge depasse les 3 s de Discord.

    python tests_porte_clics.py
"""
import sys
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import verif_discord as vd

OK, KO = 0, []


def verifier(nom, cond):
    global OK
    if cond:
        OK += 1
    else:
        KO.append(nom)


def cle():
    k = Ed25519PrivateKey.generate()
    return k, k.public_key().public_bytes_raw().hex()


(siri, pub_siri), (neuf, pub_neuf), (pirate, _) = cle(), cle(), cle()
CLES, LECTURES, FOND = [pub_siri], [], []
vd._charger_config = lambda: LECTURES.append(1)
vd.cles_publiques = lambda: list(CLES)
vd._EN_FOND = FOND.append
T, CORPS = "1700000000", b'{"type":3}'


def signe(k, corps=CORPS):
    return k.sign(T.encode() + corps).hex()


verifier("premier clic : cles lues, accepte", vd.signature_du_clic(CORPS, signe(siri), T) and len(LECTURES) == 1)
verifier("clics suivants : acceptes sans rien relire",
         all(vd.signature_du_clic(CORPS, signe(siri), T) for _ in range(5)) and len(LECTURES) == 1)
verifier("sans signature : refuse, sans rien lire", not vd.signature_du_clic(CORPS, "", "") and len(LECTURES) == 1)
verifier("signature d'un autre : refusee", not vd.signature_du_clic(CORPS, signe(pirate), T))
verifier("corps modifie : refuse", not vd.signature_du_clic(b'{"type":2}', signe(siri), T))
verifier("signature illisible : refusee", not vd.signature_du_clic(CORPS, "zz", T))
CLES.append(pub_neuf)
verifier("bot ajoute : accepte des son premier clic", vd.signature_du_clic(CORPS, signe(neuf), T))
n = len(LECTURES)
vd._CLES_CLICS["ts"] = time.time() - 90
verifier("cles vieilles de 90 s : le clic n'attend pas", vd.signature_du_clic(CORPS, signe(siri), T) and len(LECTURES) == n)
vd.signature_du_clic(CORPS, signe(siri), T)
verifier("... une seule relecture, en fond", len(FOND) == 1)
CLES.remove(pub_neuf)
FOND.pop()()
verifier("cle retiree : refusee apres la relecture", not vd.signature_du_clic(CORPS, signe(neuf), T)
         and not vd._CLES_CLICS["relit"])
CLES.remove(pub_siri)
vd._CLES_CLICS["ts"] = time.time() - 1900
verifier("cles trop vieilles : relues avant de repondre", not vd.signature_du_clic(CORPS, signe(siri), T))

print(f"{OK} réussites, {len(KO)} échecs")
for k in KO:
    print("  -", k)
sys.exit(1 if KO else 0)
