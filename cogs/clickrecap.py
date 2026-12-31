"""Récap quotidien des clics GetMySocial, posté chaque nuit dans le salon
va-<handle> de CHAQUE VA QUI A UN LIEN — avec SES clics (aujourd'hui / hier /
la quinzaine de paie en cours : 1–15 ou 16–fin de mois). En auto, les salons
sans lien sont ignorés (pas de spam). En test manuel sur un salon précis, on
affiche quand même le message « pas de lien » pour voir l'état.

Timing robuste sans zoneinfo : on poll toutes les 30 min et on calcule l'heure
de Paris à la main (DST inclus), pour lancer une seule fois après minuit Paris.
"""
import asyncio
import calendar
import contextvars
import datetime
import json
import pathlib
import re
import time

import discord
import safe_json


def _tag_call(_fn, *a, **kw):
    """Exécute un appel gms.* sous l'étiquette 'report' (instrumentation api_usage) :
    le tag doit être posé DANS le thread exécutant, pas dans la boucle asyncio."""
    try:
        import gms as _g
        with _g.api_tag("report"):
            return _fn(*a, **kw)
    except AttributeError:          # vieux gms sans api_tag
        return _fn(*a, **kw)


def _analytics_reparti(gms, lid, a, b):
    """analytics_for_link sur une clé du POOL, en rotation.

    Le quota GetMySocial est PAR CLE. Le report d'un workspace de 20 liens fait
    80 appels d'un coup : sur une seule clé, la moitie repartait en echec et le
    tableau se remplissait de « — ». En les repartissant sur les 5 clés
    dediees, chacune ne voit qu'un cinquieme du trafic.

    La cle DOIT etre posee dans le thread qui appelle : use_key travaille sur un
    thread-local. La poser dans la boucle asyncio n'aurait servi a rien — meme
    raison que pour api_tag, cf. _tag_call.

    Sans pool configure, next_dash_key rend '' et use_key est un no-op : on
    retombe sur la cle principale, comme avant.
    """
    try:
        with gms.use_key(gms.next_dash_key()):
            return _tagged_analytics(gms, lid, a, b)
    except AttributeError:          # vieux gms sans pool de cles
        return _tagged_analytics(gms, lid, a, b)


def _lot_reparti(gms, ids, a, b):
    """analytics_for_links sur une cle du POOL, meme rotation que le detail."""
    try:
        with gms.use_key(gms.next_dash_key()):
            return _tagged_lot(gms, ids, a, b)
    except AttributeError:
        return _tagged_lot(gms, ids, a, b)


def _tagged_lot(gms, ids, a, b):
    """Le releve d'un LOT de liens, etiquete 'report'."""
    try:
        with gms.api_tag("report"):
            return gms.analytics_for_links(ids, a, b)
    except AttributeError:
        return gms.analytics_for_links(ids, a, b)


def _tagged_analytics(gms, lid, a, b):
    """analytics_for_link étiqueté 'report' (instrumentation gms.api_usage)."""
    try:
        with gms.api_tag("report"):
            return gms.analytics_for_link(lid, a, b)
    except AttributeError:                       # vieux gms sans api_tag
        return gms.analytics_for_link(lid, a, b)

from discord import app_commands
from discord.ext import commands, tasks

# Flag persistant (data/ gitignore -> état runtime VPS). Cron ON par défaut
# (opt-out) : le récap auto ne poste QUE dans les salons qui ont un lien, donc
# pas de spam « pas de lien ». On peut le couper via /recapclics_auto actif:false.
_CFG_FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "clickrecap.json"


def _auto_enabled() -> bool:
    """Jamais réglé : allumé (voir plus haut). Réglé puis effacé ou abîmé :
    coupé — « désactivé » se rallumait tout seul en perdant son fichier."""
    if safe_json.reglage_perdu(_CFG_FILE):
        print(f"[clickrecap] {_CFG_FILE.name} effacé ou illisible : récap automatique coupé "
              f"(/recapclics_auto pour le rallumer)", flush=True)
        return False
    d = safe_json.load_reglages(_CFG_FILE, {})
    return d.get("auto", True) in (True, 1)


def _set_auto(v: bool):
    try:
        _CFG_FILE.parent.mkdir(parents=True, exist_ok=True)
        safe_json.write_text(_CFG_FILE, json.dumps({"auto": bool(v)}))
        safe_json.garder_trace(_CFG_FILE)
    except Exception:
        pass


# Détection auto du lien d'un VA en scannant l'historique de son salon va-<handle>
# (cherche une URL getmysocial.com/<shortcode> postée par le bot/manager/boss).
# tout domaine GetMySocial : les liens neufs sont sur thatsmy.co (11/12/2026)
_GMS_LINK_RE = re.compile(__import__("gms").RE_DOMAINES + r"/([A-Za-z0-9_\-]+)", re.I)
# Détection robuste d'un salon VA, tolérante à un rond 🟢/🟠/🔴 en préfixe
_VA_CH_RE = re.compile(r"(?:^|[^a-z0-9])va-([a-z0-9_.]+)$")


def _ch_handle(name):
    m = _VA_CH_RE.search((name or "").lower())
    return m.group(1) if m else None


# Marqueur ⚙️ : le lien du VA a fait 0 clic sur 3 jours (lien qui tourne à vide).
# ADDITIF : se pose APRÈS le rond d'activité (🟢🟠🔴) et le 🔗. Ordre canonique du
# nom de salon : {rond}{🔗}{⚙️}-va-handle.
GEAR_MARK = "⚙️"


def _va_name_set_gear(name, has_gear):
    """Pose/retire le ⚙️ en PRÉSERVANT le rond d'activité (🟢🟠🔴) et le 🔗.
    None si ce n'est pas un salon va-."""
    h = _ch_handle(name)
    if not h:
        return None
    n = name or ""
    dot = n[0] if n[:1] in ("🟢", "🟠", "🔴") else ""
    link = "🔗" if "🔗" in n else ""
    gear = GEAR_MARK if has_gear else ""
    from nom_ticket import nom_ticket, numero      # garde le numero du VA (FR)
    return nom_ticket(dot, link, gear, numero(n), h)


_LINKCACHE_FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "clickrecap_links.json"


