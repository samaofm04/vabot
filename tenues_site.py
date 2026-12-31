# -*- coding: utf-8 -*-
"""tenues_site.py — l'écran « Tenues » du site : les photos que
tenues_drive.py a rangées, en Feed / Push / Stories / Día a día.

Propriétaire, 22/12/2026 : « pas dans un drive, ouvre-moi dans le site ».
Un bouton par model, un onglet par dossier et « Personnalisé », les tenues de la
plus ancienne à la plus récente, les photos presque pareilles côte à côte
(tenues_proches.py), un filtre par mois, trimestre et semaine, un clic ouvre la photo entière. Le rangement vient de data/tenues_registre.json, tel
quel : le site et le Drive ne peuvent pas dire deux choses différentes.

Les onglets sont des boutons radio, rien à rebrancher quand l'onglet est
réinjecté dans la page. tenues_app.js ouvre la photo en grand (gauche / droite,
comme les Stories de la Bibliothèque), jamais dans un autre onglet. Pour un
accès complet, des ronds à cocher et l'envoi dans un dossier de la médiathèque
MyPuls (tenues_envoi.py). Les autres rôles regardent.

Les images sont lues sur le Drive par l'ORIGINAL (la clé du registre), pas par
la copie : une copie qu'il sort du dossier resterait un trou à l'écran. Elles
sont gardées dans data/tenues_vues/, sinon 85 allers-retours vers Google à
chaque ouverture.
"""
from __future__ import annotations

import calendar
import html
import itertools
import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

import safe_json
import tenues_drive as td
import tenues_envoi as envoi

CACHE = td.BOT_DIR / "data" / "tenues_vues"
COTE = 480
#: La page demande ses vignettes toutes à la fois : quatre lectures du Drive en
#: même temps, les autres attendent.
_PLACES = threading.BoundedSemaphore(4)
#: Combien de fils du site (16 en tout) peuvent rester à attendre une vignette
#: pas encore faite. Le 31/12/2026, 194 vignettes neuves de Scripts > Drive les
#: prenaient tous : jusqu'à 133 pages et boutons Discord faisaient la queue.
_GUICHETS = threading.BoundedSemaphore(4)
#: Les autres reçoivent un 503 tout de suite. Une balise image ne réessaie
#: jamais : ce script redemande, quatre à la fois, sans que l'écran voie
#: l'erreur (Scripts retire l'image dès qu'elle échoue). Son cookie dit au
#: serveur que la page sait réessayer ; sans lui, elle attend comme avant.
_PATIENTE = """<script>(function(){
if(window.__vignettes){return;}
window.__vignettes=1;
document.cookie='vignettes=1;path=/;samesite=lax';
var file=[],n=0;
function essai(x){
  var i=x[0],u=x[1];
  function fin(){n--;i.style.opacity='';suivant();}
  if(!i.isConnected||i.src!==u){fin();return;}
  fetch(u,{credentials:'same-origin'}).then(function(r){
    return r.status===503?'attendre':r.blob().then(function(){return r.ok;});
  }).catch(function(){return false;}).then(function(ok){
    if(ok==='attendre'){setTimeout(function(){essai(x);},1000);return;}
    if(i.src===u){i.__vignette=u;if(ok){i.src=u;}else{i.dispatchEvent(new Event('error'));}}
    fin();
  });
}
function suivant(){while(n<4&&file.length){n++;essai(file.shift());}}
window.addEventListener('error',function(e){
  var i=e.target;
  if(!i||i.tagName!=='IMG'||i.__vignette===i.src){return;}
  if(!/^[/](tenues[/]photo[/].+[?]vignette=1|scripts[/]drive[/]vignette[/].+)$/.test(i.getAttribute('src')||'')){return;}
  e.stopImmediatePropagation();
  i.style.opacity='0';
  file.push([i,i.src]);
  suivant();
},true);
})();</script>"""
#: Ce qui parle à MyPuls, posé par register(). None : le bouton dit quoi faire.
_MYPULS = None

#: Les models viennent de models_vault.py, la table que le propriétaire
#: remplit lui-même par le « + » : montrées même sans rien de rangé, il les
#: veut prêtes d'avance. La clé d'ici est le nom des LIVRAISONS Telegram
#: (drive_queue, dossiers de la semaine), celui de son dossier Drive : le tri
#: ne trouverait rien sous un autre nom, et le prénom affiché peut différer.


def models_montrees() -> List[str]:
    """Celles de la table, par prénom. Le registre du tri peut connaître une
    model qui n'y est plus (retirée par « + ») : elle n'est pas montrée, et le
    journal le dit une fois."""
    import models_vault
    l = [e["livraisons"] for e in models_vault.toutes()]
    hors = sorted(set(td._lire_registre()) - set(l))
    if hors and _DIT.get("hors") != hors:
        _DIT["hors"] = hors
        print(f"[tenues] rangées mais retirées d'Outfits : {', '.join(hors)}", flush=True)
    return sorted(l, key=prenom)


_DIT: Dict[str, Any] = {}


def prenom(model: str) -> str:
    import models_vault
    e = models_vault.par_livraisons(model)
    return e["nom"] if e else model.capitalize()


def marche_de(model: str) -> str:
    """Le marché de la model (marche.py), par sa clé de la table : le nom des
    livraisons n'est pas toujours son prénom."""
    import marche
    import models_vault
    e = models_vault.par_livraisons(model)
    return marche.de(e["cle"] if e else prenom(model).lower())


def tete(model: str) -> str:
    """La photo du bouton : celle posée dans Vault › Models, sinon celle de
    l'identité du site."""
    import models_vault
    e = models_vault.par_livraisons(model)
    return (models_vault.photo_url(e["cle"]) if e else "") or f"/identity/avatar/{model}"

#: L'onglet « Personnalisé » : une tenue entière d'un coup d'œil. Propriétaire,
#: 22/12/2026 : « je retrouve les photos de feed, push et les stories ».
PERSO = ("Feed", "Push", "Stories")

#: Au-delà, une tenue relivrée est une autre série (voir _series).
ECART_SERIE_S = 30 * 86400

T = {"fr": {"perso": "Personnalisé", "vide": "Rien de rangé pour l’instant.", "tenue": "☑ Tout", "recu": "Livrée sur Telegram le ",
            "off": "Désactivée", "offd": "Désactiver pour l’envoi", "offr": "Réactiver pour l’envoi"},
     "en": {"perso": "Custom", "vide": "Nothing sorted yet.", "tenue": "☑ All", "recu": "Delivered on Telegram: ",
            "off": "Turned off", "offd": "Turn off for sending", "offr": "Turn back on for sending"}}
