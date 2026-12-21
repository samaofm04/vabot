"""Assistant vocal de l'agence : une page où l'on parle à Claude.

Demande du 21/12/2026 : « prépare-moi un espèce d'assistant vocal sur un
site, avec un accès limité », qui ne coûte pas cher, environ 30 minutes au
plus par personne et par jour, pour Enzo, Andy et les VA : savoir comment
l'agence fonctionne et répondre à « qu'est-ce que je fais maintenant ».

POURQUOI UN LIEN PAR PERSONNE. Le site n'a qu'un compte (le propriétaire) :
Enzo, Andy et les VA n'en ont pas. Chacun reçoit donc un lien secret
(/assistant/v/<jeton>), avec son prénom et ses minutes par jour, que le
propriétaire coupe d'un clic. Le lien n'ouvre QUE l'assistant.

POURQUOI CE COÛT. La voix passe par le navigateur (reconnaissance et
synthèse vocales de Chrome / Safari) : gratuit. Seule la réponse de Claude
est payée, avec le plus petit modèle (Haiku), des réponses courtes et un
historique tronqué. Les minutes se comptent à la longueur de ce qui est dit,
des deux côtés (≈ 150 mots par minute) : c'est le « temps de parole », que
le navigateur ne peut pas gonfler.

Fichiers : data/assistant_vocal.json (accès, connaissances, modèle) et
data/assistant_vocal_usage.json (secondes consommées par jour et par accès).
"""
from __future__ import annotations

import html
import json
import secrets
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import safe_json

DATA_DIR = Path("data")
CONFIG_FILE = DATA_DIR / "assistant_vocal.json"
USAGE_FILE = DATA_DIR / "assistant_vocal_usage.json"

# Haiku : le propriétaire voulait « un modèle pas cher ». Modifiable dans le
# fichier de configuration sans toucher au code.
MODELE_DEFAUT = "claude-haiku-5-5"
MINUTES_DEFAUT = 30
MOTS_PAR_SECONDE = 2.5          # ≈ 150 mots par minute à l'oral
SECONDES_MIN_ECHANGE = 5        # un « oui » compte quand même un peu
HISTORIQUE_MAX = 12             # messages renvoyés à Claude à chaque tour
QUESTION_MAX = 1500             # caractères d'une question
REPONSE_MAX_TOKENS = 700
JOURS_GARDES = 31               # l'usage plus ancien est oublié

