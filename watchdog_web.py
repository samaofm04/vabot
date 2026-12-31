"""Watchdog dans le bot : les conversations sans reponse, lues par l'API MyPuls.

CE QUE C'EST. Le projet MyPuls Watchdog (paquet `mypuls_watchdog/`, copie du
projet du meme nom) releve chaque minute, pour chaque modele, la liste des
conversations ou le fan a ecrit en dernier, et prepare un rappel au chatteur
quand l'attente depasse sept minutes. Ici il tourne a cote du tableau de bord,
la ou se trouvent les cles : elles ne quittent pas le serveur.

IL NE DOIT RIEN GENER DE CE QUI TOURNE DEJA. C'est la consigne du proprietaire,
et tout ce fichier en decoule :

- un seul fil, en arriere-plan, qui demarre 90 s apres le bot ; une panne y
  reste enfermee (journal + reprise), elle ne remonte jamais au bot ni au site ;
- le trousseau reste celui du tableau de bord : Watchdog ne prend JAMAIS une
  cle que le site a mise au repos ou qu'il sait fautive, et se limite a
  `max_requests_per_minute` appels par minute toutes cles confondues. Quand le
  quota manque, il declare un trou de couverture au lieu d'insister ;
- uniquement des lectures (GET) chez MyPuls ;
- ses donnees vivent dans `data/watchdog/`, a part ;
- un fichier `data/watchdog/arret` (ou le bouton de la page) l'arrete net.

LES ALERTES. A sept minutes, le chatteur est alerte dans le salon des chatteurs
et le manager est notifie dans le sien : deux salons, deux textes. Le manager
demande son rapport dans Discord (commande /rapport ou boutons), Discord
appelant alors /watchdog/interactions (cf. watchdog_discord.py).
Par defaut c'est une SIMULATION : les textes sont ranges dans la base et
montres sur la page, rien ne sort du serveur. Un envoi reel passe par un bot
Discord DEDIE (pas celui de l'agence) dont le proprietaire colle lui-meme le
jeton sur la page ; il choisit ensuite le mode « test » (seuls le salon du
manager et un compte de test recoivent quelque chose) puis « reel ». Le jeton
vit dans `data/watchdog/discord.json`, n'est jamais rendu par une page ni
ecrit dans un journal.

LE CONTENU DES MESSAGES N'EST JAMAIS GARDE : le client l'ecarte a la reception.
"""
import html as _html
import json
import os
import re
import sqlite3
import threading

import watchdog_da
import time
from pathlib import Path

DOSSIER = Path("data") / "watchdog"
BASE = DOSSIER / "agence.sqlite"
REGLAGES = DOSSIER / "config.json"
DRAPEAU_ARRET = DOSSIER / "arret"
#: Le jeton du bot Discord dedie. Hors git (data/), jamais rendu, jamais journalise.
DISCORD = DOSSIER / "discord.json"
#: Ce que le proprietaire a choisi sur la page : mode, salon du manager, compte de test, coupe-circuit.
ENVOI = DOSSIER / "envoi.json"
#: Nom sous lequel les actions faites depuis la page sont inscrites au journal de Watchdog.
ACTEUR = "site"
MODES = {"simulation": "Simulation", "test": "Test", "reel": "Réel"}

#: Laisser le bot et le site finir de demarrer avant le premier appel.
DELAI_DEMARRAGE_S = 90

#: Plafond d'appels par minute, toutes cles confondues. Se regle dans config.json.
#:
#: MESURE DU 17/12/2026, premiere mise en service : 13 modeles suivis, 11 cles
#: qui sont 11 comptes. Il faut par minute 13 releves, 5 a 6 lectures de
#: membres (une par compte toutes les deux minutes), les preuves de reponse et
#: les relectures avant rappel : 35 a 45 appels. A 30, vingt releves sur
#: soixante-cinq tombaient en « budget » et la sonde des formes n'aboutissait
#: pas. A 60, tout passait (budget restant mesure : 33).
#:
#: DEPUIS LE SUIVI DE « QUI TRAVAILLE » : une lecture des messages envoyes par
#: modele et par minute, soit 13 appels de plus. 90 garde la meme marge, et
#: reste un septieme de ce que le trousseau autorise (11 x 60). Le plafond PAR
#: CLE ci-dessous ne change pas : c'est lui qui protege le tableau de bord.
APPELS_PAR_MINUTE = 90
#: Valeurs d'usine des versions precedentes, ecrites au premier demarrage :
#: personne ne les a choisies, on les remplace une fois.
ANCIENS_PLAFONDS = (30, 60)

#: Et par cle : 12 des 60 appels par minute que MyPuls accorde a chacune. Le
#: plafond global ne protege pas un trousseau d'une seule cle.
APPELS_PAR_CLE = 12

_VERROU = threading.Lock()
_STOP = threading.Event()
_ETAT = {"fil": None, "raison": "pas encore démarré", "demarre": 0.0, "cycles": 0,
         "dernier_cycle": 0.0, "pannes": 0, "derniere_panne": "", "formes": None,
         "client": None, "collecteur": None, "mode": "simulation"}


# ---------------------------------------------------------------------------
# Le trousseau du site, vu par Watchdog
# ---------------------------------------------------------------------------

def _cles():
    """Les cles du tableau de bord, avec ce que le site sait de chacune."""
    import mypuls
    maintenant, sortie = time.time(), []
    for c in mypuls._cles_brutes():
        html_suite = (int(c.get("html_suite") or 0) >= mypuls.SEUIL_HTML
                      and maintenant - float(c.get("html_ts") or 0) <= mypuls.PAUSE_HTML_S)
        sortie.append({
            "id": c.get("id"), "token": c.get("token"),
            # Une creatrice n'est visible que par les cles de SON compte.
            "account": c.get("compte") or "",
            "rest_until": c.get("repos_jusqua") or 0,
            "faulty": "refusée" in str(c.get("derniere_erreur") or "") or html_suite,
        })
    return sortie


def _noter(cle_id, evenement, attente):
    """Prevenir le site de ce que Watchdog a vu, comme le ferait api_get.

    Un 429 pris ici doit mettre la cle au repos POUR LE SITE AUSSI, sinon il
    la retaperait aussitot. Un succes n'ecrit rien : il s'ajoute au compteur
    en memoire, que la prochaine ecriture utile du site emportera.
    """
    try:
        import mypuls
        if evenement == "ok":
            mypuls._noter_cle(cle_id, compter=True)
        elif evenement == "rate_limited":
            mypuls._noter_cle(cle_id, repos_s=max(1.0, min(300.0, float(attente or 60))),
                              erreur="quota atteint (429)")
        elif evenement == "not_json":
            mypuls._noter_cle(cle_id, html=True,
                              erreur="MyPuls a répondu par une page web (répartiteur ?)")
        elif evenement == "unauthorized":
            mypuls._noter_cle(cle_id, ok=False, erreur="clé refusée (401)")
        # « forbidden » : la cle est bonne, la creatrice n'est pas dans son
        # perimetre. Rien a reprocher a la cle.
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Reglages et verrou
# ---------------------------------------------------------------------------

def _configuration():
    from mypuls_watchdog import config as reglages
    DOSSIER.mkdir(parents=True, exist_ok=True)
    if REGLAGES.exists():
        configuration = reglages.load(REGLAGES)
        if configuration.max_requests_per_minute in ANCIENS_PLAFONDS:
            configuration.max_requests_per_minute = APPELS_PAR_MINUTE
            reglages.save(REGLAGES, configuration)
        return configuration
    configuration = reglages.Config(agency="youl4b", max_requests_per_minute=APPELS_PAR_MINUTE)
    reglages.save(REGLAGES, configuration)
    return configuration


# ---------------------------------------------------------------------------
# Les alertes : simulation, test, reel
# ---------------------------------------------------------------------------

def _chiffres_seuls(valeur):
    """Un identifiant Discord est un nombre de 15 a 22 chiffres. Tout le reste est refuse."""
    valeur = str(valeur or "").strip()
    return valeur if valeur.isdigit() and 15 <= len(valeur) <= 22 else ""


def _envoi():
    """Les choix du proprietaire. Sans fichier, ou fichier abime : simulation, rien ne sort.

    Le mode ne vient jamais de la copie .prev : elle disait encore « reel », et effacer
    le fichier pour couper rallumait les alertes aux chatteurs. Les salons, le compte de
    test et le coupe-circuit en sont repris (un coupe-circuit coupe y reste coupe)."""
    import safe_json
    brut = safe_json.load_reglages(ENVOI)
    brut = brut if isinstance(brut, dict) else {}
    mode = brut.get("mode")
    # isinstance d'abord : une liste a la place du mot faisait planter le tour, et le
    # collecteur gardait son ancien canal, donc « reel »
    return {"mode": mode if isinstance(mode, str) and mode in MODES else "simulation",
            "salon": _chiffres_seuls(brut.get("salon")), "salon_nom": str(brut.get("salon_nom") or "")[:80],
            # Une section de managers par plateforme ; le salon ci-dessus sert de salon commun (ou de repli).
            "salon_mym": _chiffres_seuls(brut.get("salon_mym")),
            "salon_mym_nom": str(brut.get("salon_mym_nom") or "")[:80],
            "salon_of": _chiffres_seuls(brut.get("salon_of")),
            "salon_of_nom": str(brut.get("salon_of_nom") or "")[:80],
            "chatteurs": _chiffres_seuls(brut.get("chatteurs")),
            "chatteurs_nom": str(brut.get("chatteurs_nom") or "")[:80],
            "test": _chiffres_seuls(brut.get("test")),
            # Le coupe-circuit : faux = plus rien ne part ni ne se simule, les episodes continuent.
            "envois": brut.get("envois") is not False}


