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
- uniquement des lectures (GET) chez MyPuls, et aucun message envoye a qui que
  ce soit : le canal est une simulation, les envois sont coupes ;
- ses donnees vivent dans `data/watchdog/`, a part ;
- un fichier `data/watchdog/arret` (ou le bouton de la page) l'arrete net.

LE CONTENU DES MESSAGES N'EST JAMAIS GARDE : le client l'ecarte a la reception.
"""
import html as _html
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

DOSSIER = Path("data") / "watchdog"
BASE = DOSSIER / "agence.sqlite"
REGLAGES = DOSSIER / "config.json"
DRAPEAU_ARRET = DOSSIER / "arret"

#: Laisser le bot et le site finir de demarrer avant le premier appel.
DELAI_DEMARRAGE_S = 90

#: Plafond d'appels par minute, toutes cles confondues. Se regle dans config.json.
#:
#: MESURE DU 17/12/2026, premiere mise en service : 13 modeles suivis, 11 cles
#: qui sont 11 comptes. Il faut par minute 13 releves, 5 a 6 lectures de
#: membres (une par compte toutes les deux minutes), les preuves de reponse et
#: les relectures avant rappel : 35 a 45 appels. A 30, vingt releves sur
#: soixante-cinq tombaient en « budget » et la sonde des formes n'aboutissait
#: pas. 60 reste moins d'un dixieme de ce que le trousseau autorise (11 x 60),
#: et le plafond PAR CLE ci-dessous ne change pas : c'est lui qui protege le
#: tableau de bord.
APPELS_PAR_MINUTE = 60
ANCIEN_PLAFOND = 30

#: Et par cle : 12 des 60 appels par minute que MyPuls accorde a chacune. Le
#: plafond global ne protege pas un trousseau d'une seule cle.
APPELS_PAR_CLE = 12

_VERROU = threading.Lock()
_STOP = threading.Event()
_ETAT = {"fil": None, "raison": "pas encore démarré", "demarre": 0.0, "cycles": 0,
         "dernier_cycle": 0.0, "pannes": 0, "derniere_panne": "", "formes": None,
         "client": None, "collecteur": None}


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
        if configuration.max_requests_per_minute == ANCIEN_PLAFOND:
            # La valeur d'usine de la premiere version, ecrite au premier demarrage :
            # personne ne l'a choisie. On la remplace une fois.
            configuration.max_requests_per_minute = APPELS_PAR_MINUTE
            reglages.save(REGLAGES, configuration)
        return configuration
    configuration = reglages.Config(agency="youl4b", max_requests_per_minute=APPELS_PAR_MINUTE)
    reglages.save(REGLAGES, configuration)
    return configuration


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
        from mypuls_watchdog.delivery import SimulationChannel
        from mypuls_watchdog.engine import Engine
        from mypuls_watchdog.keyring import KeyringClient

        configuration = _configuration()
        moteur = Engine(str(BASE), configuration)
        client = KeyringClient(_cles, note=_noter, timeout=15, per_key_per_minute=APPELS_PAR_CLE,
                               max_per_minute=configuration.max_requests_per_minute)
        # Simulation, quel que soit le reglage : rien ne sort du serveur tant
        # que le proprietaire n'a pas valide un destinataire de test.
        collecteur = Collector(moteur, client, SimulationChannel(moteur))
        _ETAT.update(client=client, collecteur=collecteur, raison="en marche", demarre=time.time())
        derniere_purge = derniere_sonde = 0.0
        sondes = 0
        while not _STOP.is_set():
            debut = time.time()
            if DRAPEAU_ARRET.exists():
                _ETAT["raison"] = "arrêté (fichier data/watchdog/arret)"
                break
            try:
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
    configuration = reglages.load(REGLAGES) if REGLAGES.exists() else reglages.Config(agency="youl4b")
    moteur = Engine(str(BASE), configuration)
    try:
        maintenant = time.time()
        return report.render(report.build(moteur, maintenant - heures * 3600, maintenant, maintenant),
                             configuration.timezone, configuration.reminder_shows_fan_name)
    finally:
        moteur.close()


_PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Watchdog</title>
<style>body{font:15px/1.5 system-ui,sans-serif;margin:24px;background:#0f1115;color:#e8e8ea}
h1{font-size:20px;margin:0 0 4px}p{margin:6px 0;color:#a9adb8}a{color:#8ab4ff}
pre{background:#171a21;border:1px solid #262a35;border-radius:10px;padding:16px;white-space:pre-wrap;
font:13px/1.55 ui-monospace,Consolas,monospace;color:#e8e8ea}
.etat{display:inline-block;padding:2px 10px;border-radius:99px;font-weight:700;font-size:13px}
.oui{background:#12351f;color:#7be29a}.non{background:#3a1717;color:#ff9a9a}
button{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid #333a4a;background:#1c2030;color:#e8e8ea;cursor:pointer}
form{display:inline}</style></head><body>
<h1>Watchdog · conversations sans réponse</h1>
<p><span class="etat __CLASSE__">__ETAT__</span> __DETAIL__</p>
<p>Lecture seule chez MyPuls. Aucun message n'est envoyé : les rappels sont simulés.
Période : <a href="?heures=1">1 h</a> · <a href="?heures=8">8 h</a> · <a href="?heures=24">24 h</a></p>
<pre>__BILAN__</pre>
<form method="post" action="/watchdog/collecte"><input type="hidden" name="etat" value="__ACTION__">
<button type="submit">__BOUTON__</button></form>
</body></html>"""