MOIS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
#: Les textes de tenues_app.js.
T_JS = {"fr": {"dossier": "Dossier MyPuls", "nouveau": "+ Nouveau dossier", "nom": "Nom du dossier", "charge": "Un instant…",
               "photo": "photo", "photos": "photos", "envoyer": "Envoyer sur MyPuls", "annuler": "Annuler", "tout": "☑ Tout", "verif": "MyPuls la range…",
               "code": "MyPuls attend le code reçu par e-mail.", "regler": "Entrer le code", "essai": "L’envoi s’allume après l’essai dans le dossier TEST.",
               "choisis": "Choisis un dossier.", "deja": "Déjà dans ce dossier", "dejaen": "Déjà envoyée dans", "autredos": "un dossier MyPuls", "dejala": "déjà dans", "dejala2": "déjà dans le dossier",
               "vers": "Envoi vers ", "rien": "Rien à envoyer", "dans": "dans", "envoyee": "envoyée", "envoyees": "envoyées", "attente": "en attente",
               "pasenvoyee": "pas envoyée", "reduire": "Réduire", "agrandir": "Agrandir",
               "laissees": "pas envoyées", "sur": "sur", "reprendre": "Réessayer", "sauter": "Passer celle-ci", "arreter": "Arrêter", "arret": "Arrêt : la photo en route finit d’arriver…", "arretee": "Envoi arrêté",
               "fini": "Envoi terminé", "fermer": "Fermer", "prec": "Précédent (←)", "suiv": "Suivant (→)", "cocher": "Sélectionner cette photo",
               "floue": "le Drive ne rend pas la photo entière", "langue": "fr",
               "dates": "Toutes les dates", "sansdate": "Sans date", "semaine": "Semaine ", "periode": "Période", "reseau": "Le site ne répond pas.",
               "pp": "personnes", "ppc": "consentement requis", "ppattente": "analyse…", "ppnon": "non analysée",
               "ppcoche": "{n} avec 2 personnes ou plus : consentement requis", "pplaisse": "{n} laissée(s) décochée(s) : 2 personnes ou plus",
               "ppnonc": "{n} non analysée(s)", "ppattc": "{n} pas encore analysée(s)",
               "ppattl": "{n} pas encore analysée(s), laissée(s) décochée(s)",
               "versq": "Déplacer vers…", "deplacer": "Déplacer", "nouvelle": "+ Nouvelle tenue", "choisist": "Choisis une tenue.",
               "deplacees": "{n} déplacée(s) vers « {t} »", "enfile": "Demandé : l’écran se met à jour quand le tri l’a fait (quelques minutes s’il range une livraison).",
               "lache": "Lâcher ici", "off": "Désactivée", "offd": "Désactiver pour l’envoi", "offr": "Réactiver pour l’envoi", "desact": "Désactiver", "react": "Réactiver", "offcoche": "{n} désactivée(s) parmi les cochées : non envoyée(s)", "offenv": "désactivée(s), non envoyée(s)", "offtout": "Les photos cochées sont toutes désactivées : rien à envoyer.", "enreg": "Sauvegarde…", "ensuite": "{n} en attente", "qfile": "En file", "qmettre": "Mettre en file d’attente", "qapres": "Ensuite", "qretirer": "Retirer de la file", "sauve": "Tout est sauvegardé ✓", "perdu": "Une sauvegarde n’a pas abouti : l’écran remontre ce qui est enregistré.", "ordonne": "Ordre enregistré · {n} renommée(s) dans le Drive", "gardees": "{n} laissée(s) : tu l’avais renommée dans le Drive"},
        "en": {"dossier": "MyPuls folder", "nouveau": "+ New folder", "nom": "Folder name", "charge": "One moment…",
               "photo": "photo", "photos": "photos", "envoyer": "Send to MyPuls", "annuler": "Cancel", "tout": "☑ All", "verif": "MyPuls is filing it…",
               "code": "MyPuls is waiting for the code sent by e-mail.", "regler": "Enter the code", "essai": "Sending turns on after the trial in the TEST folder.",
               "choisis": "Pick a folder.", "deja": "Already in this folder", "dejaen": "Already sent to", "autredos": "a MyPuls folder", "dejala": "already in", "dejala2": "already in the folder",
               "vers": "Sending to ", "rien": "Nothing to send", "dans": "to", "envoyee": "sent", "envoyees": "sent", "attente": "waiting",
               "pasenvoyee": "not sent", "reduire": "Collapse", "agrandir": "Expand",
               "laissees": "not sent", "sur": "of", "reprendre": "Try again", "sauter": "Skip this one", "arreter": "Stop", "arret": "Stopping: the photo on its way finishes…", "arretee": "Sending stopped",
               "fini": "All sent", "fermer": "Close", "prec": "Previous (←)", "suiv": "Next (→)", "cocher": "Select this photo",
               "floue": "Drive did not return the full photo", "langue": "en",
               "dates": "Any date", "sansdate": "No date", "semaine": "Week ", "periode": "Period", "reseau": "The site is not responding.",
               "pp": "people", "ppc": "consent required", "ppattente": "analysing…", "ppnon": "not analysed",
               "ppcoche": "{n} with 2 people or more: consent required", "pplaisse": "{n} left unticked: 2 people or more",
               "ppnonc": "{n} not analysed", "ppattc": "{n} not analysed yet",
               "ppattl": "{n} not analysed yet, left unticked",
               "versq": "Move to…", "deplacer": "Move", "nouvelle": "+ New outfit", "choisist": "Pick an outfit.",
               "deplacees": "{n} moved to “{t}”", "enfile": "Requested: the screen updates once the sorter has done it (a few minutes if it is filing a delivery).",
               "lache": "Drop here", "off": "Turned off", "offd": "Turn off for sending", "offr": "Turn back on for sending", "desact": "Turn off", "react": "Turn on", "offcoche": "{n} turned off among the ticked ones: not sent", "offenv": "turned off, not sent", "offtout": "All ticked photos are turned off: nothing to send.", "enreg": "Saving…", "ensuite": "{n} waiting", "qfile": "Queued", "qmettre": "Add to the queue", "qapres": "Next", "qretirer": "Remove from queue", "sauve": "All saved ✓", "perdu": "A save did not go through: the screen shows what is saved.", "ordonne": "Order saved · {n} renamed in Drive", "gardees": "{n} left alone: you had renamed it in Drive"}}