def _ecrire_envoi(**changements):
    import safe_json
    envoi = _envoi()
    envoi.update(changements)
    DOSSIER.mkdir(parents=True, exist_ok=True)
    safe_json.write(ENVOI, envoi)
    return envoi


def _bot():
    """Le bot dedie : {token, nom, id}. Vide tant que le proprietaire n'a rien colle."""
    import safe_json
    brut = safe_json.load(DISCORD, default={})
    brut = brut if isinstance(brut, dict) else {}
    cle = str(brut.get("cle_publique") or "").strip().lower()
    return {"token": str(brut.get("token") or ""), "nom": str(brut.get("nom") or "")[:80],
            "id": _chiffres_seuls(brut.get("id")),
            # La cle PUBLIQUE de l'application : elle sert a verifier que c'est bien Discord qui appelle.
            "cle_publique": cle if len(cle) == 64 and all(c in "0123456789abcdef" for c in cle) else ""}


#: Les sections de managers : champ de la page -> (titre, plateformes couvertes ; None = toute l'agence).
SECTIONS = {"salon": ("salon commun des managers", None),
            "salon_mym": ("salon des managers MYM", ("mym",)),
            "salon_of": ("salon des managers OnlyFans", ("onlyfans",))}


def _salons_manager(envoi):
    """{identifiant du salon: plateformes dont il repond}. Le rapport et l'effacement suivent ce decoupage."""
    return {envoi[champ]: plateformes for champ, (_titre, plateformes) in SECTIONS.items() if envoi[champ]}


def _managers_couverts(envoi):
    """Vrai si chaque plateforme a un salon de managers : le commun, ou les deux sections."""
    return bool(envoi["salon"] or (envoi["salon_mym"] and envoi["salon_of"]))


def _mode_applique(envoi, bot):
    """Le mode reellement en vigueur : sans jeton ou sans salon de managers, on reste en simulation."""
    if envoi["mode"] != "simulation" and bot["token"] and _managers_couverts(envoi):
        return envoi["mode"]
    return "simulation"


def _appliquer(configuration, envoi, mode):
    """Traduit le mode en reglages de Watchdog. UNE seule table : le collecteur et le bilan lisent la meme."""
    if envoi["salon"]:
        salon = "channel:" + envoi["salon"]
    else:
        # « 0 » : salon commun pas encore choisi. En simulation on montre quand meme les notifications ;
        # en vrai, les deux sections couvrent tout (cf. _managers_couverts) et il n'y a pas de salon commun.
        salon = "channel:0" if mode == "simulation" else None
    sections = {plateforme: "channel:" + envoi[champ] for champ, plateforme in
                (("salon_mym", "mym"), ("salon_of", "onlyfans")) if envoi[champ]}
    if envoi["chatteurs"]:
        chatteurs = "channel:" + envoi["chatteurs"]
    else:
        # Pas de salon des chatteurs : en simulation on montre quand meme leurs alertes (salon fictif « 1 »),
        # en vrai on retombe sur le message prive au chatteur lie.
        chatteurs = "channel:1" if mode == "simulation" else None
    configuration.channel = "simulation" if mode == "simulation" else "discord"
    configuration.manager_channel = salon
    configuration.manager_channels_by_platform = sections
    configuration.chatter_channel = chatteurs
    if mode == "test":
        # Tant que cette liste n'est pas vide, RIEN ne part vers un autre destinataire.
        configuration.allowed_recipients = ([s for s in [salon, *sections.values(), chatteurs] if s]
                                            + (["user:" + envoi["test"]] if envoi["test"] else []))
    else:
        configuration.allowed_recipients = []
    return configuration


def _date_fichier(chemin):
    try:
        return chemin.stat().st_mtime_ns
    except OSError:
        return 0


def _discord(bot, methode, chemin, corps=None):
    """Un appel a Discord avec le bot dedie. Rend (code, donnees) ; (0, {}) si le reseau ne repond pas."""
    from mypuls_watchdog.delivery import DeliveryFailed, DeliveryUncertain, DiscordChannel
    try:
        return DiscordChannel(bot["token"])._call(methode, chemin, corps)
    except (DeliveryFailed, DeliveryUncertain):
        return 0, {}