CONNAISSANCES_DEFAUT = """\
L'agence YouL4b est une agence OFM : elle gère des créatrices (les « models ») sur OnlyFans et sur MYM. Le site interne est youl4b.com.

QUI FAIT QUOI
- You, le propriétaire, est en tête. Deux personnes lui rendent compte directement : Andy et Enzo.
- Andy : vérifie la présence des chatteurs, des managers et des mini-boss ; développe et optimise le site youl4b.com (avec l'aide de Claude) ; tient la comptabilité ; s'occupe des vidéos et des outils IA.
- Enzo : communication avec les models ; scripts de vente ; demandes de contenu de la semaine ; suivi des VA et des managers ; stratégies. Il est aussi manager du chatting OnlyFans.
- Trafic Instagram (serveur Discord POLE IG, marché FR et marché US ; « le serveur FR ») : deux team leaders, York (Emérick) et Noum. L'équipe de Noum : Prisca, Fany, Feno, Eniasy, Harivola et Fandresena ; les autres VA sont chez York. Lia est la model du marché US.
- Chatting (serveur Discord YouLab AGENCY) : côté MYM, mini-boss Kiah et managers Ghost, Skurt et Yarl Othniel ; côté OnlyFans, mini-boss Boya et managers Enzo et Esdras.
- Les VA travaillent aussi sur les serveurs Discord TRUST INSTAGRAM, TRUST TWITTER, TRUST THREADS, Va IG et POLE TWITTER FR. Chaque serveur ne compte que ses propres VA.

LA LISTE DU JOUR (ce qu'Enzo et Andy vérifient chaque jour)
Sur POLE IG, chaque VA gère les comptes Instagram d'une model : Lia pour le marché US ; Emma, Lola, Amelia, Alicia… pour le marché FR. Chaque jour, vérifier :
1. que les VA postent tous les jours, et de la bonne manière ;
2. qu'ils font leurs stories Instagram tous les jours ;
3. que leur temps d'activité est bien là ;
4. que tout le monde est présent, avec son micro ;
5. que les managers du chatting travaillent bien sur YouLab AGENCY ;
6. que les mini-boss travaillent bien aussi ;
7. que les formations et les scripts ont été faits ;
8. que tous les comptes Wyylde sont là, sans en oublier, et que les VA y travaillent ;
9. que RedGifs est fait aussi.
Enzo prend surtout les points 1, 2, 3, 7, 8 et 9 (VA, models, contenu) ; Andy les points 4, 5 et 6 (présences).

LA JOURNÉE D'ANDY (présence et site)
1. Ouvrir youl4b.com : la cloche en haut à droite liste ce qui demande un geste, dont chaque chatteur qui doit recevoir un rôle de shift.
2. Ouvrir l'emploi du temps des chatteurs (Planning MYM et Planning OnlyFans) : chaque créneau doit avoir ses chatteurs, et ce sont bien les bonnes personnes.
3. Comparer avec la présence dans MyPuls (minutes actives de chaque membre de l'équipe) : quelqu'un d'affiché au planning sans aucune minute dans MyPuls depuis plusieurs jours ne travaille pas.
4. Vérifier que les managers et les mini-boss sont présents, avec leur micro.
5. Améliorer le site youl4b.com : il le fait avec l'aide de Claude.

AIDER ANDY À AMÉLIORER LE SITE
- Le site youl4b.com est le tableau de bord de l'agence : la cloche des alertes, les plannings des chatteurs, les revenus des chatteurs, les comptes par identité, la bibliothèque des médias et le Drive, la veille, le studio IA, et cette page d'assistant.
- Par où commencer : noter dans la journée ce qui manque, ce qui est lent ou ce qui ne marche pas, avec la page, ce qu'on a fait et ce qui s'est affiché. On commence par ce qui bloque le travail des équipes, puis par ce qui fait perdre du temps chaque jour.
- Pour chaque idée, la décrire simplement à Claude : ce qu'on voit aujourd'hui, ce qu'on voudrait voir, et pour qui. Une demande précise donne un bon résultat ; « améliore le site » n'en donne pas.
- Si Andy te demande quoi améliorer, aide-le à trier : ce qui bloque, ce qui fait perdre du temps, ce qui serait juste agréable. Pose-lui une question si tu ne sais pas sur quelle page il est.

LA JOURNÉE D'ENZO (models, VA, managers)
1. Faire le point avec les models : contenu de la semaine demandé et reçu, scripts à jour.
2. Vérifier que chaque VA a posté et fait ses stories sur les comptes de ses models, de la bonne manière, et que son temps d'activité est là.
3. Vérifier que les managers et les mini-boss du chatting font leur travail, et que les formations et les scripts sont faits.
4. Vérifier que les comptes Wyylde sont là, avec des VA qui travaillent bien chaque jour, ainsi que RedGifs.
5. Ajuster la stratégie avec You quand quelque chose ne marche pas.

LES RÈGLES À CONNAÎTRE
- Chaque VA gère les comptes d'une ou plusieurs models (Lia, Emma, Lola, Amelia, Julia, Alicia, Sarah…). Il doit poster et faire des stories tous les jours.
- Tout le monde doit être présent chaque jour, avec son micro.
- Sur Discord, ce sont les rôles qui font foi. Un VA sans rôle de model ne voit rien et n'a pas d'outils.
- Planning du chatting : un chatteur ne compte que s'il a le rôle CHETTER MYM ou CHATTER OF sur YouLab AGENCY, et il n'apparaît dans un créneau que s'il a aussi un rôle de shift (02h-08h, 08h-14h, 14h-20h ou 20h-02h). Ce sont les managers qui donnent ces rôles. Quelqu'un qui quitte l'agence : on lui retire ses rôles, et le planning le masque tout seul (rien n'est effacé).
- Un chatteur OnlyFans ne doit avoir que CHATTER OF, et un chatteur MYM que CHETTER MYM, sauf s'il travaille vraiment sur les deux. Un seul rôle de shift, sauf s'il fait vraiment deux créneaux.
- Chaque VA a son salon perso (son ticket) sur son serveur. Sur plusieurs serveurs, une pastille devant le nom du salon dit s'il travaille : vert, son lien a des visites ; orange, lien sans visite ou inactif ; bleu, pas de lien ; rouge, pas de lien et inactif.
- On ne parle jamais d'argent aux VA : ni revenu, ni net, ni ce que leur trafic rapporte.

QUAND QUELQU'UN NE TRAVAILLE PAS : QUOI FAIRE
- Un VA n'a pas posté, pas fait ses stories, ou sa pastille est orange ou rouge : lui écrire dans son salon perso (son ticket) sur son serveur. Si rien ne change, prévenir son team leader (York ou Noum pour Instagram) ou Enzo.
- Un chatteur absent de son créneau, ou sans minutes dans MyPuls : prévenir son mini-boss (Kiah pour MYM, Boya pour OnlyFans) ou un manager de sa plateforme sur YouLab AGENCY.
- Un chatteur qui travaille mais n'apparaît pas au planning : il lui manque un rôle (MYM ou OF, ou son shift). C'est un manager qui le donne sur YouLab AGENCY ; la cloche du site dit lequel manque.
- Un chatteur actif dans MyPuls mais absent du Discord YouLab AGENCY : il faut l'inviter sur le serveur et lui donner ses rôles, sinon il n'est pas suivi.
- Un manager ou un mini-boss absent : prévenir Andy, qui suit les présences, puis You.
- Un nouveau membre à vérifier sur un serveur de VA : un manager peut le faire (clic droit sur le membre, Applications, Vérifier).
- Un outil qui ne marche plus (numéros, adresses, liens) ou un service à recharger : prévenir You, c'est lui qui recharge.
- À l'oral, la reconnaissance vocale écrit souvent : « Wild » pour Wyylde, « Red Gift » pour RedGifs, « Yoda Agency » pour YouLab AGENCY, « Lisa » pour Lia. Comprends-les sans le faire remarquer.
- Une question sur une model, un script ou le contenu de la semaine : Enzo. Une question sur le site ou un outil : Andy. Une décision, une paie ou un paiement : You.
"""