# Les cases cachées font 1 px : à la largeur que le site donne aux champs, elles
# débordaient à droite, le téléphone élargissait la page et la barre du bas
# sortait de l'écran.
# Vignettes et date : celles des Posts et Stories de la Bibliothèque (carrées,
# espacement 14, .card-date-badge). Bloc de tenue : son .box.
# Arrondis : ceux de la Bibliothèque (vignette 10, .box 12, .media-pill 18,
# .action-bar-inner 14, .action-icon 9, boutons d'en-tête 10 et 8).
# Propriétaire, 22/12/2026 : « ne garde pas les trucs en mode carré ».
_CSS = """
.tns{--b:#2a2a2a;--f:#9a9a9a;--c:#1a1a1a;--x:#eee;color:var(--x);margin-bottom:40px}
body.infloww .tns{--b:#444;--c:#242424;--x:#f2f2f2}
body.light .tns{--b:#e0e0e0;--f:#666;--c:#fff;--x:#151515}
.tns>input,.tns .tns-v>label input{position:absolute;width:1px!important;height:1px;min-width:0;margin:0;padding:0;opacity:0;pointer-events:none}
.tns>label{display:inline-flex;gap:8px;align-items:center;height:38px;padding:0 16px;margin:0 6px 18px 0;border:1px solid var(--b);border-radius:18px;background:var(--c);color:var(--f);cursor:pointer;font-size:14px;font-weight:600;width:auto}
.tns>label span{font-weight:400}
.tns-m>label{height:48px;padding:0 16px 0 8px;border-radius:10px}
.tns-m>label img{width:34px;height:34px;border-radius:50%;object-fit:cover;display:block}
.tns-m>.mvt-plus{display:inline-flex;align-items:center;justify-content:center;vertical-align:top;width:48px;height:48px;margin:0 6px 18px 0;padding:0;border:1px dashed var(--b);border-radius:10px;background:var(--c);color:var(--x);font:600 24px/1 inherit;cursor:pointer;box-shadow:none;min-width:0}
.tns-m>.mvt-plus:hover{border-color:var(--ui-accent,#3b82f6)}
.tns>input:checked+label{border-color:var(--ui-accent,#3b82f6);color:var(--x)}
.tns>input:focus-visible+label{outline:2px solid var(--ui-accent,#3b82f6)}
.tns>div{display:none}
.tns h3{font-size:14px;margin:0 0 10px;padding-bottom:7px;border-bottom:1px solid var(--b);color:var(--x)}
.tns h3 span{color:var(--f);font-weight:400;margin-left:6px}
.tns section{margin-bottom:16px;padding:16px;border:1px solid var(--b);border-radius:12px}
.tns-p{display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:14px}
.tns .tns-p a{display:block;text-decoration:none;color:var(--f)!important;font-size:12px}
.tns-p img{width:100%;aspect-ratio:1;object-fit:cover;display:block;border-radius:10px;background:var(--c);margin-bottom:5px}
.tns .tns-v{position:relative}
.tns .card-date-badge{position:absolute;top:8px;left:8px;background:rgba(255,255,255,.92);color:#1a1a1a;font-size:11px;font-weight:700;padding:4px 10px;border-radius:6px;backdrop-filter:blur(8px);letter-spacing:.01em;pointer-events:none;box-shadow:0 2px 8px rgba(0,0,0,.2),0 0 0 1px rgba(255,255,255,.4) inset}
.tns .tns-v>label{position:absolute;top:8px;right:8px;margin:0;width:auto;cursor:pointer}
.tns .tns-v>label input:focus-visible+.sel-circle{outline:2px solid var(--ui-accent,#3b82f6);outline-offset:2px}
.tns .tns-pp{position:absolute;left:8px;right:8px;top:38px;display:flex;flex-direction:column;align-items:flex-start;gap:1px;pointer-events:none}
.tns .tns-pp b,.tns .tns-pp small{padding:3px 8px;border-radius:6px;font-size:11px;line-height:1.25;background:rgba(0,0,0,.72);color:#fff}
.tns .tns-pp.deux b{background:#dc2626;color:#fff;font-weight:700}.tns .tns-pp.deux small{background:rgba(220,38,38,.88);color:#fff}
.tns .tns-v.deux img{outline:3px solid #dc2626;outline-offset:-3px}
.tns .tns-v.la img{opacity:.45}
.tns .tns-v.la a::after{content:' ✓';color:#22c55e;font-weight:700}
.tns .tns-v .tns-dj{display:block;margin-top:4px;max-width:100%;box-sizing:border-box;width:max-content;padding:3px 8px;border-radius:6px;background:rgba(21,128,61,.92);color:#fff;font-size:11px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;pointer-events:none}
.tns .tns-t{width:auto;height:auto;margin:-5px 0 -5px 10px;vertical-align:middle;padding:4px 10px;border:1px solid var(--b);border-radius:8px;background:none;color:var(--f);font-family:inherit;font-size:13px;font-weight:400;cursor:pointer}
.tns .tns-t+.tns-t{margin-left:6px}
.tns .tns-t:hover{color:var(--x)}
.tns .tns-t[aria-pressed=true]{border-color:var(--ui-accent,#3b82f6);color:var(--x)}
.tns-m>.tns-b{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:900;display:flex;align-items:center;flex-wrap:wrap;gap:10px;width:max-content;max-width:calc(100vw - 24px);box-sizing:border-box;padding:12px 14px;background:var(--c);border:1px solid var(--b);border-radius:14px;box-shadow:0 10px 30px rgba(0,0,0,.4);font-size:14px;overflow:hidden}
.tns-m>.tns-e{position:fixed;right:24px;top:72px;z-index:900;display:flex;flex-direction:column;width:340px;max-width:calc(100vw - 24px);max-height:min(520px,calc(100vh - 110px));box-sizing:border-box;background:var(--c);border:1px solid var(--b);border-radius:14px;box-shadow:0 10px 30px rgba(0,0,0,.4);font-size:13px;overflow:hidden}
.tns-e .tt{display:flex;align-items:flex-start;gap:10px;padding:14px 14px 10px}
.tns-e .tt>div{flex:1;min-width:0}
.tns-e .tt b{display:block;font-size:15px;line-height:1.35;overflow-wrap:anywhere}
.tns-e .tt span,.tns-e small{color:var(--f)}
.tns-e .jauge{display:block;flex:none;height:4px;margin:0 14px 10px;border-radius:4px;background:var(--b);overflow:hidden}
.tns-e .jauge i{display:block;height:100%;width:0;background:var(--ui-accent,#3b82f6);transition:width .8s}
.tns-e>p.mal{margin:0;padding:0 14px 10px;color:#ef4444;line-height:1.4}.tns-e>p.mal:empty{display:none}
.tns-e .bt{display:flex;flex-wrap:wrap;gap:8px;padding:0 14px 12px}.tns-e .bt:empty{display:none}
.tns-e .fi{display:flex;flex-direction:column;gap:6px;padding:0 14px 12px}.tns-e .fi:empty{display:none}.tns-e .fi>b{font-size:12px;color:var(--f)}.tns-e .fi>div{display:flex;align-items:center;gap:8px}.tns-e .fi>div>span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.tns-e .fi button{flex:none}
.tns-e button{width:auto;height:34px;margin:0;padding:0 12px;border:1px solid var(--b);border-radius:9px;background:var(--c);color:var(--x);font-family:inherit;font-size:13px;cursor:pointer}
.tns-e button.fort{background:var(--ui-accent,#3b82f6);border-color:var(--ui-accent,#3b82f6);color:var(--ui-on-accent,#fff);font-weight:600}
.tns-e button.pli{flex:none;width:34px;padding:0}
.tns-e .li{overflow-y:auto;overscroll-behavior:contain;min-height:0}
.tns-e .li>div{display:flex;align-items:center;gap:10px;padding:8px 14px;border-top:1px solid var(--b)}
.tns-e .li img{flex:none;width:38px;height:38px;border-radius:8px;object-fit:cover;background:var(--b)}
.tns-e .li p{flex:1;min-width:0;margin:0;line-height:1.35;color:var(--x);overflow-wrap:anywhere}
.tns-e .li small{display:block;font-size:12px}
.tns-e svg{flex:none;width:26px;height:26px;transform:rotate(-90deg);visibility:hidden}
.tns-e .envoi svg{visibility:visible}.tns-e .range svg{animation:tnsTour 1s linear infinite}
.tns-e circle{fill:none;stroke-width:3;stroke:var(--b)}
.tns-e circle.plein{stroke:var(--ui-accent,#3b82f6);stroke-linecap:round;stroke-dasharray:100;stroke-dashoffset:100;transition:stroke-dashoffset .8s}
.tns-e .fait,.tns-e .deja,.tns-e .rate{position:relative}
.tns-e .fait::after,.tns-e .deja::after{content:'✓';position:absolute;right:20px;color:#22c55e;font-size:17px;font-weight:700}
.tns-e .deja::after{color:var(--f)}.tns-e .rate small{color:#ef4444}
.tns-e.plie .li{display:none}
@keyframes tnsTour{to{transform:rotate(270deg)}}
@media(prefers-reduced-motion:reduce){.tns-e .range svg{animation:none}}
.tns-b button,.tns-b select,.tns-b input{height:36px;width:auto;margin:0;padding:0 12px;border:1px solid var(--b);border-radius:9px;background:var(--c);color:var(--x);font-family:inherit;font-size:14px;cursor:pointer}
.tns-b select,.tns-b input{max-width:220px}
.tns-b button.fort{background:var(--ui-accent,#3b82f6);border-color:var(--ui-accent,#3b82f6);color:var(--ui-on-accent,#fff);font-weight:600}
.tns-b button:disabled{opacity:.6}
.tns .tns-b a{color:var(--ui-accent,#3b82f6)!important;font-weight:600}
.tns-b .gris{color:var(--f)}.tns-b .mal{color:#ef4444;max-width:420px}.tns-b .bon{color:#22c55e}
.tns .tns-v[hidden],.tns section[hidden]{display:none}
.tns .tns-v[draggable=true]{cursor:grab}
.tns .tns-v.off img{opacity:.3;filter:grayscale(1)}
.tns .tns-v .tns-om{position:absolute;left:50%;top:calc(50% - 22px);transform:translateX(-50%);padding:4px 10px;border-radius:6px;background:rgba(0,0,0,.78);color:#fff;font-size:12px;font-weight:700;white-space:nowrap;pointer-events:none}
.tns .tns-v .tns-o{position:absolute;top:8px;right:44px;width:28px;height:28px;min-width:0;margin:0;padding:0;border:0;border-radius:50%;background:rgba(0,0,0,.55);color:#fff;font:600 16px/28px inherit;font-family:inherit;text-align:center;cursor:pointer;box-shadow:none;opacity:.85}
.tns .tns-v .tns-o:hover{opacity:1}
.tns .tns-v .tns-o[aria-pressed=true]{background:#dc2626;opacity:1}
.tns .tns-v .tns-o:focus-visible{outline:2px solid var(--ui-accent,#3b82f6);outline-offset:2px}
.tns .tns-v.part{opacity:.35}
.tns .tns-v.avant{box-shadow:-5px 0 0 var(--ui-accent,#3b82f6);border-radius:10px}
.tns .tns-v.apres{box-shadow:5px 0 0 var(--ui-accent,#3b82f6);border-radius:10px}
.tns section.cible{border-color:var(--ui-accent,#3b82f6);box-shadow:0 0 0 2px var(--ui-accent,#3b82f6) inset;background:rgba(59,130,246,.08)}
.tns section.cible h3::after{content:attr(data-lache);margin-left:10px;color:var(--ui-accent,#3b82f6);font-weight:600}
.tns-f{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:0 0 14px}
.tns-f button{width:auto;height:30px;margin:0;padding:0 12px;border:1px solid var(--b);border-radius:18px;background:none;color:var(--f);font-family:inherit;font-size:13px;font-weight:600;cursor:pointer}
.tns-f button span{font-weight:400;margin-left:5px}
.tns-f button[aria-pressed=true]{border-color:var(--ui-accent,#3b82f6);color:var(--x)}
.tns-f button:disabled{opacity:.4;cursor:default}
.tns-f i{width:1px;height:18px;background:var(--b)}
.tns-f hr{flex-basis:100%;height:0;margin:0;border:0}
.tns-g{display:flex;position:fixed;inset:0;background:rgba(0,0,0,.78);backdrop-filter:blur(8px);z-index:9700;align-items:center;justify-content:center;padding:60px 80px;animation:lbFade .2s;touch-action:pinch-zoom}
.tns-g .lb-stage{max-width:none}
.tns-g .lb-content-wrap img{--h:calc(100vh - 120px);width:min(100%,calc(var(--h) * var(--r,.75)));aspect-ratio:var(--r,.75);height:auto;object-fit:contain;display:block;border-radius:12px;background:#000;box-shadow:0 24px 60px rgba(0,0,0,.5)}
.tns-g .lb-header label{position:relative;margin:0}
.tns-g .lb-header input{position:absolute;width:1px!important;height:1px;min-width:0;margin:0;padding:0;opacity:0}
.tns-g button:focus-visible,.tns-g input:focus-visible+.sel-circle{outline:2px solid #fff;outline-offset:2px}
body.sfw-on .tns img{filter:blur(22px) saturate(.5)}
.tns-m>.tns-trier,.tns .tri-ui button{display:inline-flex;align-items:center;justify-content:center;gap:8px;cursor:pointer;width:auto;min-width:0;margin:0;padding:0 13px;height:38px;border:1px solid var(--b);border-radius:10px;background:var(--c);color:var(--x);font-family:inherit;line-height:1.2;font-size:14px;font-weight:600;box-shadow:none}
.tns-m>.tns-trier{height:48px;vertical-align:top;margin:0 6px 18px 0;padding:0 17px 0 12px}
.tns-m>.tns-trier:hover,.tns .tri-ui button:hover{border-color:var(--ui-accent,#3b82f6)}
.tns-m>.tns-trier img,body.sfw-on .tns-m>.tns-trier img{filter:none;display:block;width:26px;height:26px;padding:1px;box-sizing:border-box;color-scheme:only light;background:#fff;border-radius:8px}
.tns .tri-ui{position:fixed;inset:0;margin:auto;padding:0;width:min(560px,94vw);max-width:94vw;max-height:90dvh;overflow:auto;overscroll-behavior:contain;color:var(--x);background:var(--c);border:1px solid var(--b);border-radius:20px;box-shadow:0 24px 80px #0005;font-size:14px;line-height:1.45;text-align:left;color-scheme:dark}
body.light .tns .tri-ui{color-scheme:light}
.tns .tri-ui::backdrop{background:#0009;backdrop-filter:blur(4px)}
.tns .tri-ui *{box-sizing:border-box}
.tns .tri-ui header,.tns .tri-ui .tri-flex{display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap}
.tns .tri-ui header{position:sticky;top:0;z-index:1;background:var(--c);padding:16px 21px;border-bottom:1px solid var(--b);font-size:19px;font-weight:700}
.tns .tri-ui header button{font-size:21px;width:34px;height:34px;border:0}
.tns .tri-ui article{display:grid;gap:12px;padding:18px 21px;border-bottom:1px solid var(--b)}
.tns .tri-ui small{font-size:13px;font-weight:400;color:var(--f);line-height:1.45;overflow-wrap:anywhere}
.tns .tri-ui button.tri-go{background:var(--x);color:var(--c);border:0;height:42px}
.tns .tri-ui button:disabled,.tns .tri-ui input:disabled,.tns .tri-ui select:disabled{opacity:.5;cursor:default}
.tns .tri-ui :focus-visible,.tns-m>.tns-trier:focus-visible{outline:2px solid var(--ui-accent,#3b82f6);outline-offset:3px}
.tns .tri-ui label{display:flex;align-items:center;gap:10px;margin:0;font-weight:600;font-size:14px;color:var(--x)}
.tns .tri-ui input[type=checkbox]{appearance:auto;position:static;opacity:1;width:17px;height:17px;min-width:0;margin:0;accent-color:var(--ui-accent,#3b82f6)}
.tns .tri-ui select,.tns .tri-ui input[type=time]{width:auto;min-width:0;flex:1;margin:0;height:39px;border-radius:9px;padding:0 10px;color:var(--x);font-size:14px;background:var(--c);border:1px solid var(--b)}
.tns .tri-ui .tri-pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.tns .tri-ui .tri-pair img{display:block;width:100%;height:min(25vh,214px);background:#8881;border-radius:10px;object-fit:contain;margin-bottom:7px}
.tns .tri-ui .tri-pair b{display:block;font-size:14px;overflow-wrap:anywhere}
.tns .tri-ui [role=status]:empty{display:none}
.tns .tri-ui details{font-size:13px;overflow-wrap:anywhere}
.tns .tri-ui summary{cursor:pointer}
.tns .tri-ui .tri-warn{color:#e09845}
body.light .tns .tri-ui .tri-warn{color:#935011}
.tns h3 button.tns-lot{display:inline-flex;align-items:center;justify-content:center;vertical-align:middle;width:30px;min-width:30px;height:30px;padding:4px;margin:0 0 0 7px;border-radius:9px;background:var(--c);border:1px solid var(--b);cursor:pointer}
.tns h3 button.tns-lot:hover,.tns h3 button.tns-lot:focus-visible{border-color:var(--ui-accent,#3b82f6)}
.tns h3 button.tns-lot img,body.sfw-on .tns h3 button.tns-lot img{filter:none;display:block;width:19px;height:19px;margin:0;background:#fff;border-radius:6px;color-scheme:only light}
@media(pointer:coarse){.tns h3 button.tns-lot{width:39px;height:39px}}
.tns-m>.tri-recu{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 14px;padding:10px 14px;border:1px solid var(--b);border-radius:11px;color:var(--x);background:var(--c);font-size:14px;line-height:1.4}
.tns-m>.tri-recu button{width:32px;min-width:32px;height:32px;border:1px solid var(--b);border-radius:8px;cursor:pointer;background:var(--c);color:var(--x);padding:0;font:inherit}
.tns .tri-ui [hidden]{display:none!important}
.tns .tri-ui .tri-choix{display:flex;flex-wrap:wrap;gap:6px}
.tns .tri-ui .tri-choix button{flex:1 1 auto;padding:0 10px;font-size:13px;font-weight:500;min-height:36px}
.tns .tri-ui .tri-choix button[aria-pressed=true]{border-color:var(--ui-accent,#3b82f6);background:color-mix(in srgb,var(--ui-accent,#3b82f6) 13%,var(--c));font-weight:650}
.tns .tri-ui .tri-dates{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.tns .tri-ui .tri-dates label{display:grid;gap:5px;text-align:left;min-width:0;font-size:13px;font-weight:500;line-height:1.35;height:auto}
.tns .tri-ui input[type=date]{position:static;appearance:auto;display:block;margin:0;padding:0 8px;box-sizing:border-box;height:40px;font:inherit;width:100%;min-width:0;max-width:100%;opacity:1;color:var(--x);background:var(--c);border-radius:9px;border:1px solid var(--b)}
.tns .tri-ui .tri-extra{padding:14px 21px;border-top:1px solid var(--b)}
.tns .tri-ui .tri-extra article{padding:14px 0 0;border:none}
.tns .tri-ui .tri-extra summary{font-weight:550}
.tns .tri-ui .tri-niveau,.tns .tri-ui .tri-carres{display:flex;align-items:center;justify-content:center;gap:8px}
.tns .tri-ui .tri-niveau b{font-size:13px;font-weight:600;min-width:46px;font-variant-numeric:tabular-nums}
.tns .tri-ui .tri-carres i{height:15px;width:15px;background:color-mix(in srgb,var(--x) 15%,transparent);border-radius:3px;display:block}
.tns .tri-ui .tri-carres i.plein,.tns .tri-ui .tri-carres i.pulse{background:var(--ui-accent,#3b82f6)}
.tns .tri-ui .tri-carres i.pulse{animation:tns-avance 1s ease-in-out infinite alternate}
.tns .tri-ui .tri-retour{justify-self:center;height:32px;font-size:13px;border:0;color:var(--f)}
.tns .tri-ui .tri-retour:hover{color:var(--x)}
@keyframes tns-avance{from{opacity:.32;transform:scale(.88)}to{opacity:1;transform:scale(1)}}
@media(prefers-reduced-motion:reduce){.tns .tri-ui .tri-carres i.pulse{animation:none;opacity:.7}}
@media(max-width:440px){.tns .tri-ui input[type=date]{font-size:13px;padding:0 3px}.tns .tri-ui .tri-dates{gap:7px}.tns .tri-ui .tri-extra{padding:13px 14px}}
@media(max-width:500px){.tns .tri-ui article,.tns .tri-ui header{padding:14px}.tns .tri-ui .tri-save{width:100%}}
@media(max-width:768px){.tns-g{padding:66px 10px 20px}.tns-g .lb-content-wrap img{--h:calc(100dvh - 90px)}.tns-g .lb-prev{left:14px}.tns-g .lb-next{right:14px}}
@media(max-width:600px){.tns section{padding:10px}.tns-p{grid-template-columns:repeat(2,1fr);gap:10px}.tns-f i{display:none}.tns>label{padding:0 11px;font-size:13px}}
"""