def _prendre_verrou():
    """Un seul collecteur par dossier, meme si deux processus chargent le site.

    Deux collecteurs doubleraient les appels a MyPuls et se disputeraient la
    base. Le verrou tient tant que le fichier reste ouvert.
    """
    DOSSIER.mkdir(parents=True, exist_ok=True)
    fichier = open(DOSSIER / "verrou", "a+")
    try:
        if os.name == "nt":
            import msvcrt
            fichier.seek(0)
            msvcrt.locking(fichier.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fichier.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fichier.close()
        return None
    return fichier


# ---------------------------------------------------------------------------
# La forme reelle de l'API (jamais son contenu)
# ---------------------------------------------------------------------------

def _types(ligne):
    return {str(k): type(v).__name__ for k, v in sorted(ligne.items())} if isinstance(ligne, dict) else {}


def _gabarit(valeur):
    """« 2026-12-17T14:03:00+01:00 » devient « 9999-99-99T99:99:99+99:99 » : le format, pas la date."""
    return re.sub(r"\d", "9", valeur)[:40] if isinstance(valeur, str) else type(valeur).__name__


def _sonder(client, moteur, configuration):
    """Compare l'API reelle a ce que Watchdog suppose. Une fois par demarrage.

    NE GARDE QUE LA STRUCTURE : noms des champs, types, formats de date, noms
    des roles, decomptes. Aucun nom de personne, aucun texte, aucun identifiant.
    """
    formes, maintenant = {"releve": time.time()}, time.time()

    def essai(nom, fonction):
        try:
            formes[nom] = fonction()
        except Exception as probleme:
            formes[nom] = {"erreur": getattr(probleme, "code", type(probleme).__name__)}

    def lignes(donnees):
        liste = donnees.get("data") if isinstance(donnees, dict) else None
        return [l for l in liste if isinstance(l, dict)] if isinstance(liste, list) else []

    def session():
        d = client._get("session")
        roles = d.get("roles") if isinstance(d.get("roles"), list) else []
        return {"champs": _types(d), "roles": sorted({str(r) for r in roles})[:10]}

    def createurs():
        l = lignes(client._get("creators"))
        plateformes = {}
        for c in l:
            cle = "%s/%s" % (c.get("platform"), "actif" if c.get("active") else "inactif")
            plateformes[cle] = plateformes.get(cle, 0) + 1
        return {"champs": _types(l[0]) if l else {}, "par_plateforme": plateformes}

    def membres():
        l = lignes(client._get("users"))
        rattachements = [c for m in l for c in (m.get("creators") or []) if isinstance(c, dict)]
        return {"champs": _types(l[0]) if l else {}, "nombre": len(l),
                "champs_rattachement": _types(rattachements[0]) if rattachements else {},
                "roles": sorted({str(r) for c in rattachements for r in (c.get("roles") or [])})[:15],
                "format_activite": sorted({_gabarit(m.get("last_activity_at")) for m in l})[:4],
                "actifs": sum(1 for m in l if m.get("is_active_now") is True)}

    essai("session", session)
    essai("createurs", createurs)
    essai("membres", membres)

    echantillon = {}

    def sans_reponse():
        from mypuls_watchdog.api import iso
        vus = []
        for createur in moteur.watched_creators()[:4]:
            identifiant = createur["creator_id"]
            d = client._get("creators/%d/conversations/unanswered" % identifiant,
                            {"since": iso(maintenant - configuration.window_hours * 3600),
                             "page": 1, "per_page": 200})
            l = lignes(d)
            pagination = d.get("pagination") if isinstance(d.get("pagination"), dict) else {}
            vus.append({"lignes": len(l), "champs": _types(l[0]) if l else {},
                        "format_date": sorted({_gabarit(x.get("last_fan_message_at")) for x in l})[:4],
                        "pagination": _types(pagination),
                        "cles": sorted(str(k) for k in d.keys())[:12]})
            avec_fan = [x for x in l if isinstance(x.get("fan_id"), int)]
            if avec_fan and not echantillon:
                echantillon.update(createur=identifiant, fan=avec_fan[0]["fan_id"])
            if l:
                break
        return vus

    def conversation():
        d = client._get("creators/%d/fans/%d/messages" % (echantillon["createur"], echantillon["fan"]),
                        {"limit": 10})
        l = lignes(d)
        dates = [str(x.get("at")) for x in l]
        ordre = ("croissant" if dates == sorted(dates) else
                 "décroissant" if dates == sorted(dates, reverse=True) else "mêlé")
        return {"lignes": len(l), "champs": _types(l[0]) if l else {},
                "format_date": sorted({_gabarit(x.get("at")) for x in l})[:4],
                "sens": sorted({str(x.get("from")) for x in l}), "ordre": ordre if len(l) > 1 else "indéterminé",
                "avec_auteur": sum(1 for x in l if isinstance(x.get("sender_user_id"), int)),
                "cles": sorted(str(k) for k in d.keys())[:12]}

    def messages_equipe():
        from mypuls_watchdog.api import iso
        d = client._get("team/messages", {"creator": echantillon["createur"], "chatter": "all", "type": "all",
                                          "start": iso(maintenant - 1800), "end": iso(maintenant + 60),
                                          "page": 1, "per_page": 200})
        l = lignes(d)
        recents = sorted(str(x.get("sent_at")) for x in l)
        return {"lignes": len(l), "champs": _types(l[0]) if l else {},
                "format_date": sorted({_gabarit(x.get("sent_at")) for x in l})[:4],
                "avec_auteur": sum(1 for x in l if isinstance(x.get("sender_user_id"), int)),
                "avec_fan": sum(1 for x in l if isinstance(x.get("fan_id"), int)),
                # De combien le dernier message connu de cette route est en retard sur l'horloge.
                "retard_du_plus_recent_s": _retard(recents[-1], maintenant) if recents else None,
                "cles": sorted(str(k) for k in d.keys())[:12]}

    essai("sans_reponse", sans_reponse)
    if echantillon:
        essai("conversation", conversation)
        essai("messages_equipe", messages_equipe)
    return formes


def _sonde_a_refaire(formes):
    """Vrai tant que la sonde n'a pas tout lu : jamais faite, ou une partie en erreur, ou sans echantillon."""
    if not isinstance(formes, dict):
        return True
    for nom in ("session", "createurs", "membres", "sans_reponse", "conversation", "messages_equipe"):
        partie = formes.get(nom)
        if partie is None or (isinstance(partie, dict) and partie.get("erreur")):
            return True
    return False


def _retard(date_texte, maintenant):
    from mypuls_watchdog.api import parse_time
    moment = parse_time(date_texte)
    return None if moment is None else round(maintenant - moment)


# ---------------------------------------------------------------------------
# Le fil de collecte
# ---------------------------------------------------------------------------

def _boucle():
    if _STOP.wait(DELAI_DEMARRAGE_S):
        return
    verrou = moteur = None
    try:
        import mypuls
        if DRAPEAU_ARRET.exists():
            _ETAT["raison"] = "arrêté (fichier data/watchdog/arret)"
            return
        if not mypuls.api_configured():
            _ETAT["raison"] = "aucune clé d'API MyPuls dans les Réglages"
            return
        verrou = _prendre_verrou()
        if verrou is None:
            _ETAT["raison"] = "un autre processus collecte déjà"
            return
        from mypuls_watchdog.collector import Collector
        from mypuls_watchdog.delivery import DiscordChannel, SimulationChannel
        from mypuls_watchdog.engine import Engine
        from mypuls_watchdog.keyring import KeyringClient

        configuration = _configuration()
        moteur = Engine(str(BASE), configuration)
        client = KeyringClient(_cles, note=_noter, timeout=15, per_key_per_minute=APPELS_PAR_CLE,
                               max_per_minute=configuration.max_requests_per_minute)
        # Simulation au depart : rien ne sort du serveur tant que le proprietaire
        # n'a pas choisi autre chose sur la page (relu a chaque tour, ci-dessous).
        collecteur = Collector(moteur, client, SimulationChannel(moteur))
        _ETAT.update(client=client, collecteur=collecteur, raison="en marche", demarre=time.time())
        derniere_purge = derniere_sonde = 0.0
        sondes = 0
        reglages_lus = None
        while not _STOP.is_set():
            debut = time.time()
            if DRAPEAU_ARRET.exists():
                _ETAT["raison"] = "arrêté (fichier data/watchdog/arret)"
                break
            try:
                # LES CHOIX DE LA PAGE s'appliquent ici, au tour suivant, sans
                # redemarrer : la page ecrit deux fichiers, ce fil les relit quand
                # ils changent. La page ne touche donc jamais au collecteur.
                signature = (_date_fichier(ENVOI), _date_fichier(DISCORD))
                if signature != reglages_lus:
                    envoi, bot = _envoi(), _bot()
                    mode = _mode_applique(envoi, bot)
                    _appliquer(configuration, envoi, mode)
                    collecteur.channel = (SimulationChannel(moteur) if mode == "simulation"
                                          else DiscordChannel(bot["token"]))
                    if moteur.sends_enabled() != envoi["envois"]:
                        moteur.set_sends(envoi["envois"], ACTEUR)
                    _ETAT["mode"] = mode
                    reglages_lus = signature
                # LA SONDE PASSE AVANT LE RELEVE, et seulement s'il reste de la
                # marge. Lancee apres, elle trouvait le budget de la minute deja
                # depense et rendait « budget » partout — sans jamais reessayer,
                # puisqu'un resultat, meme vide, etait tenu pour acquis.
                if (_sonde_a_refaire(_ETAT["formes"]) and sondes < 6 and debut - derniere_sonde >= 120
                        and client.budget_left() >= 15 and moteur.watched_creators()):
                    sondes, derniere_sonde = sondes + 1, debut
                    _ETAT["formes"] = _sonder(client, moteur, configuration)
                collecteur.cycle(poll=debut - collecteur._polled_at >= configuration.poll_interval_seconds)
                _ETAT["cycles"] += 1
                _ETAT["dernier_cycle"] = time.time()
                if debut - derniere_purge > 6 * 3600:
                    moteur.prune(debut)
                    derniere_purge = debut
            except Exception as probleme:
                # UNE PANNE RESTE ICI. On la note, on souffle, on reprend : le
                # bot et le site ne doivent jamais en entendre parler.
                _ETAT["pannes"] += 1
                _ETAT["derniere_panne"] = "%s : %s" % (type(probleme).__name__, str(probleme)[:160])
                print("[watchdog] panne de cycle : %s" % _ETAT["derniere_panne"], flush=True)
                if _STOP.wait(60):
                    break
            _STOP.wait(max(1.0, configuration.tick_seconds - (time.time() - debut)))
        else:
            _ETAT["raison"] = "arrêté"
    except Exception as probleme:
        _ETAT["raison"] = "démarrage impossible : %s : %s" % (type(probleme).__name__, str(probleme)[:160])
        print("[watchdog] %s" % _ETAT["raison"], flush=True)
    finally:
        _ETAT.update(client=None, collecteur=None)
        for ressource in (moteur, verrou):
            try:
                if ressource is not None:
                    ressource.close()
            except Exception:
                pass
        with _VERROU:
            _ETAT["fil"] = None


def demarrer():
    """Lance le fil s'il ne tourne pas. Sans effet si une variable d'environnement l'interdit."""
    if os.environ.get("WATCHDOG", "1").strip() in ("0", "off", "non"):
        _ETAT["raison"] = "désactivé (variable WATCHDOG)"
        return False
    ancien = _ETAT["fil"]
    if ancien is not None and ancien.is_alive() and _STOP.is_set():
        # Un arret vient d'etre demande : laisser le fil finir son tour avant
        # d'en lancer un autre, sinon deux collecteurs se croiseraient.
        ancien.join(timeout=30)
    with _VERROU:
        if _ETAT["fil"] is not None and _ETAT["fil"].is_alive():
            return False
        _STOP.clear()
        _ETAT.update(raison="démarrage dans %d s" % DELAI_DEMARRAGE_S, formes=None)
        _ETAT["fil"] = threading.Thread(target=_boucle, name="watchdog", daemon=True)
        _ETAT["fil"].start()
    return True


def arreter():
    _STOP.set()


# ---------------------------------------------------------------------------
# Ce qu'on en lit
# ---------------------------------------------------------------------------

def _lecture():
    """Connexion en lecture seule : une page qui s'affiche ne doit jamais retenir le collecteur."""
    if not BASE.exists():
        return None
    connexion = sqlite3.connect("file:%s?mode=ro" % BASE.as_posix(), uri=True, timeout=5)
    connexion.row_factory = sqlite3.Row
    return connexion


def chiffres():
    """L'etat en CHIFFRES seulement : aucun nom de modele, de fan ou de chatteur.

    C'est ce que rend la porte du parc. On y lit si Watchdog tourne, ce qu'il
    couvre et ce que l'API renvoie vraiment, sans rien apprendre des personnes.
    """
    maintenant = time.time()
    fil = _ETAT["fil"]
    etat = {"ok": True, "en_marche": bool(fil is not None and fil.is_alive() and _ETAT["collecteur"]),
            "raison": _ETAT["raison"], "cycles": _ETAT["cycles"], "pannes": _ETAT["pannes"],
            "derniere_panne": _ETAT["derniere_panne"],
            "depuis_s": round(maintenant - _ETAT["demarre"]) if _ETAT["demarre"] else None,
            "dernier_cycle_il_y_a_s": round(maintenant - _ETAT["dernier_cycle"]) if _ETAT["dernier_cycle"] else None,
            "arret_demande": DRAPEAU_ARRET.exists(), "formes": _ETAT["formes"]}
    try:
        envoi, bot = _envoi(), _bot()
        # Des oui/non seulement : ni jeton, ni identifiant de salon, ni nom de bot.
        etat["alertes"] = {"mode_demande": envoi["mode"], "mode_applique": _ETAT["mode"],
                           "bot_enregistre": bool(bot["token"]), "salon_manager_choisi": bool(envoi["salon"]),
                           "section_mym_choisie": bool(envoi["salon_mym"]),
                           "section_onlyfans_choisie": bool(envoi["salon_of"]),
                           "effacements": _ETAT.get("effacements", 0),
                           "assistant": _chiffres_assistant(),
                           "salon_chatteurs_choisi": bool(envoi["chatteurs"]),
                           "cle_des_interactions": bool(bot["cle_publique"]),
                           "rapports_demandes": _ETAT.get("rapports", 0),
                           "interactions_refusees": _ETAT.get("refus", 0),
                           "compte_de_test_choisi": bool(envoi["test"]), "coupe_circuit": not envoi["envois"]}
    except Exception as probleme:
        etat["alertes"] = {"erreur": type(probleme).__name__}
    client, collecteur = _ETAT["client"], _ETAT["collecteur"]
    if client is not None:
        etat["appels"] = dict(client.counters, budget_restant=client.budget_left(),
                              plafond_par_minute=client.max_per_minute, comptes=len(client.accounts()),
                              # Comptes jamais lus, par raison (cle fautive, au repos...) : sans adresse.
                              comptes_laisses_de_cote=sorted(client.skipped.values()))
    if collecteur is not None:
        etat["erreurs"] = dict(collecteur.errors)
    try:
        import mypuls
        etat["cles"] = len(mypuls._cles_brutes())
    except Exception:
        etat["cles"] = None
    connexion = _lecture()
    if connexion is None:
        etat["base"] = "absente"
        return etat
    try:
        def groupes(requete, *parametres):
            return {str(l[0]): l[1] for l in connexion.execute(requete, parametres)}
        heure = maintenant - 3600
        etat["episodes"] = groupes("SELECT state, COUNT(*) FROM episodes GROUP BY state")
        etat["ancres"] = groupes("SELECT anchor_basis, COUNT(*) FROM episodes GROUP BY anchor_basis")
        etat["reponses"] = groupes("SELECT COALESCE(response_author_basis, response_basis, 'sans'), COUNT(*) "
                                   "FROM episodes WHERE state='answered' GROUP BY 1")
        etat["decisions"] = groupes("SELECT decision || COALESCE(':' || reason, ''), COUNT(*) "
                                    "FROM occurrences GROUP BY 1")
        etat["cibles"] = groupes("SELECT COALESCE(target_basis, 'aucune'), COUNT(*) FROM occurrences GROUP BY 1")
        etat["corrections"] = groupes("SELECT correction, COUNT(*) FROM occurrences "
                                      "WHERE correction IS NOT NULL GROUP BY 1")
        etat["envois"] = groupes("SELECT state, COUNT(*) FROM outbox GROUP BY state")
        etat["releves_1h"] = groupes("SELECT status || COALESCE(':' || error, ''), COUNT(*) FROM polls "
                                     "WHERE started_at>=? GROUP BY 1", heure)
        etat["trous_de_couverture"] = connexion.execute("SELECT COUNT(*) FROM coverage_gaps").fetchone()[0]
        etat["membres"] = dict(connexion.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(active_now), 0) AS actifs, "
            "COALESCE(SUM(is_owner), 0) AS proprietaires FROM members WHERE present=1").fetchone())
        etat["liaisons"] = connexion.execute("SELECT COUNT(*) FROM links WHERE revoked_at IS NULL").fetchone()[0]
        etat["envois_actifs"] = (connexion.execute(
            "SELECT value FROM meta WHERE key='sends_enabled'").fetchone() or ["0"])[0] == "1"
        createurs = []
        for c in connexion.execute("SELECT creator_id, platform, active FROM creators ORDER BY creator_id"):
            dernier = connexion.execute(
                "SELECT finished_at, row_count FROM polls WHERE creator_id=? AND status='ok' "
                "ORDER BY started_at DESC LIMIT 1", (c["creator_id"],)).fetchone()
            createurs.append({
                "plateforme": c["platform"], "actif": bool(c["active"]),
                "dernier_bon_releve_il_y_a_s": round(maintenant - dernier["finished_at"]) if dernier else None,
                "sans_reponse_au_dernier_releve": dernier["row_count"] if dernier else None,
                "ouverts": connexion.execute("SELECT COUNT(*) FROM episodes WHERE creator_id=? AND state='open'",
                                             (c["creator_id"],)).fetchone()[0]})
        etat["createurs"] = createurs
        # En dernier : ces deux lectures touchent ce que la version precedente
        # de la base n'avait pas. Si elles echouent, tout ce qui precede est deja rendu.
        etat["decisions_par_regle"] = groupes("SELECT rule || ':' || decision || COALESCE(':' || reason, ''), "
                                              "COUNT(*) FROM occurrences GROUP BY 1")
        # Ce que MyPuls dit du « non lu », sur les conversations ouvertes puis sur toutes. Si tout est « inconnu »,
        # l'API ne renseigne pas ce champ et la marque « vue / pas ouverte » ne s'affichera nulle part.
        lu = ("SELECT CASE WHEN unread IS NULL THEN 'inconnu' WHEN unread THEN 'non_lue' ELSE 'vue' END, COUNT(*) "
              "FROM episodes %s GROUP BY 1")
        etat["non_lu_ouvertes"] = groupes(lu % "WHERE state='open'")
        etat["non_lu_toutes"] = groupes(lu % "")
        etat["au_travail_15_min"] = connexion.execute(
            "SELECT COUNT(DISTINCT user_id) FROM activity WHERE last_sent_at>=?", (maintenant - 900,)).fetchone()[0]
        # Ce que les extensions lisent dans MyPuls. « sur_attentes_ouvertes » a zero alors qu'il y a des
        # assignations : les numeros de fan de la page ne sont pas ceux de l'API, la lecture ne sert a rien.
        try:
            lu = connexion.execute(
                "SELECT COUNT(*), SUM(a.user_id IS NOT NULL), MAX(a.seen_at), SUM(EXISTS(SELECT 1 FROM episodes e "
                "WHERE e.state='open' AND e.creator_id=a.creator_id AND e.fan_id=a.fan_id)) "
                "FROM assistant_assignments a WHERE a.seen_at>=?", (maintenant - 86400,)).fetchone()
            etat["capteur"] = {
                "assignations_lues_24h": lu[0], "dont_membre_reconnu": lu[1] or 0,
                "sur_attentes_ouvertes": lu[3] or 0,
                "derniere_lecture_il_y_a_s": None if lu[2] is None else int(maintenant - lu[2]),
                "chatteurs_dont_on_sait_le_modele": connexion.execute(
                    "SELECT COUNT(DISTINCT user_id) FROM assistant_watching WHERE seen_at>=?",
                    (maintenant - 180,)).fetchone()[0],
                "navigateurs_sous_un_autre_compte": connexion.execute(
                    "SELECT COUNT(*) FROM assistant_web_ids").fetchone()[0]}
            try:
                # Les fans dont l'extension a vu passer un message dans l'heure (un nombre, rien d'autre).
                etat["capteur"]["fans_suivis_en_direct_1h"] = connexion.execute(
                    "SELECT COUNT(*) FROM assistant_live WHERE fan_seen>=? OR reply_seen>=?",
                    (maintenant - 3600, maintenant - 3600)).fetchone()[0]
            except sqlite3.Error:
                etat["capteur"]["fans_suivis_en_direct_1h"] = None      # base d'avant la lecture des messages
            try:
                # Les relais releves sur 24 h, par nature (reponse a la place d'un collegue, assignation reprise ou
                # retiree) et, pour les reponses, selon que l'assigne etait en shift. Des nombres, aucun nom.
                etat["capteur"]["relais_24h"] = {
                    "%s%s" % (ligne[0], "" if ligne[0] != "reply" else "_assigne_en_shift" if ligne[1] else "_assigne_absent"): ligne[2]
                    for ligne in connexion.execute(
                        "SELECT kind, owner_on_shift, COUNT(*) FROM assistant_relays WHERE at>=? GROUP BY kind, "
                        "CASE WHEN kind='reply' THEN owner_on_shift ELSE 0 END", (maintenant - 86400,))}
                etat["capteur"]["reponses_regardees_pour_relais_3h"] = connexion.execute(
                    "SELECT COUNT(*) FROM assistant_relays_checked").fetchone()[0]
            except sqlite3.Error:
                etat["capteur"]["relais_24h"] = None                    # base d'avant le suivi des relais
        except sqlite3.Error:
            etat["capteur"] = "pas encore de lecture"
    except sqlite3.Error as probleme:
        etat["base"] = "illisible : %s" % str(probleme)[:120]
    finally:
        connexion.close()
    return etat