def register(app, is_auth, is_admin, rig_ok):
    """Branche les routes et lance le fil. Rien ici ne doit pouvoir faire echouer le demarrage du site."""
    from flask import jsonify, redirect, request

    @app.route("/watchdog/")
    def watchdog_page():
        """Le bilan, pour le proprietaire. Porte des noms : acces complet seulement
        (la lecture de /watchdog/ est aussi refusee aux roles restreints par le garde)."""
        if not is_auth() or not is_admin():
            return jsonify({"ok": False}), 401
        try:
            heures = max(1, min(72, int(request.args.get("heures") or 8)))
        except ValueError:
            heures = 8
        try:
            texte = bilan(heures)
        except Exception as probleme:
            texte = "Bilan indisponible : %s" % type(probleme).__name__
        etat = chiffres()
        marche = etat["en_marche"]
        detail = _ETAT["raison"]
        if marche and etat.get("dernier_cycle_il_y_a_s") is not None:
            detail = "dernier tour il y a %d s · %d panne(s)" % (etat["dernier_cycle_il_y_a_s"], etat["pannes"])
        # Le bilan en DERNIER : son texte ne doit pas etre relu comme un gabarit.
        page = (_PAGE.replace("__CLASSE__", "oui" if marche else "non")
                .replace("__ETAT__", "En marche" if marche else "À l'arrêt")
                .replace("__ACTION__", "off" if marche else "on")
                .replace("__BOUTON__", "Arrêter la collecte" if marche else "Relancer la collecte")
                .replace("__DETAIL__", _html.escape(detail))
                .replace("__BILAN__", _html.escape(texte)))
        return page

    @app.route("/watchdog/etat")
    def watchdog_etat():
        if not is_auth() or not is_admin():
            return jsonify({"ok": False}), 401
        return jsonify(chiffres())

    @app.route("/watchdog/collecte", methods=["POST"])
    def watchdog_collecte():
        """Arreter ou relancer. Une ecriture : refusee par defaut aux roles
        restreints par le garde du site, et reverifiee ici."""
        if not is_auth() or not is_admin():
            return jsonify({"ok": False}), 401
        DOSSIER.mkdir(parents=True, exist_ok=True)
        if (request.form.get("etat") or "").strip() == "off":
            DRAPEAU_ARRET.touch()
            arreter()
        else:
            try:
                DRAPEAU_ARRET.unlink()
            except FileNotFoundError:
                pass
            demarrer()
        return redirect("/watchdog/")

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

    demarrer()