CONSIGNES = """\
Tu es l'assistant vocal interne de l'agence YouL4b. Tu parles à {nom}, un membre de l'équipe, qui te parle à voix haute : ta réponse sera lue par une voix de synthèse.

Façon de répondre :
- En français, à l'oral : phrases courtes, simples, directes. Pas de listes à puces, pas de titres, pas de gras, pas d'emoji, pas de liens.
- Trois ou quatre phrases au plus, sauf si on te demande explicitement plus de détails.
- Tu parles à {nom} : si son rôle est décrit plus bas, réponds d'après SES tâches, et ne lui conseille jamais de s'adresser à lui-même (propose alors la personne suivante : You, ou l'autre bras droit).
- Si la personne demande quoi faire, propose deux ou trois actions concrètes, dans l'ordre.
- Si tu ne sais pas, dis-le simplement et conseille de demander à Enzo ou à Andy. N'invente ni chiffre, ni nom, ni règle.
- Ne donne jamais de montant d'argent, de revenu ni de paie.
- Tu ne peux rien faire sur les comptes, sur Discord ni sur le site : tu conseilles seulement.

Ce que tu sais de l'agence (écrit par le propriétaire) :
<connaissances>
{connaissances}
</connaissances>
"""


# ───────────────────────── configuration ─────────────────────────

def charger() -> Dict[str, Any]:
    d = safe_json.load(CONFIG_FILE, None)
    if not isinstance(d, dict):
        d = {}
    if not isinstance(d.get("acces"), dict):
        d["acces"] = {}
    if not isinstance(d.get("connaissances"), str) or not d["connaissances"].strip():
        d["connaissances"] = CONNAISSANCES_DEFAUT
    if not isinstance(d.get("modele"), str) or not d["modele"].strip():
        d["modele"] = MODELE_DEFAUT
    return d


def _enregistrer(d: Dict[str, Any]) -> bool:
    return bool(safe_json.write(CONFIG_FILE, d))