def bilan(heures=8):
    """Le bilan manager en texte. AVEC les noms : reserve aux acces complets."""
    from mypuls_watchdog import config as reglages, report
    from mypuls_watchdog.engine import Engine
    if not BASE.exists():
        return "Watchdog n'a encore rien relevé."
    moteur = _moteur_de_page()
    try:
        maintenant = time.time()
        configuration = moteur.config
        return report.render(report.build(moteur, maintenant - heures * 3600, maintenant, maintenant),
                             configuration.timezone, configuration.reminder_shows_fan_name)
    finally:
        moteur.close()


def rapport_court(heures=8, plateformes=None):
    """Le rapport du manager en un message Discord. AVEC les noms : ne sort que vers un salon de managers.

    `plateformes` : la section du salon d'ou vient la demande (None = toute l'agence).
    """
    from mypuls_watchdog import report
    if not BASE.exists():
        return "Watchdog n'a encore rien relevé."
    moteur = _moteur_de_page()
    try:
        maintenant, configuration = time.time(), moteur.config
        bilan_section = report.build(moteur, maintenant - heures * 3600, maintenant, maintenant,
                                     platforms=set(plateformes) if plateformes else None)
        return report.render_short(bilan_section, configuration.timezone, configuration.reminder_shows_fan_name)
    finally:
        moteur.close()


def effacer_rapport(acteur, plateformes=None):
    """Le manager a releve son rapport et demande l'effacement. Rend le decompte de ce qui a ete supprime."""
    moteur = _moteur_de_page()
    try:
        return moteur.erase_report(time.time(), acteur, set(plateformes) if plateformes else None)
    finally:
        moteur.close()


def _moteur_de_page():
    """Un moteur le temps d'une page, avec les MEMES reglages que le collecteur. A fermer par l'appelant."""
    from mypuls_watchdog import config as reglages
    from mypuls_watchdog.engine import Engine
    configuration = reglages.load(REGLAGES) if REGLAGES.exists() else reglages.Config(agency="youl4b")
    envoi = _envoi()
    _appliquer(configuration, envoi, _mode_applique(envoi, _bot()))
    return Engine(str(BASE), configuration)


def _nom_membre(rattachements, identifiant):
    return next((str(r.get("pseudo")) for r in rattachements if r.get("pseudo")), "membre n° %d" % identifiant)