#: Les photos qu'il a désactivées pour l'envoi (propriétaire, 30/12/2026 :
#: « des boutons pour que je puisse désactiver des photos pour que ça ne les
#: prenne pas en compte au moment de l'envoi »). Un fichier à part, écrit par
#: le site : ni le registre (au tri) ni le Drive ne changent, et rien n'est
#: retiré de l'écran. {model: {photo: {"par", "quand"}}}.
DESACTIVEES = td.BOT_DIR / "data" / "tenues_desactivees.json"
_VERROU_OFF = threading.Lock()


def desactivees(model: str) -> Dict[str, Any]:
    return (safe_json.load(DESACTIVEES, default={}) or {}).get(model) or {}


def desactiver(model: str, ids: List[str], off: bool, par: str = "") -> List[str]:
    """Désactive (off) ou réactive des photos de l'écran. Rend celles qui
    sont désactivées parmi `ids` après le changement."""
    src = (td._lire_registre().get(model) or {}).get("sources") or {}
    ids = list(dict.fromkeys(str(i) for i in ids))
    if not ids:
        raise ValueError("Aucune photo choisie.")
    if any(not (src.get(i) or {}).get("nom") for i in ids):
        raise ValueError("Une des photos n'est plus dans l'écran. Recharge la page.")
    with _VERROU_OFF:
        tout = safe_json.load(DESACTIVEES, default={}) or {}
        l = tout.setdefault(model, {})
        for i in ids:
            if off:
                l.setdefault(i, {"par": par, "quand": int(time.time())})
            else:
                l.pop(i, None)
        if not safe_json.write(DESACTIVEES, tout):
            raise ValueError("Le choix n'a pas pu être enregistré.")
    return [i for i in ids if i in l]