def _load_linkcache() -> dict:
    try:
        return json.loads(_LINKCACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_linkcache(d: dict):
    try:
        _LINKCACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        safe_json.write_text(_LINKCACHE_FILE, json.dumps(d, ensure_ascii=False))
    except Exception:
        pass


# ---- Report des clics d'un GROUPE GMS (ex: Hybride) dans un salon dedie ----
# data/ est gitignore -> config runtime VPS. {guild_id: {channel_id, team_id,
# group_id, group_name, marche, message_id}}. La cle est « serveur:salon » —
# un report par SALON, pour tenir un click-fr et un click-us cote a cote.
# message_id = le message live, edite toutes les 30 minutes.
_REPORT_CFG_FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "report_click.json"


def _load_report_cfg() -> dict:
    try:
        d = json.loads(_REPORT_CFG_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_report_cfg(d: dict):
    try:
        _REPORT_CFG_FILE.parent.mkdir(parents=True, exist_ok=True)
        safe_json.write_text(_REPORT_CFG_FILE, json.dumps(d, ensure_ascii=False, indent=2))
    except Exception:
        pass


#: LA QUINZAINE PRECEDENTE, PAR LIEN, gardee sur disque. Demande du
#: proprietaire du 29/09 : les clics d'aujourd'hui, d'hier, de la quinzaine et
#: de la quinzaine precedente, par personne et par lien. Une quinzaine close ne
#: bouge plus (e4ab6f3 : « quand la quinzaine est finie, c'est juste un
#: report ») : chaque lien est lu UNE fois, puis relu d'ici -- le quota
#: GetMySocial ne paie pas trente appels toutes les trente minutes pour des
#: chiffres qui ne changeront plus. Un releve n'est garde que s'il est pris
#: APRES la fin de la periode (la regle de la paie) : c'est toujours le cas
#: ici, la quinzaine precedente finit avant aujourd'hui (heure de Paris).
#: {"liens": {"<id>|<debut>|<fin>": {"total", "pays", "lu"}}} ; un echec
#: n'est jamais garde (il sera relu au cycle suivant).
_PREC_FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "clickrecap_quinzaine_precedente.json"


def _cle_prec(lid, plage) -> str:
    return "%s|%s|%s" % (lid, plage[0], plage[1])


def _prec_charger() -> dict:
    """{cle: releve} ; {} si le fichier manque ou est illisible (on relira)."""
    try:
        d = safe_json.load(_PREC_FILE, {}) or {}
        liens = d.get("liens") if isinstance(d, dict) else None
        return dict(liens) if isinstance(liens, dict) else {}
    except Exception as e:                       # noqa: BLE001
        print("[reportclick] quinzaine precedente illisible (%s) : relue" % e, flush=True)
        return {}


def _prec_garder(liens: dict, debut_min: str) -> None:
    """Ecrit les releves (atomique), sans ceux d'avant `debut_min` : seule la
    quinzaine precedente sert, les plus vieilles n'ont rien a faire la."""
    try:
        garde = {k: v for k, v in (liens or {}).items()
                 if str(k).split("|")[-1] >= str(debut_min)}
        _PREC_FILE.parent.mkdir(parents=True, exist_ok=True)
        safe_json.write(_PREC_FILE, {"liens": garde})
    except Exception as e:                       # noqa: BLE001
        print("[reportclick] quinzaine precedente non gardee (%s) : relue au "
              "prochain cycle" % e, flush=True)


def _match_shortcode(sc, links):
    sc = (sc or "").lower()
    if not sc:
        return None
    for l in links:
        if (l.get("shortcode") or "").lower() == sc:
            return l
    return None

GMS_DOMAIN = "https://getmysocial.com"


def _adresse_lien(link, shortcode):
    """L'adresse du lien sur SON domaine (thatsmy.co pour les neufs)."""
    import gms
    return gms.adresse_publique(link, shortcode)

# Cache court des clics calculés pour le bouton 'Mes clics' : évite de re-taper
# GetMySocial si un VA reclique rapidement (clé = (link_id, date du jour)).
_CLICKS_CACHE: dict = {}
_CLICKS_TTL = 60  # secondes
FR_MONTHS = ["", "janv.", "févr.", "mars", "avr.", "mai", "juin",
             "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _last_sunday(year: int, month: int) -> int:
    for week in reversed(calendar.monthcalendar(year, month)):
        if week[6]:  # dimanche
            return week[6]
    return 28


def _paris_now() -> datetime.datetime:
    """Heure locale de Paris calculée depuis l'UTC (CET=+1, CEST=+2).
    DST UE : dernier dimanche de mars 01:00 UTC → dernier dimanche d'octobre 01:00 UTC."""
    u = datetime.datetime.utcnow()
    y = u.year
    dst_start = datetime.datetime(y, 3, _last_sunday(y, 3), 1)
    dst_end = datetime.datetime(y, 10, _last_sunday(y, 10), 1)
    offset = 2 if (dst_start <= u < dst_end) else 1
    return u + datetime.timedelta(hours=offset)


def _pay_period(d: datetime.date):
    """Quinzaine de paie contenant la date d : (debut, fin)."""
    if d.day <= 15:
        return d.replace(day=1), d.replace(day=15)
    last = calendar.monthrange(d.year, d.month)[1]
    return d.replace(day=16), d.replace(day=last)


def _quinzaine_precedente(d: datetime.date):
    """La quinzaine qui precede celle de d : (debut, fin).

    Le 1er-15 est precede du 16-fin du mois d'avant ; le 16-fin est precede
    du 1er-15 du meme mois. Passer par « la veille du debut » evite d'avoir a
    traiter janvier a part : le mois d'avant se deduit tout seul.
    """
    debut, _fin = _pay_period(d)
    return _pay_period(debut - datetime.timedelta(days=1))


#: Marches proposes au report. La cle est ce qu'on ecrit dans la config ; la
#: valeur est (libelle, drapeau, pays comptes). Un ensemble vide = « tout », on
#: n'affiche alors que le total.
MARCHES = {
    "fr": ("FR", "🇫🇷", frozenset({"FR", "BE", "CH", "LU", "MC"})),
    # « US » au sens du proprietaire : les pays anglophones ou le public a de
    # l'argent, pas les seuls Etats-Unis. Un clic canadien ou britannique vaut
    # un clic americain ; les compter a part n'aurait servi a rien.
    # Pour en ajouter un (NZ, IE...), il suffit de l'ecrire ici.
    "us": ("US", "🇺🇸", frozenset({"US", "CA", "AU", "GB"})),
    "tout": ("tous pays", "🌍", frozenset()),
}

#: Ce que « US » recouvre, dit en toutes lettres sous le titre du report :
#: sans ca, un chiffre plus gros que le nombre de clics americains passerait
#: pour une erreur.
MARCHE_DETAIL = {
    "us": "🇺🇸 🇨🇦 🇦🇺 🇬🇧",
    "fr": "🇫🇷 🇧🇪 🇨🇭 🇱🇺 🇲🇨",
}


def _marche_de(c: dict) -> tuple:
    """(cle, libelle, drapeau, pays) du marche d'un report. Defaut : tout."""
    cle = str((c or {}).get("marche") or "tout").lower()
    if cle not in MARCHES:
        cle = "tout"
    lib, dra, pays = MARCHES[cle]
    return cle, lib, dra, pays


def _cle_report(guild_id, channel_id) -> str:
    """La cle d'un report dans la config : un par SALON, pas un par serveur.

    Le proprietaire veut un salon « click-fr » et un salon « click-us » sur le
    meme serveur. L'ancienne cle (l'identifiant du serveur seul) n'en autorisait
    qu'un ; les anciennes entrees restent lues telles quelles, voir
    _reports_configures.
    """
    return "%s:%s" % (guild_id, channel_id)


#: Les noms de salon ou le classement s'installe tout seul. On compare en
#: minuscules et en « contient » : Discord laisse mettre des emoji et des
#: tirets dans un nom de salon (« 🏆・ranking »), et exiger l'egalite stricte
#: aurait fait echouer la pose sans rien dire.
_SALONS_RANKING = ("ranking", "classement")

#: La cle, dans la config, ou l'on retient les salons DEJA poses. Ce n'est pas
#: un report : _reports_configures l'ignore, puisqu'elle n'a pas de
#: « channel_id ». Sans cette memoire, couper le report d'un salon ranking le
#: verrait revenir tout seul au cycle suivant -- et on ne pourrait plus s'en
#: debarrasser.
_CLE_AUTO_RANKING = "_auto_ranking"


def _reports_configures(cfg: dict) -> list:
    """[(cle, config)] de tous les reports, anciens formats compris.

    Une entree ecrite avant le passage au multi-salon est rangee sous le seul
    identifiant du serveur. On la rend telle quelle : elle continue de marcher,
    personne n'a a refaire sa configuration.
    """
    out = []
    for cle, c in (cfg or {}).items():
        if isinstance(c, dict) and c.get("channel_id"):
            out.append((str(cle), c))
    return out


def _code_suivi(destination) -> str:
    """Le code de suivi MyPuls au bout d'une destination, ou ''.

    Les liens GetMySocial pointent vers onlyfans.com/<pseudo>/c85 : « c85 » est
    le code du lien de suivi cote MyPuls. C'est par LUI qu'on rattache les
    abonnes aux clics — jamais par le nom, qui s'ecrit « Bo07 » d'un cote et
    « BO7 » de l'autre, « Pam Pam » ici et « PAMPAM » la.
    """
    m = re.search(r"/([A-Za-z]+\d+)/?$", str(destination or "").strip())
    return m.group(1) if m else ""


def _cle_adresse(url) -> str:
    """« onlyfans.com/jessyewdiference/c88 » -> « jessyewdiference/c88 ».

    LE CODE SEUL NE SUFFIT PAS. Il n'est unique que dans une creatrice :
    « c47 » designe cinq liens differents selon la modele — « VA 4 JB » chez
    Jessye, « peaky » ailleurs, une campagne SFS ailleurs encore. Rapprocher
    sur le code seul prenait le premier venu, d'ou des campagnes SFS collees
    aux VA et les memes abonnes affiches a six personnes.

    L'adresse, elle, porte le pseudo ET le code, des deux cotes : la
    destination d'un lien GetMySocial et l'URL d'un lien de suivi MyPuls ont
    la meme forme. Le rapprochement devient exact.

    Rend '' si l'adresse n'a pas cette forme — mieux vaut ne rien rattacher
    que rattacher au hasard.
    """
    m = re.search(r"([^/]+)/([A-Za-z]+\d+)/?$", str(url or "").strip())
    return ("%s/%s" % (m.group(1), m.group(2))).lower() if m else ""


# _cle_nom a ete RETIRE avec _suivi_de : il servait a rapprocher « BO7 » de
# « Bo07 ». On ne rapproche plus par le nom du tout — l'adresse complete
# (pseudo + code) ne peut pas se tromper de personne, la ou un prenom ramenait
# des campagnes SFS.


async def _liens_suivi_periode(debut, fin) -> list:
    """Les liens de suivi sur UNE periode. [] si l'API ne repond pas.

    `subscribers_period` est le differentiel GAGNE sur la fenetre demandee —
    c'est ce qu'on veut dire par « aujourd'hui » ou « cette quinzaine », et
    non le cumul depuis toujours.
    """
    try:
        import mypuls
        return await asyncio.to_thread(
            mypuls.api_tracking_links, False,
            debut.isoformat(), fin.isoformat()) or []
    except Exception as e:
        print(f"[reportclick] liens de suivi {debut}..{fin} : {e}")
        return []


# _liens_suivi et _abonnes_par_code ont ete RETIRES : plus aucun appelant.
# Le report demande desormais une PERIODE precise (_liens_suivi_periode),
# parce que le cumul depuis toujours ne dit rien de ce qui vient de se
# passer -- un lien a 4 000 abonnes depuis un an ressemble a un lien qui
# marche, meme sans rien avoir rapporte depuis trois semaines.


#: Combien de lignes par classement. Un champ Discord tient 1024 signes et
#: l'embed entier 6000 : dix lignes laissent la place au tableau par lien,
#: qui reste la piece maitresse du report.
_RANG_MAX = 10


def _rang_puce(i: int) -> str:
    """La medaille du podium, sinon le numero. Definies une seule fois, dans
    clics_personnes : l'or doit etre le meme sur Discord et sur la page web."""
    import clics_personnes as _cp
    return _cp.medaille(i) or ("`%2d`" % (i + 1))


def _lignes_classement(gens, valeur, suffixe, detail=None) -> list:
    """Les lignes d'un classement, pretes pour un champ d'embed.

    HORS BLOC DE CODE, volontairement. Le tableau par lien est en chasse fixe
    parce que ses colonnes doivent s'aligner ; un classement, lui, porte un
    emoji par personne -- et un emoji dans un bloc de code Discord ne fait pas
    la largeur d'un caractere, il decale tout ce qui suit. En texte normal, le
    gras porte le podium et rien n'a besoin de s'aligner.
    """
    out = []
    for i, g in enumerate(gens[:_RANG_MAX]):
        v = valeur(g)
        # PAS DE « 0 » QUAND ON N'A PAS SU LIRE. Et pas un tiret non plus : la
        # ligne en porte deja un comme separateur, les deux se confondaient
        # (« VA 9 — — clicks »). On ecrit ce que ca veut dire.
        txt = ("_not read_" if v is None
               else "{:,}".format(int(v)).replace(",", " ") + suffixe)
        nom = g["titre"]
        if i < 3:
            nom = "**%s**" % nom
        # LE COMPTE DISCORD, EN BACKTICKS ET PAS EN MENTION.
        #
        # « <@id> » ferait sonner la personne a CHAQUE edition du message,
        # c'est-a-dire toutes les 30 minutes, nuit comprise. Le bilan de
        # quinzaine a deja tranche ainsi : le pseudo entre backticks, et rien
        # du tout quand on ne le connait pas.
        if g.get("discord"):
            nom += " `@%s`" % g["discord"]
        bout = " · ".join(x for x in [detail(g) if detail else ""] if x)
        out.append("%s %s %s — %s%s"
                   % (_rang_puce(i), g["emoji"], nom, txt,
                      (" · " + bout) if bout else ""))
    reste = len(gens) - _RANG_MAX
    if reste > 0:
        out.append("_… +%d more_" % reste)
    return out


#: Les deux titres commencent par ces dessins. UNE SEULE table : le filtre du
#: salon « ranking » les reconnait par la, et une deuxieme liste de prefixes
#: finirait par oublier celui qu'on ajoute demain.
_PREFIXES_CLASSEMENT = ("\U0001F3C6", "\u2B50")


def _garder_que_les_classements(emb) -> None:
    """Ne laisse dans l'embed que les classements.

    Le salon « ranking » ne veut pas les trente lignes du tableau par lien :
    il veut savoir qui porte. On construit le report ENTIER quand meme -- les
    classements en sortent, et refaire un second chemin de calcul pour ce
    salon nous donnerait deux resultats a reconcilier -- puis on retire ce
    qui n'est pas un classement.
    """
    try:
        gardes = [f for f in list(emb.fields)
                  if str(f.name or "").startswith(_PREFIXES_CLASSEMENT)]
        emb.clear_fields()
        for f in gardes:
            emb.add_field(name=f.name, value=f.value, inline=False)
        if not gardes:
            # JAMAIS un embed vide : Discord refuserait le message, et
            # l'exception serait avalee par _post_or_update_report -- le
            # salon resterait sur son dernier bon message sans que personne
            # ne sache pourquoi il ne bouge plus.
            emb.add_field(
                name="\u23F3 No ranking yet",
                value="_(no link read on this period \u2014 nothing to rank.)_",
                inline=False)
    except Exception as e:                       # noqa: BLE001
        print("[reportclick] filtre classement : %s" % e, flush=True)


def _champs_classements(donnees: dict, identite: str = "") -> list:
    """[(titre, valeur)] : les deux classements, ou [] s'il n'y a rien.

    LES DEUX REPONDENT A DEUX QUESTIONS DIFFERENTES. Les clics disent qui
    envoie du trafic ; les abonnes disent qui en fait quelque chose. Quelqu'un
    a 500 clics et 0 abonne ne se voyait nulle part. On ne les additionne pas :
    ce sont deux unites, et un score qui les melangerait sans dire comment
    serait moins lisible que deux classements cote a cote.

    LE TABLEAU PAR LIEN N'EST PAS TOUCHE. Il reste alphabetique, une ligne par
    lien : c'est ce qui se lit tous les jours, et un tableau qui se reordonne
    a chaque heure ne se parcourt pas du regard. Les classements s'AJOUTENT a
    cote, comme le palmares de la page web.
    """
    try:
        import clics_personnes as _cp
    except Exception as _e:                      # noqa: BLE001
        print("[reportclick] classements indisponibles : %s" % _e, flush=True)
        return []
    entrees = _cp.depuis_report(donnees, "quinz")
    if not entrees:
        return []
    # L'annuaire des fiches VA de CETTE creatrice : le meme nom sous deux
    # creatrices designe deux personnes differentes.
    try:
        annu = _cp.annuaire_va(identite or donnees.get("identity") or "")
    except Exception:
        annu = {}
    quinz = str(donnees.get("quinzaine") or "").strip()
    champs = []

    gens = _cp.par_clics(entrees, annu)
    if gens:
        champs.append((
            # « in progress » : le report ne mesure que la quinzaine EN
            # COURS. Le classement bouge donc a chaque cycle, et il ne faut
            # pas le lire comme un solde arrete.
            ("\U0001F3C6 Clicks ranking — %s · in progress" % quinz) if quinz
            else "\U0001F3C6 Clicks ranking — in progress",
            "\n".join(_lignes_classement(
                gens, lambda g: g["clics"], " clicks",
                lambda g: ("%d links" % len(g["liens"])) if len(g["liens"]) > 1 else ""))))

    # Le second classement n'a de sens que si MyPuls a repondu : sans abonnes,
    # il recopierait l'ordre du premier avec des tirets partout.
    # ABSENT DE `abonnes` NE VEUT PAS DIRE ZERO ABONNE : ca veut dire que le
    # lien n'est rattache a aucun lien de suivi MyPuls (une destination sans
    # « pseudo/code »), donc qu'on ne peut RIEN dire de sa conversion. Ces
    # personnes sortent du classement et sont comptees a part, plutot que
    # d'occuper le bas du tableau avec une rangee de tirets.
    _tous = _cp.par_abonnes(entrees, annu)
    conv = [g for g in _tous if not g["abonnes_muets"]]
    hors = len(_tous) - len(conv)
    if conv:
        _l = _lignes_classement(
            conv, lambda g: g["abonnes"], " subs",
            lambda g: " · ".join(x for x in [
                ("%s clicks" % g["clics"]) if g["clics"] is not None else "",
                ("%s%%" % g["taux"]) if g["taux"] is not None else ""] if x))
        if hors:
            _l.append("_(+%d not linked to a MyPuls tracking link)_" % hors)
        champs.append(("\u2B50 Subs ranking — who converts · in progress",
                       "\n".join(_l)))
    # CE QU'ON N'A PAS SU RATTACHER SE DIT. Un « @ » manquant n'est pas une
    # panne : c'est une fiche VA dont personne n'a rempli le pseudo Discord.
    # Tant que ca ne se voit pas, personne ne le remplit.
    _sans = sum(1 for g in gens if not g.get("discord"))
    # Le journal dit PAR QUELLE ETAPE chacun a ete retrouve (fiche_de) : un
    # rattachement lache qui se trompe doit pouvoir se retrouver.
    print("[reportclick] %s" % _cp.bilan_rattachements(gens), flush=True)
    if champs and _sans:
        _n0, _v0 = champs[0]
        champs[0] = (_n0, (_v0 + "\n_(%d without a Discord account on their "
                                 "VA card)_" % _sans)[:1024])
    return champs


def _tenir_dans_embed(emb, plafond: int = 5900) -> None:
    """Retire des champs de la FIN tant que l'embed depasse le plafond.

    Sans cette garde, un report trop long faisait lever msg.edit, l'exception
    etait avalee plus haut (« edit transitoire echoue, ancien garde ») et le
    message epingle se FIGEAIT sur sa derniere version valide, a chaque cycle
    de 30 minutes, sans que personne ne soit prevenu. Un chiffre faux que
    personne ne voit est exactement ce qu'on cherche a eviter partout ailleurs.

    On coupe par la fin -- les derniers blocs du tableau par lien -- et on le
    DIT dans un champ final, au lieu de tronquer en silence.
    """
    try:
        coupes = 0
        while len(emb) > plafond and len(emb.fields) > 2:
            emb.remove_field(len(emb.fields) - 1)
            coupes += 1
        if coupes:
            emb.add_field(name="\u26A0\uFE0F Truncated",
                          value="_(%d field(s) removed — the report exceeded "
                                "Discord's 6000-character limit.)_" % coupes,
                          inline=False)
    except Exception as _e:                      # noqa: BLE001
        print("[reportclick] garde de taille : %s" % _e, flush=True)


# ==============================================================================
# Le report en IMAGES. Deux demandes du proprietaire, le 29/09 :
#   1) « tu vois ce qu'on a fait pour les sessions, fais la meme pour les
#      clicks et subs, un tableau avec les PP » -> une image (f77f466) ;
#   2) « un pour les clicks genre la US vs GLOB, et un autre pour les subs et
#      la LTV » -> DEUX images, « Clicks — US vs global » et « Subs & LTV ».
# Le dessin vit dans clics_image ; ici, ce qui le relie a Discord.
#
# LE FORMAT : l'embed texte RESTE (en-tete, avertissements), les images vont
# dans UN message a part, juste dessous, tenu a jour avec lui (salon ranking :
# le message du report devient lui-meme les deux images).
#   - UN message, DEUX galeries d'UNE image chacune, l'une sous l'autre. Une
#     galerie de deux images les range COTE A COTE : chacune tombe a la moitie
#     de la largeur (~270 px au lieu de ~550 sur un ecran d'ordinateur), soit
#     des chiffres de 22 px dessines a ~5 px -- illisibles. Deux galeries
#     d'une image gardent chacune la pleine largeur. Et un seul message, c'est
#     un seul identifiant a suivre (celui de l'image de f77f466, converti en
#     place), une seule edition par cycle, pas d'ordre a garder entre deux ;
#   - dans un embed, une image tomberait a ~400 px ;
#   - un message V2 plafonne son texte a 4 000 signes, et le report en porte
#     jusqu'a ~5 900 : le report reste un embed ;
#   - l'embed est aussi ce que relisent la page web (sortie) et les patchs du
#     VPS qui suivent l'envoi du report : on n'y touche pas.
# UNE IMAGE QUI ECHOUE LAISSE SA PARTIE DU TEXTE : le tableau par lien ne part
# que si l'image des clics est postee, la section Subscribers que si celle des
# abonnes l'est. Rien ne disparait.
# ==============================================================================

#: Ce que _build_group_report a calcule pour les images, rendu a
#: _post_or_update_report SANS toucher a leur signature ni a l'appel : la
#: page web appelle _build_group_report avec un faux « self », et deux
#: patchs du VPS s'appuient sur la ligne d'appel. Une variable de contexte
#: est propre a la tache asyncio : deux reports publies en meme temps (la
#: boucle et un clic sur « Rafraichir ») ne se melangent pas.
_PREP_IMAGE = contextvars.ContextVar("clics_prep_image", default=None)

#: La cle (« serveur:salon ») du report en train d'etre PUBLIE, posee par
#: _post_or_update_report ; vide partout ailleurs. Va Twitter et Va Threads ne
#: reprennent que les reports publies (recap_clics_rest.retenir) : la page
#: publique des clics et l'essai du rig construisent le meme report sous un
#: autre nom (« Jessy US », « Groupe »), et chacune de leurs vues renommait le
#: recap des deux serveurs -- l'essai, qui promet de ne rien ecrire, ecrivait.
#: Une variable de contexte, pour la meme raison que _PREP_IMAGE.
_REPORT_PUBLIE = contextvars.ContextVar("clics_report_publie", default="")

#: Les dernieres images dessinees, par report : /democlics (bot admin) montre
#: celles REELLEMENT postees, sans relancer GetMySocial.
_DERNIERS_CLASSEMENTS = {}

#: Le titre d'un champ de resume (« Today / Yesterday ... ») : une espace
#: sans chasse, pour un champ sans titre visible.
_NOM_RESUME = "​"

#: Ce que chaque image REMPLACE dans l'embed, par debut de titre de champ.
#: UNE table, lue par l'allegement et par le repli du salon ranking.
#:   clics : le classement clics (🏆), le tableau par lien (📋) et la liste
#:           des liens sortis du tableau (💤) -- l'image les montre tous ;
#:   subs  : le classement abonnes (⭐) et la section Subscribers (👥).
_REMPLACE = {
    "clics": ("\U0001F3C6", "\U0001F4CB", "\U0001F4A4"),
    "subs": ("⭐", "\U0001F465"),
}
#: Le nom de chaque image, dit quand elle manque.
_NOM_PARTIE = {"clics": "Clicks", "subs": "Subs"}


def _identite_fiches(c) -> str:
    """L'identite du site dont les fiches VA donnent les comptes Discord.

    Le report de l'espace du classement est configure SANS identite (un
    workspace entier, pas un groupe). annuaire_va('') rendait un annuaire
    vide : personne n'avait de compte Discord, le report disait « 27 without
    a Discord account » et l'image n'aurait montre que des initiales. La
    carte du tableau de bord lit deja IDENTITE_RANKING pour ce meme espace :
    une seule regle pour les deux.
    """
    ident = str((c or {}).get("identity") or "").strip()
    if ident:
        return ident
    try:
        import clics_personnes as _cp
    except Exception:                            # noqa: BLE001
        return ""
    if str((c or {}).get("team_id") or "") == _cp.ESPACE_RANKING:
        return _cp.IDENTITE_RANKING
    return ""


def _periode_en(debut: datetime.date, fin: datetime.date) -> str:
    """« 16 Sep → 30 Sep » : la quinzaine du report, en anglais."""
    return "%d %s → %d %s" % (debut.day, _en(debut), fin.day, _en(fin))


def _colonnes_en(today: datetime.date) -> list:
    """Les quatre colonnes des clics : Today, Yesterday, « 16–30 », « 1–15 ».

    La quinzaine precedente d'un 1er-15 est le 16-fin du mois d'avant : elle
    porte alors son mois (« Aug 16–31 »), sinon on croirait lire celle du
    mois en cours."""
    q_deb, q_fin = _pay_period(today)
    p_deb, p_fin = _quinzaine_precedente(today)
    prec = "%d–%d" % (p_deb.day, p_fin.day)
    if p_deb.month != q_deb.month:
        prec = "%s %s" % (_en(p_deb), prec)
    return ["Today", "Yesterday", "%d–%d" % (q_deb.day, q_fin.day), prec]


def _bornes_evolution(today: datetime.date) -> dict:
    """Les dates dont la fleche d'evolution des images a besoin
    (clics_image.evolution) : les VRAIES bornes des deux quinzaines -- le
    16-31 a 16 jours, le 16-28 fevrier 13 -- et le jour du report."""
    q_deb, q_fin = _pay_period(today)
    p_deb, p_fin = _quinzaine_precedente(today)
    return {"debut_q": q_deb, "fin_q": q_fin, "debut_p": p_deb, "fin_p": p_fin,
            "aujourd_hui": today}


def _remplace(nom, quoi) -> bool:
    n = str(nom or "")
    if "clics" in quoi and n == _NOM_RESUME:
        return True                  # les tuiles des periodes sont dans l'image
    return any(n.startswith(_REMPLACE[q]) for q in quoi if q in _REMPLACE)


def _alleger_pour_image(emb, champs=None, quoi=("clics", "subs")) -> None:
    """Retire de l'embed ce que les images POSTEES montrent (`quoi`).

    Image des clics : le resume des periodes, le classement clics, le tableau
    par lien et la liste des liens sortis du tableau. Image des abonnes : le
    classement abonnes et la section Subscribers. Le reste (en-tete,
    avertissements) ne bouge pas.

    `champs` : les champs AVANT la garde de taille. Sans eux, un report que
    la garde avait coupe (« Truncated ») le resterait alors que les images
    viennent de lui rendre la place.
    """
    quoi = set(quoi or ())
    if champs is None:
        champs = [(f.name, f.value, f.inline) for f in emb.fields]
    gardes = [(n, v, i) for n, v, i in champs if not _remplace(n, quoi)]
    emb.clear_fields()
    for n, v, i in gardes:
        emb.add_field(name=n, value=v, inline=i)
    _tenir_dans_embed(emb)


async def images_report(bot, prep: dict, guilde=None) -> tuple:
    """(images, tableaux, infos) : les deux images du report.

    `images` : [{"quoi": "clics"|"subs", "png", "nom", "alt"}], celles qui ont
    pu etre dessinees ; [] si aucune. Chacune se rate SEULE : un dessin des
    abonnes qui echoue n'emporte pas celui des clics.

    Le calcul et le dessin passent hors de la boucle (asyncio.to_thread). Les
    photos passent par photos_avatars et son cache par cle d'avatar : un cycle
    de 30 minutes ne retelecharge rien tant que personne n'a change de photo.

    Toute erreur est dite dans infos (« erreur », « erreurs » par image) et au
    journal : l'appelant garde alors la partie correspondante en TEXTE.
    """
    infos = {"mode": "image", "erreur": "", "erreurs": {}, "photos": {}, "pseudos": {},
             "sans_discord": 0, "sans_suivi": 0, "personnes": 0}
    try:
        import clics_image as _ci
        import clics_personnes as _cp
        donnees = (prep or {}).get("donnees")
        if not donnees:
            raise ValueError("aucune donnee pour les images")
        annu = await asyncio.to_thread(_cp.annuaire_va, prep.get("identite") or "")
        kw = dict(periode=prep.get("periode") or "", espace=prep.get("espace") or "",
                  maj=prep.get("maj") or "", colonnes=prep.get("colonnes") or _ci.COLONNES,
                  bornes=prep.get("bornes"))
        tc = _ci.tableau_clics(donnees, annu, liens=prep.get("liens"), **kw)
        ts = _ci.tableau_subs(donnees, annu, **kw)
        if not tc["lignes"]:
            raise ValueError("personne a montrer")
        # Le PSEUDO de la fiche VA, retrouve parmi les membres du serveur du
        # salon -- correspondance unique, sinon des initiales.
        membres = list(getattr(guilde, "members", None) or []) if guilde is not None else []
        ids, compte_ps = _ci.resoudre_pseudos(_ci.pseudos(tc, ts), membres)
        photos_id, compte = {}, {}
        if ids:
            import cogs.sessionsvoc as _svc
            photos_id, compte = await _svc.photos_avatars(
                bot, sorted(set(ids.values())), guilde=guilde)
        photos = {ps: photos_id[i] for ps, i in ids.items() if photos_id.get(i)}
    except Exception as e:                       # noqa: BLE001
        infos.update(mode="texte", erreur="%s: %s" % (type(e).__name__, str(e)[:200]))
        print("[reportclick] images impossibles (%s) — report en texte"
              % infos["erreur"], flush=True)
        return [], {}, infos
    images = []
    for quoi, t, dessin, nom, alt in (
            ("clics", tc, _ci.dessiner_clics, _ci.NOM_CLICS, _ci.texte_alt_clics),
            ("subs", ts, _ci.dessiner_subs, _ci.NOM_SUBS, _ci.texte_alt_subs)):
        if quoi == "subs" and not ts.get("quinz_lus"):
            # MyPuls n'a rien rendu (ou aucun lien n'a de lien de suivi) :
            # une image de tirets dirait « personne n'a de lien de suivi »,
            # ce qui est faux. Pas d'image ; le texte, s'il y en a, reste.
            # Meme chose quand SEULE la quinzaine en cours manque (le jour et
            # la precedente lus) : la colonne du tri etait « — » partout, et
            # l'image partait quand meme en emportant la section texte
            # (relecture du 29/09).
            infos["erreurs"][quoi] = (
                "aucun abonne lu (MyPuls)" if not any(x.get("suivi") for x in ts["lignes"])
                else "abonnes de la quinzaine illisibles (MyPuls)")
            print("[reportclick] image Subs non dessinee : %s" % infos["erreurs"][quoi],
                  flush=True)
            continue
        try:
            png = await asyncio.to_thread(dessin, t, photos)
            images.append({"quoi": quoi, "png": png, "nom": nom, "alt": alt(t)})
        except Exception as e:                   # noqa: BLE001
            infos["erreurs"][quoi] = "%s: %s" % (type(e).__name__, str(e)[:200])
            print("[reportclick] image %s impossible (%s) — sa partie reste en texte"
                  % (quoi, infos["erreurs"][quoi]), flush=True)
    infos.update(photos=compte, pseudos=compte_ps, sans_discord=tc["sans_discord"],
                 sans_suivi=ts["sans_suivi"], personnes=tc["personnes"])
    if not images:
        infos.update(mode="texte", erreur="; ".join(
            "%s: %s" % (k, v) for k, v in infos["erreurs"].items()) or "aucune image")
    print("[reportclick] images dessinees : %s ; %d personne(s), %d sans Discord, "
          "%d sans lien de suivi, pseudos %s, photos %s ; %s"
          % ([im["quoi"] for im in images] or "aucune", tc["personnes"], tc["sans_discord"],
             ts["sans_suivi"], compte_ps, compte, tc.get("rattachements") or ""),
          flush=True)
    return images, {"clics": tc, "subs": ts}, infos


class _BoutonRafraichir(discord.ui.Button):
    """Le bouton « Rafraichir » d'un message en composants (salon ranking).

    Le MEME custom_id que ReportRefreshView : apres un redemarrage, c'est la
    vue persistante enregistree au chargement qui repond ; avant, celle-ci.
    Les deux passent par _rafraichir : un seul comportement.
    """

    def __init__(self, cog=None):
        super().__init__(label="Rafraîchir", emoji="🔄",
                         style=discord.ButtonStyle.secondary,
                         custom_id="reportclick:refresh")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        await _rafraichir(interaction, self.cog)


def vue_images(images, entete: str = "", cog=None, bouton: bool = False,
               manque: str = ""):
    """(vue Components V2, [fichiers]) : chaque image dans SA galerie, l'une
    sous l'autre, a pleine largeur (voir LE FORMAT plus haut).

    `entete` : une ligne de texte au-dessus (salon ranking) ; `manque` : du
    texte sous les images, pour ce qu'une image ratee ne montre pas ;
    `bouton` : le « Rafraichir » du report. Un discord.File ne se lit qu'une
    fois : une nouvelle liste a chaque envoi.
    """
    import io as _io
    ui = discord.ui
    if not (hasattr(ui, "LayoutView") and hasattr(ui, "MediaGallery")):
        raise RuntimeError("discord.py %s ne sait pas envoyer de galerie (V2)"
                           % discord.__version__)
    if not images:
        raise ValueError("aucune image a envoyer")
    vue = ui.LayoutView(timeout=None)
    if entete:
        vue.add_item(ui.TextDisplay(entete[:1000]))
    for im in images:
        vue.add_item(ui.MediaGallery(discord.MediaGalleryItem(
            "attachment://" + im["nom"], description=(im.get("alt") or im["nom"])[:1024])))
    if manque:
        vue.add_item(ui.TextDisplay(manque[:2800]))
    if bouton:
        rang = ui.ActionRow()
        rang.add_item(_BoutonRafraichir(cog))
        vue.add_item(rang)
    return vue, [discord.File(_io.BytesIO(im["png"]), filename=im["nom"]) for im in images]


def _est_v2(msg) -> bool:
    """Un message V2 ne redevient jamais un embed : son repli est du texte."""
    return bool(getattr(getattr(msg, "flags", None), "components_v2", False))


def _porte_image(msg, moi_id) -> bool:
    """Ce message est-il celui des images du report, poste par ce bot ?

    Les DEUX noms d'aujourd'hui, et celui de l'image unique de f77f466 : un
    message d'avant est ainsi retrouve et converti en place, pas double."""
    import clics_image as _ci
    if getattr(getattr(msg, "author", None), "id", None) != moi_id:
        return False
    return any(getattr(a, "filename", None) in _ci.NOMS
               for a in (getattr(msg, "attachments", None) or []))


def _retenir_image(cle: str, champ: str, valeur) -> None:
    """Retient l'identifiant du message des images dans la config de CE report.

    Relue juste avant d'ecrire, comme message_id : un /reportclick_off a pu
    passer pendant l'envoi, et on ne ressuscite pas un report coupe.
    """
    fresh = _load_report_cfg()
    if cle in fresh and isinstance(fresh[cle], dict):
        if valeur is None:
            fresh[cle].pop(champ, None)
        else:
            fresh[cle][champ] = valeur
        _save_report_cfg(fresh)


async def _poser_image_a_part(cog, ch, cle: str, c: dict, report, images, infos,
                              absente: str = "") -> set:
    """Les images du report dans LEUR message, juste sous le report.

    Rend l'ensemble des parties en place ({"clics", "subs"}, ou une seule) :
    l'embed peut alors etre allege de celles-la ; set() sinon, et le report
    garde tout son texte.

    JAMAIS DEUX MESSAGES. Le message est retenu dans la config
    (image_message_id) ; sans trace -- config perdue, /setreportclick
    relance --, on le RETROUVE parmi les messages qui suivent le report avant
    d'en poster un autre, y compris l'image unique de f77f466, CONVERTIE en
    place. Un message pose AVANT le report (le report a ete reposte) est
    retire : il se lirait au-dessus d'un report qui ne le concerne plus.

    `absente` : sans image, la ligne qui remplace un message devenu perime
    (par defaut : le report a repris tout son texte).
    """
    moi = getattr(getattr(cog, "bot", None), "user", None)
    moi_id = getattr(moi, "id", None)
    images = list(images or [])
    image = None
    mid = c.get("image_message_id")
    if mid:
        try:
            ancien = await ch.fetch_message(int(mid))
        except discord.NotFound:
            ancien = None
            _retenir_image(cle, "image_message_id", None)
        except Exception as e:                   # noqa: BLE001
            # Discord ne repond pas : on ne poste pas un second message au
            # hasard. Le report garde son texte pour ce cycle.
            print("[reportclick] %s : message des images illisible (%s) — "
                  "report en texte" % (cle, e), flush=True)
            return set()
        if ancien is not None and int(ancien.id) < int(report.id):
            try:
                await ancien.delete()
                print("[reportclick] %s : anciennes images retirees (posees avant "
                      "le report)" % cle, flush=True)
            except Exception as e:               # noqa: BLE001
                print("[reportclick] %s : anciennes images non retirees (%s)" % (cle, e),
                      flush=True)
            _retenir_image(cle, "image_message_id", None)
            ancien = None
        image = ancien
    if image is None and images and moi_id is not None and hasattr(ch, "history"):
        try:
            async for m in ch.history(limit=15, after=report, oldest_first=True):
                if _porte_image(m, moi_id):
                    image = m
                    print("[reportclick] %s : message des images retrouve (%s)"
                          % (cle, m.id), flush=True)
                    break
        except Exception as e:                   # noqa: BLE001
            print("[reportclick] %s : recherche des images impossible (%s)" % (cle, e),
                  flush=True)
    try:
        if not images:
            if image is not None:
                # Les images ne peuvent pas etre refaites : elles ne doivent pas
                # rester la, figees, a se faire passer pour les chiffres du
                # moment.
                await image.edit(view=_vue_texte(absente or (
                    "-# ⚠️ Report images unavailable at %s — the figures are back "
                    "in the report above." % _paris_now().strftime("%H:%M"))),
                    attachments=[])
                print("[reportclick] %s : images marquees perimees (%s)"
                      % (cle, image.id), flush=True)
            return set()
        vue, fichiers = vue_images(images)
        if image is not None:
            # La conversion du message de f77f466 est cette meme edition :
            # ses pieces jointes sont REMPLACEES par les deux nouvelles.
            await image.edit(view=vue, attachments=fichiers)
        else:
            image = await ch.send(view=vue, files=fichiers)
            print("[reportclick] %s : images postees (%s)" % (cle, image.id), flush=True)
        if str(c.get("image_message_id") or "") != str(image.id):
            _retenir_image(cle, "image_message_id", image.id)
        return {im["quoi"] for im in images}
    except Exception as e:                       # noqa: BLE001
        print("[reportclick] %s : images refusees (%s: %s) — report en texte"
              % (cle, type(e).__name__, str(e)[:200]), flush=True)
        return set()


async def _retirer_image_a_part(ch, cle: str, c: dict) -> None:
    """Un report passe en « classement » : son message d'images A PART n'a
    plus lieu d'etre (le message du report devient lui-meme la galerie).

    Vu en relecture le 29/09 : /setreportclick contenu:classement relance
    dans le salon d'un report complet reprenait image_message_id ; plus rien
    ne lisait ce champ, et l'ancienne image restait sous la galerie, figee --
    deux classements dans le salon, dont un faux.
    """
    mid = (c or {}).get("image_message_id")
    if not mid:
        return
    try:
        ancien = await ch.fetch_message(int(mid))
        await ancien.delete()
        print("[reportclick] %s : images a part retirees (report passe en "
              "classement)" % cle, flush=True)
    except discord.NotFound:
        pass
    except Exception as e:                       # noqa: BLE001
        # On garde l'id : le cycle suivant reessaie.
        print("[reportclick] %s : images a part non retirees (%s)" % (cle, e), flush=True)
        return
    _retenir_image(cle, "image_message_id", None)


def _vue_texte(texte: str):
    """Un message V2 fait d'un seul bloc de texte."""
    vue = discord.ui.LayoutView(timeout=None)
    vue.add_item(discord.ui.TextDisplay(texte[:4000]))
    return vue


def _texte_classements(emb, prefixes=None, plafond: int = 3900, titre: bool = True) -> str:
    """Les classements de l'embed, en texte pour un bloc V2 (repli d'un salon
    ranking deja converti : un message V2 ne reprend jamais d'embed).
    `prefixes` : seulement les champs qui commencent ainsi (la partie dont
    l'image manque)."""
    lignes = ["## %s" % (emb.title or "")] if titre else []
    for f in emb.fields:
        if prefixes and not str(f.name or "").startswith(tuple(prefixes)):
            continue
        lignes.append("**%s**" % f.name)
        lignes.extend(str(f.value or "").splitlines())
    if titre and emb.footer and emb.footer.text:
        lignes.append("-# %s" % emb.footer.text)
    out, total = [], 0
    for i, l in enumerate(lignes):
        if total + len(l) + 1 > plafond:
            out.append("_… +%d line(s)_" % (len(lignes) - i))
            break
        out.append(l)
        total += len(l) + 1
    return "\n".join(out)


def _ligne_sans_classement() -> str:
    """La ligne qui remplace les images quand il n'y a plus rien a montrer."""
    return ("-# ⚠️ No images at %s — per-link clicks are unavailable (more "
            "than 60 links, or no per-link detail from GetMySocial). The report "
            "images come back here once they are." % _paris_now().strftime("%H:%M"))


async def _classement_en_image(cog, ch, cle: str, c: dict, msg, emb, content: str,
                               prep: dict):
    """Branche les images sur la publication d'un report.

    Rend None pour laisser _post_or_update_report editer le report texte
    (avec l'embed allege des parties en image), ou une chaine quand le
    message a ete traite ICI (salon ranking en galerie) : "" si tout va bien,
    sinon la raison.
    """
    classement = str(c.get("contenu") or "").strip().lower() == "classement"
    if classement:
        await _retirer_image_a_part(ch, cle, c)
    if not isinstance(prep, dict) or not prep.get("donnees"):
        if not classement and msg is not None and c.get("image_message_id"):
            # Plus de 60 liens, ou pas de detail par lien : rien a dessiner.
            # Sans ceci, les images du cycle d'avant restaient sous le
            # report, figees, avec leur « updated » perime -- vu en relecture
            # le 29/09.
            await _poser_image_a_part(
                cog, ch, cle, c, msg, [], {}, absente=_ligne_sans_classement())
        if (msg is not None and _est_v2(msg) and classement):
            # Salon ranking deja converti et rien a dessiner : le texte, dans
            # un bloc V2 (Discord refuserait l'embed).
            try:
                vue = _vue_texte(_texte_classements(emb))
                vue.add_item(discord.ui.ActionRow(_BoutonRafraichir(cog)))
                await msg.edit(view=vue, attachments=[])
                return ""
            except Exception as e:               # noqa: BLE001
                return f"edition refusee ({e})"[:180]
        return None
    guilde = getattr(ch, "guild", None)
    images, tables, infos = await images_report(getattr(cog, "bot", None), prep, guilde)
    prep.update(images=images, infos=infos)
    if images:
        _DERNIERS_CLASSEMENTS[cle] = {"images": images, "infos": infos, "tables": tables,
                                      "quand": time.time(),
                                      "contenu": c.get("contenu") or "tout"}
    if classement:
        return await _ranking_en_galerie(cog, ch, cle, msg, emb, content, images, infos)
    if msg is None:
        # Premiere pose : les images suivront le report
        # (_image_apres_premier_envoi), pour se lire EN DESSOUS. Le report
        # part complet.
        return None
    posees = await _poser_image_a_part(cog, ch, cle, c, msg, images, infos)
    if posees:
        _alleger_pour_image(emb, prep.get("champs"), posees)
    return None


def _manque_ranking(emb, images) -> str:
    """Salon ranking : le texte de la partie dont l'image a echoue, pour
    qu'elle ne disparaisse pas du salon."""
    faites = {im["quoi"] for im in images or []}
    morceaux = []
    for quoi in ("clics", "subs"):
        if quoi in faites:
            continue
        txt = _texte_classements(emb, _REMPLACE[quoi], plafond=1300, titre=False)
        if txt.strip():
            morceaux.append("-# ⚠️ %s image unavailable at %s — in text:\n%s"
                            % (_NOM_PARTIE[quoi], _paris_now().strftime("%H:%M"), txt))
    return "\n".join(morceaux)


async def _ranking_en_galerie(cog, ch, cle, msg, emb, content, images, infos):
    """Le salon ranking : les deux images, une ligne courte, le bouton."""
    titre = emb.title or "Ranking"
    if not images:
        if msg is not None and _est_v2(msg):
            try:
                vue = _vue_texte(_texte_classements(emb))
                vue.add_item(discord.ui.ActionRow(_BoutonRafraichir(cog)))
                await msg.edit(view=vue, attachments=[])
                print("[reportclick] %s : classement en TEXTE (repli, bloc V2)" % cle,
                      flush=True)
                return ""
            except Exception as e:               # noqa: BLE001
                return f"edition refusee ({e})"[:180]
        return None          # ancien format ou premiere pose : l'embed texte
    entete = "## %s\n-# %s" % (titre, content)
    manque = _manque_ranking(emb, images)
    if msg is not None:
        try:
            vue, fichiers = vue_images(images, entete, cog, True, manque)
            if _est_v2(msg):
                await msg.edit(view=vue, attachments=fichiers)
            else:
                # Ancien format (embed) : converti dans la MEME requete,
                # contenu et embed vides -- le message garde son epingle et
                # sa place, pas de second message.
                await msg.edit(content=None, embed=None, view=vue, attachments=fichiers)
                print("[reportclick] %s : classement converti en images (ancien "
                      "format embed)" % cle, flush=True)
            return ""
        except discord.NotFound:
            msg = None
        except Exception as e:                   # noqa: BLE001
            print("[reportclick] %s : images du classement refusees (%s: %s)"
                  % (cle, type(e).__name__, str(e)[:200]), flush=True)
            if not _est_v2(msg):
                return None      # l'embed texte, par le chemin habituel
            return f"edition refusee ({e})"[:180]
    try:
        vue, fichiers = vue_images(images, entete, cog, True, manque)
        m = await ch.send(view=vue, files=fichiers)
    except Exception as e:                       # noqa: BLE001
        print("[reportclick] %s : envoi des images refuse (%s: %s) — texte"
              % (cle, type(e).__name__, str(e)[:200]), flush=True)
        return None
    try:
        await m.pin()
    except Exception:                            # noqa: BLE001
        pass
    _retenir_image(cle, "message_id", m.id)
    return ""


async def _image_apres_premier_envoi(cog, ch, cle: str, c: dict, report, emb,
                                     prep: dict) -> None:
    """Premiere pose (ou report reposte) : les images viennent APRES, puis le
    report est allege. Si elles echouent, le report reste tel quel, complet."""
    try:
        if str(c.get("contenu") or "").strip().lower() == "classement":
            return
        # La config RELUE : des images ont pu etre posees plus tot dans ce
        # meme cycle, avant que l'edition du report ne tombe sur NotFound.
        # Avec le `c` d'avant, elles restaient au-dessus du nouveau report,
        # orphelines -- vu en relecture le 29/09.
        c = _load_report_cfg().get(cle, c)
        if not isinstance(prep, dict) or "images" not in prep:
            # Rien a dessiner (plus de 60 liens...) : des images d'un cycle
            # precedent, restees au-dessus du report reposte, sont retirees.
            if c.get("image_message_id"):
                await _poser_image_a_part(cog, ch, cle, c, report, [], {},
                                          absente=_ligne_sans_classement())
            return
        posees = await _poser_image_a_part(cog, ch, cle, c, report, prep.get("images"),
                                           prep.get("infos") or {})
        if posees:
            _alleger_pour_image(emb, prep.get("champs"), posees)
            await report.edit(embed=emb)
    except Exception as e:                       # noqa: BLE001
        print("[reportclick] %s : images apres la premiere pose : %s" % (cle, e),
              flush=True)


async def demo_classement(bot, channel_id=None) -> tuple:
    """(images, infos, notes) pour /democlics (bot admin) : les DEUX images.

    Le report du salon de l'utilisateur, sinon le premier report configure.
    Les images sont celles du DERNIER cycle (celles qui sont postees) ; sans
    cycle depuis le demarrage, elles sont calculees maintenant, par le MEME
    chemin que le report -- une lecture GetMySocial, comme le bouton
    Rafraichir.
    """
    notes = []
    cfg = _load_report_cfg()
    reports = _reports_configures(cfg)
    if not reports:
        return [], {}, ["ℹ️ Aucun report de clics configuré."]
    choisi = next(((k, c) for k, c in reports
                   if str(c.get("channel_id")) == str(channel_id)), None)
    if choisi is None:
        choisi = next(((k, c) for k, c in reports
                       if str(c.get("contenu") or "") != "classement"), reports[0])
        notes.append("ℹ️ Pas de report dans ce salon : celui de <#%s>."
                     % choisi[1].get("channel_id"))
    cle, c = choisi
    deja = _DERNIERS_CLASSEMENTS.get(cle)
    if deja and deja.get("images"):
        notes.append("ℹ️ Les images du dernier cycle, il y a %d min (celles qui sont postées)."
                     % max(0, int((time.time() - deja["quand"]) // 60)))
        return deja["images"], deja.get("infos") or {}, notes
    cog = bot.get_cog("ClickRecap") if bot is not None else None
    if cog is None:
        return [], {}, notes + ["⚠️ Bot principal ou module des clics introuvable."]
    prep = {}
    jeton = _PREP_IMAGE.set(prep)
    try:
        emb = await cog._build_group_report(c)
    finally:
        _PREP_IMAGE.reset(jeton)
    if emb is None:
        return [], {}, notes + ["⚠️ GetMySocial n'a rien renvoyé (quota ou panne)."]
    ch = bot.get_channel(int(c["channel_id"]))
    images, _t, infos = await images_report(bot, prep, getattr(ch, "guild", None))
    notes.append("ℹ️ Aucun cycle depuis le démarrage : images calculées maintenant.")
    return images, infos, notes


def _personne_du_lien(nom) -> str:
    """La PERSONNE derriere un nom de lien, ou '' si on ne peut pas la nommer.

    Une meme personne tient plusieurs telephones, et chacun a son lien :
    « ( BO7 ) 1 », « ( BO7 ) 2 »… Sans regroupement, ses lignes se retrouvent
    dispersees dans le tableau et on ne voit jamais ce qu'elle rapporte.

    La personne est TOUT ce qui est entre parentheses ; seul le nombre qui SUIT
    la parenthese est le numero du telephone.

    Piege corrige le 23/08 : on retirait un prefixe « VA n » a l'interieur des
    parentheses, en le prenant pour un numero. C'etait faux — « VA 1 Noum »,
    « VA 2 Noum » et « VA 3 Noum » sont TROIS personnes differentes. Seuls
    « (VA 1 Noum) 1 » et « (VA 1 Noum) 2 » sont les deux telephones d'une meme.

    Les espaces sont normalises : le meme compte s'ecrit « ( BO7 ) 1 » ici et
    « (BO7) 2 » la, ce qui en ferait deux personnes.

    Rend '' quand on ne peut nommer personne (« VA 1 », « TEMPLATE ») : mieux
    vaut ne pas regrouper que regrouper a tort. Dans certains workspaces, cinq
    liens s'appellent tous « VA 1 » sans etre la meme personne.

    29/09 : LA REGLE EST CELLE DE clics_personnes.etiquette, et plus une copie.
    Celle-ci prenait « LaBoule ( Phone ) » pour une personne nommee « Phone »
    quand le classement, lui, allait en apprendre une autre -- deux regles
    pour decider la meme chose finissent par dire deux choses.
    """
    import clics_personnes as _cp
    return _cp.etiquette(nom)


def _cle_tri(nom) -> tuple:
    """La cle de tri d'un nom de lien : NATUREL, pas alphabetique.

    « VA 10 » se rangeait avant « VA 2 » — la comparaison de chaines lit
    « 1 » puis « 0 » et s'arrete au premier caractere. Sur une liste ou tout
    le monde s'appelle « VA <n> », l'ordre devient illisible.

    On decoupe en morceaux et on compare les nombres COMME des nombres. Les
    morceaux sont etiquetes (0 pour un nombre, 1 pour du texte) : sans ca,
    Python refuse de comparer un entier a une chaine des que deux noms
    divergent sur la nature du morceau.

    La ponctuation de tete est ignoree : « (ANDRY) 1 » se range a A.
    """
    t = re.sub(r"^[^0-9A-Za-z]+", "", str(nom or "")).lower()
    return tuple((0, int(m), "") if m.isdigit() else (1, 0, m)
                 for m in re.findall(r"\d+|\D+", t))


def _nom_propre(nom) -> str:
    """Le nom d'un lien, espaces normalises : « ( BO7 )  1 » -> « (BO7) 1 ».

    Les noms sont saisis a la main et l'espacement varie d'un lien a l'autre ;
    en chasse fixe, ces espaces en trop se voient et decalent la lecture.
    """
    n = re.sub(r"\s+", " ", str(nom or "")).strip()
    n = re.sub(r"\(\s+", "(", n)
    n = re.sub(r"\s+\)", ")", n)
    return n


def _creneau_30(d: datetime.datetime) -> tuple:
    """Le creneau de 30 minutes auquel appartient cet instant : (heure, 0|30).

    Sert de repere au rafraichissement : on compare le creneau courant au
    dernier traite. Aligne sur l'horloge (h:00 et h:30) plutot que sur un
    compteur interne, pour que la cadence survive a un redemarrage — sinon
    chaque relance du bot decalait le rythme.
    """
    return (d.hour, 0 if d.minute < 30 else 30)


def _creneau_60(d: datetime.datetime) -> tuple:
    """Le creneau d'UNE HEURE de cet instant : (date, heure), a Paris.

    Le report passe a l'heure pleine (proprietaire, 06/10/2026 : « pour les
    clics fais un refresh toutes les 1h, pas avant ») : chaque publication
    relit les clics de tous les liens chez GetMySocial, deux cents appels et
    plus. La date entre dans le creneau : une heure d'hier n'est pas celle
    d'aujourd'hui, meme au meme chiffre."""
    return (d.date().isoformat(), d.hour)


#: Le dernier creneau publie, SUR DISQUE : le bot redemarre a chaque
#: deploiement (29 fois le 05/10/2026), et un creneau en memoire repartait
#: vide -- chaque redemarrage republiait tout, hors cadence.
_CRENEAU_FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "report_click_creneau.json"


def _creneau_lu():
    try:
        v = json.loads(_CRENEAU_FILE.read_text(encoding="utf-8")).get("creneau")
        return (str(v[0]), int(v[1])) if isinstance(v, list) and len(v) == 2 else None
    except Exception:
        return None


def _creneau_ecrit(creneau) -> None:
    try:
        import safe_json as _sj_cr
        _CRENEAU_FILE.parent.mkdir(parents=True, exist_ok=True)
        _sj_cr.write(_CRENEAU_FILE, {"creneau": list(creneau)})
    except Exception as e:
        print(f"[reportclick] creneau non enregistre ({e}) : un redemarrage republiera",
              flush=True)


def _next_heure_unix() -> int:
    """Timestamp Unix (UTC) de la prochaine heure pleine — pour le timer Discord
    <t:…:R>. Les heures pleines de Paris et d'UTC coincident (decalage en
    heures entieres), donc on calcule direct en UTC."""
    u = datetime.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    return int(calendar.timegm((u + datetime.timedelta(hours=1)).timetuple()))


def _next_demi_heure_unix() -> int:
    """Timestamp Unix (UTC) du prochain h:00 ou h:30 — pour le timer Discord
    dynamique <t:…:R> (« dans X min »). Les demi-heures Paris et UTC coincident
    (decalage en heures pleines), donc on calcule direct en UTC."""
    u = datetime.datetime.utcnow().replace(second=0, microsecond=0)
    nxt = (u.replace(minute=30) if u.minute < 30
           else u.replace(minute=0) + datetime.timedelta(hours=1))
    return int(calendar.timegm(nxt.timetuple()))


#: Mois en anglais : le report est en anglais, les VA du marche US le lisent.
EN_MONTHS = ("", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
             "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _en(d: datetime.date) -> str:
    """« Aug » — le mois d'une date, en anglais abrege."""
    return EN_MONTHS[d.month]


def _fr(d: datetime.date) -> str:
    return f"{d.day} {FR_MONTHS[d.month]}"


NO_LINK_MSG = (
    "🔗 **Pas encore de lien GetMySocial.**\n"
    "Demande ton lien à un **manager** ou au **boss** "
    "(bouton « Demander un lien » dans tes commandes, ou `/lien`)."
)


#: Dernier rafraichissement manuel, par salon. Le bouton est ouvert a TOUT le
#: monde : sans ce frein, dix personnes qui cliquent d'affilee lanceraient dix
#: series d'appels GetMySocial, et le quota est partage avec le rapport de paie
#: — un 429 la-bas coute bien plus cher qu'un report en retard de trente
#: secondes.
_REFRESH_DERNIER = {}
#: Une heure, comme le report (proprietaire, 06/10/2026 : « pour les clics
#: fais un refresh toutes les 1h, pas avant ») : un clic coute une
#: publication entiere, deux cents appels et plus.
_REFRESH_ATTENTE_S = 3600


#: Noms de groupes GMS, pour l'autocompletion. Un cache est OBLIGATOIRE :
#: Discord coupe une autocompletion qui n'a pas repondu en 3 secondes, et
#: list_team_groups interroge le board prive (cookie, ~1 s par workspace).
#: Sans cache, la liste serait vide une fois sur deux.
_ESPACES_CACHE = {"ts": 0.0, "espaces": [], "tache": None}
_ESPACES_TTL = 600


async def _charger_espaces_gms() -> list:
    """Les workspaces du compte, par la CLE API. [{id, name, link_count}].

    Par la cle et non par le cookie de session : le cookie expire, et la
    fonction qui l'utilise rend alors une liste vide sans le dire — c'est ce
    qui affichait « aucune option ne correspond ».

    Et par teams_via_api plutot que par la constante KNOWN_TEAMS, qui n'en
    liste que deux en dur alors que le compte en compte sept.
    """
    import gms
    teams = await asyncio.to_thread(gms.teams_via_api)
    out = [{"id": t["id"], "name": t.get("name") or t["id"],
            "link_count": t.get("link_count") or 0}
           for t in (teams or []) if t.get("id")]
    # Les plus fournis d'abord : c'est presque toujours celui-la qu'on cherche.
    out.sort(key=lambda e: (-(e["link_count"] or 0), e["name"].lower()))
    return out


def _rafraichir_espaces(bot=None):
    """Lance (ou retrouve) le chargement des groupes EN FOND. Rend la tache.

    Rendre la tache compte : l'autocompletion l'ATTEND avec un delai, au lieu
    d'envelopper le chargement dans un wait_for. La difference n'est pas un
    detail — wait_for ANNULE la coroutine quand le delai expire, si bien que le
    travail etait jete a chaque frappe et n'aboutissait jamais. Le cache
    restait vide indefiniment, et l'autocompletion echouait a chaque fois.
    """
    tache = _ESPACES_CACHE.get("tache")
    if tache is not None and not tache.done():
        return tache

    async def _travail():
        try:
            liste = await _charger_espaces_gms()
            if liste:
                _ESPACES_CACHE.update({"ts": time.time(), "espaces": liste})
            return liste
        except Exception as e:
            print(f"[reportclick] chargement des groupes echoue : {e}")
            return []

    try:
        tache = asyncio.get_running_loop().create_task(_travail())
    except RuntimeError:
        return None                    # pas de boucle : rien a lancer
    _ESPACES_CACHE["tache"] = tache
    return tache


async def _espaces_gms(budget_s: float = 2.2) -> list:
    """Les groupes connus. Rend la liste PERIMEE plutot que rien.

    Si le cache est encore VIDE — juste apres un redemarrage, par exemple — on
    accepte d'attendre un court instant plutot que de rendre une liste vide :
    une autocompletion vide se lit comme « ce groupe n'existe pas ». Le budget
    reste sous les 3 secondes au-dela desquelles Discord abandonne.

    Si le cache contient deja quelque chose, on ne bloque jamais : le
    rafraichissement part en fond et la frappe suivante en profitera.
    """
    vieux = (time.time() - _ESPACES_CACHE.get("ts", 0)) >= _ESPACES_TTL
    deja = _ESPACES_CACHE.get("espaces") or []
    if deja:
        if vieux:
            _rafraichir_espaces()      # en fond, on ne fait attendre personne
        return deja
    tache = _rafraichir_espaces()
    if tache is not None:
        # asyncio.wait — et NON wait_for : le delai expire sans annuler la
        # tache. Elle continue, et la frappe suivante trouvera le cache rempli.
        # wait_for l'aurait tuee, et le cache ne se serait jamais rempli.
        try:
            await asyncio.wait({tache}, timeout=budget_s)
        except Exception as e:
            print(f"[reportclick] attente des groupes : {e}")
    return _ESPACES_CACHE.get("espaces") or []


class ReportRefreshView(discord.ui.View):
    """Bouton « Rafraichir » sous le report de clics. Ouvert a tout le monde.

    Persistant (timeout=None + custom_id fixe) : le bouton doit continuer de
    repondre apres un redemarrage du bot, sinon le message epingle deviendrait
    un decor mort.
    """

    def __init__(self, cog=None):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Rafraîchir", emoji="🔄",
                       style=discord.ButtonStyle.secondary,
                       custom_id="reportclick:refresh")
    async def b_refresh(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _rafraichir(interaction, self.cog)


async def _rafraichir(interaction: discord.Interaction, cog=None):
    """Le clic sur « Rafraichir » : sous le report (vue classique) comme sous
    le classement en image du salon ranking (message en composants V2)."""
    cog = cog or interaction.client.get_cog("ClickRecap")
    if cog is None:
        await interaction.response.send_message("⚠️ Module indispo.", ephemeral=True)
        return
    cid = getattr(interaction.channel, "id", None)
    cfg = _load_report_cfg()
    vises = [cle for cle, c in _reports_configures(cfg)
             if str(c.get("channel_id")) == str(cid)]
    if not vises:
        await interaction.response.send_message(
            "ℹ️ Aucun report configuré dans ce salon.", ephemeral=True)
        return
    reste = _REFRESH_ATTENTE_S - (time.time() - _REFRESH_DERNIER.get(cid, 0))
    if reste > 0:
        # On le DIT au lieu de faire semblant : un bouton qui ne repond
        # rien passe pour casse, et la personne reclique.
        await interaction.response.send_message(
            f"⏳ Déjà rafraîchi il y a moins d'une heure. Réessaie dans "
            f"{max(1, int(reste) // 60)} min — les chiffres viennent de GetMySocial, "
            f"qui a un quota.", ephemeral=True)
        return
    _REFRESH_DERNIER[cid] = time.time()
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        _soucis = []
        for cle in vises:
            _r = await cog._post_or_update_report(cle)
            if _r:
                _soucis.append(_r)
        # « Report mis a jour » alors que rien n'est parti, c'est le
        # message le plus trompeur qu'on puisse afficher.
        await interaction.followup.send(
            ("⚠️ Rien n'a pu être mis à jour :\n**"
             + "**\n**".join(_soucis[:3]) + "**")
            if _soucis else "🔄 Report mis à jour.", ephemeral=True)
    except Exception as e:
        # Le compteur est relache : l'essai n'a rien coute en quota, la
        # personne ne doit pas attendre une minute pour retenter.
        _REFRESH_DERNIER.pop(cid, None)
        await interaction.followup.send(
            f"⚠️ Mise à jour impossible : {str(e)[:120]}", ephemeral=True)


class MyClicksView(discord.ui.View):
    """Bouton persistant '📊 Mes clics' posé dans chaque salon va-.
    Au clic, le VA voit EN DIRECT ses clics (aujourd'hui / hier / semaine /
    quinzaine) pour le lien de CE salon. Réponse éphémère (privée)."""

    def __init__(self, cog=None):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Mes clics", emoji="📊",
                       style=discord.ButtonStyle.primary, custom_id="myclicks:show")
    async def b_clicks(self, interaction: discord.Interaction, button: discord.ui.Button):
        cog = self.cog or interaction.client.get_cog("ClickRecap")
        if cog is None:
            await interaction.response.send_message("⚠️ Module indispo.", ephemeral=True)
            return
        await cog._handle_myclicks(interaction)


class ClickRecap(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._owner_id = None
        self._last_run = None  # date ISO du dernier récap auto (anti-doublon)
        self._report_creneau = _creneau_lu()  # dernier creneau d'une heure publie (disque)
        if _auto_enabled():
            self.daily_recap.start()
        self.hourly_report.start()

    async def cog_load(self):
        # Vue persistante : le bouton 'Mes clics' marche même après un restart.
        try:
            self.bot.add_view(MyClicksView(self))
            self.bot.add_view(ReportRefreshView(self))
        except Exception as e:
            print(f"[clickrecap] add_view échoué : {e}")
        # Cache des groupes rempli dès le démarrage : sans ça la première
        # autocomplétion tombe sur un cache vide et n'affiche rien, ce qui se
        # lit comme « ce groupe n'existe pas » alors qu'il existe.
        _rafraichir_espaces()

    def cog_unload(self):
        if self.daily_recap.is_running():
            self.daily_recap.cancel()
        if self.hourly_report.is_running():
            self.hourly_report.cancel()

    async def _ac_groupe(self, interaction: discord.Interaction, current: str):
        """Propose les groupes GMS a la frappe.

        Discord plafonne a 25 propositions et coupe au-dela de 3 secondes :
        _espaces_gms travaille sur cache et rend une liste perimee plutot que
        rien. Une autocompletion vide passerait pour un bug alors que le
        groupe existe.
        """
        # TOUT est sous garde : une exception ici fait afficher « Échec des
        # options de chargement » a Discord, sans la moindre trace cote bot.
        # Mieux vaut une liste incomplete qu'un message d'echec.
        try:
            return await self._ac_groupe_reel(current)
        except Exception as e:
            print(f"[reportclick] autocompletion groupes : {type(e).__name__} {e}")
            return []

    async def _ac_groupe_reel(self, current: str):
        """Propose les WORKSPACES, pas les groupes.

        Le proprietaire suit ses clics par workspace (« marche francais »,
        « JESSY LE RETOUR »…), pas groupe par groupe : proposer les 54 groupes
        noyait le choix. Six lignes valent mieux que cinquante-quatre.
        """
        espaces = await _espaces_gms()
        cur = (current or "").strip().lower()
        if cur:
            debut = [e for e in espaces if e["name"].lower().startswith(cur)]
            dedans = [e for e in espaces
                      if cur in e["name"].lower() and e not in debut]
            espaces = debut + dedans
        choix = []
        for e in espaces[:25]:
            lib = f"{e['name']} ({e.get('link_count') or 0} lien(s))"
            choix.append(app_commands.Choice(name=lib[:100],
                                             value=str(e["id"])[:100]))
        return choix

    async def _is_owner(self, uid):
        if self._owner_id is None:
            app = await self.bot.application_info()
            self._owner_id = app.owner.id
        return uid == self._owner_id

    # ---------- Loop : poll 30 min, déclenche 1×/jour après minuit Paris ----------
    @tasks.loop(minutes=30)
    async def daily_recap(self):
        now = _paris_now()
        dstr = now.date().isoformat()
        if now.hour == 0 and self._last_run != dstr:
            self._last_run = dstr
            try:
                await self._run_all()
            except Exception as e:
                print(f"[clickrecap] erreur loop : {e}")

    @daily_recap.before_loop
    async def _before(self):
        await self.bot.wait_until_ready()

    # ---------- Report HORAIRE des clics d'un groupe (ex: Hybride) ----------
    @tasks.loop(minutes=5)
    async def hourly_report(self):
        """Met a jour (edite) le message de report de chaque serveur configure,
        toutes les heures (aligne sur h:00, survit aux redemarrages : le
        dernier creneau publie est garde sur disque).

        La boucle tourne toutes les 5 minutes mais ne fait rien tant que le
        creneau n'a pas change : c'est ce qui garde la cadence alignee sur
        l'horloge meme apres un redemarrage du bot.
        """
        now = _paris_now()
        creneau = _creneau_60(now)
        if self._report_creneau == creneau:
            return
        self._report_creneau = creneau
        _creneau_ecrit(creneau)
        # Un salon « ranking » ouvert entre deux cycles s'equipe tout seul.
        # On relit la config APRES : la pose vient d'y ajouter une entree.
        try:
            await self._poser_ranking_auto()
        except Exception as e:
            print(f"[reportclick] pose auto du classement : {e}", flush=True)
        cfg = _load_report_cfg()
        for cle, _c in _reports_configures(cfg):
            try:
                _r = await self._post_or_update_report(cle)
                if _r:
                    print(f"[reportclick] {cle} non publie : {_r}", flush=True)
            except Exception as e:
                print(f"[reportclick] update {cle} echoue : {e}", flush=True)
            await asyncio.sleep(1)
        # Va Twitter et Va Threads reprennent le report de leur espace TOUT DE
        # SUITE apres lui (recap_clics_rest, par le bot de chaque serveur) :
        # sans attendre la boucle du podium (dix minutes), leur « prochaine
        # mise a jour » dit la meme heure que le report d'origine. Sur la
        # seule machine qui poste (VA_MACHINE_PROD), comme les demons du site.
        try:
            import os as _os_rc
            if _os_rc.environ.get("VA_MACHINE_PROD") == "1":
                import recap_clics_rest as _rcr
                await asyncio.to_thread(_rcr.publier_tous)
        except Exception as e:                   # noqa: BLE001
            print(f"[recap-clics] apres le report : {type(e).__name__}: {e}", flush=True)

    async def _poser_ranking_auto(self) -> bool:
        """Installe le classement dans un salon « ranking », sans commande.

        Le proprietaire a ouvert le salon et demande que ca s'y mette tout
        seul. ON NE DEVINE RIEN POUR AUTANT : on reprend le groupe
        GetMySocial du report de clics DEJA configure sur ce serveur. S'il n'y
        a pas de report, on ne fait rien -- poster dans un salon que personne
        n'a designe serait une invention, et ce message-la est epingle.

        UNE SEULE FOIS PAR SALON, meme si le report est ensuite coupe : la
        liste des salons deja poses est gardee dans la config. Sans elle, un
        /reportclick_off sur ce salon serait defait au cycle suivant.

        Rend True si quelque chose a ete pose (l'appelant doit relire la
        config avant de publier).
        """
        cfg = _load_report_cfg()
        deja = {str(x) for x in (cfg.get(_CLE_AUTO_RANKING) or [])}
        avant = set(deja)
        pose = False
        # QUEL ESPACE ? « Le ranking, c'est celui de JESSY LE RETOUR. »
        #
        # Plusieurs reports peuvent coexister sur un serveur (un FR, un US) :
        # prendre le premier venu poserait dans #ranking le classement d'une
        # AUTRE creatrice, sous le meme titre, et personne ne le verrait. On
        # cherche donc d'abord le report de cet espace-la ; a defaut, on
        # accepte le report unique du serveur ; sinon on ne fait rien et on le
        # dit, plutot que de tirer au sort.
        try:
            import clics_personnes as _cp_r
            _vise = _cp_r.ESPACE_RANKING
        except Exception:
            _vise = ""
        _modeles = [(cle, c) for cle, c in _reports_configures(cfg)
                    if str(c.get("contenu") or "").strip().lower() != "classement"]
        _bons = [(cle, c) for cle, c in _modeles
                 if _vise and str(c.get("team_id") or "") == _vise]
        if _bons:
            _modeles = _bons
        elif len(_modeles) > 1:
            print("[reportclick] pose auto annulee : %d reports sur ce serveur "
                  "et aucun sur l'espace du classement" % len(_modeles),
                  flush=True)
            _modeles = []
        for cle, c in _modeles:
            gid = str(cle).split(":")[0]
            if not gid.isdigit():
                continue
            g = self.bot.get_guild(int(gid))
            if g is None:
                continue
            for ch in getattr(g, "text_channels", []) or []:
                nom = str(getattr(ch, "name", "")).lower()
                if not any(m in nom for m in _SALONS_RANKING):
                    continue
                if str(ch.id) in deja:
                    continue
                deja.add(str(ch.id))
                k = _cle_report(gid, ch.id)
                if k in cfg:
                    continue              # deja configure a la main
                # Le MEME groupe, le MEME marche : seul le contenu change.
                # message_id est retire, sinon on editerait le message d'un
                # autre salon.
                neuf = dict(c)
                neuf.pop("message_id", None)
                # Ni son image : elle vit dans le salon du report d'origine.
                neuf.pop("image_message_id", None)
                neuf["channel_id"] = ch.id
                neuf["contenu"] = "classement"
                cfg[k] = neuf
                pose = True
                print("[reportclick] classement pose automatiquement dans "
                      "#%s (%s)" % (nom, k), flush=True)
        if pose or deja != avant:
            cfg[_CLE_AUTO_RANKING] = sorted(deja)
            _save_report_cfg(cfg)
        return pose

    @hourly_report.before_loop
    async def _before_report(self):
        await self.bot.wait_until_ready()

    async def _build_group_report(self, c: dict, permettre_vide: bool = True,
                                  sortie: dict | None = None):
        """Construit l'embed du report d'un groupe : aujourd'hui / hier / semaine
        / période 1–15 / période 16–fin. None si le module GMS est indispo."""
        import gms
        team_id = c.get("team_id")
        group_id = c.get("group_id")
        identity = c.get("identity")  # si défini -> énumération par suffixe (clé API)
        name = c.get("group_name") or "Groupe"
        _cle_m, libelle, drapeau, pays_marche = _marche_de(c)
        tout_le_ws = bool(c.get("tout"))
        metas = await asyncio.to_thread(_tag_call, gms.report_links_meta,
                                        team_id, identity, group_id, tout_le_ws)
        # None = board GMS injoignable (cookie expiré, HTTP KO…). On NE réécrit
        # PAS le report avec un faux « 0 clic » : on skip et on garde le dernier
        # message valide (l'appelant voit None -> ne touche pas au message).
        if metas is None:
            return None
        # LES PAGES DE BASE DES LIENS D'IDENTITE US (« TEMPLATE <identite> »,
        # faites a la main dans JESSY LE RETOUR) ne sont personne : le
        # classement les ecartait deja (clics_personnes.grouper), mais chacune
        # coutait encore trois appels GetMySocial par heure, une ligne « zero
        # clic » au tableau, et une place sous le plafond _MAX_PER_LIEN au-dela
        # duquel le detail par lien disparait. Ecartees ici, pour cet espace
        # seulement (les autres gardent leur report tel quel), et dites au
        # journal comme dans les donnees de la page (« gabarits_ecartes »).
        # La regle ETROITE (le nom commence par « TEMPLATE »), celle du podium :
        # un lien « (Teamplayer) 1 » reste au tableau, comme avant.
        #
        # LES PAGES D'IDENTITE, elles, vont dans la ligne de leur lien global
        # (`_pages_de`) : relevees AVEC lui, en un appel par periode
        # (analytics_for_links), sans ligne a elles. Une ligne chacune coutait
        # trois appels par passage (la reserve de la paie : « report ») et,
        # des la quinzieme, faisait passer l'espace au-dela de _MAX_PER_LIEN :
        # detail par lien et classements disparaissaient.
        _gabarits_ecartes = []
        _pages_de = {}                    # id du global -> [metas de ses pages]
        try:
            import clics_personnes as _cp_g
            if str(team_id or "") == _cp_g.ESPACE_RANKING:
                _ratt_g = _cp_g.rattachements_identite()
                _garde = []
                for m in metas:
                    _nm = m.get("display_name") or m.get("shortcode") or ""
                    if _cp_g.commence_par_gabarit(_nm) and str(m.get("id") or "") not in _ratt_g:
                        _gabarits_ecartes.append(_nm)
                    else:
                        _garde.append(m)
                metas = _garde
                if _gabarits_ecartes:
                    print("[reportclick] %s : %d gabarit(s) hors report : %s"
                          % (name, len(_gabarits_ecartes), ", ".join(_gabarits_ecartes[:6])),
                          flush=True)
                _ids_g = {str(m.get("id")) for m in metas if m.get("id")}
                for m in metas:
                    _lid_g = str(m.get("id") or "")
                    _glob_g = _ratt_g.get(_lid_g, "")
                    # une page dont le global n'est pas dans cette liste garde
                    # sa ligne : ses clics ne se perdent pas
                    if _lid_g and _glob_g and _glob_g != _lid_g and _glob_g in _ids_g \
                            and _glob_g not in _ratt_g:
                        _pages_de.setdefault(_glob_g, []).append(m)
        except Exception as _e_g:
            print("[reportclick] gabarits non ecartes : %s: %s"
                  % (type(_e_g).__name__, _e_g), flush=True)
            _pages_de = {}
        _ids_pages = {str(pm.get("id")) for _pl in _pages_de.values() for pm in _pl}
        ids = [m["id"] for m in metas if m.get("id")]
        # le plafond du detail porte sur les LIGNES : une page d'identite n'en
        # a pas, elle vit dans celle de son global
        _n_lignes = len([i for i in ids if str(i) not in _ids_pages])
        today = _paris_now().date()
        yest = today - datetime.timedelta(days=1)
        week_start = today - datetime.timedelta(days=today.weekday())  # lundi
        last = calendar.monthrange(today.year, today.month)[1]
        p1s, p1e = today.replace(day=1), today.replace(day=15)
        p2s, p2e = today.replace(day=16), today.replace(day=last)
        ranges = [
            (today, today),        # aujourd'hui
            (yest, yest),          # hier
            (week_start, today),   # cette semaine
            (p1s, p1e),            # période 1–15
            (p2s, p2e),            # période 16–fin
        ]
        vals = await asyncio.gather(*[
            asyncio.to_thread(_tag_call, gms.clicks_for_ids, ids, s.isoformat(), e.isoformat())
            for (s, e) in ranges
        ])
        c_today, c_yest, c_week, c_p1, c_p2 = vals
        all_none = all(v is None for v in vals)
        # Tout a echoue ET un message existe deja : on rend None pour que
        # l'appelant garde l'ancien. Ecraser des chiffres justes par « No data »
        # est pire que de laisser un report d'une heure : le lecteur croit que
        # personne n'a clique, alors qu'on n'a simplement pas su lire.
        # A la premiere pose, en revanche, on affiche l'echec — sinon rien
        # n'apparaitrait et le report passerait pour non configure.
        if all_none and not permettre_vide:
            return None

        # ---- Detail par lien, calcule AVANT l'embed --------------------------
        # Il faut les clics du marche par lien pour pouvoir en faire le cumul
        # affiche dans le resume : clicks_for_ids ne rend aucun detail pays.
        _MAX_PER_LIEN = 60
        cyc_s, cyc_e = _pay_period(today)
        rows, cumul, detail_ok = [], [None, None, None, None], False
        _appels, _echoues = 0, 0         # le DETAIL par lien
        _lot_appels, _lot_echoues = 0, 0  # le total hebdomadaire, en lot
        _partiels, _tronque_lot = 0, 0
        _hors_periode = 0                 # cases « avant son arrivee »
        _dep_par_lab = {}                 # nom affiche -> date d'arrivee
        # Le nom affiche ne porte pas la destination : on la garde a part pour
        # en tirer le code de suivi MyPuls (…/c85) plus bas.
        _dest_par_nom = {}
        # CE QUI VOYAGE AVEC UNE LIGNE, PAS AVEC UN NOM : {id(periodes):
        # (lien GetMySocial, quinzaine precedente)}. GetMySocial ne garantit
        # pas l'unicite des libelles : indexes par nom, deux liens « (BO7) 1 »
        # s'echangeaient leur quinzaine precedente des que le tri par clics
        # les inversait, et recevaient tous deux les abonnes et le revenu du
        # dernier (relecture du 29/09). La cle est la liste des periodes de
        # la ligne, vivante tant que `rows` l'est.
        _par_ligne = {}
        if ids and not all_none and _n_lignes <= _MAX_PER_LIEN:
            # analytics_for_link plutot que clicks_for_link : MEME appel reseau,
            # mais il rend aussi le detail par pays. Les clics du marche sortent
            # donc gratuitement — les demander a part aurait double la facture.
            # « Cette semaine » ne sert QU'AU total du resume, jamais au
            # detail par lien : la demander lien par lien coutait trente
            # appels pour une colonne que personne n'affiche. Les totaux du
            # resume sont demandes en LOT, plus bas.
            _plages = [
                (today, today),          # today
                (yest, yest),            # yesterday
                (cyc_s, cyc_e),          # current pay period
            ]
            _avec_id = [m for m in metas if m.get("id") and str(m["id"]) not in _ids_pages]

            def _lot_de(lid):
                """Le global et ses pages d'identite : ce qui se releve ensemble."""
                return [lid] + [pm["id"] for pm in _pages_de.get(str(lid), [])]

            def _cle_lot(lid):
                # la quinzaine precedente gardee sur disque suit le LOT : une
                # page de plus, et le releve garde ne vaut plus
                _l = _lot_de(lid)
                return "+".join([str(_l[0])] + sorted(str(x) for x in _l[1:]))

            # DEPUIS QUAND CE LIEN EST-IL A LUI.
            #
            # Les liens de suivi survivent aux personnes : quand un VA part,
            # le suivant herite du lien ET de tout son historique. Il lisait
            # donc comme siens des clics et des abonnes gagnes par un autre.
            # La date d'arrivee coupe chaque periode ; une periode entierement
            # anterieure ne vaut pas zero, elle ne le concerne pas.
            try:
                import clics_arrivees as _arr
                _depuis = _arr.toutes()
                # Le panneau de reglage a besoin de la liste des liens. La
                # redemander a GetMySocial couterait du quota pour afficher un
                # formulaire : le report passe deja devant, il la depose ici.
                _arr.enregistrer_liens(
                    [{"id": m["id"],
                      "nom": m.get("display_name") or m.get("shortcode") or ""}
                     for m in _avec_id], str(team_id or ""))
            except Exception as _e_arr:
                print("[clickrecap] dates d'arrivee illisibles : %s: %s"
                      % (type(_e_arr).__name__, _e_arr), flush=True)
                _arr, _depuis = None, {}

            def _plages_de(lid):
                if not _arr:
                    return [(str(s), str(e)) for (s, e) in _plages]
                d = _depuis.get(str(lid) or "", "")
                return [_arr.couper(pl, d) for pl in _plages]

            # Concurrence BORNEE. Sans elle, 20 liens x 4 periodes partaient en
            # 80 appels simultanes : GetMySocial en laissait tomber la moitie,
            # et le tableau se remplissait de « — » alors que les memes appels,
            # passes en file, reussissent tous (mesure : 12/12 en 3,7 s).
            # Meme borne que _fetch_daily_stats, qui a deja tranche la question.
            _sem = asyncio.Semaphore(6)

            async def _un(lid, plage):
                if plage is None:
                    # Rien a demander : la periode precede son arrivee. On
                    # economise l'appel ET on garde l'information, qui n'est
                    # pas la meme qu'un echec.
                    return "NA"
                async with _sem:
                    if _pages_de.get(str(lid)):
                        return await asyncio.to_thread(_lot_reparti, gms, _lot_de(lid),
                                                       plage[0], plage[1])
                    return await asyncio.to_thread(_analytics_reparti, gms, lid,
                                                   plage[0], plage[1])

            # Le nom AFFICHE porte la date : c'est par lui que les abonnes
            # retrouvent leur lien, ils n'ont pas l'identifiant.
            _dep_par_lab = {
                str(m.get("display_name") or m.get("shortcode") or "?"):
                    _depuis.get(str(m.get("id")), "")
                for m in _avec_id}

            _plages_lien = [_plages_de(m["id"]) for m in _avec_id]

            # LA QUINZAINE PRECEDENTE, PAR LIEN (voir _PREC_FILE) : gardee
            # sur disque, lue une seule fois. Coupee a la date d'arrivee
            # comme les autres periodes. Un echec ne bloque rien : « — »
            # dans l'image, la raison au journal, et on relira.
            _pq_deb, _pq_fin = _quinzaine_precedente(today)
            _garde_prec = _prec_charger()
            _plages_prec = [
                (_arr.couper((_pq_deb, _pq_fin), _depuis.get(str(m["id"]) or "", ""))
                 if _arr else (_pq_deb.isoformat(), _pq_fin.isoformat()))
                for m in _avec_id]
            _prec_bilan = {"garde": 0, "lu": 0, "echec": 0, "na": 0}
            _prec_raisons = []

            async def _prec_un(lid, plage):
                if plage is None:
                    _prec_bilan["na"] += 1
                    return "NA"
                _g = _garde_prec.get(_cle_prec(_cle_lot(lid), plage))
                if isinstance(_g, dict) and isinstance(_g.get("total"), int):
                    _prec_bilan["garde"] += 1
                    return _g["total"], dict(_g.get("pays") or {})
                try:
                    _r = await _un(lid, plage)
                except Exception as _e_p:        # noqa: BLE001
                    _r = (None, None)
                    _prec_raisons.append("%s: %s" % (type(_e_p).__name__, str(_e_p)[:80]))
                if isinstance(_r, tuple) and isinstance(_r[0], int):
                    _garde_prec[_cle_prec(_cle_lot(lid), plage)] = {
                        "total": _r[0], "pays": dict(_r[1] or {}),
                        "lu": _paris_now().strftime("%Y-%m-%d %H:%M")}
                    _prec_bilan["lu"] += 1
                else:
                    _prec_bilan["echec"] += 1
                return _r

            per, _prec_releves = await asyncio.gather(
                asyncio.gather(*[
                    asyncio.gather(*[_un(m["id"], pl) for pl in pls])
                    for m, pls in zip(_avec_id, _plages_lien)]),
                asyncio.gather(*[_prec_un(m["id"], pl)
                                 for m, pl in zip(_avec_id, _plages_prec)]))
            if _prec_bilan["lu"]:
                _prec_garder(_garde_prec, _pq_deb.isoformat())
            if _prec_bilan["echec"]:
                _quota_p = ""
                try:
                    _qp = gms.etat_quota()
                    if _qp.get("pause_s"):
                        _quota_p = " ; quota GetMySocial epuise, reprise vers %s" % _qp.get("reprise")
                except Exception:
                    pass
                _prec_raisons.insert(0, "GetMySocial n'a pas rendu le releve%s" % _quota_p)
            print("[reportclick] quinzaine precedente %s..%s par lien : %d gardee(s), "
                  "%d lue(s), %d en echec, %d avant arrivee%s"
                  % (_pq_deb, _pq_fin, _prec_bilan["garde"], _prec_bilan["lu"],
                     _prec_bilan["echec"], _prec_bilan["na"],
                     (" — " + " | ".join(dict.fromkeys(_prec_raisons))[:300])
                     if _prec_bilan["echec"] else ""), flush=True)

            def _duo_de(couple):
                """(clics du marche, total).

                Trois sorties, et elles ne se confondent pas :
                  (nombre, nombre)  ce qui a ete lu
                  (None, None)      l'appel a echoue : on ne sait pas
                  ("NA", "NA")      avant son arrivee : ce n'est pas a lui
                Ecrire 0 pour l'un des deux derniers se lirait « personne n'a
                clique », ce qui est faux dans les deux cas.
                """
                if couple == "NA":
                    return "NA", "NA"
                total, pays = couple if isinstance(couple, tuple) else (None, None)
                if total is None:
                    return None, None
                if not pays_marche:
                    return None, total
                return sum(v for k, v in (pays or {}).items() if k in pays_marche), total

            # COMBIEN SONT TOMBES. Sans ce comptage, un pool de cles hors
            # service rendait 120 echecs sur 120, le tableau se remplissait de
            # « — », et rien ne distinguait ca d'un jour sans clic.
            # Les cases « avant arrivee » ne sont PAS des appels : les compter
            # comme tels ferait baisser le taux d'echec a chaque nouveau VA.
            _appels = sum(1 for q in per for c in q if c != "NA")
            _echoues = sum(1 for q in per for c in q
                           if c != "NA" and not (isinstance(c, tuple)
                                                 and c[0] is not None))
            _hors_periode = sum(1 for q in per for c in q if c == "NA")

            for m, trio, _pr in zip(_avec_id, per, _prec_releves):
                label = m.get("display_name") or m.get("shortcode") or "?"
                _periodes = [_duo_de(c) for c in trio]
                rows.append((label, _periodes))
                _dest_par_nom[str(label)] = m.get("destination") or ""
                # A part de `rows` : le tri, les ecartes et le tableau texte
                # ne regardent que les trois periodes du jour.
                _par_ligne[id(_periodes)] = (m, _duo_de(_pr))

            def _rang(v):
                """Pour le tri : « — » et « · » ne sont pas des nombres."""
                return v if isinstance(v, (int, float)) else 0

            rows.sort(key=lambda r: (-_rang(r[1][0][1]), -_rang(r[1][2][1]),
                                     str(r[0])))

            # LES TOTAUX DU RESUME VIENNENT DU LOT, PAS DE LA SOMME DES LIENS.
            #
            # Ils decrivent l'ESPACE, pas une personne : les couper aux dates
            # d'arrivee les rendrait faux. Et les tirer de la somme des relevés
            # par lien les rendait dependants de trente appels dont un seul
            # manquant suffisait a fausser le total.
            #
            # Quatre periodes, un appel par paquet de quinze liens :
            # GetMySocial refuse les paquets trop gros (400 « link_id must
            # contain at least one value » a trente).
            cumul = [None, None, None, None]
            _partiels = 0
            if pays_marche:
                # les totaux decrivent l'ESPACE : les pages d'identite en sont
                _ids_lot = [i for m in _avec_id for i in _lot_de(m["id"])]
                _paquets = [_ids_lot[i:i + 15]
                            for i in range(0, len(_ids_lot), 15)]
                _plages_resume = [(today, today), (yest, yest),
                                  (week_start, today), (cyc_s, cyc_e)]

                async def _total_marche(_s, _e):
                    res = await asyncio.gather(*[
                        asyncio.to_thread(_lot_reparti, gms, _pq,
                                          _s.isoformat(), _e.isoformat())
                        for _pq in _paquets])
                    return res

                for _i, (_s, _e) in enumerate(_plages_resume):
                    _res = await _total_marche(_s, _e)
                    _lot_appels += len(_paquets)
                    _lot_echoues += sum(1 for x in _res
                                        if not (isinstance(x, tuple)
                                                and x[0] is not None))
                    if not (_res and all(isinstance(x, tuple) and x[0] is not None
                                         for x in _res)):
                        _partiels += 1
                        continue
                    # LE TOP PAYS EST PLAFONNE (~10 entrees). Sur un paquet de
                    # quinze liens, un pays du marche peut tomber hors du top
                    # et compter pour zero — un chiffre ampute, presente comme
                    # lu. On le DETECTE : GetMySocial rend aussi le total, donc
                    # la part couverte par le top se mesure. En dessous de
                    # 95 %, la traine est trop grosse pour affirmer quoi que
                    # ce soit.
                    _somme, _sur = 0, True
                    for _t, _pays in _res:
                        _couvert = sum((_pays or {}).values())
                        if _t and _couvert < 0.95 * _t:
                            _sur = False
                            break
                        _somme += sum(v for k, v in (_pays or {}).items()
                                      if k in pays_marche)
                    if _sur:
                        cumul[_i] = _somme
                    else:
                        _tronque_lot += 1
                        _partiels += 1
            detail_ok = True

        # ---- L'embed ---------------------------------------------------------
        if all_none:
            color = discord.Color.orange()
        elif (c_today or 0) > 0 or (c_week or 0) > 0:
            color = discord.Color.green()
        else:
            color = discord.Color.dark_grey()

        _rank_only = str(c.get("contenu") or "tout").strip().lower() == "classement"
        emb = discord.Embed(
            title=(f"{drapeau} Ranking — {name}" if _rank_only
                   else f"{drapeau} Clicks — {name}"),
            description=(
                f"**{len(ids)}** link(s) tracked."
                + (f"  ·  {libelle} = {MARCHE_DETAIL[_cle_m]}"
                   if _cle_m in MARCHE_DETAIL else "")),
            color=color,
        )

        def _n(v):
            return "—" if v is None else f"{v:,}".replace(",", " ")

        # Resume : une seule zone, alignee. Cinq champs separes rendaient la
        # lecture impossible sur telephone (une colonne par periode).
        # Le detail par lien ne mesure que la quinzaine EN COURS : on l'attribue
        # a la bonne moitie du mois. L'autre n'affiche que le total — dire un
        # chiffre US qu'on n'a pas mesure serait pire que de ne rien dire.
        _premiere_moitie = cyc_s.day == 1
        lignes_resume = []
        # LES MEMES CHIFFRES, EN BRUT. La page web ne peut pas relire un
        # tableau a chasse fixe sans le reanalyser ; on lui donne les valeurs
        # telles qu'elles sortent du calcul, et personne ne recalcule rien.
        _donnees = {"marche": libelle if pays_marche else "",
                    "drapeau": drapeau if pays_marche else "🌍",
                    # L'espace GetMySocial, pour que la page publique puisse
                    # aller chercher ses propres statistiques d'audience.
                    # Discord n'en fait rien.
                    "team_id": c.get("team_id") or "",
                    "group_id": c.get("group_id") or "",
                    "resume": [], "abonnes": [], "par_lien": []}
        if _gabarits_ecartes:
            _donnees["gabarits_ecartes"] = list(_gabarits_ecartes)
        if _echoues or _partiels:
            # La page en fera une banniere : « — » partout doit s'expliquer.
            try:
                _cles_hs = gms.sante_cles()
            except Exception:
                _cles_hs = []
            _donnees["clics_hs"] = {
                "echecs": _echoues, "appels": _appels,
                "partiels": _partiels,
                "cles": [k for k in _cles_hs if k.get("ecartee") or k.get("echecs")],
            }
        for etiquette, marche_v, total_v in (
                ("Today", cumul[0], c_today),
                ("Yesterday", cumul[1], c_yest),
                ("This week", cumul[2], c_week),
                (f"{_en(p1s)} 1–15",
                 cumul[3] if _premiere_moitie else None, c_p1),
                (f"{_en(p2s)} 16–{p2e.day}",
                 None if _premiere_moitie else cumul[3], c_p2)):
            _donnees["resume"].append(
                {"quand": etiquette,
                 "marche": marche_v if (pays_marche and marche_v is not None) else None,
                 "total": total_v})
            if pays_marche and marche_v is not None:
                lignes_resume.append(
                    f"`{etiquette:<12}` {drapeau} **{_n(marche_v)}**"
                    f"   🌍 **{_n(total_v)}**")
            else:
                lignes_resume.append(f"`{etiquette:<12}` 🌍 **{_n(total_v)}**")
        emb.add_field(name="​", value="\n".join(lignes_resume), inline=False)

        if _lot_echoues or _tronque_lot:
            # A NE PAS CONFONDRE avec l'echec du detail : ici le tableau par
            # lien est INTACT, seul le total hebdomadaire du marche manque.
            # La premiere version versait ces echecs dans `_echoues` et
            # accusait des colonnes qui allaient parfaitement bien.
            emb.add_field(
                name="⚠️ Weekly market total unavailable",
                value=("The per-link table below is complete. Only the "
                       "**This week** market figure could not be established "
                       "(%s). It shows as `—`."
                       % ("%d/%d batch call(s) failed" % (_lot_echoues, _lot_appels)
                          if _lot_echoues else
                          "country breakdown truncated beyond reliable reading")),
                inline=False)

        if _echoues or _partiels:
            _det = ""
            try:
                _k = [k for k in gms.sante_cles() if k.get("ecartee")]
                if _k:
                    _det = ("\nDedicated key **%s** sidelined after %d failures — "
                            "last: `%s`"
                            % (_k[0]["cle"], _k[0]["echecs"],
                               str(_k[0].get("dernier") or "?")[:80]))
            except Exception:
                pass
            emb.add_field(
                name="⚠️ Per-link clicks unavailable",
                value=("%d/%d analytics calls failed — the click columns show "
                       "`—`, which means **not read**, not zero.%s%s"
                       % (_echoues, _appels,
                          ("\n%d period total(s) left blank: a partial read is "
                           "not a total." % _partiels) if _partiels else "",
                          _det)),
                inline=False)

        if all_none:
            # « ne repond pas » envoyait chercher un probleme reseau. Neuf
            # fois sur dix c'est le budget du jour qui est epuise, et l'API
            # dit elle-meme a quelle heure il revient.
            _quota = ""
            try:
                _q = gms.etat_quota()
                if _q.get("pause_s"):
                    _quota = (" Daily quota exhausted — back around **%s**. "
                              "Nothing to retry until then." % _q["reprise"])
            except Exception:
                pass
            emb.add_field(name="⚠️ No data",
                          value=("GetMySocial is not responding right now.%s"
                                 % _quota),
                          inline=False)
        elif not ids:
            # board OK mais 0 lien : groupe reellement vide OU config perimee.
            # On le signale, sinon « 0 clic » serait trompeur.
            emb.color = discord.Color.orange()
            emb.add_field(
                name="⚠️ No links here",
                value="Empty workspace, or stale config. "
                      "Run `/setreportclick` again if that's unexpected.",
                inline=False)

        if detail_ok and rows:
            # DEUX tableaux, pas un : « 10/17 » dans une seule colonne laissait
            # se demander lequel des deux chiffres etait le US. Chaque tableau
            # porte son drapeau dans son titre, il n'y a plus a deviner.
            #
            # Bloc de code : c'est la seule mise en forme que Discord aligne.
            # Les drapeaux, eux, ne s'alignent pas en chasse fixe — d'ou leur
            # place dans le titre plutot que dans le tableau.
            # UN seul tableau, deux colonnes par periode : le marche et le
            # total, cote a cote sur la meme ligne. Deux tableaux separes
            # obligeaient a chercher la meme personne deux fois pour comparer.
            # DEUX COLONNES PAR PERIODE, OU UNE SEULE.
            #
            # Le marche et le total ne meritent d'etre separes que s'ils
            # DIFFERENT quelque part. Sur un espace ou tout le trafic vient
            # deja du marche, on recopiait deux fois le meme chiffre — et
            # cette largeur-la, sur un telephone, fait deborder le bloc :
            # « les mecs sur telephone, ca leur montre pas le bon truc ».
            #
            # 54 signes de large avant, 31 quand les deux colonnes disent la
            # meme chose. Un bloc de code Discord tient environ 34 signes sur
            # un telephone en portrait.
            _duo = bool(pays_marche) and any(
                _p[_i][0] != _p[_i][1]
                for _lab_d, _p in rows for _i in (0, 1, 2))
            _larg_nom = 14 if _duo else 16
            _m = libelle if pays_marche else ""
            entete = (
                (f"{'':<{_larg_nom}}"
                 + "".join(f"{_t:^9}" for _t in ("TODAY", "YESTER", "PERIOD"))
                 + "\n" + f"{'LINK':<{_larg_nom}}"
                 + f"{_m:>4}{'GLOB':>5}" * 3)
                if _duo else
                (f"{'LINK':<{_larg_nom}}"
                 + "".join(f"{_t:>5}" for _t in ("AUJ", "HIER", "PER"))))

            def _c(v):
                # TROIS ETATS, TROIS SIGNES.
                #   un nombre  ce qui a ete lu
                #   « — »      pas su lire : JAMAIS ecrire 0 a la place
                #   « · »      avant son arrivee : ce n'est pas a lui
                # Le dernier ressortait en chiffre : le nouveau VA heritait
                # des clics de celui qu'il remplace.
                if v == "NA":
                    return "·"
                return "—" if v is None else str(v)

            def _duo_col(paire):
                """La periode : « marche total » quand les deux different,
                sinon le seul total — la colonne en double ne servait qu'a
                repeter le meme chiffre, et a faire deborder les telephones."""
                u, t = paire
                if not _duo:
                    return f"{_c(t):>5}"
                return f"{_c(u):>4}{_c(t):>5}"

            # LE REGROUPEMENT PAR PERSONNE A ETE RETIRE, avec ses sous-totaux
            # et son classement par chiffres. Une ligne par lien, par ordre
            # alphabetique : c'est ce que le proprietaire lit tous les jours,
            # et un tableau qui se reordonne a chaque heure ne se parcourt pas
            # du regard. Les sous-totaux, eux, additionnaient des lignes qu'il
            # veut voir separement -- « c'est deux trucs differents ».

            # (« classer sur le marche ou sur le total » n'a plus lieu
            #  d'etre : on classe par NOM.)

            def _tableau():
                # AUCUN REGROUPEMENT. Une ligne par lien, dans l'ordre
                # alphabetique, un point c'est tout.
                #
                # On empilait les telephones d'une meme personne sous un
                # sous-total, et on classait par nombre de clics. Deux defauts
                # pour le prix d'un : le sous-total additionnait des lignes que
                # le proprietaire veut voir separement (« c'est deux trucs
                # differents »), et un classement par chiffres change d'ordre a
                # chaque heure -- on cherche quelqu'un et il a bouge de six
                # lignes.
                #
                # La parenthese de tete est ignoree au tri : « (ANDRY) 1 » se
                # range a A. Le numero de telephone suit le nom, donc
                # « (BO7) 1 » precede « (BO7) 2 » sans rien de special.
                # `depuis` voyage avec la ligne : la page l'affiche a cote du
                # nom, sinon un « · » ne s'explique pas.
                _dep_par_nom = {}
                try:
                    for _m in _avec_id:
                        _dep_par_nom[_nom_propre(
                            _m.get("display_name") or _m.get("shortcode") or "?"
                        )] = _depuis.get(str(_m.get("id")), "")
                except Exception:
                    _dep_par_nom = {}
                # La 4e periode, la quinzaine precedente, vient a part : les
                # trois premieres restent celles que tout le reste lit.
                def _prec_de(p):
                    return (_par_ligne.get(id(p)) or (None, (None, None)))[1]

                def _dep_de(lab, p):
                    _m_l = (_par_ligne.get(id(p)) or (None,))[0]
                    if _m_l is not None:
                        return _depuis.get(str(_m_l.get("id")), "")
                    return _dep_par_nom.get(_nom_propre(lab), "")

                # L'identifiant GetMySocial voyage avec la ligne : c'est par
                # lui qu'une page d'identite US rejoint la personne de son lien
                # global dans le classement (clics_personnes.grouper). Par le
                # nom, la page de « tsiry 1 » faisait une personne a part.
                def _id_de(p):
                    _m_i = (_par_ligne.get(id(p)) or (None,))[0]
                    return str((_m_i or {}).get("id") or "")

                _donnees["par_lien"] = [
                    {"lien": _nom_propre(lab),
                     "depuis": _dep_de(lab, p),
                     "id": _id_de(p),
                     "periodes": [{"marche": p[i][0], "total": p[i][1]}
                                  for i in (0, 1, 2)]
                     + [dict(zip(("marche", "total"), _prec_de(p)))]}
                    for lab, p in sorted(rows, key=lambda x: _cle_tri(x[0]))]
                # les pages d'identite comptees dans la ligne de leur global :
                # nommees avec elle, pour que le chiffre s'explique
                for _r_pl in _donnees["par_lien"]:
                    _pg_pl = _pages_de.get(_r_pl.get("id") or "")
                    if _pg_pl:
                        _r_pl["pages"] = [_nom_propre(pm.get("display_name") or pm.get("shortcode") or "?")
                                          for pm in _pg_pl]
                if _ids_pages:
                    _donnees["pages_identite"] = len(_ids_pages)
                # CE QUI NE DIT RIEN SORT DU TABLEAU, MAIS EST NOMME.
                #
                # Sur la capture du proprietaire, quarante lignes sur
                # cinquante n'etaient que des « — » et des « 0 » : on lisait
                # le vide, et les trois liens qui travaillent se perdaient
                # dedans. On les sort donc du tableau — et on les NOMME juste
                # en dessous, parce qu'un lien qu'on retire en silence est un
                # lien que personne ne va plus jamais regarder.
                #
                # Deux sorts differents, et ils ne veulent pas dire la meme
                # chose : « zero clic » est un fait, « pas su lire » est une
                # panne. Les melanger ferait passer une panne pour un resultat.
                def _sort(p):
                    tot = [p[i][1] for i in (0, 1, 2)]
                    if all(v is None for v in tot):
                        return "muet"
                    if any(isinstance(v, int) and v > 0 for v in tot):
                        return ""
                    return "zero"

                _triees = sorted(rows, key=lambda x: _cle_tri(x[0]))
                _actifs = [(l, p) for l, p in _triees if not _sort(p)]
                _zeros = [_nom_propre(l) for l, p in _triees if _sort(p) == "zero"]
                _muets = [_nom_propre(l) for l, p in _triees if _sort(p) == "muet"]
                # Tout est vide : on montre quand meme le tableau, sinon le
                # message ne porterait plus que deux phrases de resume.
                if not _actifs:
                    _actifs, _zeros, _muets = [(l, p) for l, p in _triees], [], []
                _donnees["ecartes"] = {"zero": _zeros, "muet": _muets}
                lignes_plates = [
                    f"{_nom_propre(lab)[:_larg_nom - 1]:<{_larg_nom}}"
                    + "".join(_duo_col(p[i]) for i in (0, 1, 2))
                    for lab, p in _actifs
                ]

                # Un champ Discord plafonne a 1024 signes ; on garde de la
                # marge pour l'en-tete, repete dans CHAQUE bloc — sans lui, le
                # second n'a plus de titres de colonnes et ses chiffres ne
                # veulent plus rien dire.
                blocs, courant, taille = [], [], 0
                for ligne in lignes_plates:
                    if courant and taille + len(ligne) + 1 > 820:
                        blocs.append("\n".join(courant))
                        courant, taille = [], 0
                    courant.append(ligne)
                    taille += len(ligne) + 1
                if courant:
                    blocs.append("\n".join(courant))
                return blocs

            # ---- Abonnes MyPuls, par personne ------------------------------
            # Les clics disent qui envoie du trafic ; les abonnes disent qui le
            # convertit. Un VA a 500 clics et 0 abonne ne se voyait nulle part.
            # ---- Abonnes MyPuls, par lien ---------------------------------
            #
            # DEUX INFORMATIONS, PAS PLUS : ce qui est arrive aujourd'hui, et
            # les deux dernieres quinzaines. Le cumul depuis toujours ne dit
            # rien de ce qui vient de se passer -- un lien a 4 000 abonnes
            # depuis un an ressemble a un lien qui marche, meme s'il n'a rien
            # rapporte depuis trois semaines.
            #
            # `subscribers_period` est le differentiel GAGNE sur la fenetre
            # demandee, d'ou trois appels : le jour, la quinzaine en cours,
            # celle d'avant. C'est trois requetes sur les soixante du quota,
            # et le trousseau en couvre largement le cout.
            _q_deb, _q_fin = _pay_period(today)
            _p_deb, _p_fin = _quinzaine_precedente(today)
            _jour, _quinz, _prec = await asyncio.gather(
                _liens_suivi_periode(today, today),
                _liens_suivi_periode(_q_deb, _q_fin),
                _liens_suivi_periode(_p_deb, _p_fin))

            if _jour or _quinz or _prec:
                def _index(liste):
                    """{adresse: lien}, l'adresse portant le pseudo ET le code.

                    Le code n'est unique QUE dans une creatrice : « c47 »
                    designe cinq liens differents selon la modele. Indexer sur
                    le code seul collait des campagnes SFS aux VA.
                    """
                    d = {}
                    for _t in liste or []:
                        _a = _cle_adresse(_t.get("url"))
                        if _a:
                            d.setdefault(_a, _t)
                    return d

                _iJ, _iQ, _iP = _index(_jour), _index(_quinz), _index(_prec)

                def _n(idx, adr, champ="abonnes_periode"):
                    # UNE PERIODE ILLISIBLE N'EST PAS ZERO. MyPuls rend []
                    # quand il refuse : chaque lien y valait 0 abonne, et le
                    # revenu 0 $. Rien de lu -> None (« — »).
                    if not idx:
                        return None
                    _t = idx.get(adr)
                    if champ == "revenu":
                        # Lien absent de la periode : rien gagne. Present
                        # sans revenu : on ne sait pas (None), pas 0 $.
                        return (_t or {}).get("revenu") if _t is not None else 0.0
                    return (_t or {}).get(champ) or 0

                # LES ABONNES S'ARRETENT AUSSI A LA DATE D'ARRIVEE.
                #
                # « Abonnés — quinzaine précédente » est la colonne la plus
                # exposee : elle montre telle quelle le travail de celui qui
                # tenait le lien avant. Trois cas, et le troisieme coute un
                # appel :
                #   periode entierement avant  -> « · », ce n'est pas a lui
                #   periode entierement apres  -> le chiffre tel quel
                #   arrivee AU MILIEU          -> on redemande la periode
                #                                 raccourcie, sinon on lui
                #                                 compte les jours d'avant
                #
                # Un seul appel par date d'arrivee distincte, et seulement
                # pour les dates qui tombent dans une periode affichee : en
                # regime normal, zero.
                _sup = {}
                for _pn, _deb_p, _fin_p in (("q", _q_deb, _q_fin),
                                            ("p", _p_deb, _p_fin)):
                    _dedans = sorted({
                        # Par lien, pas par nom : deux homonymes peuvent ne
                        # pas etre arrives le meme jour.
                        _d for _d in (_depuis.get(str(_m_d.get("id")), "")
                                      for _m_d in _avec_id)
                        if _d and _deb_p.isoformat() < _d <= _fin_p.isoformat()})
                    for _d in _dedans:
                        try:
                            _sup[(_pn, _d)] = _index(await _liens_suivi_periode(
                                datetime.date.fromisoformat(_d), _fin_p))
                        except Exception as _e_sup:
                            print("[reportclick] periode raccourcie %s %s : %s"
                                  % (_pn, _d, _e_sup), flush=True)

                def _ab(_pn, _idx, _adr, _deb_p, _fin_p, _dep, champ="abonnes_periode"):
                    if not _dep:
                        return _n(_idx, _adr, champ)
                    if _fin_p.isoformat() < _dep:
                        return "NA"          # avant son arrivee
                    if _deb_p.isoformat() < _dep:
                        _i2 = _sup.get((_pn, _dep))
                        # Pas de releve raccourci : on ne sait pas ce qui lui
                        # revient. Rendre le chiffre entier lui attribuerait
                        # les jours d'avant.
                        return _n(_i2, _adr, champ) if _i2 is not None else None
                    return _n(_idx, _adr, champ)

                _assoc = []
                for lab, _p in rows:
                    # La destination et la date d'arrivee DE CETTE LIGNE : par
                    # le nom, deux liens homonymes recevaient les abonnes et
                    # le revenu du dernier.
                    _m_l = (_par_ligne.get(id(_p)) or (None,))[0]
                    _adr = _cle_adresse(
                        (_m_l.get("destination") or "") if _m_l is not None
                        else _dest_par_nom.get(str(lab), ""))
                    if not _adr:
                        continue
                    if _adr not in _iJ and _adr not in _iQ and _adr not in _iP:
                        continue
                    _dep_l = (_depuis.get(str(_m_l.get("id")), "")
                              if _m_l is not None
                              else _dep_par_lab.get(str(lab), ""))
                    _assoc.append((
                        _nom_propre(lab), _adr,
                        # « Aujourd'hui » ne se coupe pas : arriver dans la
                        # journee donne droit a la journee entiere.
                        "NA" if (_dep_l and today.isoformat() < _dep_l)
                        else _n(_iJ, _adr),
                        _ab("q", _iQ, _adr, _q_deb, _q_fin, _dep_l),
                        _ab("p", _iP, _adr, _p_deb, _p_fin, _dep_l),
                        # Le revenu NET, lu dans les MEMES reponses (aucun
                        # appel de plus), coupe a l'arrivee comme les abonnes.
                        _ab("q", _iQ, _adr, _q_deb, _q_fin, _dep_l, "revenu"),
                        _ab("p", _iP, _adr, _p_deb, _p_fin, _dep_l, "revenu")))

                # PAR ORDRE ALPHABETIQUE. Un classement par chiffres change
                # d'ordre a chaque heure : on cherche quelqu'un et il a
                # bouge de six lignes. Un tableau qu'on lit tous les jours se
                # parcourt du regard, et pour ca il faut que chacun soit
                # TOUJOURS au meme endroit.
                #
                # La parenthese de tete est ignoree : « (ANDRY) 1 » se range a
                # A, pas avant tout le monde. Le numero de telephone suit le
                # nom, donc « (BO7) 1 » precede « (BO7) 2 » naturellement.
                _assoc.sort(key=lambda x: _cle_tri(x[0]))
                _donnees["abonnes"] = [
                    {"lien": _n2, "auj": _a1, "quinz": _a2, "prec": _a3,
                     "net_quinz": _r2, "net_prec": _r3}
                    for _n2, _adr2, _a1, _a2, _a3, _r2, _r3 in _assoc]
                _donnees["quinzaine"] = "%s→%s" % (_fr(_q_deb), _fr(_q_fin))
                _donnees["precedente"] = "%s→%s" % (_fr(_p_deb), _fr(_p_fin))
                _e = (f"{'LINK':<18}{'AUJ':>5}{'QUINZ':>7}{'PRÉC':>7}")

                # UN CHAMP DISCORD TIENT 1024 CARACTERES, et on ne tronque
                # pas : on DECOUPE. Un plafond en LIGNES est un pari sur la
                # longueur des noms — 22 lignes faisaient 1199 caracteres le
                # 05/09, et Discord refuse alors le MESSAGE ENTIER.
                _PLAFOND = 1024 - 10
                _pages, _cour, _taille = [], [], len(_e)
                def _fa(v):
                    # `f"{None:>5}"` LEVE une exception, et « NA » n'est pas un
                    # nombre : on convertit avant d'aligner, sinon le report
                    # entier tombait des qu'un VA avait une date d'arrivee.
                    if v == "NA":
                        return "·"
                    return "—" if v is None else str(v)

                for _nom, _adr, _a1, _a2, _a3, _r2, _r3 in _assoc:
                    _ligne = (f"{str(_nom)[:17]:<18}"
                              f"{_fa(_a1):>5}{_fa(_a2):>7}{_fa(_a3):>7}")
                    if _cour and _taille + 1 + len(_ligne) > _PLAFOND:
                        _pages.append(_cour)
                        _cour, _taille = [], len(_e)
                    _cour.append(_ligne)
                    _taille += 1 + len(_ligne)
                if _cour:
                    _pages.append(_cour)

                _restant = sum(len(x) for x in _pages[3:])
                for _i, _pg in enumerate(_pages[:3]):
                    if _i == 2 and _restant:
                        _pg = list(_pg) + [f"… +{_restant} de plus"]
                    _nb = min(len(_pages), 3)
                    _t1 = (f"👥 Subscribers — {_fr(_q_deb)}→{_fr(_q_fin)} "
                           f"vs {_fr(_p_deb)}→{_fr(_p_fin)}")
                    emb.add_field(
                        name=(_t1 if _i == 0 else f"👥 Subscribers ({_i + 1}/{_nb})"),
                        value="```\n" + _e + "\n" + "\n".join(_pg) + "\n```",
                        inline=False)

            _titre = (f"📋 Per link — {drapeau} {libelle} vs 🌍 global"
                      if pays_marche else "📋 Per link — 🌍 global")
            _blocs = _tableau()

            # RENDUES A L'APPELANT PAR `sortie`, pas accrochees a l'embed.
            #
            # Premier essai : `emb.donnees_clics = _donnees`. discord.Embed
            # declare __slots__ — l'affectation leve AttributeError, mon
            # try/except l'avalait, et la page web retombait en silence sur le
            # rendu texte. Elle marchait « presque », ce qui est le pire etat.
            #
            # ET APRES `_tableau()`, PAS AVANT. Le detail par lien est rempli
            # DANS cette fonction : recopier le dictionnaire plus haut rendait
            # une colonne « clics » entierement vide, avec des tirets sur
            # trente lignes — la page s'affichait, et il manquait la moitie de
            # ce qu'on venait d'y mettre.
            if sortie is not None:
                sortie.update(_donnees)
            # Ce qu'il faut pour dessiner les classements (voir _PREP_IMAGE) :
            # les MEMES donnees que le texte, rien n'est recalcule.
            _prep_i = _PREP_IMAGE.get()
            if _prep_i is not None:
                _prep_i.update(
                    donnees=_donnees, identite=_identite_fiches(c), espace=name,
                    liens=len(ids), periode=_periode_en(cyc_s, cyc_e),
                    colonnes=_colonnes_en(today), bornes=_bornes_evolution(today),
                    maj=_paris_now().strftime("%H:%M"))

            # LES CLASSEMENTS PASSENT DEVANT LE DETAIL. On les calcule ici,
            # parce que _donnees n'est complet qu'apres _tableau(), mais on
            # les INSERE en deuxieme position : c'est la reponse a « qui
            # porte ? », et elle ne se lit pas apres trente lignes de tableau.
            try:
                for _ic, (_nc, _vc) in enumerate(
                        _champs_classements(_donnees, _identite_fiches(c))):
                    emb.insert_field_at(1 + _ic, name=_nc, value=_vc,
                                        inline=False)
            except Exception as _e_rang:         # noqa: BLE001
                print("[reportclick] classements non poses : %s" % _e_rang,
                      flush=True)
            for i, b in enumerate(_blocs):
                # L'en-tete est repete partout : un bloc de suite sans titres
                # de colonnes n'est qu'une grille de chiffres.
                nom_champ = (_titre if i == 0
                             else f"{_titre} ({i + 1}/{len(_blocs)})")
                emb.add_field(name=nom_champ,
                              value=f"```\n{entete}\n{b}\n```",
                              inline=False)

            # CE QU'ON A RETIRE DU TABLEAU, EN TOUTES LETTRES.
            #
            # Un lien qu'on ecarte en silence est un lien que plus personne ne
            # regarde. Les deux cas sont separes parce qu'ils n'appellent pas
            # la meme reaction : « zero clic » se discute avec le VA, « pas su
            # lire » se discute avec GetMySocial.
            _ec = _donnees.get("ecartes") or {}
            _lig_ec = []
            for _cle_ec, _titre_ec in (("zero", "\u26AA No click this period"),
                                       ("muet", "\u2753 Not read (GMS did not answer)")):
                _noms_ec = _ec.get(_cle_ec) or []
                if not _noms_ec:
                    continue
                _txt_ec = ", ".join(_noms_ec)
                # Un champ Discord tient 1024 signes : on coupe la LISTE, pas
                # le compte, et on dit combien manquent a l'appel.
                if len(_txt_ec) > 380:
                    _gardes_ec, _long_ec = [], 0
                    for _n_ec in _noms_ec:
                        if _long_ec + len(_n_ec) + 2 > 360:
                            break
                        _gardes_ec.append(_n_ec)
                        _long_ec += len(_n_ec) + 2
                    _txt_ec = (", ".join(_gardes_ec)
                               + " … +%d" % (len(_noms_ec) - len(_gardes_ec)))
                _lig_ec.append("**%s** (%d) — %s" % (_titre_ec, len(_noms_ec), _txt_ec))
            if _lig_ec:
                emb.add_field(name="\U0001F4A4 Out of the table",
                              value="\n".join(_lig_ec)[:1024], inline=False)
        elif ids and not all_none and _n_lignes > _MAX_PER_LIEN:
            emb.add_field(
                name="📋 Per link",
                value=f"_({_n_lignes} links — too many to detail, totals above.)_",
                inline=False)

        # Le salon « ranking » ne garde que les classements. Le filtre passe
        # AVANT la garde de taille : inutile de couper un tableau qu'on
        # s'apprete a retirer.
        if str(c.get("contenu") or "tout").strip().lower() == "classement":
            _garder_que_les_classements(emb)
        # Les champs AVANT la garde de taille : si l'image prend la place des
        # classements, le report allege n'a plus a etre coupe.
        _prep_c = _PREP_IMAGE.get()
        if _prep_c is not None and _prep_c.get("donnees") is not None:
            _prep_c["champs"] = [(f.name, f.value, f.inline) for f in emb.fields]
        _tenir_dans_embed(emb)

        # Pas de drapeau dans le PIED de page : Discord y rend les emoji en
        # toutes petites lettres, « 🇺🇸 US » se lisait « us US ».
        _quoi = (f"{libelle} vs global" if pays_marche else "all countries")
        emb.set_footer(
            text=f"Updated {_paris_now().strftime('%H:%M')} · every hour · "
                 f"{_quoi} · GetMySocial")
        # Va Twitter et Va Threads reprennent ce report tel quel
        # (recap_clics_rest) : l'embed COMPLET est garde ici, avant que l'image
        # des classements ne l'allege, et aucun appel GetMySocial de plus ne
        # sera fait pour eux. Un report vide (« No data ») n'est jamais garde,
        # un report qui n'est pas publie non plus (_REPORT_PUBLIE).
        _source_rcr = _REPORT_PUBLIE.get()
        if _source_rcr and not all_none:
            try:
                import recap_clics_rest as _rcr
                _rcr.retenir(c, emb.to_dict(), _source_rcr)
            except Exception as _e_rcr:          # noqa: BLE001
                print("[recap-clics] report non garde pour Twitter/Threads : %s: %s"
                      % (type(_e_rcr).__name__, _e_rcr), flush=True)
        return emb

    async def _post_or_update_report(self, guild_id: str):
        """Édite le message live de report du serveur, ou le poste (1re fois).

        REND LA RAISON DE SON ECHEC, ou "" quand tout s'est bien passe.

        Vu le 12/09 : /setreportclick a repondu « activé dans #ranking » et
        rien n'est jamais apparu dans le salon. Toutes les sorties d'echec
        etaient muettes ou n'ecrivaient que dans le journal du serveur — que
        le proprietaire ne lit pas. Une commande qui dit « OK » alors que rien
        n'est parti est pire qu'une commande qui echoue.
        """
        cfg = _load_report_cfg()
        c = cfg.get(guild_id)
        if not c:
            return "aucune configuration pour ce salon"
        ch = self.bot.get_channel(int(c["channel_id"]))
        if ch is None:
            try:
                ch = await self.bot.fetch_channel(int(c["channel_id"]))
            except Exception as e:
                return f"salon introuvable ({e})"[:180]
        # Un dictionnaire neuf par publication, que _build_group_report remplit
        # pour l'image des classements (voir _PREP_IMAGE).
        _prep_img = {}
        _PREP_IMAGE.set(_prep_img)
        # Ce report-ci est publie : Va Twitter et Va Threads peuvent le
        # reprendre (voir _REPORT_PUBLIE).
        _REPORT_PUBLIE.set(str(guild_id))
        # LES PERMISSIONS, AVANT D'ESSAYER. Sans « Envoyer des messages » ou
        # « Liens integres », l'envoi leve une Forbidden qu'on attrapait plus
        # bas sans la montrer. Les nommer permet de corriger en dix secondes.
        try:
            _moi = getattr(getattr(ch, "guild", None), "me", None)
            if _moi is not None:
                _pp = ch.permissions_for(_moi)
                _manque = [n for n, ok in (
                    ("Voir le salon", _pp.view_channel),
                    ("Envoyer des messages", _pp.send_messages),
                    ("Liens integres", _pp.embed_links)) if not ok]
                if _manque:
                    return ("le bot n'a pas ces droits dans le salon : "
                            + ", ".join(_manque))
        except Exception:
            pass
        # Un message existe deja -> on refuse un report vide, pour ne pas
        # remplacer de bons chiffres par « No data ».
        emb = await self._build_group_report(
            c, permettre_vide=not c.get("message_id"))
        if emb is None:
            return "GetMySocial n'a rien renvoye (module indisponible ou quota)"
        # Timer dynamique : Discord rend <t:…:R> en « dans X min » qui décompte
        # tout seul côté client (pas besoin d'éditer pour le voir bouger).
        ts = _next_heure_unix()
        content = f"⏱️ **Prochaine mise à jour** <t:{ts}:R> (à <t:{ts}:t>)"
        mid = c.get("message_id")
        msg = None
        if mid:
            try:
                msg = await ch.fetch_message(int(mid))
            except discord.NotFound:
                msg = None  # message vraiment supprimé -> on en reposte un
            except Exception as e:
                # Erreur transitoire (5xx/perm) : on garde l'ancien message,
                # mais on dit pourquoi on ne l'a pas rafraichi.
                return f"message existant illisible ({e})"[:180]
        # LES CLASSEMENTS EN IMAGE (demande du proprietaire du 29/09). Dans le
        # report : l'image a part, et l'embed allege si elle est en place.
        # Dans le salon ranking : le message devient la galerie. Si l'image
        # echoue, rien ne change : les classements restent en texte.
        # UN REPORT COMPLET NE PEUT PAS VIVRE DANS UN MESSAGE V2. Un salon
        # ranking (galerie) repasse en « tout » par /setreportclick garde son
        # message_id ; Discord refusait alors l'embed a chaque cycle et le
        # report ne revenait jamais (vu en relecture le 29/09). On en poste un
        # neuf ; l'ancienne galerie n'est retiree qu'une fois le neuf parti.
        _galerie_a_retirer = None
        if (msg is not None and _est_v2(msg)
                and str(c.get("contenu") or "").strip().lower() != "classement"):
            print("[reportclick] %s : message V2 (ancien classement) -> report "
                  "complet reposte" % guild_id, flush=True)
            _galerie_a_retirer, msg = msg, None
        _fin_img = await _classement_en_image(self, ch, guild_id, c, msg, emb,
                                              content, _prep_img)
        if _fin_img is not None:
            return _fin_img
        if msg is not None:
            try:
                await msg.edit(content=content, embed=emb,
                               view=ReportRefreshView(self))
                return ""
            except discord.NotFound:
                pass  # supprimé entre fetch et edit -> repost ci-dessous
            except Exception as e:
                # 5xx / perte de perm / 429 : on NE reposte PAS (sinon doublons
                # de messages épinglés qui s'accumulent) -> on garde l'ancien.
                print(f"[reportclick] edit transitoire échoué, ancien gardé : {e}")
                return f"edition refusee ({e})"[:180]
        try:
            m = await ch.send(content=content, embed=emb,
                              view=ReportRefreshView(self))
            try:
                await m.pin()
            except Exception:
                pass
            # Re-load juste avant d'écrire : un /reportclick_off ou un autre
            # /setreportclick a pu modifier le fichier pendant le ch.send().
            # On ne touche QUE le message_id de CE serveur (pas d'écrasement
            # du snapshot complet, pas de résurrection d'un guild supprimé).
            fresh = _load_report_cfg()
            if guild_id in fresh:
                fresh[guild_id]["message_id"] = m.id
                _save_report_cfg(fresh)
            if _galerie_a_retirer is not None:
                try:
                    await _galerie_a_retirer.delete()
                    print("[reportclick] %s : ancienne galerie retiree (%s)"
                          % (guild_id, _galerie_a_retirer.id), flush=True)
                except Exception as e:           # noqa: BLE001
                    print("[reportclick] %s : ancienne galerie non retiree (%s)"
                          % (guild_id, e), flush=True)
            # L'image des classements vient APRES le report, pour se lire
            # dessous ; le report n'est allege qu'une fois l'image en place.
            await _image_apres_premier_envoi(self, ch, guild_id, c, m, emb, _prep_img)
            return ""
        except Exception as e:
            print(f"[reportclick] post initial échoué : {e}", flush=True)
            return f"envoi refuse par Discord ({type(e).__name__} : {e})"[:180]

    # ---------- Coeur ----------
    async def _links(self):
        import gms
        res = await asyncio.to_thread(_tag_call, gms.list_all_links)
        return (res.get("links") or []) if res.get("ok") else []

    async def _resolve_link(self, ch, links):
        """Trouve le lien GMS d'un VA pour son salon va-<handle> :
        1) cache  2) nom du lien va_@handle  3) SCAN de l'historique du salon
        (1re URL getmysocial.com/<shortcode> qui correspond à un vrai lien)."""
        import gms
        handle = _ch_handle(getattr(ch, "name", ""))
        if not handle:
            return None
        cache = _load_linkcache()
        # 1) cache
        sc = cache.get(handle)
        if sc:
            l = _match_shortcode(sc, links)
            if l:
                return l
        # 2) nom du lien va_@handle
        l = gms.find_link_for_handle(handle, links)
        if l:
            cache[handle] = (l.get("shortcode") or "").lower()
            _save_linkcache(cache)
            return l
        # 3) scan de l'historique du salon
        try:
            async for msg in ch.history(limit=400):
                blobs = [msg.content or ""]
                for emb in msg.embeds:
                    blobs += [emb.title or "", emb.description or "", emb.url or ""]
                    for f in emb.fields:
                        blobs.append(f.value or "")
                for b in blobs:
                    for m in _GMS_LINK_RE.finditer(b or ""):
                        hit = _match_shortcode(m.group(1), links)
                        if hit:
                            cache[handle] = (hit.get("shortcode") or "").lower()
                            _save_linkcache(cache)
                            return hit
        except Exception as e:
            print(f"[clickrecap] scan historique #{getattr(ch, 'name', '?')} : {e}")
        return None

    def _build_message(self, link, gms, ref_yesterday, today):
        """(content, embed) pour un VA. link=None -> message 'pas de lien' (sans réseau)."""
        if not link:
            return (NO_LINK_MSG, None)
        lid = link.get("id")
        shortcode = link.get("shortcode") or ""
        p_start, p_end = _pay_period(ref_yesterday)
        c_today = gms.clicks_for_link(lid, today.isoformat(), today.isoformat())
        c_yest = gms.clicks_for_link(lid, ref_yesterday.isoformat(), ref_yesterday.isoformat())
        c_period = gms.clicks_for_link(lid, p_start.isoformat(), ref_yesterday.isoformat())

        def fmt(v):
            return "—" if v is None else f"**{v}**"

        emb = discord.Embed(
            title="📊 Tes clics",
            description=f"🔗 {_adresse_lien(link, shortcode)}",
            color=discord.Color.green() if (c_yest or 0) > 0 else discord.Color.dark_grey(),
        )
        emb.add_field(name="📅 Hier", value=f"{fmt(c_yest)} clic(s)", inline=True)
        emb.add_field(name="🟢 Aujourd'hui", value=f"{fmt(c_today)} clic(s)", inline=True)
        emb.add_field(
            name=f"🗓️ Quinzaine ({_fr(p_start)}–{_fr(p_end)})",
            value=f"{fmt(c_period)} clic(s)",
            inline=False,
        )
        emb.set_footer(text="Récap automatique chaque nuit · GetMySocial")
        return (None, emb)

    async def _fetch_myclicks(self, lid, gms, today):
        """Récupère les 4 compteurs (aujourd'hui/hier/semaine/quinzaine) EN
        PARALLÈLE (au lieu de 4 appels réseau en série) + cache court.
        Retourne (c_today, c_yest, c_week, c_period) — chaque valeur int ou None."""
        ck = (lid, today.isoformat())
        cached = _CLICKS_CACHE.get(ck)
        if cached and (time.time() - cached[0]) < _CLICKS_TTL:
            return cached[1]
        yest = today - datetime.timedelta(days=1)
        week_start = today - datetime.timedelta(days=today.weekday())  # lundi
        p_start, _p_end = _pay_period(today)
        ranges = [
            (today, today),            # aujourd'hui
            (yest, yest),              # hier
            (week_start, today),       # cette semaine
            (p_start, today),          # quinzaine en cours
        ]
        vals = await asyncio.gather(*[
            asyncio.to_thread(_tag_call, gms.clicks_for_link, lid, s.isoformat(), e.isoformat())
            for (s, e) in ranges
        ])
        vals = tuple(vals)
        # On ne met en cache que les résultats exploitables (pas un échec total).
        if not all(v is None for v in vals):
            _CLICKS_CACHE[ck] = (time.time(), vals)
        return vals

    def _myclicks_embed(self, link, today, counts):
        """Construit l'embed à partir des compteurs déjà récupérés."""
        shortcode = link.get("shortcode") or ""
        week_start = today - datetime.timedelta(days=today.weekday())
        p_start, p_end = _pay_period(today)
        c_today, c_yest, c_week, c_period = counts
        all_none = all(v is None for v in counts)

        def fmt(v):
            return "—" if v is None else f"**{v}**"

        if all_none:
            color = discord.Color.orange()
        elif (c_today or 0) > 0 or (c_week or 0) > 0:
            color = discord.Color.green()
        else:
            color = discord.Color.dark_grey()
        emb = discord.Embed(
            title="📊 Tes clics — en direct",
            description=f"🔗 {_adresse_lien(link, shortcode)}",
            color=color,
        )
        emb.add_field(name="🟢 Aujourd'hui", value=f"{fmt(c_today)} clic(s)", inline=True)
        emb.add_field(name="📅 Hier", value=f"{fmt(c_yest)} clic(s)", inline=True)
        emb.add_field(name=f"🗓️ Cette semaine (depuis {_fr(week_start)})",
                      value=f"{fmt(c_week)} clic(s)", inline=False)
        emb.add_field(name=f"💰 Quinzaine ({_fr(p_start)}–{_fr(p_end)})",
                      value=f"{fmt(c_period)} clic(s)", inline=False)
        if all_none:
            emb.add_field(name="⚠️ Données indisponibles",
                          value="GetMySocial ne répond pas pour l'instant — réessaie dans un instant.",
                          inline=False)
        emb.set_footer(text="Mis à jour à l'instant · GetMySocial")
        return emb

    # ---------- Argent (paliers JOURNALIERS, taux unique par jour) ----------
    # 0-50 clics/jour -> 0.05$/clic | 51-100 -> 0.06$/clic | >100 -> 0.07$/clic.
    @staticmethod
    def _rate_for_clicks(clicks):
        c = clicks or 0
        if c <= 50:
            return 0.05
        if c <= 100:
            return 0.06
        return 0.07

    @classmethod
    def _money_for_clicks(cls, clicks):
        c = clicks or 0
        if c <= 0:
            return 0.0
        return c * cls._rate_for_clicks(c)

    def _tier_breakdown(self, dstats, s, e):
        """Repartit les jours de s..e par palier (selon les clics ELIGIBLES/jour) :
        {'deb':[jours,$], 'moy':[jours,$], 'exp':[jours,$]}. Ignore les jours a 0 elig."""
        out = {"deb": [0, 0.0], "moy": [0, 0.0], "exp": [0, 0.0]}
        d = s
        while d <= e:
            v = dstats.get(d.isoformat())
            d += datetime.timedelta(days=1)
            if v is None:
                continue
            elig = v[1] or 0
            if elig <= 0:
                continue
            money = self._money_for_clicks(elig)
            if elig <= 50:
                out["deb"][0] += 1
                out["deb"][1] += money
            elif elig <= 100:
                out["moy"][0] += 1
                out["moy"][1] += money
            else:
                out["exp"][0] += 1
                out["exp"][1] += money
        return out

    # Pays "eligibles" (qui paient bien) : l'argent se calcule sur CES clics.
    _ELIGIBLE_COUNTRIES = {"FR", "BE", "CH", "LU", "MC"}  # UE francophone

    async def _fetch_daily_stats(self, lid, gms, start, end):
        """Par JOUR de start..end -> {iso: (total, eligible)|None}. 'eligible' = clics
        des pays qui paient bien (FR/BE/CH/LU/MC). Meme appel API que le total
        (analytics_for_link) -> 0 cout reseau en plus. Cache PAR JOUR (partage entre
        'Mes clics' et le rapport de paie -> ne refetch que les jours manquants) +
        concurrence limitee a 6."""
        now = time.time()
        days, d = [], start
        while d <= end:
            days.append(d)
            d += datetime.timedelta(days=1)
        out, missing = {}, []
        for dd in days:
            c = _CLICKS_CACHE.get(("dstat1", lid, dd.isoformat()))
            if c and (now - c[0]) < _CLICKS_TTL:
                out[dd.isoformat()] = c[1]
            else:
                missing.append(dd)
        if missing:
            sem = asyncio.Semaphore(6)

            async def _one(dd):
                async with sem:
                    t, ctry = await asyncio.to_thread(
                        _tagged_analytics, gms, lid, dd.isoformat(), dd.isoformat())
                    return dd, t, ctry

            for dd, total, countries in await asyncio.gather(*[_one(x) for x in missing]):
                if total is None:
                    out[dd.isoformat()] = None
                    continue
                elig = sum(v for k, v in (countries or {}).items()
                           if k in self._ELIGIBLE_COUNTRIES)
                val = (total, elig)
                out[dd.isoformat()] = val
                _CLICKS_CACHE[("dstat1", lid, dd.isoformat())] = (now, val)
        return out

    def _myclicks_money_embed(self, link, today, dstats):
        """Embed clics + ARGENT. dstats[iso] = (total, eligible). L'argent est calcule
        sur les clics ELIGIBLES (FR/BE/CH/LU/MC), JOUR PAR JOUR (palier journalier)
        puis somme. On affiche aussi le total (tous pays)."""
        shortcode = link.get("shortcode") or ""
        week_start = today - datetime.timedelta(days=today.weekday())
        p_start, p_end = _pay_period(today)
        yest = today - datetime.timedelta(days=1)

        def _sum(s, e, idx):
            vals, d = [], s
            while d <= e:
                v = dstats.get(d.isoformat())
                vals.append(v[idx] if v is not None else None)
                d += datetime.timedelta(days=1)
            known = [x for x in vals if x is not None]
            return sum(known) if known else None

        def _money(s, e):
            total, d = 0.0, s
            while d <= e:
                v = dstats.get(d.isoformat())
                if v is not None:
                    total += self._money_for_clicks(v[1])  # v[1] = clics eligibles
                d += datetime.timedelta(days=1)
            return total

        vt = dstats.get(today.isoformat())
        vy = dstats.get(yest.isoformat())
        t_today, e_today = (vt if vt is not None else (None, None))
        t_yest, e_yest = (vy if vy is not None else (None, None))
        t_week, e_week = _sum(week_start, today, 0), _sum(week_start, today, 1)
        t_period, e_period = _sum(p_start, today, 0), _sum(p_start, today, 1)
        all_none = (not dstats) or all(v is None for v in dstats.values())

        m_today = self._money_for_clicks(e_today or 0)
        m_yest = self._money_for_clicks(e_yest or 0)
        m_week = _money(week_start, today)
        m_period = _money(p_start, today)

        if all_none:
            color = discord.Color.orange()
        elif (t_today or 0) > 0 or (t_period or 0) > 0:
            color = discord.Color.green()
        else:
            color = discord.Color.dark_grey()

        def fmt(v):
            return "—" if v is None else f"**{v}**"

        emb = discord.Embed(
            title="📊 Tes clics & ton argent — en direct",
            description=f"🔗 {_adresse_lien(link, shortcode)}\n"
                        "_L'argent est payé sur les **clics éligibles** "
                        "(🇫🇷 France · 🇨🇭 Suisse · 🇧🇪 Belgique · 🇱🇺 · 🇲🇨)._",
            color=color,
        )
        emb.add_field(
            name="🟢 Aujourd'hui",
            value=f"{fmt(t_today)} clic(s) · {fmt(e_today)} élig. → 💵 **${m_today:.2f}**",
            inline=True)
        emb.add_field(
            name="📅 Hier",
            value=f"{fmt(t_yest)} clic(s) · {fmt(e_yest)} élig. → 💵 **${m_yest:.2f}**",
            inline=True)
        emb.add_field(
            name=f"🗓️ Cette semaine (depuis {_fr(week_start)})",
            value=f"{fmt(t_week)} clic(s) · {fmt(e_week)} élig. → 💵 **${m_week:.2f}**",
            inline=False)
        emb.add_field(
            name=f"💰 Quinzaine EN COURS ({_fr(p_start)}–{_fr(p_end)})",
            value=f"{fmt(t_period)} clic(s) · {fmt(e_period)} élig. → 💵 **${m_period:.2f} gagnés**",
            inline=False)

        # Quinzaine PRECEDENTE (celle qu'on paie le jour de paie) + detail par palier.
        prev_end = p_start - datetime.timedelta(days=1)
        prev_start, _ = _pay_period(prev_end)
        n_prev = (prev_end - prev_start).days + 1
        prev_has = any(dstats.get((prev_start + datetime.timedelta(days=i)).isoformat()) is not None
                       for i in range(n_prev))
        if prev_has:
            pt = _sum(prev_start, prev_end, 0)
            pe = _sum(prev_start, prev_end, 1)
            pm = _money(prev_start, prev_end)
            emb.add_field(
                name=f"📅 Quinzaine PRÉCÉDENTE ({_fr(prev_start)}–{_fr(prev_end)})",
                value=f"{fmt(pt)} clic(s) · {fmt(pe)} élig. → 💵 **${pm:.2f}**",
                inline=False)
            tb = self._tier_breakdown(dstats, prev_start, prev_end)
            emb.add_field(
                name="💵 Détail paiement (période précédente)",
                value=(f"🥉 Débutant (≤50/j, $0.05) : **{tb['deb'][0]}** j → ${tb['deb'][1]:.2f}\n"
                       f"🥈 Moyen (51-100/j, $0.06) : **{tb['moy'][0]}** j → ${tb['moy'][1]:.2f}\n"
                       f"🥇 Expert (>100/j, $0.07) : **{tb['exp'][0]}** j → ${tb['exp'][1]:.2f}"),
                inline=False)

        et = e_today or 0
        if not all_none:
            if et <= 50:
                emb.add_field(name="🚀 Astuce",
                              value=f"Encore **{51 - et}** clic(s) **éligibles** aujourd'hui → **$0.06/clic** !",
                              inline=False)
            elif et <= 100:
                emb.add_field(name="🚀 Astuce",
                              value=f"Encore **{101 - et}** clic(s) **éligibles** aujourd'hui → **$0.07/clic** !",
                              inline=False)
            else:
                emb.add_field(name="🔥 Palier max",
                              value="Tu es au **meilleur taux : $0.07/clic éligible** aujourd'hui 💪",
                              inline=False)

        if all_none:
            emb.add_field(name="⚠️ Données indisponibles",
                          value="GetMySocial ne répond pas pour l'instant — réessaie dans un instant.",
                          inline=False)
        emb.set_footer(
            text="Payé sur clics éligibles/jour : ≤50 → $0.05 · 51-100 → $0.06 · >100 → $0.07 · GetMySocial")
        return emb

    async def _handle_myclicks(self, interaction: discord.Interaction):
        """Clic sur le bouton 'Mes clics' : calcule et montre en privé les clics
        du lien de CE salon va-, en temps réel."""
        await interaction.response.defer(ephemeral=True, thinking=True)
        import guild_features as gf
        if not gf.enabled(interaction.guild, "clics"):
            await interaction.followup.send("⚠️ Fonction désactivée sur ce serveur.", ephemeral=True)
            return
        try:
            import gms
        except Exception as e:
            await interaction.followup.send(f"❌ Module GMS indispo : {e}", ephemeral=True)
            return
        ch = interaction.channel
        if not _ch_handle(getattr(ch, "name", "")):
            await interaction.followup.send(
                "⚠️ Ce bouton fonctionne dans ton salon `va-…`.", ephemeral=True)
            return
        links = await self._links()
        link = await self._resolve_link(ch, links)
        if not link:
            await interaction.followup.send(NO_LINK_MSG, ephemeral=True)
            return
        today = _paris_now().date()
        p_start, _p_end = _pay_period(today)
        prev_end = p_start - datetime.timedelta(days=1)
        prev_start, _ = _pay_period(prev_end)
        week_start = today - datetime.timedelta(days=today.weekday())
        yest = today - datetime.timedelta(days=1)
        # On remonte jusqu'a la quinzaine PRECEDENTE (visible le jour de paie).
        start = min(prev_start, week_start, yest)
        dstats = await self._fetch_daily_stats(link.get("id"), gms, start, today)
        emb = self._myclicks_money_embed(link, today, dstats)
        try:
            await interaction.followup.send(embed=emb, ephemeral=True)
        except Exception as e:
            print(f"[clickrecap] followup myclicks échoué : {e}")

    async def _recap_channel(self, ch, links, gms, today, yest, skip_if_no_link=False):
        """Poste le récap dans un salon va-<handle>. Retourne 'sent'|'nolink'|'skip'.
        skip_if_no_link=True -> on ne poste RIEN si le salon n'a pas de lien
        (utilisé par le cron auto : on ne reporte que là où il y a un lien)."""
        handle = _ch_handle(ch.name) or ""
        if not handle:
            return "skip"
        link = await self._resolve_link(ch, links)  # nom va_@ OU scan historique du salon
        if link is None and skip_if_no_link:
            return "skip"  # pas de lien -> pas de message (anti-spam)
        content, emb = await asyncio.to_thread(_tag_call, self._build_message, link, gms, yest, today)
        try:
            if emb is not None:
                await ch.send(content=content, embed=emb)
            else:
                await ch.send(content)
            return "sent" if link else "nolink"
        except discord.Forbidden:
            return "skip"
        except Exception as e:
            print(f"[clickrecap] envoi #{ch.name} échoué : {e}")
            return "skip"

    async def _run_all(self):
        import gms
        links = await self._links()
        today = _paris_now().date()
        yest = today - datetime.timedelta(days=1)
        sent = nolink = 0
        import guild_features as gf
        for guild in self.bot.guilds:
            if not gf.enabled(guild, "clics"):
                continue  # serveur bridé sans la fonction clics
            for ch in guild.text_channels:
                if not _ch_handle(ch.name):
                    continue
                # Auto : on ne poste QUE dans les salons qui ont un lien (pas de spam).
                r = await self._recap_channel(ch, links, gms, today, yest, skip_if_no_link=True)
                if r == "sent":
                    sent += 1
                elif r == "nolink":
                    nolink += 1
                await asyncio.sleep(1.2)  # rate-limit friendly (Discord + GMS API)
            # MAJ auto des ⚙️ (lien 0 clic 3j) pour ce serveur
            try:
                await self._apply_gear_marks(guild)
            except Exception as e:
                print(f"[clickrecap] gear marks: {e}")
        print(f"[clickrecap] récap posté : {sent} avec lien, {nolink} sans lien")
        return sent, nolink

    async def _apply_gear_marks(self, guild):
        """Pose ⚙️ sur les salons va- dont le LIEN a fait 0 clic sur 3 jours
        (J-2..J), le retire sinon. Préserve le rond d'activité + le 🔗.
        Best-effort. Retourne un dict de compteurs, ou None si GMS indispo."""
        import gms
        try:
            lr = await asyncio.to_thread(_tag_call, gms.list_all_links)
        except Exception:
            return None
        if not isinstance(lr, dict) or not lr.get("ok"):
            return None
        link_list = lr.get("links") or []
        try:
            from cogs.user import _gms_exact_link
        except Exception:
            return None
        today = _paris_now().date()
        start3 = today - datetime.timedelta(days=2)  # 3 jours inclus : J-2, J-1, J
        st = {"gear": 0, "ungear": 0, "skip": 0, "fail": 0}
        for ch in guild.text_channels:
            h = _ch_handle(ch.name)
            if not h:
                continue
            link = _gms_exact_link(h, link_list)
            has_gear = False
            if link:
                c3 = await asyncio.to_thread(
                    _tag_call, gms.clicks_for_link, link.get("id"),
                    start3.isoformat(), today.isoformat())
                # 0 EXACT -> ⚙️. None = API indispo -> on ne marque PAS (évite un faux ⚙️).
                if c3 == 0:
                    has_gear = True
            target = _va_name_set_gear(ch.name, has_gear)
            cur = ch.name or ""
            # comparaison insensible au sélecteur de variante (évite une boucle)
            if not target or target.replace("️", "") == cur.replace("️", ""):
                st["skip"] += 1
                continue
            try:
                await ch.edit(name=target, reason="VA lien 0 clic 3j")
                st["gear" if has_gear else "ungear"] += 1
                await asyncio.sleep(2)  # anti rate-limit (rename de salon)
            except Exception:
                st["fail"] += 1
        return st

    # ---------- Commandes ----------
    @app_commands.command(
        name="marquerinactifs",
        description="[OWNER] Met ⚙️ sur les salons VA dont le lien a fait 0 clic en 3 jours",
    )
    async def marquerinactifs(self, interaction: discord.Interaction):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
            return
        await interaction.response.send_message(
            "🔄 Analyse des clics (3 derniers jours) en arrière-plan — je pose ⚙️ sur les liens "
            "à 0 clic, sans toucher au rond d'activité ni au 🔗. Je préviens ici à la fin.",
            ephemeral=True)
        _chan = interaction.channel
        _uid = interaction.user.id

        async def _run():
            st = await self._apply_gear_marks(guild)
            try:
                if st is None:
                    await _chan.send(
                        f"<@{_uid}> ⚠️ GetMySocial indisponible — réessaie dans un instant.")
                else:
                    await _chan.send(
                        f"✅ <@{_uid}> ⚙️ terminé : posé sur **{st['gear']}** salon(s) "
                        f"(lien + 0 clic/3j), retiré de {st['ungear']}, {st['skip']} inchangé(s)"
                        + (f", {st['fail']} échec(s)" if st['fail'] else "") + ".")
            except Exception:
                pass
        interaction.client.loop.create_task(_run())

    async def _pay_report(self, guild, gms, p_start, p_end):
        """Paie (clics ELIGIBLES) par VA sur p_start..p_end. Retourne une liste de
        (categorie, handle, eligibles, money) pour les VA a payer ($>0). Detection du
        lien par nom (va_@handle) pour rester rapide sur bcp de salons."""
        try:
            from cogs.user import _gms_exact_link
        except Exception:
            return []
        links = await self._links()
        rows = []
        for ch in guild.text_channels:
            h = _ch_handle(ch.name)
            if not h:
                continue
            link = _gms_exact_link(h, links)
            if not link:
                continue
            dstats = await self._fetch_daily_stats(link.get("id"), gms, p_start, p_end)
            elig = sum(v[1] for v in dstats.values() if v is not None)
            money = sum(self._money_for_clicks(v[1]) for v in dstats.values() if v is not None)
            # Jours dont la lecture GetMySocial a ECHOUE (429/timeout) : ils
            # etaient purement ignores -> montant sous-evalue SANS aucun signal.
            missing = sum(1 for v in dstats.values() if v is None)
            if money <= 0 and not missing:
                continue
            cat = ch.category.name if getattr(ch, "category", None) else "Sans catégorie"
            rows.append((cat, h, elig, money, missing))
        return rows

    @staticmethod
    def _format_pay_report(rows, title):
        """Groupe par categorie (triees par sous-total desc), VA tries par $ desc.
        Retourne une liste de lignes."""
        from collections import defaultdict
        by_cat = defaultdict(list)
        for _r in rows:
            cat, h, elig, money = _r[0], _r[1], _r[2], _r[3]
            miss = _r[4] if len(_r) > 4 else 0
            by_cat[cat].append((h, elig, money, miss))
        cat_total = {c: sum(m for _, _, m, _m in v) for c, v in by_cat.items()}
        grand = sum(cat_total.values())
        lines = [f"💸 **{title}**",
                 "_clics éligibles uniquement · triés du + payé au - payé_", ""]
        for c in sorted(by_cat.keys(), key=lambda x: -cat_total[x]):
            lines.append(f"📁 **{c}** — sous-total **${cat_total[c]:.2f}**")
            for h, elig, money, miss in sorted(by_cat[c], key=lambda x: -x[2]):
                warn = f"  ⚠️ {miss} j illisible(s) — montant INCOMPLET" if miss else ""
                lines.append(f"  • `va-{h}` — {elig} élig. → **${money:.2f}**{warn}")
            lines.append("")
        n_miss = sum((r[4] if len(r) > 4 else 0) for r in rows)
        lines.append(f"💰 **TOTAL À PAYER : ${grand:.2f}**  ·  {len(rows)} VA")
        if n_miss:
            lines.append(f"⚠️ **{n_miss} jour(s) non lus** (quota GMS) : le total est un MINIMUM. "
                         f"Relance la commande dans quelques minutes avant de payer.")
        return lines

    async def _run_pay_report(self, interaction, which):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
            return
        import gms
        today = _paris_now().date()
        p_start, p_end = _pay_period(today)
        if which == "previous":
            pe = p_start - datetime.timedelta(days=1)
            p_start, p_end = _pay_period(pe)
            title = f"RAPPORT DE PAIE — quinzaine PRÉCÉDENTE ({_fr(p_start)}–{_fr(p_end)})"
        else:
            p_end = today
            title = f"RAPPORT DE PAIE — quinzaine EN COURS ({_fr(p_start)}–{_fr(p_end)})"
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            rows = await self._pay_report(guild, gms, p_start, p_end)
        except Exception as e:
            await interaction.followup.send(f"❌ Erreur rapport : {e}", ephemeral=True)
            return
        if not rows:
            await interaction.followup.send(
                f"💸 **{title}**\nAucun VA à payer (0 clic éligible sur la période).",
                ephemeral=True)
            return
        lines = self._format_pay_report(rows, title)
        buf = ""
        for ln in lines:
            if len(buf) + len(ln) + 1 > 1900:
                await interaction.followup.send(buf, ephemeral=True)
                buf = ""
            buf += ln + "\n"
        if buf.strip():
            await interaction.followup.send(buf, ephemeral=True)

    @app_commands.command(
        name="rapportpaie",
        description="[OWNER] Qui payer — quinzaine EN COURS (clics éligibles, par catégorie, trié par $)",
    )
    async def rapportpaie(self, interaction: discord.Interaction):
        await self._run_pay_report(interaction, "current")

    @app_commands.command(
        name="rapportpaieavant",
        description="[OWNER] Qui payer — quinzaine PRÉCÉDENTE (clics éligibles, par catégorie, trié par $)",
    )
    async def rapportpaieavant(self, interaction: discord.Interaction):
        await self._run_pay_report(interaction, "previous")

    @app_commands.command(
        name="recapclics",
        description="[OWNER] Poste le récap des clics dans CE salon (test), ou partout",
    )
    @app_commands.describe(
        salon="Salon va-… du VA → APERÇU privé de son récap (recommandé : choisis le salon directement)",
        va="OU le pseudo exact (ce qui suit « va- » dans le nom du salon — PAS le nom affiché Discord)",
        partout="true = lance le récap dans TOUS les salons va- (comme le cron de minuit)",
    )
    async def recapclics(self, interaction: discord.Interaction,
                          salon: discord.TextChannel = None, va: str = None, partout: bool = False):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            import gms
        except Exception as e:
            await interaction.followup.send(f"❌ Module GMS indispo : {e}", ephemeral=True)
            return
        # Aperçu CIBLÉ (par salon précis, ou pseudo) — montré en privé, rien posté chez le VA
        target_handle = None
        if salon is not None and _ch_handle(getattr(salon, "name", "")):
            target_handle = _ch_handle(salon.name)
        elif va:
            h = va.strip().lstrip("@")
            if h.lower().startswith("va-"):
                h = h[3:]
            target_handle = h
        if target_handle:
            links = await self._links()
            # retrouve le salon va-<handle> pour pouvoir scanner son historique
            tch = salon
            if tch is None:
                for g in self.bot.guilds:
                    tch = discord.utils.find(lambda c: _ch_handle(c.name) == target_handle, g.text_channels)
                    if tch is not None:
                        break
            if tch is not None:
                link = await self._resolve_link(tch, links)
            else:
                link = gms.find_link_for_handle(target_handle, links)
            today = _paris_now().date()
            yest = today - datetime.timedelta(days=1)
            if link:
                _c, emb = await asyncio.to_thread(self._build_message, link, gms, yest, today)
                via = " · 🔎 lien détecté dans l'historique du salon" if not gms.find_link_for_handle(target_handle, links) else ""
                await interaction.followup.send(
                    content=f"👁️ Aperçu — **va-{target_handle}** (test, non posté chez le VA){via} :",
                    embed=emb, ephemeral=True)
            else:
                va_names = sorted({(l.get("display_name") or "") for l in links
                                   if (l.get("display_name") or "").lower().startswith("va_@")})
                hint = ("\n\n**Liens `va_@…` existants sur GMS :**\n" + "\n".join("• `" + n + "`" for n in va_names[:25])) \
                    if va_names else "\n\n(aucun lien nommé `va_@…` sur GMS pour l'instant)"
                await interaction.followup.send(
                    f"👁️ **va-{target_handle}** : ❌ aucun lien `va_@{target_handle}` trouvé sur GMS.\n"
                    f"💡 Le récap relie le VA à son lien par le **nom du lien** `va_@<pseudo>` "
                    f"(le pseudo = ce qui suit `va-` dans le salon, **pas** le nom affiché Discord). "
                    f"Si son lien existe sous un autre nom, régénère-le via `/gmslink` **dans son salon** pour qu'il soit renommé `va_@{target_handle}`.{hint}",
                    ephemeral=True)
            return
        if partout:
            sent, nolink = await self._run_all()
            await interaction.followup.send(
                f"✅ Récap envoyé : **{sent}** salon(s) avec lien · **{nolink}** sans lien.",
                ephemeral=True,
            )
            return
        ch = interaction.channel
        if not _ch_handle(getattr(ch, "name", "")):
            await interaction.followup.send(
                "Lance cette commande dans un salon `va-<pseudo>` (ou `/recapclics partout:true`).",
                ephemeral=True,
            )
            return
        links = await self._links()
        today = _paris_now().date()
        yest = today - datetime.timedelta(days=1)
        r = await self._recap_channel(ch, links, gms, today, yest)
        msg = {"sent": "✅ Récap posté ici.", "nolink": "✅ Posté (ce VA n'a pas de lien).",
               "skip": "⚠️ Impossible de poster ici."}.get(r, "?")
        await interaction.followup.send(msg, ephemeral=True)

    @app_commands.command(
        name="clicsbouton",
        description="[OWNER] Pose le bouton '📊 Mes clics' dans CE salon",
    )
    async def clicsbouton(self, interaction: discord.Interaction):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        ch = interaction.channel
        if not _ch_handle(getattr(ch, "name", "")):
            await interaction.followup.send(
                "Lance ça dans un salon `va-<pseudo>` (ou `/clicsboutontous` pour tous).",
                ephemeral=True)
            return
        try:
            msg = await ch.send(
                "📊 **Tes clics en direct** — clique pour voir tes clics "
                "(aujourd'hui, hier, cette semaine, quinzaine).",
                view=MyClicksView(self),
            )
            try:
                await msg.pin()
            except Exception:
                pass
            await interaction.followup.send("✅ Bouton « Mes clics » posé ici.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Échec : {e}", ephemeral=True)

    @app_commands.command(
        name="clicsboutontous",
        description="[OWNER] Pose le bouton '📊 Mes clics' dans TOUS les salons va- (sans rien à remplir)",
    )
    async def clicsboutontous(self, interaction: discord.Interaction):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        n = 0
        fails = []
        for guild in self.bot.guilds:
            for ch in guild.text_channels:
                if not _ch_handle(ch.name):
                    continue
                try:
                    msg = await ch.send(
                        "📊 **Tes clics en direct** — clique pour voir tes clics "
                        "(aujourd'hui, hier, cette semaine, quinzaine).",
                        view=MyClicksView(self),
                    )
                    try:
                        await msg.pin()
                    except Exception:
                        pass
                    n += 1
                except discord.Forbidden:
                    fails.append(f"{ch.name} (pas la permission)")
                except Exception as e:
                    fails.append(f"{ch.name} ({type(e).__name__})")
                    print(f"[clickrecap] bouton #{getattr(ch, 'name', '?')} : {e}")
                await asyncio.sleep(1.0)  # rate-limit friendly (succès ET échec)
        msg = f"✅ Bouton « Mes clics » posé dans **{n}** salon(s) va-."
        if fails:
            msg += f"\n⚠️ **{len(fails)}** échec(s) : " + ", ".join(fails[:10])
            if len(fails) > 10:
                msg += f" … (+{len(fails) - 10})"
        await interaction.followup.send(msg[:1900], ephemeral=True)

    @app_commands.command(
        name="recapclicstous",
        description="[OWNER] Envoie MAINTENANT le récap des clics dans TOUS les salons va- (sans rien à remplir)",
    )
    async def recapclicstous(self, interaction: discord.Interaction):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            import gms  # noqa: F401  (vérifie juste que le module est dispo)
        except Exception as e:
            await interaction.followup.send(f"❌ Module GMS indispo : {e}", ephemeral=True)
            return
        sent, nolink = await self._run_all()
        await interaction.followup.send(
            f"✅ Récap des clics envoyé dans **{sent}** salon(s) (ceux qui ont un lien). "
            f"Les salons sans lien sont ignorés.",
            ephemeral=True,
        )

    @app_commands.command(
        name="recapclics_auto",
        description="[OWNER] Active/désactive le récap clics AUTOMATIQUE de chaque nuit",
    )
    @app_commands.describe(actif="true = récap auto chaque nuit dans tous les salons va- · false = manuel seulement")
    async def recapclics_auto(self, interaction: discord.Interaction, actif: bool):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        _set_auto(actif)
        if actif and not self.daily_recap.is_running():
            self.daily_recap.start()
        elif not actif and self.daily_recap.is_running():
            self.daily_recap.cancel()
        await interaction.response.send_message(
            ("✅ Récap clics **automatique activé** (chaque nuit ~minuit, dans chaque salon va- **qui a un lien** — les autres sont ignorés)."
             if actif else
             "🛑 Récap clics automatique **désactivé**. Utilise `/recapclics` pour tester à la main."),
            ephemeral=True,
        )


    @app_commands.command(
        name="setreportclick",
        description="[OWNER] Report des clics d'un groupe GMS dans CE salon (maj toutes les heures)",
    )
    @app_commands.describe(
        groupe="Workspace GetMySocial a suivre (choisis dans la liste)",
        marche="Quels clics mettre en avant : fr, us, ou tout (défaut : tout)",
        contenu="Tout le report, ou seulement les classements (salon #ranking)",
    )
    @app_commands.choices(marche=[
        app_commands.Choice(name="🇫🇷 France (FR/BE/CH/LU/MC)", value="fr"),
        app_commands.Choice(name="🇺🇸 États-Unis", value="us"),
        app_commands.Choice(name="🌍 Tous pays", value="tout"),
    ])
    @app_commands.choices(contenu=[
        app_commands.Choice(name="📋 Tout le report", value="tout"),
        app_commands.Choice(name="🏆 Classements seulement", value="classement"),
    ])
    @app_commands.autocomplete(groupe=_ac_groupe)
    async def setreportclick(self, interaction: discord.Interaction,
                             groupe: str = None, marche: str = None,
                             contenu: str = None):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        if interaction.guild is None:
            await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            import gms
        except Exception as e:
            await interaction.followup.send(f"❌ Module GMS indispo : {e}", ephemeral=True)
            return
        data, err = await self._resolve_report_group(interaction.guild, groupe)
        if err:
            await interaction.followup.send(err, ephemeral=True)
            return
        gid = str(interaction.guild.id)
        cid = interaction.channel.id
        cfg = _load_report_cfg()
        cle = _cle_report(gid, cid)
        marche_cle = (marche or "tout").strip().lower()
        if marche_cle not in MARCHES:
            marche_cle = "tout"
        new_c = {
            "channel_id": cid, "team_id": data["team_id"],
            "group_id": data["group_id"], "identity": data["identity"],
            "group_name": data["group_name"], "marche": marche_cle,
            # Sans ce drapeau, un report de workspace repartirait chercher un
            # groupe au premier rafraichissement et ne trouverait plus rien.
            "tout": bool(data.get("tout")),
            # « classement » = le salon #ranking : meme calcul, mais on ne
            # garde que les deux classements dans le message.
            "contenu": ("classement"
                        if str(contenu or "").strip().lower() == "classement"
                        else "tout"),
        }
        # Re-lancer dans le MÊME salon : on réutilise le message existant (sinon
        # on poste un doublon). On regarde AUSSI l'ancienne clé, rangée sous le
        # seul identifiant du serveur — sans ça, une config d'avant le
        # multi-salon repartirait sur un second message dans le même salon.
        for ancienne in (cle, gid):
            old = cfg.get(ancienne)
            if (isinstance(old, dict) and str(old.get("channel_id")) == str(cid)
                    and old.get("message_id")):
                new_c["message_id"] = old["message_id"]
                # L'image des classements aussi : sans elle, le cycle suivant
                # en posterait une seconde sous le report.
                if old.get("image_message_id"):
                    new_c["image_message_id"] = old["image_message_id"]
                if ancienne != cle:
                    cfg.pop(ancienne, None)   # migrée vers la clé par salon
                break
        cfg[cle] = new_c
        _save_report_cfg(cfg)
        gid = cle          # tout ce qui suit publie ce report-là
        self._report_creneau = _creneau_60(_paris_now())  # evite un double post immediat par la boucle
        _creneau_ecrit(self._report_creneau)
        _souci = await self._post_or_update_report(gid)
        if _souci:
            # ON NE DIT PAS « active » QUAND RIEN N'EST PARTI.
            await interaction.followup.send(
                f"⚠️ Report enregistré, mais le message n'a pas pu être posté "
                f"dans {interaction.channel.mention} :\n**{_souci}**\n"
                f"Corrige, puis relance `/reportclicknow`.", ephemeral=True)
            return
        await interaction.followup.send(
            f"✅ Report des clics **{data['group_name']}** {_marche_de(new_c)[2]} "
            f"(workspace **{data['ws']}**, "
            f"{data['n']} lien(s)) activé dans {interaction.channel.mention}.\n"
            + ("\n🏆 **Classements seulement** — ce salon ne porte que « qui envoie » "
               "et « qui convertit », pas le tableau par lien.\n"
               if new_c["contenu"] == "classement" else "\n")
            + f"Message **édité toutes les heures** (aujourd'hui / hier / semaine / période 1–15 / 16–fin), "
            f"et un bouton **Rafraîchir** que n'importe qui peut cliquer. "
            f"Snapshot à la demande : `/reportclicknow`. Désactive : `/reportclick_off`.{data['ambig']}",
            ephemeral=True)

    @app_commands.command(
        name="reportclick_off",
        description="[OWNER] Désactive le report horaire des clics sur CE serveur",
    )
    async def reportclick_off(self, interaction: discord.Interaction):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        if interaction.guild is None:
            await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
            return
        cfg = _load_report_cfg()
        gid = str(interaction.guild.id)
        cid = getattr(interaction.channel, "id", None)
        # On coupe le report DE CE SALON. Deux reports peuvent coexister sur un
        # meme serveur (un FR, un US) : couper le serveur entier en tuerait un
        # que personne n aurait demande a arreter.
        vises = [cle for cle, c in _reports_configures(cfg)
                 if str(c.get("channel_id")) == str(cid)]
        if not vises and gid in cfg:
            vises = [gid]        # ancienne config, rangee sous le serveur seul
        if vises:
            for cle in vises:
                cfg.pop(cle, None)
            _save_report_cfg(cfg)
            await interaction.response.send_message(
                "🛑 Report des clics désactivé dans ce salon.", ephemeral=True)
        else:
            restants = len(_reports_configures(cfg))
            await interaction.response.send_message(
                "ℹ️ Aucun report configuré dans ce salon."
                + (f" ({restants} ailleurs sur ce serveur.)" if restants else ""),
                ephemeral=True)

    async def _resolve_report_group(self, guild, groupe):
        """Résout la cible d'un report de clics. Retourne (data, None) si OK —
        data = {team_id, identity, group_id, group_name, ws, ambig, n} —, sinon
        (None, message_erreur). Partagé par /setreportclick et /reportclicknow."""
        import gms
        import guild_features as gf
        name = (groupe or gf.get_server_identity(guild) or "").strip()
        if not name:
            return None, ("⚠️ Précise le groupe : `groupe:Hybride` — ou définis l'identité "
                          "du serveur (`/setidentite`).")

        # Valeur venue de l'autocomplétion : un identifiant de WORKSPACE
        # (« tm_… »). Le report couvre alors TOUS ses liens, sans regarder les
        # groupes — c'est ce que veut le propriétaire : un salon par workspace,
        # pas un par groupe (il y en a 54).
        if name.startswith("tm_") and "|" not in name:
            tid = name.strip()
            libelle = tid
            for e in (_ESPACES_CACHE.get("espaces") or []):
                if str(e.get("id")) == tid:
                    libelle = e.get("name") or tid
                    break
            ids = await asyncio.to_thread(gms.report_link_ids, tid, None, None,
                                          True)
            if ids is None:
                return None, ("❌ Impossible de lister les liens de ce workspace "
                              "(GetMySocial injoignable). Réessaie dans un instant.")
            return {"team_id": tid, "identity": None, "group_id": None,
                    "tout": True, "group_name": libelle, "ws": libelle,
                    "ambig": "", "n": len(ids)}, None

        # Le NOM d'un workspace, tape a la main plutot que choisi dans la liste.
        # Sans ce repli, « marche francais » partait chercher un GROUPE de ce
        # nom — qui n'existe pas, c'est un workspace — et repondait
        # « introuvable » alors que la liste le proposait juste au-dessus.
        _espaces = await _espaces_gms()
        _cherche = name.strip().lower()
        for e in _espaces:
            if str(e.get("name") or "").strip().lower() == _cherche:
                tid = str(e["id"])
                ids = await asyncio.to_thread(gms.report_link_ids, tid, None,
                                              None, True)
                if ids is None:
                    return None, ("❌ Impossible de lister les liens de "
                                  f"**{e['name']}** (GetMySocial injoignable). "
                                  "Réessaie dans un instant.")
                return {"team_id": tid, "identity": None, "group_id": None,
                        "tout": True, "group_name": e["name"], "ws": e["name"],
                        "ambig": "", "n": len(ids)}, None
        ident = name.lower()
        group_name = name[0].upper() + name[1:]  # hybride -> Hybride (groupes capitalisés)

        def _ws_label(tid):
            if tid == getattr(gms, "THREADS_US_TID", None):
                return "Threads US"
            if tid == getattr(gms, "MARCHE_FRANCAIS_TID", None):
                return "marché FR"
            return str(tid)

        team_id = group_id = identity = None
        ambig = ""
        suffix = getattr(gms, "_SHORTCODE_SUFFIX", {}).get(ident)
        pref_team = getattr(gms, "IDENTITY_TEAM", {}).get(ident)
        if suffix and pref_team:
            # Identité connue (ex: hybride) -> workspace préféré + énumération par
            # suffixe `…secret` via la CLÉ API (insensible à l'expiration du cookie).
            team_id, identity = pref_team, ident
        else:
            # Groupe arbitraire -> résolution par nom de groupe (cookie de session).
            order = list(getattr(gms, "KNOWN_TEAMS", ()))
            if pref_team and pref_team in order:
                order.remove(pref_team)
                order.insert(0, pref_team)
            matches = []
            for tid in order:
                g = await asyncio.to_thread(gms.group_id_by_name, tid, group_name)
                if g:
                    matches.append((tid, g))
            if not matches:
                # On NOMME ce qui existe au lieu de laisser chercher : un
                # « introuvable » sec envoie soupçonner le cookie alors que le
                # nom tapé n'est simplement pas celui d'un groupe.
                _dispo = ", ".join(f"**{e['name']}**" for e in _espaces[:8])
                return None, (
                    f"❌ « **{group_name}** » ne correspond à aucun groupe.\n"
                    + (f"Workspaces disponibles : {_dispo}.\n" if _dispo else "")
                    + "Choisis-en un **dans la liste** du champ `groupe` plutôt "
                      "que de le taper.\n"
                      "_(Si tu visais bien un groupe et non un workspace, le "
                      "cookie de session GMS du VPS est peut-être expiré.)_")
            team_id, group_id = matches[0]
            if len(matches) > 1:
                ambig = (f"\n⚠️ Un groupe « {group_name} » existe dans **{len(matches)}** workspaces "
                         f"— j'ai pris **{_ws_label(team_id)}**.")
        ids = await asyncio.to_thread(gms.report_link_ids, team_id, identity, group_id)
        if ids is None:
            return None, ("❌ Impossible de lister les liens (API/cookie GMS injoignable). "
                          "Réessaie dans un instant.")
        return {"team_id": team_id, "identity": identity, "group_id": group_id,
                "group_name": group_name, "ws": _ws_label(team_id),
                "ambig": ambig, "n": len(ids)}, None

    @app_commands.command(
        name="reportclicknow",
        description="[OWNER] Poste MAINTENANT un report complet des clics (snapshot)",
    )
    @app_commands.describe(groupe="Workspace GetMySocial a suivre (choisis dans la liste)")
    @app_commands.autocomplete(groupe=_ac_groupe)
    async def reportclicknow(self, interaction: discord.Interaction, groupe: str = None):
        if not await self._is_owner(interaction.user.id):
            await interaction.response.send_message("Owner only.", ephemeral=True)
            return
        if interaction.guild is None:
            await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            import gms  # noqa: F401 (vérifie juste que le module est dispo)
        except Exception as e:
            await interaction.followup.send(f"❌ Module GMS indispo : {e}", ephemeral=True)
            return
        data, err = await self._resolve_report_group(interaction.guild, groupe)
        if err:
            await interaction.followup.send(err, ephemeral=True)
            return
        emb = await self._build_group_report({
            "team_id": data["team_id"], "group_id": data["group_id"],
            "identity": data["identity"], "group_name": data["group_name"],
        })
        if emb is None:
            await interaction.followup.send(
                "❌ GMS injoignable pour l'instant — réessaie dans un instant.", ephemeral=True)
            return
        try:
            await interaction.channel.send(embed=emb)
        except Exception as e:
            await interaction.followup.send(f"❌ Envoi impossible ici : {e}", ephemeral=True)
            return
        await interaction.followup.send(
            f"✅ Report complet **{data['group_name']}** posté ici ({data['n']} lien(s)).{data['ambig']}",
            ephemeral=True)


async def setup(bot):
    await bot.add_cog(ClickRecap(bot))