def _tableau_alertes():
    """Ce que la page montre des alertes : liaisons, membres, derniers textes simules. AVEC les noms."""
    vide = {"liaisons": [], "membres": [], "simules": [], "au_travail": set()}
    connexion = _lecture()
    if connexion is None:
        return vide
    try:
        maintenant = time.time()
        try:
            au_travail = {l[0] for l in connexion.execute(
                "SELECT DISTINCT user_id FROM activity WHERE last_sent_at>=?", (maintenant - 900,))}
        except sqlite3.Error:
            au_travail = set()          # base d'avant le suivi de l'activite
        lies = {l["mypuls_user"]: l["recipient"] for l in connexion.execute(
            "SELECT mypuls_user, recipient FROM links WHERE revoked_at IS NULL")}
        membres = []
        for m in connexion.execute("SELECT user_id, creators, active_now FROM members "
                                   "WHERE present=1 AND is_owner=0"):
            try:
                rattachements = json.loads(m["creators"])
            except ValueError:
                rattachements = []
            membres.append({"id": m["user_id"], "nom": _nom_membre(rattachements, m["user_id"]),
                            "actif": bool(m["active_now"]), "travaille": m["user_id"] in au_travail,
                            "modeles": len(rattachements), "discord": lies.get(m["user_id"], "")})
        # Ceux qui travaillent d'abord, puis ceux qui sont connectes : ce sont eux qu'on lie en premier.
        membres.sort(key=lambda m: (not m["travaille"], not m["actif"], m["nom"].lower()))
        simules = [dict(l) for l in connexion.execute(
            "SELECT recipient, body, at FROM simulated_messages ORDER BY at DESC LIMIT 12")]
        return {"liaisons": [m for m in membres if m["discord"]], "membres": membres, "simules": simules,
                "au_travail": au_travail}
    except sqlite3.Error:
        return vide
    finally:
        connexion.close()


def _a_l_arret():
    """La collecte ne tourne pas, et ce n'est pas le delai du demarrage. Rend la raison, ou None si elle tourne."""
    fil = _ETAT["fil"]
    if fil is not None and fil.is_alive() and (_ETAT["collecteur"] or _ETAT["raison"].startswith("démarrage")):
        return None
    return _ETAT["raison"] or "arrêtée"


def _bandeau_arret():
    """Dit EN GRAND que rien n'est releve. Le 17/12 la collecte est restee coupee des heures : la page
    n'en montrait qu'une pastille grise, et l'extension un panneau calme."""
    raison = _a_l_arret()
    if raison is None:
        return ""
    if DRAPEAU_ARRET.exists():
        # Arret demande depuis la page : on dit quand, c'est ce qui permet de comprendre un trou dans les chiffres.
        raison = "arrêt demandé depuis le site"
        try:
            from datetime import datetime
            from zoneinfo import ZoneInfo
            quand = datetime.fromtimestamp(DRAPEAU_ARRET.stat().st_mtime, ZoneInfo(_configuration().timezone))
            raison += ", le %s à %s" % (quand.strftime("%d/%m"), quand.strftime("%H h %M"))
        except Exception:
            pass                         # sans date plutot que sans bandeau
    return ('<div class="avis arret c-12"><span><b>La collecte est arrêtée</b> — %s. Aucune conversation n\'est relevée : '
            'les chatteurs ne voient plus rien de neuf et aucune alerte ne part.</span><form method="post" '
            'action="/watchdog/collecte"><input type="hidden" name="etat" value="on">'
            '<button type="submit">Relancer la collecte</button></form></div>' % _html.escape(raison))


def _collecte(reglages=False):
    """L'etat du collecteur, dans l'en-tete de la page.

    « Arreter » n'est plus sous la main sur la page principale : un clic, sans confirmation, a cote du choix
    de la periode, suffisait a tout couper. Il vit dans les Reglages et demande confirmation ; « Relancer »
    est offert partout.
    """
    etat = chiffres()
    marche = etat["en_marche"]
    detail = _ETAT["raison"]
    if marche and etat.get("dernier_cycle_il_y_a_s") is not None:
        detail = "dernier tour il y a %d s · %d panne(s)" % (etat["dernier_cycle_il_y_a_s"], etat["pannes"])
    puce = '<span class="etat %s">%s</span><span class="doux">%s</span>' % (
        "oui" if marche else "non", "Collecte en marche" if marche else "Collecte à l'arrêt", _html.escape(detail))
    if marche and not reglages:
        return puce
    confirme = (' data-confirme="Arrêter la collecte ? Plus aucune conversation ne sera relevée et les extensions des '
                'chatteurs ne recevront plus rien, jusqu\'à ce que tu la relances."' if marche else "")
    return puce + ('<form method="post" action="/watchdog/collecte"%s><input type="hidden" name="etat" value="%s">'
                   '<button type="submit" class="petit">%s</button></form>' % (
                       confirme, "off" if marche else "on", "Arrêter" if marche else "Relancer"))


def _page(heures, message=""):
    """La page du proprietaire : les resultats de l'equipe, les acces, de quoi en donner. Le reste est a part.

    Une panne de l'assistant ne doit pas emporter la page : on la dit a la place des resultats.
    """
    try:
        import watchdog_assistant
        import watchdog_resultats
        corps = watchdog_resultats.corps(_moteur_de_page, BASE, heures, watchdog_assistant.version())
        rail = watchdog_da.rail(watchdog_resultats.RAIL, watchdog_resultats.RAIL_BAS)
        periode = watchdog_resultats.segment(heures, "/watchdog/")
    except Exception as probleme:
        corps = '<p class="avis c-12">Résultats indisponibles (%s).</p>' % type(probleme).__name__
        rail = watchdog_da.rail((), (("/watchdog/reglages", "Réglages Discord"), ("/", "← Tableau de bord")))
        periode = ""
    tete = ('<div><h1>Watchdog</h1><p class="page-sous">Temps de réponse des chatteurs · lecture seule chez MyPuls</p></div>'
            '<div class="outils">%s%s</div>' % (periode, _collecte()))
    casse = "" if not _ETAT.get("assistant") else (
        '<p class="avis c-12">Une partie de Watchdog n\'est pas branchée (%s) : accès, codes ou téléchargement de '
        "l'extension peuvent manquer. À signaler tout de suite.</p>" % _html.escape(_ETAT["assistant"]))
    return watchdog_da.page("Watchdog", rail, tete, _bandeau_arret() + casse + corps, message)