def _naturel(nom: str) -> list:
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", nom)]


def _moment(s: Dict[str, Any]) -> tuple:
    """(heure de livraison, numéro du message) ; à défaut le jour, sinon à la fin."""
    if s.get("quand"):
        return tuple(s["quand"])
    try:
        return calendar.timegm(time.strptime(s.get("recu") or "", "%Y-%m-%d")), 0
    except ValueError:
        return 1 << 40, 0


def _series(src: Dict[str, Dict[str, Any]]) -> Dict[str, tuple]:
    """{photo: (rang, titre)} : les tenues de la plus ancienne à la plus récente.

    Une tenue relivrée plus d'un mois après fait DEUX séries, chacune à sa
    date : Emma a bronzé entre-temps, il ne veut pas les voir mélangées
    (propriétaire, 22/12/2026)."""
    tenues: Dict[str, list] = {}
    for i, s in sorted(src.items(), key=lambda x: _moment(x[1])):
        l = tenues.setdefault(s.get("tenue") or td.AUTRE, [])
        if not l or _moment(s)[0] - _moment(src[l[-1][-1]])[0] > ECART_SERIE_S:
            l.append([])
        l[-1].append(i)
    series = [(src[x[0]], t, x, len(l) > 1) for t, l in tenues.items() for x in l]
    # le même jour, les « Autre » passent après les vraies tenues
    series.sort(key=lambda x: (x[0].get("recu") or "9", x[1] in (td.AUTRE, td.SANS_TENUE), _moment(x[0]), _naturel(x[1])))
    return {i: (n, t + (f" · {_date(p.get('recu'))}" if coupee else "")) for n, (p, t, x, coupee) in enumerate(series) for i in x}