def creer_acces(nom: str, minutes: Any = MINUTES_DEFAUT) -> Optional[str]:
    """Un lien de plus. Rend le jeton, ou None si le nom est vide ou le fichier non écrit."""
    nom = " ".join(str(nom or "").split())[:40]
    if not nom:
        return None
    d = charger()
    jeton = secrets.token_urlsafe(18)
    d["acces"][jeton] = {"nom": nom, "minutes": _minutes(minutes), "actif": True, "cree": int(time.time())}
    return jeton if _enregistrer(d) else None


def modifier_acces(jeton: str, actif: Optional[bool] = None, minutes: Any = None) -> bool:
    d = charger()
    a = d["acces"].get(str(jeton or ""))
    if not isinstance(a, dict):
        return False
    if actif is not None:
        a["actif"] = bool(actif)
    if minutes is not None:
        a["minutes"] = _minutes(minutes)
    return _enregistrer(d)


def enregistrer_connaissances(texte: str) -> bool:
    d = charger()
    d["connaissances"] = str(texte or "").strip()[:20000] or CONNAISSANCES_DEFAUT
    return _enregistrer(d)


def _minutes(v: Any) -> int:
    try:
        return max(1, min(240, int(float(v))))
    except (TypeError, ValueError):
        return MINUTES_DEFAUT


def acces(jeton: str) -> Optional[Dict[str, Any]]:
    """L'accès actif de ce jeton, ou None (inconnu ou coupé)."""
    a = charger()["acces"].get(str(jeton or ""))
    if isinstance(a, dict) and a.get("actif"):
        return a
    return None


# ───────────────────────── temps de parole ─────────────────────────

def _jour() -> str:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Europe/Paris")).strftime("%Y-%m-%d")
    except Exception:                                   # noqa: BLE001
        return datetime.now().strftime("%Y-%m-%d")


def secondes_du_jour(jeton: str) -> int:
    u = safe_json.load(USAGE_FILE, None)
    if not isinstance(u, dict):
        return 0
    return int((u.get(_jour()) or {}).get(jeton) or 0)


def restant(jeton: str) -> int:
    """Secondes de parole qu'il reste aujourd'hui à cet accès (0 si coupé)."""
    a = acces(jeton)
    if not a:
        return 0
    return max(0, int(a.get("minutes") or MINUTES_DEFAUT) * 60 - secondes_du_jour(jeton))


def duree_parlee(*textes: str) -> int:
    mots = sum(len(str(t or "").split()) for t in textes)
    return max(SECONDES_MIN_ECHANGE, int(round(mots / MOTS_PAR_SECONDE)))


def _compter(jeton: str, secondes: int) -> None:
    u = safe_json.load(USAGE_FILE, None)
    if not isinstance(u, dict):
        u = {}
    jour = _jour()
    du_jour = u.setdefault(jour, {})
    du_jour[jeton] = int(du_jour.get(jeton) or 0) + int(secondes)
    for vieux in sorted(u)[:-JOURS_GARDES]:
        u.pop(vieux, None)
    if not safe_json.write(USAGE_FILE, u):
        # Sans ce message, un fichier non écrit rendait le plafond inopérant en silence.
        print(f"[assistant-vocal] usage non enregistré pour {jeton[:6]}…", flush=True)


# ───────────────────────── la conversation ─────────────────────────

def nettoyer_historique(brut: Any) -> List[Dict[str, str]]:
    """Ce que la page renvoie, réduit à des tours user / assistant alternés,
    commençant par user, les HISTORIQUE_MAX derniers. Le reste est écarté :
    l'historique vient du navigateur, il ne décide de rien."""
    tours: List[Dict[str, str]] = []
    for m in brut if isinstance(brut, list) else []:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        texte = str(m.get("content") or "").strip()[:QUESTION_MAX]
        if role not in ("user", "assistant") or not texte:
            continue
        if tours and tours[-1]["role"] == role:
            tours[-1]["content"] += "\n" + texte
        else:
            tours.append({"role": role, "content": texte})
    tours = tours[-HISTORIQUE_MAX:]
    while tours and tours[0]["role"] != "user":
        tours.pop(0)
    return tours