# Les reglages du bot Discord : sortis de la page principale, ou ils noyaient les resultats. Rien n'y est
# perdu, coupe-circuit compris ; le circuit Discord reste en simulation tant que le proprietaire ne le change pas.
_REGLAGES = """<header class="groupe" id="alertes"><h2>Alertes Discord <span class="etat __MODE_CLASSE__">__MODE__</span></h2>
<p>__MODE_PHRASE__</p></header>
<section class="carte c-7 m-12" id="bot">
<header class="carte-tete"><h3>Le bot dédié</h3><span class="doux">__BOT__</span></header>
<div class="carte-corps">
<ol><li>Sur <a href="https://discord.com/developers/applications" target="_blank" rel="noopener">discord.com/developers/applications</a> :
« New Application », puis l'onglet « Bot » → « Reset Token » et copier le jeton.</li>
<li>Coller le jeton ci-dessous (il reste sur le serveur, la page ne le réaffiche jamais).</li>
<li>Inviter le bot sur le serveur de l'agence avec le lien qui apparaît ici une fois le jeton enregistré,
puis lui donner accès aux deux salons (voir et écrire).</li>
<li>Pour le rapport à la demande : dans le portail, onglet « General Information », coller dans
« Interactions Endpoint URL » l'adresse <b>__ADRESSE__</b> puis enregistrer. __CLE__</li></ol>
</div>
<div class="carte-corps">
<form method="post" action="/watchdog/discord" autocomplete="off" class="champs">
<label>Jeton du bot <input type="password" name="jeton" autocomplete="new-password" placeholder="__JETON_AIDE__"></label>
<label>Compte de test <input name="test" inputmode="numeric" placeholder="identifiant" value="__TEST__"></label>
<label>Salon commun des managers <input name="salon" inputmode="numeric" placeholder="identifiant" value="__SALON__"></label>
<label>Salon des chatteurs <input name="chatteurs" inputmode="numeric" placeholder="identifiant" value="__CHATTEURS__"></label>
<label>Salon des managers MYM <input name="salon_mym" inputmode="numeric" placeholder="identifiant" value="__SALON_MYM__"></label>
<label>Salon des managers OnlyFans <input name="salon_of" inputmode="numeric" placeholder="identifiant" value="__SALON_OF__"></label>
<div class="actions large"><button type="submit" class="fort">Enregistrer</button></div></form>
<p class="petit">Managers : soit un salon commun, soit une section par plateforme (MYM, OnlyFans) — une notification part
dans la section de la plateforme du modèle, à défaut dans le salon commun. Le rapport et l'effacement demandés dans une
section ne portent que sur ses modèles.</p>
<p class="petit">Identifiant : dans Discord, Paramètres → Avancés → « Mode développeur », puis clic droit sur le salon
ou sur la personne → « Copier l'identifiant ». __SALON_NOM__ __INVITATION__</p>
</div>
</section>
<section class="carte c-5 m-12" id="mode">
<header class="carte-tete"><h3>Le mode</h3></header>
<div class="carte-corps">
<div class="actions">
<form method="post" action="/watchdog/mode"><input type="hidden" name="mode" value="simulation"><button type="submit" class="__CHOIX_SIMULATION__">Simulation</button></form>
<form method="post" action="/watchdog/mode"><input type="hidden" name="mode" value="test"><button type="submit" class="__CHOIX_TEST__">Test</button></form>
</div>
<form method="post" action="/watchdog/mode" class="actions"><input type="hidden" name="mode" value="reel">
<label class="coche"><input type="checkbox" name="confirme" value="oui" required> Je confirme l'envoi réel à toute l'équipe liée</label>
<button type="submit" class="__CHOIX_REEL__">Réel</button></form>
<p><b>Simulation</b> : rien ne sort, les textes s'affichent plus bas.</p>
<p><b>Test</b> : rien ne part ailleurs que dans les deux salons et vers le compte de test.</p>
<p><b>Réel</b> : les alertes des chatteurs partent dans leur salon (avec une mention du chatteur s'il est lié), les
notifications du manager dans le sien.</p>
</div>
<div class="carte-corps">
<div class="actions">
<form method="post" action="/watchdog/essai"><button type="submit">Envoyer un message d'essai</button></form>
<form method="post" action="/watchdog/panneau"><button type="submit">Poster les boutons de rapport</button></form>
</div>
<p>Le rapport se demande dans le salon du manager : commande <b>/rapport</b> ou boutons ; il n'est visible que de la
personne qui le demande. Une fois le rapport relevé, le manager efface lui-même les données : bouton « Effacer les
données » ou commande <b>/effacer</b>, avec une confirmation.</p>
</div>
<div class="carte-corps">
<form method="post" action="/watchdog/envois" class="actions"><input type="hidden" name="etat" value="__COUPE_ACTION__">
<button type="submit" class="__COUPE_CLASSE__">__COUPE_BOUTON__</button>
<span class="doux">Le coupe-circuit : plus aucune alerte ne part, les attentes restent suivies.</span></form>
</div>
</section>
<section class="carte c-12" id="liaisons">
<header class="carte-tete"><h3>Chatteurs ↔ comptes Discord</h3><span class="doux">__NB_MEMBRES__</span></header>
<div class="carte-corps">
<p>La liaison sert à <b>mentionner</b> le chatteur dans le salon (il reçoit la notification Discord). Sans liaison,
l'alerte part quand même, avec son pseudo MyPuls.</p>
<form method="post" action="/watchdog/liaison" class="champs"><input type="hidden" name="action" value="lier">
<label>Chatteur <select name="membre">__OPTIONS__</select></label>
<label>Compte Discord <input name="discord" inputmode="numeric" placeholder="identifiant"></label>
<div class="actions large"><button type="submit" class="fort">Lier</button></div></form>
</div>
__LIAISONS__
</section>
<header class="groupe"><h2>Relevé</h2>
<p>Le bilan en texte, tel que le bot Discord le remet, et les dernières alertes qu'il aurait envoyées en simulation.</p></header>
<section class="carte c-7 m-12" id="releve">
<header class="carte-tete"><h3>Relevé brut</h3><span class="segment doux">
<a class="bouton petit __P1__" href="?heures=1#releve">1 h</a><a class="bouton petit __P8__" href="?heures=8#releve">8 h</a><a class="bouton petit __P24__" href="?heures=24#releve">24 h</a></span></header>
<pre>__BILAN__</pre>
</section>
<section class="carte c-5 m-12">
<header class="carte-tete"><h3>Dernières alertes simulées</h3></header>
__SIMULES__
</section>"""


def _page_reglages(heures, message="", adresse="/watchdog/interactions"):
    """Les reglages du bot Discord. Tout ce qui vient des donnees est echappe ; le bilan passe en dernier."""
    e = _html.escape
    try:
        texte = bilan(heures)
    except Exception as probleme:
        texte = "Bilan indisponible : %s" % type(probleme).__name__
    envoi, bot = _envoi(), _bot()
    mode = _mode_applique(envoi, bot)
    tableau = _tableau_alertes()
    if not envoi["envois"]:
        phrase = "Coupe-circuit enclenché : aucune alerte ne part ni ne se simule. Les attentes restent suivies."
    elif mode == "simulation" and envoi["mode"] != "simulation":
        phrase = ("Mode « %s » demandé, mais il manque %s : Watchdog reste en simulation." % (
            MODES[envoi["mode"]], "le jeton du bot" if not bot["token"] else
            "un salon de managers (le commun, ou les deux sections)"))
    else:
        phrase = {"simulation": "Aucun message n'est envoyé : les alertes sont simulées et s'affichent plus bas.",
                  "test": "Seuls le salon du manager et le compte de test reçoivent des messages.",
                  "reel": "Les alertes partent pour de bon : chatteurs liés en privé, manager dans son salon."}[mode]
    if bot["token"]:
        bot_texte = "enregistré : <b>%s</b>" % e(bot["nom"] or "bot sans nom")
        invitation = ("" if not bot["id"] else
                      '<br>Lien d\'invitation du bot : <a target="_blank" rel="noopener" href="https://discord.com/oauth2/'
                      'authorize?client_id=%s&amp;scope=bot%%20applications.commands&amp;permissions=3072">inviter le bot '
                      'sur le serveur</a>.'
                      % e(bot["id"]))
    else:
        bot_texte, invitation = "aucun jeton enregistré pour l'instant.", ""
    options = "".join('<option value="%d">%s%s%s</option>' % (
        m["id"], e(m["nom"]), " · au travail" if m["travaille"] else " · connecté" if m["actif"] else "",
        " · déjà lié" if m["discord"] else "") for m in tableau["membres"]) or '<option value="">aucun membre relevé</option>'
    if tableau["liaisons"]:
        liaisons = '<div class="defile"><table><tr><th>Chatteur</th><th>Compte Discord</th><th></th></tr>' + "".join(
            '<tr><td>%s</td><td>%s</td><td><form method="post" action="/watchdog/liaison">'
            '<input type="hidden" name="action" value="delier"><input type="hidden" name="membre" value="%d">'
            '<button type="submit" class="petit">Délier</button></form></td></tr>'
            % (e(m["nom"]), e(m["discord"].partition(":")[2]), m["id"]) for m in tableau["liaisons"]) + "</table></div>"
    else:
        liaisons = '<p class="vide">Aucune liaison pour le moment.</p>'
    if tableau["simules"]:
        # A l'heure de l'agence, comme le bilan : le serveur, lui, est en temps universel.
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from mypuls_watchdog import config as reglages
        fuseau = ZoneInfo((reglages.load(REGLAGES) if REGLAGES.exists() else reglages.Config()).timezone)
        simules = '<pre class="borne">' + "\n".join("%s → %s\n   %s" % (
            datetime.fromtimestamp(l["at"], fuseau).strftime("%d/%m %H:%M"),
            "salon du manager" if str(l["body"]).startswith("⏱") else "salon des chatteurs"
            if str(l["recipient"]).startswith("channel:") else "chatteur, en privé", e(str(l["body"])))
            for l in tableau["simules"]) + "</pre>"
    else:
        simules = '<p class="vide">Aucune pour le moment (elles apparaissent en mode simulation, à chaque dépassement).</p>'
    choix = lambda nom: "fort" if envoi["mode"] == nom else ""
    periode = lambda nombre: "choisi" if heures == nombre else ""
    corps = (_REGLAGES
            .replace("__CHOIX_SIMULATION__", choix("simulation"))
            .replace("__CHOIX_TEST__", choix("test"))
            .replace("__CHOIX_REEL__", "rouge")
            .replace("__P1__", periode(1)).replace("__P8__", periode(8)).replace("__P24__", periode(24))
            .replace("__MODE_CLASSE__", {"simulation": "mi", "test": "mi", "reel": "oui"}[mode] if envoi["envois"] else "non")
            .replace("__MODE_PHRASE__", e(phrase))
            .replace("__MODE__", MODES[mode] if envoi["envois"] else "Coupé")
            .replace("__BOT__", bot_texte)
            .replace("__JETON_AIDE__", "laisser vide pour garder le jeton actuel" if bot["token"] else "coller le jeton ici")
            .replace("__SALON_NOM__", " ".join(
                "%s : <b>#%s</b>." % (titre, e(nom)) for titre, nom in (
                    ("Managers", envoi["salon_nom"]), ("Managers MYM", envoi["salon_mym_nom"]),
                    ("Managers OnlyFans", envoi["salon_of_nom"]), ("Chatteurs", envoi["chatteurs_nom"])) if nom))
            .replace("__SALON__", e(envoi["salon"]))
            .replace("__SALON_MYM__", e(envoi["salon_mym"]))
            .replace("__SALON_OF__", e(envoi["salon_of"]))
            .replace("__CHATTEURS__", e(envoi["chatteurs"]))
            .replace("__ADRESSE__", e(adresse))
            .replace("__CLE__", "" if bot["cle_publique"] or not bot["token"] else
                     "La clé de l'application n'a pas pu être lue : ré-enregistrer le jeton.")
            .replace("__TEST__", e(envoi["test"]))
            .replace("__INVITATION__", invitation)
            .replace("__COUPE_ACTION__", "off" if envoi["envois"] else "on")
            .replace("__COUPE_CLASSE__", "rouge" if envoi["envois"] else "fort")
            .replace("__COUPE_BOUTON__", "Couper toutes les alertes" if envoi["envois"] else "Rétablir les alertes")
            .replace("__NB_MEMBRES__", "%d membre(s) relevé(s), dont %d au travail" % (
                len(tableau["membres"]), sum(1 for m in tableau["membres"] if m["travaille"])))
            .replace("__OPTIONS__", options)
            .replace("__LIAISONS__", liaisons)
            # Les textes venus des donnees en DERNIER : ils ne doivent pas etre relus comme un gabarit.
            .replace("__SIMULES__", simules)
            .replace("__BILAN__", e(texte)))
    tete = ('<div><a class="fil" href="/watchdog/">← Watchdog</a><h1>Réglages Discord</h1><p class="page-sous">Le bot dédié, '
            'ses salons et son mode d\'envoi · indépendant de l\'extension</p></div><div class="outils">%s</div>' % _collecte(True))
    rail = watchdog_da.rail((("Discord", (("#alertes", "Mode"), ("#bot", "Bot et salons"), ("#liaisons", "Liaisons"),
                                          ("#releve", "Relevé"))),), (("/watchdog/", "← Watchdog"),))
    return watchdog_da.page("Réglages Discord · Watchdog", rail, tete, corps, message)