def groupes(l: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Les photos dans l'ordre de l'écran, en paquets : une photo presque
    pareille à une autre de la même série vient juste après elle.

    Sauf celles dont il a choisi la place en les glissant (« rang ») : elles
    passent d'abord, dans son ordre, sans paquet ; une photo arrivée après se
    met à la suite (propriétaire, 30/12/2026 : « la cinquième, je la passe au
    niveau de la quatrième »)."""
    ici = {p["id"]: p for p in l}
    out, vues = [], set()
    rang = lambda p: (p.get("rang") is None, p.get("rang") or 0)
    for p in sorted(l, key=lambda p: (p["serie"], *rang(p), p["moment"], _naturel(p["nom"]))):
        if p["id"] in vues:
            continue
        if p.get("rang") is not None:
            vues.add(p["id"])
            out.append([p])
            continue
        paquet, reste = [], [p["id"]]
        while reste:
            i = reste.pop()
            if i in vues or i not in ici or ici[i]["serie"] != p["serie"] or ici[i].get("rang") is not None:
                continue
            vues.add(i)
            paquet.append(ici[i])
            reste += ici[i]["proches"]
        out.append(sorted(paquet, key=lambda p: (p["moment"], _naturel(p["nom"]))))
    return out


def ordonner(l: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [p for g in groupes(l) for p in g]


def photos(model: str) -> Dict[str, List[Dict[str, Any]]]:
    """{dossier: [photo]}, dans l'ordre de l'écran, qui est aussi celui de
    l'envoi vers MyPuls. Les doublons, que le tri n'a pas copiés, n'ont pas de
    nom : ils ne sont pas montrés."""
    import tenues_tri, tenues_visuel
    sources = (td._lire_registre().get(model) or {}).get("sources") or {}
    ordres = tenues_tri.ordres(model)
    return {c: tenues_visuel.appliquer(l, ordres) for c, l in classement(sources, desactivees(model)).items()}


def classement(sources, off=()):
    """Ordre de référence sans les permutations locales du bouton Trier."""
    out: Dict[str, List[Dict[str, Any]]] = {c: [] for c in td.CATEGORIES.values()}
    src = {i: s for i, s in sources.items()
           if s.get("nom") and s.get("cat") in out}
    series = _series(src)
    for i, s in src.items():
        out[s["cat"]].append({"id": i, "cat": s["cat"], "nom": s["nom"], "serie": series[i][0], "titre": series[i][1], "tenue": s.get("tenue") or td.AUTRE, "rang": s.get("rang"), "off": i in off, "moment": _moment(s),
                              "proches": s.get("proches") or [], "date": _date(s.get("recu")), "recu": s.get("recu") or ""})
    return {c: ordonner(l) for c, l in out.items()}


def a_compter(model: str) -> List[tuple]:
    """Ses photos pour personnes_photos.py : (id, md5, lecture)."""
    import personnes_photos
    src = (td._lire_registre().get(model) or {}).get("sources") or {}
    return [(i, s.get("md5") or "", personnes_photos.lire_drive(i, video=s["nom"].lower().endswith((".mp4", ".mov"))))
            for i, s in src.items() if s.get("nom")]


def _date(recu: Any) -> str:
    """« 8 oct. », comme la Bibliothèque. Vide si le registre n'en a pas.

    C'est le jour de la LIVRAISON sur Telegram, pas celui de la prise de vue :
    Telegram l'efface, aucune des 85 photos d'Emma ne l'avait (22/12/2026)."""
    try:
        _, m, j = (int(x) for x in str(recu).split("-"))
        return f"{j} {MOIS[m - 1]}" if 1 <= m <= 12 else ""
    except ValueError:
        return ""


def _categories(m: str, t: Dict[str, str], cocher: bool = False) -> List[str]:
    """Les quatre dossiers d'une model, puis « Personnalisé »."""
    h, ouvert, cats = [], html.escape, photos(m)
    if not any(cats.values()):
        return [f"<p>{t['vide']}</p>"]
    import tenues_tri, tenues_visuel
    cats[t["perso"]] = tenues_visuel.appliquer(
        ordonner([p for c in PERSO for p in cats.get(c, [])]), tenues_tri.ordres(m))
    for k, (c, l) in enumerate(cats.items()):
        i = f"tns-{ouvert(m)}-{k}"
        h.append(f'<input type="radio" name="tns-{ouvert(m)}" id="{i}"{" checked" if not k else ""}>'
                 f'<label for="{i}">{ouvert(c)} <span>{len(l)}</span></label>')
    for l in cats.values():
        h.append("<div>")
        for (_n, nom), ph in ((k, list(g)) for k, g in itertools.groupby(l, key=lambda p: (p["serie"], p["titre"]))):
            tout = f'<button type="button" class="tns-t">{ouvert(t["tenue"])}</button>' if cocher else ""
            parties = [c for c in cats if any(p["cat"] == c for p in ph)]
            if cocher and len(parties) > 1:         # la tenue entière, ou une seule partie
                tout += "".join(f'<button type="button" class="tns-t" data-cat="{ouvert(c)}">{ouvert(c)}</button>' for c in parties)
            icone = ""
            if cocher:
                action = ("Sort " if t == T["en"] else "Trier ") + nom
                icone = (f'<button type="button" class="tns-lot" data-titre="{ouvert(nom)}" '
                         f'aria-label="{ouvert(action)}" title="{ouvert(action)}" aria-haspopup="dialog">'
                         '<img src="/static/tenues/chatgpt.svg" alt="" width="19" height="19"></button>')
            # la tenue où une photo glissée est lâchée (tenues_app.js)
            cible = f' data-tenue="{ouvert(ph[0]["tenue"])}"' if cocher else ""
            h.append(f'<section{cible}><h3>{ouvert(nom)}<span>{len(ph)}</span>{icone}{tout}</h3><div class="tns-p">')
            for p in ph:
                u = f"/tenues/photo/{ouvert(m)}/{ouvert(p['id'])}"
                court = ouvert(p["nom"].rsplit(".", 1)[0])
                # le rond de la Bibliothèque, tel quel : il suit les mêmes thèmes
                coche = (f'<label class="sel-circle-wrap"><input type="checkbox" class="sel-cb" autocomplete="off" '
                         f'data-model="{ouvert(m)}" data-id="{ouvert(p["id"])}" aria-label="{court}">'
                         f'<span class="sel-circle"></span></label>' if cocher else "")
                date = f'<span class="card-date-badge">{p["date"]}</span>' if p["date"] else ""
                dit = f' title="{ouvert(t["recu"] + p["date"])} {p["recu"][:4]}"' if date else ""
                glisse = ' draggable="true"' if cocher else ""
                # désactivée pour l'envoi : grise et marquée, à sa place ; le
                # bouton la réactive (accès complet seulement)
                eteinte = ' off' if p["off"] else ""
                marque = f'<span class="tns-om">{ouvert(t["off"])}</span>' if p["off"] else ""
                bascule = (f'<button type="button" class="tns-o" aria-pressed="{"true" if p["off"] else "false"}" '
                           f'title="{ouvert(t["offr"] if p["off"] else t["offd"])}" aria-label="{ouvert(t["offr"] if p["off"] else t["offd"])}">⊘</button>'
                           if cocher else "")
                h.append(f'<div class="tns-v{eteinte}"{glisse} data-cat="{ouvert(p["cat"])}" data-j="{p["recu"] if date else ""}" data-id="{ouvert(p["id"])}"><a href="{u}"{dit} draggable="false"><img src="{u}?vignette=1" draggable="false" '
                         f'loading="lazy" decoding="async" alt="{court}">{date}{marque}{court}</a>{bascule}{coche}</div>')
            h.append("</div></section>")
        if not l:
            h.append(f"<p>{t['vide']}</p>")
        h.append("</div>")
    return h


def rendu_html(langue: str = "fr", admin: bool = False) -> str:
    """Un bouton par model, avec sa tête (la photo de profil du site) et
    son prénom, sans le cœur de Discord, et jamais de « All » (propriétaire,
    22/12/2026 : « c'est pas bon les cœurs », « jamais avoir un all »)."""
    t, ouvert = T["en" if langue == "en" else "fr"], html.escape
    models = models_montrees()
    # Propriétaire, 30/12/2026 : « quand je fais français, il y a uniquement
    # français qui apparaît », pour ne pas confondre les deux marchés. Le
    # drapeau est celui du haut du site ; tenues_app.js suit ses clics.
    import marche
    choisi, cote = marche.choisi(), {m: marche_de(m) for m in models}
    montrees = [m for m in models if not choisi or cote[m] == choisi] or models
    pleines = [m for m in montrees if any(photos(m).values())]
    ouverte = (pleines or montrees)[0]
    # la règle « le n-ième bouton ouvre le n-ième bloc » sert aux deux rangées
    regles = "".join(f".tns>input:nth-of-type({k + 1}):checked~div:nth-of-type({k + 1}){{display:block}}"
                     for k in range(max(len(models), len(td.CATEGORIES) + 1)))
    h = [_PATIENTE, f'<style>{_CSS}{regles}</style><div class="tns tns-m">']
    for m in models:
        cache = "" if m in montrees else ' style="display:none"'
        h.append(f'<input type="radio" name="tns-model" id="tns-m-{ouvert(m)}"{" checked" if m == ouverte else ""}>'
                 f'<label for="tns-m-{ouvert(m)}" data-marche="{cote[m]}"{cache}><img src="{ouvert(tete(m))}" alt="" onerror="this.remove()">'
                 f'{ouvert(prenom(m))}</label>')
    if admin:
        # le « + » (models_vault.py), le même que celui de Scripts : un bouton,
        # ni input ni div, donc hors des règles nth-of-type des onglets
        import models_vault
        h.append(models_vault.BOUTON_PLUS)
        trier = "Sort" if langue == "en" else "Trier"
        h.append(f'<button type="button" class="tns-trier" aria-haspopup="dialog">'
                 f'<img src="/static/tenues/chatgpt.svg" alt="" width="24" height="24">{trier}</button>')
    for m in models:
        h += ['<div><div class="tns">', *_categories(m, t, admin), "</div></div>"]
    h.append("</div>")
    # où une photo cochée peut être déplacée (tenues_fusion.cibles), par model
    import tenues_fusion
    reg = td._lire_registre() if admin else {}
    textes = json.dumps({"t": T_JS["en" if langue == "en" else "fr"],
                         "envoi": sorted(envoi.comptes()) if admin else [],
                         "cibles": {m: tenues_fusion.cibles(reg[m]) for m in models if m in reg}}, ensure_ascii=False)
    version = int((td.BOT_DIR / "tenues_app.js").stat().st_mtime)
    h.append(f'<script>window.TNS={textes};</script><script src="/tenues/app.js?v={version}" defer></script>')
    return "".join(h)


def _lisible(octets: bytes) -> bytes:
    """Les photos HEIC des iPhone en JPEG : ni Chrome ni MyPuls ne les ouvrent.
    Sans les données de prise de vue, donc sans le lieu."""
    if octets[4:8] != b"ftyp" or octets[8:12] not in (b"heic", b"heix", b"heim", b"heis", b"mif1", b"msf1"):
        return octets
    import io
    import pillow_heif
    from PIL import Image, ImageOps
    pillow_heif.register_heif_opener()
    with Image.open(io.BytesIO(octets)) as im:
        b = io.BytesIO()
        ImageOps.exif_transpose(im).convert("RGB").save(b, "JPEG", quality=95, icc_profile=im.info.get("icc_profile"))
        return b.getvalue()


def fichier(source: str, vignette: bool) -> Path:
    """La photo (ou sa vignette), lue une seule fois sur le Drive."""
    f = CACHE / (source + ("-v.jpg" if vignette else ""))
    if f.is_file():
        return f
    with _PLACES:
        if f.is_file():
            return f
        sess = td.gdrive_sync._session_thread()
        if vignette:
            octets = td._miniature(sess, td._infos(sess, source), COTE)
        else:
            r = sess.get(f"{td.API}/{source}", params={"alt": "media"}, timeout=120)
            td.gdrive_sync._ok(r, "lecture d'une photo")
            octets = _lisible(r.content)
        CACHE.mkdir(parents=True, exist_ok=True)
        # à côté puis renommé : une coupure laisserait une photo tronquée
        # servie pour toujours
        tmp = CACHE / f"{f.name}.{threading.get_ident()}.tmp"
        tmp.write_bytes(octets)
        tmp.replace(f)
    return f


def register(app, deps: Dict[str, Any]) -> None:
    """`deps` : is_auth, is_admin, onglets (-> set des onglets du rôle, None =
    tout), mypuls (ce qui parle à la médiathèque MyPuls ; absent : pas d'envoi),
    mypuls_code (MyPuls attend-il son code par e-mail ?)."""
    from flask import abort, g, jsonify, make_response, request, send_file
    global _MYPULS
    _MYPULS = deps.get("mypuls")

    def _json(faire):
        """Accès complet seulement : c'est la médiathèque MyPuls d'une model."""
        if not deps["is_auth"]():
            return jsonify({"ok": False, "erreur": "unauth"}), 401
        if not deps["is_admin"]():
            return jsonify({"ok": False, "erreur": "forbidden"}), 403
        code = deps.get("mypuls_code", bool)()
        if code or not _MYPULS:
            # l'écran le dit avec ses mots, et mène au bon réglage
            return jsonify({"ok": False, "bloque": "code" if code else "essai"}), 503
        try:
            r = jsonify({"ok": True, **(faire() or {})})
        except envoi.Refus as e:
            r = jsonify({"ok": False, "erreur": str(e)})
            r.status_code = 400
        except Exception as e:                                    # noqa: BLE001
            print(f"[tenues] MyPuls : {type(e).__name__} {e}", flush=True)
            r = jsonify({"ok": False, "erreur": f"MyPuls ne répond pas comme prévu ({type(e).__name__})."})
            r.status_code = 502
        r.headers["Cache-Control"] = "no-store"
        return r

    def _corps() -> Dict[str, Any]:
        d = request.get_json(silent=True)
        return d if isinstance(d, dict) else {}

    @app.route("/tenues/app.js")
    def tenues_app_js():
        if not deps["is_auth"]():
            return "", 401
        return send_file(str(td.BOT_DIR / "tenues_app.js"), mimetype="text/javascript", conditional=True)

    @app.route("/tenues/tri", methods=["GET", "POST"])
    def tenues_tri_local():
        if not deps["is_auth"]():
            return jsonify(ok=False, erreur="unauth"), 401
        if not deps["is_admin"]():
            return jsonify(ok=False, erreur="forbidden"), 403
        import tenues_tri as tri
        d = _corps() if request.method == "POST" else request.args
        m = d.get("model")
        if not isinstance(m, str) or m not in models_montrees():
            return jsonify(ok=False, erreur="profil"), 404
        if request.method == "POST":
            if not request.is_json or request.headers.get("X-Tenues-Tri") != "1" or request.headers.get("Sec-Fetch-Site") == "cross-site":
                return jsonify(ok=False, erreur="forbidden"), 403
            if d.get("action") != "annuler" and not tri.etat(m)["disponible"]:
                return jsonify(ok=False, erreur="indisponible"), 503
            if d.get("action") == "planning":
                try:
                    tri.regler(m, d.get("planning"))
                except ValueError:
                    return jsonify(ok=False, erreur="horaire"), 400
            elif d.get("action") == "analyser":
                try:
                    plage = tri.periode(d.get("debut"), d.get("fin"))
                except ValueError:
                    return jsonify(ok=False, erreur="dates"), 400
                cible = d.get("cible")
                try:
                    tri.verifier_cible(cible)
                except ValueError:
                    return jsonify(ok=False, erreur="cible"), 400
                src = tri._sources(m)
                if not tri._lot(src, tri._photos(m, src), plage, cible):
                    return jsonify(ok=False, erreur="vide"), 400
                conserver = d.get("conserver", False)
                if type(conserver) is not bool:
                    return jsonify(ok=False, erreur="option"), 400
                if not tri.demander(m, plage, conserver, cible):
                    return jsonify(ok=False, erreur="occupe"), 409
            elif d.get("action") == "annuler":
                if not tri.annuler(m):
                    return jsonify(ok=False, erreur="aucun"), 409
            else:
                return jsonify(ok=False, erreur="action"), 400
        etat = tri.etat(m)
        etat["jour_paris"] = tri.datetime.now(tri.PARIS).date().isoformat()
        if etat["statut"] in ("file", "analyse"):
            etat["resultat"] = None
        if etat["resultat"]:
            etat["perime"] = tri._signature(tri._photos(m)) != etat["resultat"]["empreinte"]
        if etat["statut"] == "pret" and request.args.get("ordre") == "1":
            etat["ordre"] = {c: [p["id"] for p in l] for c, l in photos(m).items()}
        r = jsonify(ok=True, **etat)
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/tenues/mypuls/dossiers")
    def tenues_dossiers():
        return _json(lambda: {"dossiers": envoi.dossiers(request.args.get("model", ""), deps["mypuls"])})

    @app.route("/tenues/mypuls/etat")
    def tenues_etat():
        m, dos = request.args.get("model", ""), request.args.get("dossier", "")

        def faire():
            if dos.isdigit():
                envoi.relire(m, dos, deps["mypuls"])
            return envoi.etat(m)
        return _json(faire)

    @app.route("/tenues/mypuls/envoyer", methods=["POST"])
    def tenues_envoyer():
        d = _corps()

        def faire():
            m, mp = str(d.get("model") or ""), deps["mypuls"]
            photos = [str(x) for x in d["photos"]] if isinstance(d.get("photos"), list) else []
            if photos and all(i in desactivees(m) for i in photos):
                raise envoi.Refus("Les photos cochées sont toutes désactivées : rien à envoyer.")
            if d.get("dossier"):
                dos = next(({"id": x["id"], "nom": x["nom"]} for x in envoi.dossiers(m, mp)
                            if x["id"] == str(d["dossier"])), None)
                if not dos:
                    raise envoi.Refus("Ce dossier n'est plus dans MyPuls. Recharge la page.")
                envoi.relire(m, dos["id"], mp)
            else:
                dos = envoi.creer_dossier(m, d.get("nouveau"), mp)
            # les désactivées ne partent pas, et l'envoi le dit (jamais en silence)
            off = desactivees(m)
            laissees = [i for i in photos if i in off]
            envoi.deposer(m, dos, [i for i in photos if i not in off], desactivees=len(laissees))
            return {"dossier": dos, "desactivees": len(laissees)}
        return _json(faire)

    @app.route("/tenues/mypuls/agir", methods=["POST"])
    def tenues_agir():
        d = _corps()
        return _json(lambda: envoi.agir(str(d.get("model") or ""), str(d.get("envoi") or ""), str(d.get("action") or "")))

    @app.route("/tenues/deplacer", methods=["POST"])
    def tenues_deplacer():
        """Déplacer des photos cochées vers une autre tenue (tenues_fusion) :
        accès complet seulement, comme les ronds. Le tri le fait ; on attend
        quelques secondes qu'il ait fini, sinon l'écran dit que c'est en file."""
        if not deps["is_auth"]():
            return jsonify({"ok": False, "erreur": "unauth"}), 401
        if not deps["is_admin"]():
            return jsonify({"ok": False, "erreur": "forbidden"}), 403
        import tenues_fusion
        from flask import session
        d = _corps()
        if d.get("tri"):
            import tenues_tri as tri
            m = str(d.get("model") or "")
            ids = d.get("photos")
            if m not in models_montrees() or not isinstance(ids, list) or len(ids) != 1:
                return jsonify(ok=False, erreur="profil"), 400
            p = (tri.etat(m).get("resultat") or {}).get("propositions", [])
            photo = next((x for x in p if x["id"] == ids[0] and x["vers"] == d.get("vers")), None)
            src = tri._photos(m)
            actuel = src.get(str(ids[0]), {})
            if (not photo or actuel.get("main") or actuel.get("garde") or actuel.get("nom") != photo["nom"]
                    or actuel.get("tenue") != photo["de"] or src.get(photo["exemple"], {}).get("tenue") != photo["vers"]):
                return jsonify(ok=False, erreur="modifie"), 409
        if td._FIL is None or not td._FIL.is_alive():
            # une copie du site ne range rien : la demande attendrait pour toujours
            return jsonify({"ok": False, "erreur": "Le tri ne tourne pas sur cette copie du site : rien n'est déplacé."}), 503
        try:
            dem = tenues_fusion.demander_deplacement(
                str(d.get("model") or ""), [str(x) for x in d["photos"]] if isinstance(d.get("photos"), list) else [],
                str(d.get("vers") or ""), str(session.get("username") or ""))
        except ValueError as e:
            return jsonify({"ok": False, "erreur": str(e)}), 400
        fait = None
        for _ in range(40):
            fait = tenues_fusion.resultat(dem)
            if fait:
                break
            time.sleep(0.5)
        r = jsonify({"ok": True, "fait": fait, "demande": dem})
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/tenues/ordre", methods=["POST"])
    def tenues_ordre():
        """L'ordre qu'il a choisi en glissant une photo dans sa tenue : il sert
        à l'écran et aux envois, et les copies du Drive sont renumérotées pour
        le suivre (tenues_fusion._ordonner). Rien n'est réordonné d'office."""
        if not deps["is_auth"]():
            return jsonify({"ok": False, "erreur": "unauth"}), 401
        if not deps["is_admin"]():
            return jsonify({"ok": False, "erreur": "forbidden"}), 403
        import tenues_fusion
        from flask import session
        d = _corps()
        if td._FIL is None or not td._FIL.is_alive():
            return jsonify({"ok": False, "erreur": "Le tri ne tourne pas sur cette copie du site : l'ordre n'est pas changé."}), 503
        try:
            dem = tenues_fusion.demander_ordre(
                str(d.get("model") or ""), [str(x) for x in d["photos"]] if isinstance(d.get("photos"), list) else [],
                str(session.get("username") or ""))
        except ValueError as e:
            return jsonify({"ok": False, "erreur": str(e)}), 400
        fait = None
        for _ in range(40):
            fait = tenues_fusion.resultat(dem)
            if fait:
                break
            time.sleep(0.5)
        r = jsonify({"ok": True, "fait": fait, "demande": dem})
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/tenues/desactiver", methods=["POST"])
    def tenues_desactiver():
        """Désactiver une photo pour l'envoi, ou la réactiver : accès complet
        seulement, comme les ronds. Tout de suite, sans le tri ni le Drive."""
        if not deps["is_auth"]():
            return jsonify({"ok": False, "erreur": "unauth"}), 401
        if not deps["is_admin"]():
            return jsonify({"ok": False, "erreur": "forbidden"}), 403
        from flask import session
        d = _corps()
        try:
            off = desactiver(str(d.get("model") or ""), [str(x) for x in d["photos"]] if isinstance(d.get("photos"), list) else [],
                             bool(d.get("off")), str(session.get("username") or ""))
        except ValueError as e:
            return jsonify({"ok": False, "erreur": str(e)}), 400
        r = jsonify({"ok": True, "off": off})
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/tenues/fait")
    def tenues_fait():
        """Ce que le tri a fait d'une demande (déplacer, ordre) : l'écran la
        suit jusqu'au bout au lieu d'abandonner après 20 secondes, quand le
        tri range une livraison."""
        if not deps["is_auth"]():
            return jsonify({"ok": False, "erreur": "unauth"}), 401
        if not deps["is_admin"]():
            return jsonify({"ok": False, "erreur": "forbidden"}), 403
        import tenues_fusion
        dem = request.args.get("demande", "")
        f = safe_json.load(tenues_fusion.DEPLACEMENTS, default={}) or {}
        connue = any(x.get("id") == dem for x in f.get("file") or []) or dem in (f.get("faits") or {})
        r = jsonify({"ok": True, "fait": tenues_fusion.resultat(dem), "connue": connue})
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/tenues/personnes")
    def tenues_personnes():
        """Combien de personnes sur chaque photo de la model (personnes_photos.py) :
        un nombre, null (pas encore analysée) ou la raison d'un échec. Les
        siennes passent en tête de la file."""
        if not deps["is_auth"]():
            return jsonify({"ok": False, "erreur": "unauth"}), 401
        a = deps["onglets"]()
        if a is not None and "tenues" not in a:
            return jsonify({"ok": False, "erreur": "forbidden"}), 403
        import personnes_photos
        l = a_compter(request.args.get("model", ""))
        personnes_photos.demander(l, devant=True)           # ce qui est déjà compté n'y va pas
        r = jsonify({"ok": True, "p": personnes_photos.etats((i, m) for i, m, _ in l), "alerte": personnes_photos.ALERTE})
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.before_request
    def tenues_guichet():
        """Une vignette pas encore faite prend un guichet, ou repart aussitôt.
        Avant la route : celle de Scripts rend un 404 sur toute erreur."""
        v, relit = request.view_args or {}, False
        if request.endpoint == "tenues_photo" and request.args.get("vignette"):
            i = v["source"]
        elif request.endpoint == "scripts_drive_vignette":
            i = v["i"]
            # toutes les 10 minutes, la première relit les dossiers du Drive et
            # les autres l'attendent, même déjà faites : un guichet aussi
            import scripts_drive as sd
            import scripts_site as sc
            # models([]) : sans aller demander sa liste à OnlyChat
            m = next((x for x in sc.models([]) if x["cle"] == v["cle"]), None)
            relit = bool(m) and time.time() - sd._CACHE.get(sc._dk(m), (0,))[0] > sd.FRAIS_S
        else:
            return None
        if not request.cookies.get("vignettes") or ((CACHE / (i + "-v.jpg")).is_file() and not relit):
            return None
        if _GUICHETS.acquire(blocking=False):
            g.tenues_guichet = True
            return None
        if not deps["is_auth"]():
            return None                 # la route refuse, sans rien attendre
        r = make_response("", 503)
        r.headers["Retry-After"], r.headers["Cache-Control"] = "1", "no-store"
        return r

    @app.teardown_request
    def tenues_guichet_rendu(_e=None):
        if g.pop("tenues_guichet", False):
            _GUICHETS.release()

    @app.after_request
    def tenues_patiente(r):
        """L'écran Scripts montre les mêmes vignettes : il reçoit le même script."""
        if request.args.get("lazy") == "scripts" and r.status_code == 200 and r.mimetype == "text/html":
            r.set_data(_PATIENTE + r.get_data(as_text=True))
        return r

    @app.route("/tenues/photo/<model>/<source>")
    def tenues_photo(model, source):
        if not deps["is_auth"]():
            abort(401)
        a = deps["onglets"]()
        if a is not None and "tenues" not in a:
            abort(403)
        # le registre dit ce qui est montrable : sans ça, l'adresse servirait
        # n'importe quel fichier du Drive de l'agence
        # gardé en mémoire tant que le fichier ne change pas : 2,2 Mo étaient
        # redécodés à chaque image. Illisible : _lire_registre le dit.
        reg = safe_json.load_cached(td.REGISTRE) or td._lire_registre()
        s = ((reg.get(model) or {}).get("sources") or {}).get(source)
        if not s or not s.get("nom"):
            abort(404)
        try:
            f = fichier(source, bool(request.args.get("vignette")))
        except Exception as e:
            print(f"[tenues] photo {source} : {type(e).__name__} {e}", flush=True)
            abort(502)
        nom = td.nom_lisible(s["nom"])
        ext = nom.rsplit(".", 1)[-1].lower()
        mime = "image/jpeg" if request.args.get("vignette") else \
            {v: k for k, v in td.EXTENSIONS.items()}.get(ext, "application/octet-stream")
        r = send_file(str(f), mimetype=mime, download_name=nom, conditional=True)
        r.headers["Cache-Control"] = "private, max-age=86400"
        return r