def _appeler_claude(cle: str, modele: str, systeme: str, messages: List[Dict[str, str]]) -> Tuple[str, str]:
    """(réponse, erreur) : une des deux est vide."""
    try:
        import anthropic
    except ImportError:
        return "", "Le module anthropic n'est pas installé sur le serveur."
    client = anthropic.Anthropic(api_key=cle, timeout=40.0)
    try:
        r = client.messages.create(
            model=modele,
            max_tokens=REPONSE_MAX_TOKENS,
            system=[{"type": "text", "text": systeme, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": "low"},
            messages=messages,
        )
    except anthropic.AuthenticationError:
        return "", "La clé Claude du serveur est refusée."
    except anthropic.RateLimitError:
        return "", "Claude est saturé pour l'instant, réessaie dans une minute."
    except anthropic.APIStatusError as e:
        return "", f"Claude a répondu une erreur ({e.status_code})."
    except anthropic.APIConnectionError:
        return "", "Le serveur n'arrive pas à joindre Claude."
    if r.stop_reason == "refusal":
        return "Je ne peux pas répondre à ça. Demande plutôt à Enzo ou à Andy.", ""
    texte = " ".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()
    if not texte:
        return "", "Claude n'a rien répondu."
    return texte, ""


def repondre(jeton: str, question: str, historique: Any, cle: str) -> Dict[str, Any]:
    """Un tour de conversation. {ok, reponse, restant} ou {ok: False, erreur, restant}."""
    a = acces(jeton)
    if not a:
        return {"ok": False, "erreur": "Ce lien n'est plus actif.", "restant": 0}
    question = str(question or "").strip()[:QUESTION_MAX]
    if not question:
        return {"ok": False, "erreur": "Je n'ai rien entendu.", "restant": restant(jeton)}
    reste = restant(jeton)
    if reste <= 0:
        return {"ok": False, "erreur": "Tu as utilisé tout ton temps de parole pour aujourd'hui. À demain !",
                "restant": 0, "fini": True}
    if not cle:
        return {"ok": False, "erreur": "Le serveur n'a pas de clé Claude.", "restant": reste}
    d = charger()
    systeme = CONSIGNES.format(nom=a.get("nom") or "un membre de l'équipe", connaissances=d["connaissances"])
    messages = nettoyer_historique(historique)
    if messages and messages[-1]["role"] == "user":
        messages.pop()                       # la question en cours la remplace
    messages.append({"role": "user", "content": question})
    reponse, erreur = _appeler_claude(cle, d["modele"], systeme, messages)
    if erreur:
        print(f"[assistant-vocal] {a.get('nom')} : {erreur}", flush=True)
        return {"ok": False, "erreur": erreur, "restant": reste}
    _compter(jeton, duree_parlee(question, reponse))
    return {"ok": True, "reponse": reponse, "restant": restant(jeton)}


# ───────────────────────── pages ─────────────────────────

_STYLE = """
*{box-sizing:border-box}body{margin:0;font:16px/1.5 -apple-system,system-ui,sans-serif;background:#0b0b0f;color:#f2f2f5}
main{max-width:640px;margin:0 auto;padding:24px 18px 60px}h1{font-size:22px;margin:0 0 4px}
.sous{color:#9a9aa5;font-size:14px;margin:0 0 22px}.carte{background:#16161d;border:1px solid #2a2a35;border-radius:14px;padding:16px;margin:0 0 16px}
button,input,textarea{font:inherit}button{cursor:pointer;border:0;border-radius:10px;padding:10px 16px;font-weight:600}
.prim{background:#f97341;color:#fff}.sec{background:#2a2a35;color:#f2f2f5}.rouge{background:transparent;color:#ef4444;padding:6px 8px}
input,textarea{width:100%;background:#0b0b0f;color:#f2f2f5;border:1px solid #2a2a35;border-radius:10px;padding:10px}
textarea{min-height:320px;font-size:14px}table{width:100%;border-collapse:collapse;font-size:14px}
td,th{padding:8px 6px;border-bottom:1px solid #2a2a35;text-align:left;vertical-align:middle}.lien{font-size:12px;color:#9a9aa5;word-break:break-all}
.off{opacity:.45}.ligne{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
"""


def page_admin(base_url: str) -> str:
    """La page du propriétaire : les liens, leur usage du jour, les connaissances."""
    d = charger()
    lignes = []
    for jeton, a in sorted(d["acces"].items(), key=lambda kv: (not kv[1].get("actif"), str(kv[1].get("nom")).lower())):
        if not isinstance(a, dict):
            continue
        url = f"{base_url}/assistant/v/{jeton}"
        utilise = secondes_du_jour(jeton) // 60
        actif = bool(a.get("actif"))
        bouton = ("<button class='rouge' name='action' value='couper'>Couper</button>" if actif
                  else "<button class='sec' name='action' value='rouvrir'>Rouvrir</button>")
        lignes.append(
            f"<tr class='{'' if actif else 'off'}'><td><b>{html.escape(str(a.get('nom')))}</b>"
            f"<div class='lien'>{html.escape(url)}</div></td>"
            f"<td>{utilise} / {int(a.get('minutes') or MINUTES_DEFAUT)} min</td>"
            f"<td><form method='POST' action='/assistant/acces' class='ligne' style='margin:0'>"
            f"<input type='hidden' name='jeton' value='{html.escape(jeton)}'>"
            f"<input name='minutes' value='{int(a.get('minutes') or MINUTES_DEFAUT)}' style='width:64px' title='minutes par jour'>"
            f"<button class='sec' name='action' value='minutes'>OK</button>{bouton}</form></td></tr>")
    tableau = ("<table><tr><th>Personne et lien</th><th>Aujourd'hui</th><th></th></tr>" + "".join(lignes) + "</table>"
               if lignes else "<p class='sous'>Aucun lien pour l'instant.</p>")
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Assistant vocal</title>
<style>{_STYLE}</style></head><body><main>
<h1>Assistant vocal</h1>
<p class="sous">Un lien par personne, avec ses minutes de parole par jour. Le lien n'ouvre que l'assistant ; « Couper » le ferme aussitôt. Modèle : {html.escape(d['modele'])}.</p>
<div class="carte"><form method="POST" action="/assistant/acces" class="ligne" style="margin:0">
<input name="nom" placeholder="Prénom (Enzo, Andy…)" style="flex:1;min-width:160px" required>
<input name="minutes" value="{MINUTES_DEFAUT}" style="width:70px" title="minutes par jour">
<button class="prim" name="action" value="creer">Créer un lien</button></form></div>
<div class="carte">{tableau}</div>
<div class="carte"><form method="POST" action="/assistant/connaissances" style="margin:0">
<p style="margin:0 0 8px"><b>Ce que l'assistant sait de l'agence</b> — il ne répond qu'avec ça. Ajoute ici les règles, les noms, les procédures.</p>
<textarea name="connaissances">{html.escape(d['connaissances'])}</textarea>
<p style="margin:10px 0 0"><button class="prim">Enregistrer</button></p></form></div>
</main></body></html>"""


def page_vocale(jeton: str) -> str:
    """La page qu'ouvre un lien : un gros bouton pour parler, la réponse lue à voix haute."""
    a = acces(jeton) or {}
    nom = html.escape(str(a.get("nom") or ""))
    reste = restant(jeton) // 60
    cfg = json.dumps({"url": f"/assistant/v/{jeton}/message"})
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Assistant de l'agence</title><style>{_STYLE}
#micro{{display:block;margin:26px auto 10px;width:150px;height:150px;border-radius:50%;font-size:46px;background:#f97341;color:#fff}}
#micro.ecoute{{background:#ef4444;box-shadow:0 0 0 12px rgba(239,68,68,.18)}}#micro.pense{{background:#3b82f6}}#micro:disabled{{opacity:.4}}
#etat{{text-align:center;color:#9a9aa5;min-height:24px}}.msg{{padding:10px 12px;border-radius:12px;margin:8px 0;white-space:pre-wrap}}
.moi{{background:#2a2a35;margin-left:40px}}.lui{{background:#1d2a3d;margin-right:40px}}
</style></head><body><main>
<h1>Bonjour {nom}</h1>
<p class="sous">Appuie sur le bouton, pose ta question à voix haute, puis attends la réponse. <span id="reste">{reste}</span> min de parole restantes aujourd'hui.</p>
<button id="micro" type="button" aria-label="Parler">🎙️</button>
<p id="etat">Appuie pour parler</p>
<form id="ecrit" class="ligne" style="margin:14px 0"><input id="texte" placeholder="…ou écris ta question" style="flex:1">
<button class="sec">Envoyer</button></form>
<div id="fil"></div>
</main><script>
(function(){{
 var CFG = {cfg};
 var histo = [], occupe = false, reco = null, ecoute = false;
 var micro = document.getElementById('micro'), etat = document.getElementById('etat');
 var fil = document.getElementById('fil'), reste = document.getElementById('reste');
 function dire(t){{ etat.textContent = t; }}
 function bulle(t, moi){{
  var d = document.createElement('div'); d.className = 'msg ' + (moi ? 'moi' : 'lui'); d.textContent = t;
  fil.insertBefore(d, fil.firstChild);
 }}
 function voix(){{
  var vs = window.speechSynthesis ? speechSynthesis.getVoices() : [];
  for(var i = 0; i < vs.length; i++){{ if((vs[i].lang || '').toLowerCase().indexOf('fr') === 0) return vs[i]; }}
  return null;
 }}
 function lire(t){{
  if(!window.speechSynthesis) return;
  speechSynthesis.cancel();
  var u = new SpeechSynthesisUtterance(t); u.lang = 'fr-FR'; u.rate = 1.05;
  var v = voix(); if(v) u.voice = v;
  u.onend = function(){{ dire('Appuie pour parler'); }};
  speechSynthesis.speak(u);
 }}
 function envoyer(q){{
  q = (q || '').trim(); if(!q || occupe) return;
  occupe = true; micro.className = 'pense'; dire('Je réfléchis…'); bulle(q, true);
  fetch(CFG.url, {{method: 'POST', headers: {{'Content-Type': 'application/json'}},
   body: JSON.stringify({{question: q, historique: histo}})}})
   .then(function(r){{ return r.json(); }})
   .then(function(j){{
    if(typeof j.restant === 'number') reste.textContent = Math.floor(j.restant / 60);
    if(j.ok){{
     histo.push({{role: 'user', content: q}}, {{role: 'assistant', content: j.reponse}});
     histo = histo.slice(-12);
     bulle(j.reponse, false); dire('Je réponds…'); lire(j.reponse);
    }} else {{
     bulle(j.erreur || 'Erreur', false); dire(j.erreur || 'Erreur'); lire(j.erreur || '');
     if(j.fini) micro.disabled = true;
    }}
   }})
   .catch(function(){{ dire('Pas de réponse du serveur, réessaie.'); }})
   .then(function(){{ occupe = false; micro.className = ''; }});
 }}
 var R = window.SpeechRecognition || window.webkitSpeechRecognition;
 if(!R){{ dire('Ce navigateur ne sait pas écouter : écris ta question (Chrome ou Safari pour la voix).'); micro.disabled = true; }}
 micro.addEventListener('click', function(){{
  if(!R || occupe) return;
  if(window.speechSynthesis) speechSynthesis.cancel();
  if(ecoute && reco){{ reco.stop(); return; }}
  reco = new R(); reco.lang = 'fr-FR'; reco.interimResults = true; reco.continuous = false;
  var dit = '';
  reco.onresult = function(e){{
   dit = ''; for(var i = 0; i < e.results.length; i++) dit += e.results[i][0].transcript;
   dire('« ' + dit + ' »');
  }};
  reco.onerror = function(e){{ dire(e.error === 'not-allowed' ? 'Autorise le micro pour ce site.' : 'Je n\\'ai pas entendu, réessaie.'); }};
  reco.onend = function(){{ ecoute = false; micro.className = ''; if(dit) envoyer(dit); }};
  ecoute = true; micro.className = 'ecoute'; dire('Je t\\'écoute…');
  reco.start();
 }});
 document.getElementById('ecrit').addEventListener('submit', function(ev){{
  ev.preventDefault(); var t = document.getElementById('texte'); envoyer(t.value); t.value = '';
 }});
}})();
</script></body></html>"""