def _chiffres_assistant():
    """Des comptes seulement : aucun nom, aucun code, aucun jeton."""
    try:
        import watchdog_assistant
        compte = dict(watchdog_assistant.COMPTEURS)
        compte["version_extension"] = watchdog_assistant.version()
        try:
            from mypuls_watchdog import engine as _moteur
            compte["verrou_base"] = dict(_moteur.LOCKS)
        except Exception:
            pass
        connexion = _lecture()
        if connexion is not None:
            try:
                compte["shifts_ouverts"] = connexion.execute(
                    "SELECT COUNT(*) FROM assistant_shifts WHERE ended_at IS NULL").fetchone()[0]
                compte["extensions_appairees"] = connexion.execute(
                    "SELECT COUNT(*) FROM assistant_access WHERE kind='token' AND revoked_at IS NULL").fetchone()[0]
                compte["alertes_24h"] = {l[0]: l[1] for l in connexion.execute(
                    "SELECT kind, COUNT(*) FROM assistant_alerts WHERE at>=? GROUP BY kind", (time.time() - 86400,))}
                # La taille de ce que les vues relisent : pour juger une lenteur de loin.
                compte["conversations_en_base"] = connexion.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
                compte["relais_en_base"] = connexion.execute("SELECT COUNT(*) FROM assistant_relays").fetchone()[0]
            except sqlite3.Error:
                pass                     # base d'avant l'assistant : le collecteur la mettra a niveau
            finally:
                connexion.close()
        return compte
    except Exception as probleme:
        return {"erreur": type(probleme).__name__}


def register(app, is_auth, is_admin, rig_ok):
    """Branche les routes et lance le fil. Rien ici ne doit pouvoir faire echouer le demarrage du site."""
    from urllib.parse import quote
    from flask import jsonify, redirect, request
    app = watchdog_da.RoutesAPart(app)      # nos noms de routes ne peuvent plus heurter ceux d'une autre page

    def refus():
        return None if is_auth() and is_admin() else (jsonify({"ok": False}), 401)

    def retour(message):
        return redirect("/watchdog/?msg=" + quote(message[:300]))

    def retour_reglages(message):
        """Les gestes du bot Discord reviennent sur LEUR page, pas sur les resultats."""
        return redirect("/watchdog/reglages?msg=" + quote(message[:300]))

    @app.route("/watchdog/")
    def watchdog_page():
        """Le bilan et les reglages d'alerte, pour le proprietaire. Porte des noms : acces complet
        seulement (la lecture de /watchdog/ est aussi refusee aux roles restreints par le garde)."""
        if refus():
            return refus()
        try:
            heures = max(1, min(72, int(request.args.get("heures") or 8)))
        except ValueError:
            heures = 8
        return _page(heures, (request.args.get("msg") or "")[:300])

    @app.route("/watchdog/reglages")
    def watchdog_reglages():
        """Le bot Discord : jeton, salons, mode, liaisons, coupe-circuit. Acces complet seulement."""
        if refus():
            return refus()
        try:
            heures = max(1, min(72, int(request.args.get("heures") or 8)))
        except ValueError:
            heures = 8
        return _page_reglages(heures, (request.args.get("msg") or "")[:300],
                              "https://%s/watchdog/interactions" % request.host)

    @app.route("/watchdog/etat")
    def watchdog_etat():
        if refus():
            return refus()
        return jsonify(chiffres())

    @app.route("/watchdog/collecte", methods=["POST"])
    def watchdog_collecte():
        """Arreter ou relancer. Une ecriture : refusee par defaut aux roles
        restreints par le garde du site, et reverifiee ici."""
        if refus():
            return refus()
        DOSSIER.mkdir(parents=True, exist_ok=True)
        if (request.form.get("etat") or "").strip() == "off":
            DRAPEAU_ARRET.touch()
            arreter()
            return redirect("/watchdog/reglages")
        else:
            try:
                DRAPEAU_ARRET.unlink()
            except FileNotFoundError:
                pass
            demarrer()
        return redirect("/watchdog/")

    @app.route("/watchdog/discord", methods=["POST"])
    def watchdog_discord():
        """Le jeton du bot dedie, le salon du manager, le compte de test.

        LE JETON EST VERIFIE AUPRES DE DISCORD AVANT D'ETRE GARDE (une lecture de
        l'identite du bot, rien d'autre) et n'est jamais rendu ni journalise.
        """
        if refus():
            return refus()
        import safe_json
        notes = []
        jeton = (request.form.get("jeton") or "").strip()
        if jeton:
            code, donnees = _discord({"token": jeton}, "GET", "/users/@me")
            if code != 200 or not donnees.get("id"):
                return retour_reglages("Jeton refusé par Discord (%s) : rien n'a été enregistré." % (code or "pas de réponse"))
            DOSSIER.mkdir(parents=True, exist_ok=True)
            # Sans copie .prev : un ancien jeton ne doit pas trainer a cote du nouveau.
            # La cle publique de l'application : sans elle, /watchdog/interactions refuse tout.
            code_app, application = _discord({"token": jeton}, "GET", "/applications/@me")
            safe_json.write(DISCORD, {"token": jeton, "nom": str(donnees.get("username") or "")[:80],
                                      "id": str((application.get("id") if code_app == 200 else "") or donnees.get("id")),
                                      "cle_publique": str(application.get("verify_key") or "") if code_app == 200 else "",
                                      "enregistre": time.time()}, backup=False)
            notes.append("Bot « %s » enregistré." % str(donnees.get("username") or "")[:80])
        bot = _bot()
        saisie = {"salon": ("salon commun des managers", _chiffres_seuls(request.form.get("salon"))),
                  "salon_mym": ("salon des managers MYM", _chiffres_seuls(request.form.get("salon_mym"))),
                  "salon_of": ("salon des managers OnlyFans", _chiffres_seuls(request.form.get("salon_of"))),
                  "chatteurs": ("salon des chatteurs", _chiffres_seuls(request.form.get("chatteurs"))),
                  "test": ("compte de test", _chiffres_seuls(request.form.get("test")))}
        for champ, (titre, valeur) in saisie.items():
            if (request.form.get(champ) or "").strip() and not valeur:
                notes.append("Identifiant du %s invalide (des chiffres seulement) : ignoré." % titre)
        noms, serveurs = {champ: "" for champ in (*SECTIONS, "chatteurs")}, set()
        for champ in noms:
            titre, valeur = saisie[champ]
            if valeur and bot["token"]:
                code, donnees = _discord(bot, "GET", "/channels/" + valeur)
                if code == 200:
                    noms[champ] = str(donnees.get("name") or "")[:80]
                    if champ in SECTIONS and _chiffres_seuls(donnees.get("guild_id")):
                        serveurs.add(_chiffres_seuls(donnees.get("guild_id")))
                else:
                    notes.append("Le bot ne voit pas encore le %s (%s) : l'inviter sur le serveur et lui donner "
                                 "accès à ce salon." % (titre, code or "pas de réponse"))
        _ecrire_envoi(test=saisie["test"][1], **{champ: saisie[champ][1] for champ in noms},
                      **{champ + "_nom": nom for champ, nom in noms.items()})
        notes.append("Enregistré : %s." % (", ".join(
            saisie[champ][0] for champ in noms if saisie[champ][1]) or "aucun salon"))
        for serveur in sorted(serveurs) if bot["id"] else []:
            # Les commandes /rapport et /effacer, sur ce serveur seulement. Les rejouer les remplace : sans effet.
            import watchdog_discord
            code, _donnees = _discord(bot, "PUT", "/applications/%s/guilds/%s/commands" % (bot["id"], serveur),
                                      watchdog_discord.COMMANDES)
            notes.append("Commandes /rapport et /effacer installées." if code == 200 else
                         "Commandes non installées (%s) : réinviter le bot avec le lien de la page."
                         % (code or "pas de réponse"))
        return retour_reglages(" ".join(notes))

    @app.route("/watchdog/mode", methods=["POST"])
    def watchdog_mode():
        """Simulation, test ou reel. C'est le proprietaire qui bascule, jamais le programme."""
        if refus():
            return refus()
        mode = (request.form.get("mode") or "").strip()
        if mode not in MODES:
            return retour_reglages("Mode inconnu.")
        envoi, bot = _envoi(), _bot()
        if mode != "simulation":
            if not bot["token"]:
                return retour_reglages("Enregistrer d'abord le jeton du bot.")
            if not _managers_couverts(envoi):
                return retour_reglages("Enregistrer d'abord un salon de managers : le commun, ou les deux sections.")
        if mode == "reel" and request.form.get("confirme") != "oui":
            return retour_reglages("Cocher la confirmation pour passer en réel.")
        _ecrire_envoi(mode=mode)
        return retour_reglages("Mode « %s » enregistré : appliqué au prochain tour (15 secondes)." % MODES[mode])

    @app.route("/watchdog/envois", methods=["POST"])
    def watchdog_envois():
        """Le coupe-circuit : plus aucune alerte ne part, les attentes restent suivies."""
        if refus():
            return refus()
        actif = (request.form.get("etat") or "").strip() != "off"
        _ecrire_envoi(envois=actif)
        return retour_reglages("Alertes rétablies." if actif else "Alertes coupées : plus rien ne part.")

    @app.route("/watchdog/essai", methods=["POST"])
    def watchdog_essai():
        """Un message d'essai au salon du manager et au compte de test, sur demande du proprietaire."""
        if refus():
            return refus()
        from mypuls_watchdog.delivery import DeliveryFailed, DeliveryUncertain, DiscordChannel
        envoi, bot = _envoi(), _bot()
        if not bot["token"] or not _salons_manager(envoi):
            return retour_reglages("Il faut d'abord le jeton du bot et un salon de managers.")
        canal, notes = DiscordChannel(bot["token"]), []
        reference = "T-%d" % int(time.time())
        cibles = [(SECTIONS[champ][0], "channel:" + envoi[champ]) for champ in SECTIONS if envoi[champ]]
        if envoi["chatteurs"]:
            cibles.append(("salon des chatteurs", "channel:" + envoi["chatteurs"]))
        if envoi["test"]:
            cibles.append(("compte de test", "user:" + envoi["test"]))
        for nom, cible in cibles:
            try:
                canal.send(cible, "Watchdog · message d'essai envoyé depuis la page du site. S'il arrive ici, "
                                  "le bot est bien branché. (réf. %s)" % reference,
                           "%s%d" % (reference, len(notes)))
                notes.append("%s : reçu." % (nom[:1].upper() + nom[1:]))
            except (DeliveryFailed, DeliveryUncertain) as probleme:
                aide = {"discord_403": "le bot n'a pas le droit d'écrire là",
                        "discord_404": "salon introuvable pour le bot",
                        "discord_401": "jeton refusé"}.get(probleme.code, "")
                if probleme.code.startswith("dm_channel_refused") or probleme.code == "discord_403" and cible[0] == "u":
                    aide = "le bot ne peut pas écrire en privé à ce compte (pas de serveur commun, ou messages privés fermés)"
                notes.append("%s : échec (%s%s)." % (nom[:1].upper() + nom[1:], probleme.code, " — " + aide if aide else ""))
        return retour_reglages(" ".join(notes))

    @app.route("/watchdog/panneau", methods=["POST"])
    def watchdog_panneau():
        """Poste dans le salon du manager le message a boutons qui donne le rapport."""
        if refus():
            return refus()
        import watchdog_discord
        envoi, bot = _envoi(), _bot()
        if not bot["token"] or not _salons_manager(envoi):
            return retour_reglages("Il faut d'abord le jeton du bot et un salon de managers.")
        notes = []
        for champ in SECTIONS:
            if not envoi[champ]:
                continue
            code, _donnees = _discord(bot, "POST", "/channels/%s/messages" % envoi[champ], watchdog_discord.panneau())
            notes.append("%s : %s." % (SECTIONS[champ][0][:1].upper() + SECTIONS[champ][0][1:], "boutons postés" if code in (200, 201) else
                                      "échec (%s), le bot doit voir le salon et pouvoir y écrire"
                                      % (code or "pas de réponse")))
        return retour_reglages(" ".join(notes) + " Ils ne répondent qu'une fois l'adresse des interactions enregistrée "
                      "dans le portail Discord.")

    @app.route("/watchdog/interactions", methods=["POST"])
    def watchdog_interactions():
        """Discord appelle ici quand un manager demande son rapport (commande ou bouton).

        ROUTE PUBLIQUE : la signature de Discord est sa seule serrure, verifiee
        AVANT de lire quoi que ce soit du corps. Elle ne fait qu'une chose, rendre
        le rapport, et seulement a qui le demande DEPUIS LE SALON DU MANAGER.
        """
        import watchdog_discord
        bot, corps = _bot(), request.get_data(cache=False)
        if (not bot["cle_publique"] or len(corps) > 65536 or not watchdog_discord.signature_valide(
                bot["cle_publique"], request.headers.get("X-Signature-Ed25519", ""),
                request.headers.get("X-Signature-Timestamp", ""), corps)):
            _ETAT["refus"] = _ETAT.get("refus", 0) + 1
            return jsonify({"error": "signature"}), 401
        try:
            interaction = json.loads(corps.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return jsonify({"error": "corps"}), 400
        if not isinstance(interaction, dict):
            return jsonify({"error": "corps"}), 400
        if interaction.get("type") == 1:               # le « ping » de Discord a l'enregistrement de l'adresse
            return jsonify({"type": 1})
        heures = watchdog_discord.heures_demandees(interaction)
        effacement = watchdog_discord.effacement_demande(interaction)
        if heures is None and effacement is None:
            return jsonify({"type": 4, "data": {"content": "Commande inconnue.", "flags": 64}})
        salons = _salons_manager(_envoi())
        salon = str(interaction.get("channel_id") or "")
        if salon not in salons:
            return jsonify({"type": 4, "data": {"flags": 64,
                            "content": "Cette commande ne fonctionne que dans un salon de managers."}})
        # LA SECTION EST CELLE DU SALON : un manager MYM ne lit ni n'efface les donnees d'OnlyFans.
        plateformes = salons[salon]
        section = "" if plateformes is None else " de la section %s" % " + ".join(
            {"mym": "MYM", "onlyfans": "OnlyFans"}[nom] for nom in plateformes)
        if effacement == "demande":
            return jsonify({"type": 4, "data": watchdog_discord.confirmation(section)})
        if effacement == "confirme":
            membre = interaction.get("member") if isinstance(interaction.get("member"), dict) else {}
            auteur = membre.get("user") if isinstance(membre.get("user"), dict) else {}
            try:
                compte = effacer_rapport("discord:" + (_chiffres_seuls(auteur.get("id")) or "inconnu"), plateformes)
                _ETAT["effacements"] = _ETAT.get("effacements", 0) + 1
                texte = ("Données du rapport%s effacées : %d discussion(s) close(s) supprimée(s). Le compteur "
                         "repart de maintenant ; les attentes en cours restent suivies." % (section, compte["episodes"]))
            except Exception as probleme:
                texte = "Effacement impossible pour le moment (%s) : rien n'a été supprimé." % type(probleme).__name__
            # Type 7 : remplace le message de confirmation, dont le bouton disparait.
            return jsonify({"type": 7, "data": {"content": texte, "components": []}})
        jeton_reponse, application = str(interaction.get("token") or ""), str(interaction.get("application_id") or "")

        def envoyer():
            # Discord veut une reponse en moins de trois secondes : on accuse reception tout de
            # suite et le rapport suit. Une panne ici ne doit rien toucher d'autre.
            try:
                texte = rapport_court(heures, plateformes).replace("`", "'")
            except Exception as probleme:
                texte = "Rapport indisponible pour le moment (%s)." % type(probleme).__name__
            _discord(bot, "PATCH", "/webhooks/%s/%s/messages/@original" % (application, jeton_reponse),
                     {"content": "```\n%s\n```" % texte[:1900], "allowed_mentions": {"parse": []}})

        if not (application.isdigit() and re.fullmatch(r"[A-Za-z0-9_.\-]{20,400}", jeton_reponse)):
            return jsonify({"error": "corps"}), 400
        _ETAT["rapports"] = _ETAT.get("rapports", 0) + 1
        threading.Thread(target=envoyer, name="watchdog-rapport", daemon=True).start()
        return jsonify({"type": 5, "data": {"flags": 64}})      # « réfléchit… », visible du seul demandeur

    @app.route("/watchdog/liaison", methods=["POST"])
    def watchdog_liaison():
        """Lier un chatteur MyPuls a un compte Discord, ou le delier. Ne donne aucun droit d'acces."""
        if refus():
            return refus()
        try:
            membre = int(request.form.get("membre") or "")
        except ValueError:
            return retour_reglages("Choisir un chatteur.")
        if not BASE.exists():
            return retour_reglages("Watchdog n'a encore rien relevé.")
        moteur = _moteur_de_page()
        try:
            if not moteur.is_manager(ACTEUR):
                moteur.grant_manager(ACTEUR, by="site-admin")
            if (request.form.get("action") or "") == "delier":
                moteur.unlink(ACTEUR, membre)
                return retour_reglages("Liaison retirée.")
            compte = _chiffres_seuls(request.form.get("discord"))
            if not compte:
                return retour_reglages("Identifiant Discord invalide : des chiffres seulement (clic droit → Copier l'identifiant).")
            moteur.link(ACTEUR, membre, "user:" + compte, method="site")
            return retour_reglages("Chatteur lié.")
        except LookupError:
            return retour_reglages("Ce membre n'a pas été relevé dans l'équipe MyPuls.")
        except sqlite3.Error as probleme:
            return retour_reglages("Base occupée, réessayer (%s)." % type(probleme).__name__)
        finally:
            moteur.close()

    @app.route("/api/rig/watchdog")
    def rig_watchdog():
        """L'etat de Watchdog derriere le jeton du parc : des chiffres et la
        FORME de l'API, jamais un nom de personne ni un texte (cf. chiffres)."""
        code = rig_ok()
        if code != 200:
            return jsonify({"ok": False, "error": "jeton"}), code
        try:
            return jsonify(chiffres())
        except Exception as probleme:
            return jsonify({"ok": False, "error": type(probleme).__name__}), 500

    try:
        import watchdog_assistant
        watchdog_assistant.register(app, refus, retour, _moteur_de_page, BASE, effacer_rapport)
    except Exception as probleme:        # l'assistant ne doit jamais empecher le site ni la collecte de demarrer
        _ETAT["assistant"] = type(probleme).__name__
        print("watchdog : branchement de l'assistant interrompu : %s" % probleme, flush=True)

    demarrer()
