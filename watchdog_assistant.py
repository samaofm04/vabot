"""Watchdog : les routes de l'assistant, l'extension que le chatteur active pendant qu'il chatte.

L'extension ne lit rien dans MyPuls et n'y fait rien : elle affiche ce que le serveur sait
deja (attentes, alertes, temps de reponse) et dit au serveur quand le shift commence et finit.

Acces : le proprietaire (ou un manager) remet un CODE a usage unique ; l'extension l'echange
contre un jeton qu'elle garde. Le serveur ne garde que des empreintes. Ces routes sont publiques
par necessite (l'extension n'a pas de session du site) : leur seule serrure est ce jeton.

    POST /watchdog/assistant/appairer   {code}            -> {jeton, role, nom}
    GET  /watchdog/assistant/moi                          -> la vue du chatteur
    POST /watchdog/assistant/shift      {action}          -> debut | fin
    POST /watchdog/assistant/observer   {modele, instantanes, evenements} -> ce que l'extension a lu dans la
                                        page MyPuls du chatteur : modele affiche, qui est assigne a quoi
                                        (des numeros ; jamais un message ni un nom)
    GET  /watchdog/assistant/equipe                       -> le tableau du manager
    GET  /watchdog/assistant/membres                      -> a qui remettre un code
    POST /watchdog/assistant/inviter    {membre}          -> un code pour ce chatteur
    POST /watchdog/assistant/effacer    {confirmer}       -> le manager efface sa section
    GET  /watchdog/assistant/creneaux                     -> le planning de sa section, avec les repos
    POST /watchdog/assistant/repos      {membre, jours | aujourd_hui} -> le manager regle les repos
    GET  /watchdog/extension.zip                          -> l'extension a installer
"""
import html as _html
import io
import json
import re
import threading
import time
import hashlib
import zipfile
from pathlib import Path

EXTENSION = Path(__file__).resolve().parent / "watchdog_extension"
SECTIONS = {"": None, "mym": ["mym"], "onlyfans": ["onlyfans"]}
NOMS_SECTIONS = {"mym": "MYM", "onlyfans": "OnlyFans"}

#: Une vue calculee sert pendant quelques secondes : cent extensions ouvertes ne doivent rien couter au site.
DUREE_CACHE_S = 8
ESSAIS_PAR_ADRESSE = 8          # codes essayes par adresse et par quart d'heure
ESSAIS_EN_TOUT = 150

_VERROU = threading.Lock()
_CACHE = {}                     # cle -> (instant, reponse)
_EN_COURS = {}                  # cle -> signal leve a la fin du calcul en cours
#: Une reponse reste servable ce temps-la pendant qu'un calcul plus recent tourne ; une demande sans reponse
#: connue attend le calcul en cours au plus ATTENTE_CALCUL_S, puis s'entend dire que le serveur est occupe.
PERIME_S = 180
ATTENTE_CALCUL_S = 25


class CalculOccupe(Exception):
    """Un calcul de cette vue tourne deja et n'a pas fini a temps : on ne l'empile pas."""
_ESSAIS = {}                    # adresse -> [instants]
_ZIP = {"empreinte": None, "octets": b""}
COMPTEURS = {"appairages": 0, "codes_refuses": 0, "appels": 0, "jetons_refuses": 0, "observations": 0,
             "observations_refusees": 0, "listes_lues": 0, "lignes_lues": 0, "dont_assignees": 0,
             "evenements_lus": 0, "assignations_changees": 0, "messages_lus": 0, "attentes_en_direct": 0,
             # Ce que les capteurs voient passer sur le flux de MyPuls : type d'evenement, messages vus, retenus,
             # rejetes et pourquoi, forme des messages (des types de champs). Des nombres, depuis le demarrage.
             "flux": {},
             # « Il ecrit » : observations qui portaient une heure de frappe, et reprises apres une pause.
             "frappes_recues": 0, "reprises_apres_pause": 0, "rapports_de_chatteur_effaces": 0,
             # Une assignation vue passer d'un membre a un autre, ou retiree, dans la page MyPuls.
             "changements_de_main_vus": 0,
             # La page des managers sur le site : connexions par code, ouvertures de la page, equipes modifiees.
             "connexions_site": 0, "page_manager_ouverte": 0, "equipes_modifiees": 0,
             # La vitesse : le temps de chaque calcul par genre de vue (millisecondes), les erreurs par genre et par
             # type, et ce que le garde-fou a evite (reponses servies ou mises en attente pendant un calcul).
             "durees_ms": {}, "erreurs": {}, "servies_pendant_un_calcul": 0, "attentes_d_un_calcul": 0,
             "calculs_refuses_car_occupe": 0}
#: Ce que la page des managers a le droit de charger : elle-meme. Aucun script ni style en ligne, aucun autre site.
_CSP_PAGE = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
             "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
_FICHIERS_PAGE = {"tableau.css": "text/css; charset=utf-8", "tableau.js": "application/javascript; charset=utf-8",
                  "sons.js": "application/javascript; charset=utf-8", "tic.js": "application/javascript; charset=utf-8",
                  "icones/16.png": "image/png", "icones/32.png": "image/png", "icones/48.png": "image/png",
                  "icones/128.png": "image/png"}
#: Les sons du tableau : seulement des fichiers audio du dossier sons/, au nom simple (ni sous-dossier, ni « .. »).
_SON_PAGE = re.compile(r"^sons/[a-z0-9-]{1,48}\.(wav|ogg)$")
_CLE_FLUX = re.compile(r"^[A-Za-z0-9_-]{1,90}$")


def _mesurer(nom, debut, erreur=None):
    """Le temps d'un calcul, par genre de vue : combien, le dernier, le plus long, la somme. Des nombres."""
    duree = int((time.perf_counter() - debut) * 1000)
    with _VERROU:
        ligne = COMPTEURS["durees_ms"].setdefault(nom, {"calculs": 0, "dernier": 0, "max": 0, "somme": 0, "lents": 0})
        ligne["calculs"] += 1
        ligne["dernier"] = duree
        ligne["max"] = max(ligne["max"], duree)
        ligne["somme"] += duree
        ligne["lents"] += duree >= 2000
        if erreur is not None:
            genre = COMPTEURS["erreurs"].setdefault(nom, {})
            genre[type(erreur).__name__] = genre.get(type(erreur).__name__, 0) + 1


def _en_cache(cle, calcul, duree=None):
    """La reponse gardee quelques secondes, et UN SEUL calcul a la fois par cle.

    Le 18/12, une vue devenue lente (quinze secondes) etait recalculee par chaque page ouverte, toutes les quinze
    secondes : les calculs s'empilaient et tout le site ralentissait. Depuis, pendant qu'un calcul tourne, les
    autres demandes recoivent la derniere reponse connue, ou attendent CE calcul : elles n'en lancent pas un autre.
    """
    duree = DUREE_CACHE_S if duree is None else min(duree, DUREE_CACHE_S * 3)
    maintenant = time.time()
    with _VERROU:
        garde = _CACHE.get(cle)
        if garde and maintenant - garde[0] < duree:
            return garde[1]
        attente = _EN_COURS.get(cle)
        if attente is None:
            _EN_COURS[cle] = threading.Event()                # ce fil calcule, les autres le suivent
        elif garde and maintenant - garde[0] < PERIME_S:
            COMPTEURS["servies_pendant_un_calcul"] += 1
            return garde[1]
    if attente is not None:
        COMPTEURS["attentes_d_un_calcul"] += 1
        attente.wait(ATTENTE_CALCUL_S)
        with _VERROU:
            garde = _CACHE.get(cle)
            if garde and time.time() - garde[0] < PERIME_S:
                return garde[1]
            # Le calcul suivi a echoue ou depasse l'attente : ce fil prend le relais, seul lui aussi.
            if cle in _EN_COURS and not _EN_COURS[cle].is_set():
                raise CalculOccupe(cle[0])
            _EN_COURS[cle] = threading.Event()
    debut = time.perf_counter()
    try:
        valeur = calcul()
    except BaseException as erreur:
        _mesurer(cle[0], debut, erreur)
        with _VERROU:
            fini = _EN_COURS.pop(cle, None)
        if fini is not None:
            fini.set()
        raise
    _mesurer(cle[0], debut)
    with _VERROU:
        if len(_CACHE) > 2000:
            _CACHE.clear()
        _CACHE[cle] = (time.time(), valeur)
        fini = _EN_COURS.pop(cle, None)
    if fini is not None:
        fini.set()
    return valeur


def _oublier(prefixe):
    with _VERROU:
        for cle in [c for c in _CACHE if c[0] == prefixe[0] and c[1] == prefixe[1]]:
            del _CACHE[cle]


def _essai_permis(adresse):
    """Frein aux essais de codes : par adresse, et en tout. Rend False quand il faut refuser."""
    maintenant = time.time()
    with _VERROU:
        for cle in list(_ESSAIS):
            _ESSAIS[cle] = [t for t in _ESSAIS[cle] if maintenant - t < 900]
            if not _ESSAIS[cle]:
                del _ESSAIS[cle]
        if (len(_ESSAIS.get(adresse, ())) >= ESSAIS_PAR_ADRESSE
                or sum(len(v) for v in _ESSAIS.values()) >= ESSAIS_EN_TOUT):
            return False
        _ESSAIS.setdefault(adresse, []).append(maintenant)
        return True


def archive():
    """L'extension en un fichier .zip, refait seulement quand un de ses fichiers change."""
    fichiers = sorted(p for p in EXTENSION.rglob("*") if p.is_file() and not p.name.startswith("."))
    empreinte = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in fichiers)
    with _VERROU:
        if _ZIP["empreinte"] != empreinte:
            tampon = io.BytesIO()
            with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as sortie:
                for p in fichiers:
                    sortie.writestr("youl4b-assistant/" + p.relative_to(EXTENSION).as_posix(), p.read_bytes())
            _ZIP.update(empreinte=empreinte, octets=tampon.getvalue())
        return _ZIP["octets"]


def version():
    try:
        return str(json.loads((EXTENSION / "manifest.json").read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError):
        return ""


_PAGE_CODE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Code d'accès</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<style>__STYLE__</style></head><body class="seule"><main class="carte">
<header class="carte-tete"><h1>Code d'accès</h1><span class="doux">__ROLE__</span></header>
<div class="carte-corps"><p>Pour <strong>__NOM__</strong></p><div class="code">__CODE__</div>
<p>À saisir dans l'extension — ou, pour un manager, sur <a href="/watchdog-manager/">la page des managers</a>.
Il reste valable jusqu'à ce que l'accès soit retiré : il sert aussi à revenir.</p>
<p class="petit">Cette page ne le réaffichera pas : le noter ou le transmettre maintenant.</p></div>
<div class="carte-corps"><a href="/watchdog/">← Retour à Watchdog</a></div></main></body></html>"""


_PAGE_LISTE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>__TITRE__</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<style>__STYLE__</style></head><body class="seule"><main class="carte large">
<header class="carte-tete"><h1>__TITRE__</h1></header><div class="corps-libre">__CORPS__</div>
<div class="carte-corps"><a href="/watchdog/">← Retour à Watchdog</a></div></main></body></html>"""


def _page_liste(titre, corps):
    from flask import Response
    import watchdog_da
    # La feuille d'abord, les donnees en dernier : un texte venu d'un import ne doit pas etre relu comme un gabarit.
    return Response(_PAGE_LISTE.replace("__STYLE__", watchdog_da.CSS)
                    .replace("__TITRE__", _html.escape(titre)).replace("__CORPS__", corps),
                    mimetype="text/html", headers={"Cache-Control": "no-store"})


def register(app, refus, retour, moteur_de_page, base, effacer_rapport):
    import watchdog_da
    app = watchdog_da.RoutesAPart(app)
    from flask import Response, jsonify, redirect, request
    from mypuls_watchdog import assistant

    def reponse(corps, code=200):
        rendu = jsonify(corps)
        rendu.status_code = code
        rendu.headers["Cache-Control"] = "no-store"
        return rendu

    @app.errorhandler(CalculOccupe)
    def assistant_occupe(_erreur):
        COMPTEURS["calculs_refuses_car_occupe"] += 1
        return reponse({"ok": False, "erreur": "occupe"}, 503)

    def corps_json():
        donnees = request.get_json(silent=True)
        return donnees if isinstance(donnees, dict) else {}

    def acces(role=None):
        """(ligne d'acces, None) ou (None, reponse de refus). Le jeton arrive dans l'en-tete, jamais dans l'adresse."""
        COMPTEURS["appels"] += 1
        if not base.exists():
            return None, reponse({"ok": False, "erreur": "pas_pret"}, 503)
        entete = request.headers.get("Authorization") or ""
        jeton = entete[7:].strip() if entete[:7].lower() == "bearer " else ""

        def chercher():
            moteur = moteur_de_page()
            try:
                ligne = assistant.authenticate(moteur, time.time(), jeton)
                return dict(ligne) if ligne is not None else None
            finally:
                moteur.close()
        ligne = _en_cache(("acces", assistant._digest(jeton)), chercher, 20) if jeton else None
        if ligne is None or (role and ligne["role"] != role):
            COMPTEURS["jetons_refuses"] += 1
            return None, reponse({"ok": False, "erreur": "acces_refuse"}, 401)
        return ligne, None

    def avec_moteur(fonction):
        moteur = moteur_de_page()
        try:
            return fonction(moteur)
        finally:
            moteur.close()

    @app.route("/watchdog/assistant/appairer", methods=["POST"])
    def assistant_appairer():
        adresse = (request.headers.get("CF-Connecting-IP") or request.remote_addr or "?")[:60]
        if not base.exists():
            return reponse({"ok": False, "erreur": "pas_pret"}, 503)
        if not _essai_permis(adresse):
            return reponse({"ok": False, "erreur": "trop_d_essais"}, 429)
        demande = corps_json()
        code = str(demande.get("code") or "")[:40]
        # La page des managers dit quel role elle attend : un code de chatteur y est refuse SANS etre consomme.
        role = demande.get("role") if demande.get("role") in ("manager", "chatter") else None
        resultat = avec_moteur(lambda moteur: assistant.pair(moteur, time.time(), code, role))
        if resultat is None:
            COMPTEURS["codes_refuses"] += 1
            return reponse({"ok": False, "erreur": "code_refuse"}, 403)
        with _VERROU:                    # le frein vise les essais rates : une equipe entiere peut se connecter du meme bureau
            if _ESSAIS.get(adresse):
                _ESSAIS[adresse].pop()
        COMPTEURS["appairages"] += 1
        COMPTEURS["connexions_site"] += role == "manager"
        return reponse({"ok": True, "jeton": resultat["token"], "role": resultat["role"], "nom": resultat["label"]})

    @app.route("/watchdog/assistant/moi")
    def assistant_moi():
        ligne, refuse = acces()
        if refuse:
            return refuse
        if ligne["role"] == "manager":
            return reponse({"ok": True, "role": "manager", "nom": ligne["label"],
                            "section": json.loads(ligne["platforms"]) if ligne["platforms"] else None})
        vue = _en_cache(("moi", ligne["user_id"]), lambda: avec_moteur(
            lambda moteur: assistant.chatter_view(moteur, ligne["user_id"], time.time())))
        return reponse({"ok": True, "role": "chatter", "nom": ligne["label"], "vue": vue})

    @app.route("/watchdog/assistant/shift", methods=["POST"])
    def assistant_shift():
        ligne, refuse = acces("chatter")
        if refuse:
            return refuse
        action = str(corps_json().get("action") or "")
        if action not in ("debut", "fin"):
            return reponse({"ok": False, "erreur": "action"}, 400)

        def agir(moteur):
            maintenant = time.time()
            if action == "debut":
                assistant.start_shift(moteur, ligne["user_id"], maintenant)
            else:
                assistant.end_shift(moteur, ligne["user_id"], maintenant)
            return assistant.chatter_view(moteur, ligne["user_id"], maintenant)
        vue = avec_moteur(agir)
        _oublier(("moi", ligne["user_id"]))
        return reponse({"ok": True, "role": "chatter", "nom": ligne["label"], "vue": vue})

    @app.route("/watchdog/assistant/equipe")
    def assistant_equipe():
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        section = assistant.scope(ligne)
        try:
            heures = max(1, min(24, int(request.args.get("heures") or 8)))
        except ValueError:
            heures = 8
        cle = ("equipe", ",".join(sorted(section)) if section else "*", heures)
        vue = _en_cache(cle, lambda: avec_moteur(
            lambda moteur: assistant.team_view(moteur, time.time(), section, heures)))
        equipes = _en_cache(("equipes", cle[1]), lambda: avec_moteur(lambda moteur: assistant.teams(moteur, section)))
        return reponse({"ok": True, "nom": ligne["label"], "vue": vue, "equipes": equipes})

    @app.route("/watchdog/assistant/equipes", methods=["POST"])
    def assistant_equipes():
        """Les equipes du manager : en creer une, la supprimer, y mettre ou en retirer un chatteur DE SA SECTION.

        Rend la liste a jour. Supprimer une equipe ne touche ni les chatteurs, ni leurs acces, ni leurs chiffres.
        """
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        section = assistant.scope(ligne)
        demande = corps_json()
        action, acteur = demande.get("action"), "manager:%d" % ligne["id"]
        if action not in ("creer", "supprimer", "membre"):
            return reponse({"ok": False, "erreur": "demande"}, 400)

        def faire(moteur):
            maintenant = time.time()
            if action == "creer":
                fait = assistant.create_team(moteur, maintenant, acteur, demande.get("nom"), section, ligne["label"]) is not None
            elif action == "supprimer":
                fait = assistant.delete_team(moteur, maintenant, acteur, demande.get("equipe"), section)
            else:
                membre = demande.get("membre")
                fait = type(membre) is int and assistant.set_team_member(
                    moteur, maintenant, acteur, demande.get("equipe"), membre, demande.get("present") is True, section)
            return bool(fait), assistant.teams(moteur, section)
        fait, equipes = avec_moteur(faire)
        COMPTEURS["equipes_modifiees"] += fait
        with _VERROU:
            _CACHE.clear()
        return reponse({"ok": True, "fait": fait, "equipes": equipes})

    @app.route("/watchdog/assistant/sortir", methods=["POST"])
    def assistant_sortir():
        """Le manager se deconnecte de la page du site : cet appareil est coupe, son code reste valable pour revenir."""
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        avec_moteur(lambda moteur: assistant.sign_out(moteur, time.time(), "manager:%d" % ligne["id"], ligne["id"]))
        with _VERROU:
            _CACHE.clear()
        return reponse({"ok": True})

    # --- la page des managers, sur le site ------------------------------------------------------------
    # Le meme tableau que celui de l'extension, servi tel quel. La page ne porte AUCUNE donnee : tout passe par les
    # routes a jeton ci-dessus, comme dans l'extension. Elle vit hors de /watchdog/ expres : ce prefixe est refuse
    # aux roles restreints du site, et un manager connecte au site dans le meme navigateur n'aurait pas pu l'ouvrir.
    def _entetes_page(type_mime):
        return {"Content-Type": type_mime, "Cache-Control": "no-cache", "Content-Security-Policy": _CSP_PAGE,
                "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                "X-Robots-Tag": "noindex, nofollow"}

    @app.route("/watchdog-manager")
    def manager_sans_barre():
        return redirect("/watchdog-manager/")

    @app.route("/watchdog-manager/")
    def manager_page():
        try:
            page = (EXTENSION / "tableau.html").read_text(encoding="utf-8")
        except OSError:
            return reponse({"ok": False}, 404)
        # Le pare-feu devant le site garde les .js et .css quatre heures, et le navigateur aussi, quoi que dise
        # notre en-tete : apres une mise a jour, la page neuve tournait avec l'ancien script. Chaque fichier est donc
        # appele avec l'empreinte de son contenu : un contenu qui change est une adresse nouvelle, jamais gardee.
        for nom in ("tableau.css", "tableau.js", "sons.js"):
            try:
                empreinte = hashlib.sha1((EXTENSION / nom).read_bytes()).hexdigest()[:12]
            except OSError:
                continue
            page = page.replace('"%s"' % nom, '"%s?v=%s"' % (nom, empreinte))
        COMPTEURS["page_manager_ouverte"] += 1
        return Response(page.encode("utf-8"), headers=_entetes_page("text/html; charset=utf-8"))

    @app.route("/watchdog-manager/<path:nom>")
    def manager_fichier(nom):
        son = _SON_PAGE.match(nom)
        if nom not in _FICHIERS_PAGE and not son:
            return reponse({"ok": False}, 404)
        try:
            octets = (EXTENSION / nom).read_bytes()
        except OSError:
            return reponse({"ok": False}, 404)
        entetes = _entetes_page("audio/" + son.group(1) if son else _FICHIERS_PAGE[nom])
        if son:
            entetes["Cache-Control"] = "public, max-age=86400"      # un son ne change pas sous le meme nom
        return Response(octets, headers=entetes)

    @app.route("/watchdog/assistant/membres")
    def assistant_membres():
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        return reponse({"ok": True, "membres": avec_moteur(
            lambda moteur: assistant.roster(moteur, assistant.scope(ligne)))})

    @app.route("/watchdog/assistant/inviter", methods=["POST"])
    def assistant_inviter():
        """Un manager remet un code a un chatteur DE SA SECTION, et a personne d'autre."""
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        try:
            membre = int(corps_json().get("membre"))
        except (TypeError, ValueError):
            return reponse({"ok": False, "erreur": "membre"}, 400)

        def inviter(moteur):
            if membre not in {m["user_id"] for m in assistant.roster(moteur, assistant.scope(ligne))}:
                return None
            return assistant.issue_code(moteur, time.time(), "manager:%d" % ligne["id"], "chatter", user_id=membre)
        code = avec_moteur(inviter)
        if code is None:
            return reponse({"ok": False, "erreur": "hors_section"}, 403)
        return reponse({"ok": True, "code": code})

    @app.route("/watchdog/assistant/creneaux")
    def assistant_creneaux():
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        return reponse({"ok": True, "jours": list(assistant.DAYS), "planning": avec_moteur(
            lambda moteur: assistant.planning(moteur, time.time(), assistant.scope(ligne)))})

    @app.route("/watchdog/assistant/repos", methods=["POST"])
    def assistant_repos():
        """Un manager regle les repos d'un chatteur DE SA SECTION : ses jours de la semaine, ou le jour meme."""
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        demande = corps_json()
        jours, aujourd_hui = demande.get("jours"), demande.get("aujourd_hui")
        try:
            membre = int(demande.get("membre"))
            if jours is not None:
                if not isinstance(jours, list) or any(type(j) is not int for j in jours):
                    raise ValueError
            if aujourd_hui is not None and type(aujourd_hui) is not bool:
                raise ValueError
            if jours is None and aujourd_hui is None:
                raise ValueError
        except (TypeError, ValueError):
            return reponse({"ok": False, "erreur": "demande"}, 400)

        def regler(moteur):
            section = assistant.scope(ligne)
            if membre not in {l["user_id"] for l in assistant.planning(moteur, time.time(), section)}:
                return None
            assistant.set_rest(moteur, time.time(), "manager:%d" % ligne["id"], membre, weekly=jours, today=aujourd_hui)
            return assistant.planning(moteur, time.time(), section)
        try:
            planning = avec_moteur(regler)
        except ValueError:
            return reponse({"ok": False, "erreur": "jours"}, 400)
        if planning is None:
            return reponse({"ok": False, "erreur": "hors_section"}, 403)
        with _VERROU:
            _CACHE.clear()
        return reponse({"ok": True, "jours": list(assistant.DAYS), "planning": planning})

    @app.route("/watchdog/assistant/effacer", methods=["POST"])
    def assistant_effacer():
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        if corps_json().get("confirmer") is not True:
            return reponse({"ok": False, "erreur": "confirmation"}, 400)
        section = assistant.scope(ligne)
        membre = corps_json().get("membre")
        if membre is not None:
            # Le rapport d'UN chatteur, lu puis supprime. Meme porte que l'effacement de la section : aucune
            # route d'ecriture de plus a declarer.
            if type(membre) is not int:
                return reponse({"ok": False, "erreur": "demande"}, 400)
            compte = avec_moteur(lambda moteur: assistant.erase_member_report(
                moteur, time.time(), "manager:%d" % ligne["id"], membre, section))
            if compte is None:
                return reponse({"ok": False, "erreur": "hors_section"}, 403)
            COMPTEURS["rapports_de_chatteur_effaces"] += 1
            with _VERROU:
                _CACHE.clear()
            return reponse({"ok": True, "discussions": compte["episodes"], "shifts": compte["shifts"],
                            "pauses": compte["pauses"], "alertes": compte["alerts"]})
        compte = effacer_rapport("manager:%d" % ligne["id"], section)
        with _VERROU:
            _CACHE.clear()
        return reponse({"ok": True, "discussions": compte["episodes"]})

    @app.route("/watchdog/assistant/observer", methods=["POST"])
    def assistant_observer():
        """Ce que l'extension a lu dans la page MyPuls du chatteur : le modele qu'il a sous les yeux et a qui
        MyPuls assigne chaque conversation. L'API de MyPuls ne donne pas l'assignation ; sa page, si.
        Des numeros seulement. Le paquet verifie chaque ligne et ecarte les modeles qui ne sont pas les siens."""
        ligne, refuse = acces("chatter")
        if refuse:
            return refuse
        if (request.content_length or 0) > 1500000:
            COMPTEURS["observations_refusees"] += 1
            return reponse({"ok": False, "erreur": "trop_gros"}, 413)
        demande = corps_json()
        try:
            instantanes = [(i["modele"], [(l[0], l[1], l[2] == 1) for l in i["lignes"][:12000]])
                           for i in (demande.get("instantanes") or [])[:6]]
            evenements = [(e[0], e[1], e[2], e[3] == 1) for e in (demande.get("evenements") or [])[:400]]
            # Un message vu passer dans la page : modele, fan, sens (1 = reponse), heure. Jamais son texte.
            messages = [(m[0], m[1], m[2] == 1, m[3]) for m in (demande.get("messages") or [])[:400]]
        except (TypeError, KeyError, IndexError, AttributeError):
            COMPTEURS["observations_refusees"] += 1
            return reponse({"ok": False, "erreur": "demande"}, 400)
        # L'heure de sa derniere frappe dans MyPuls (0 : pas encore) : une heure, jamais une touche. Absente d'une
        # extension d'avant la 1.11.0 : rien n'est alors suivi pour ce chatteur.
        frappe = demande.get("frappe")
        frappe = frappe if type(frappe) in (int, float) else None
        resultat = avec_moteur(lambda moteur: assistant.observe(
            moteur, ligne["user_id"], time.time(), demande.get("modele"), instantanes, evenements, messages, frappe))
        COMPTEURS["frappes_recues"] += bool(frappe is not None and time.time() - 86400 <= frappe <= time.time() + 120)
        COMPTEURS["reprises_apres_pause"] += bool(resultat.get("resumed"))
        COMPTEURS["changements_de_main_vus"] += resultat.get("handoffs") or 0
        COMPTEURS["observations"] += 1
        # De quoi verifier de loin que la lecture de la page marche (des nombres, rien d'autre) : une liste
        # lue sans aucune ligne assignee n'a pas le meme sens qu'aucune liste lue.
        COMPTEURS["listes_lues"] += len(instantanes)
        COMPTEURS["lignes_lues"] += sum(len(lignes) for _modele, lignes in instantanes)
        COMPTEURS["dont_assignees"] += sum(1 for _modele, lignes in instantanes for l in lignes if l[1])
        COMPTEURS["evenements_lus"] += len(evenements)
        COMPTEURS["assignations_changees"] += int(resultat["changed"] or 0)
        COMPTEURS["messages_lus"] += len(messages)
        bilan = demande.get("diag")
        if isinstance(bilan, dict):
            flux = COMPTEURS["flux"]
            for cle, nombre in list(bilan.items())[:60]:
                if isinstance(cle, str) and _CLE_FLUX.match(cle) and type(nombre) is int and 0 < nombre <= 100000 \
                        and (cle in flux or len(flux) < 80):
                    flux[cle] = flux.get(cle, 0) + nombre
        COMPTEURS["attentes_en_direct"] += int(resultat["live"] or 0)
        change = bool(resultat["changed"] or resultat["moved"] or resultat["live"] or resultat.get("resumed"))
        if change:
            with _VERROU:
                _CACHE.clear()           # une assignation change la liste de plusieurs chatteurs et le tableau
        return reponse({"ok": True, "change": change})

    @app.route("/watchdog/assistant/ecarter", methods=["POST"])
    def assistant_ecarter():
        """Le chatteur retire une conversation de SA liste (elle revient si le fan recrit), remet tout,
        ou PREND un sub non pris (« prendre »). Une seule porte : aucune route d'ecriture de plus a declarer."""
        ligne, refuse = acces("chatter")
        if refuse:
            return refuse
        demande = corps_json()
        attente, remettre, prendre = demande.get("attente"), demande.get("remettre"), demande.get("prendre")
        if prendre is not None:
            attente = prendre
        if remettre is not True and (not isinstance(attente, str) or not attente or len(attente) > 80):
            return reponse({"ok": False, "erreur": "demande"}, 400)

        def agir(moteur):
            maintenant = time.time()
            if prendre is not None:
                fait = assistant.take(moteur, ligne["user_id"], maintenant, attente)
            elif remettre is True:
                assistant.restore(moteur, ligne["user_id"])
                fait = True
            else:
                fait = assistant.dismiss(moteur, ligne["user_id"], maintenant, attente)
            return fait, assistant.chatter_view(moteur, ligne["user_id"], maintenant)
        fait, vue = avec_moteur(agir)
        with _VERROU:
            _CACHE.clear()               # la vue du chatteur ET le tableau de son manager changent
        return reponse({"ok": True, "fait": fait, "role": "chatter", "nom": ligne["label"], "vue": vue})

    @app.route("/watchdog/assistant/rapport")
    def assistant_rapport():
        """Le detail d'une ligne du rapport : a qui ce chatteur n'a pas repondu a temps. Section du manager seulement."""
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        try:
            membre = int(request.args.get("membre") or "")
            heures = max(1, min(24, int(request.args.get("heures") or 8)))
        except ValueError:
            return reponse({"ok": False, "erreur": "demande"}, 400)
        section = assistant.scope(ligne)
        cle = ("rapport", ",".join(sorted(section)) if section else "*", membre, heures)
        detail = _en_cache(cle, lambda: avec_moteur(
            lambda moteur: assistant.member_report(moteur, time.time(), membre, section, heures)))
        if detail is None:
            return reponse({"ok": False, "erreur": "hors_section"}, 403)
        return reponse({"ok": True, "detail": detail})

    @app.route("/watchdog/assistant/acces")
    def assistant_acces():
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        chatteurs, managers = avec_moteur(lambda moteur: (
            assistant.section_accesses(moteur, time.time(), assistant.scope(ligne)),
            assistant.manager_accesses(moteur, time.time(), ligne)))
        return reponse({"ok": True, "acces": chatteurs, "managers": managers})

    @app.route("/watchdog/assistant/retirer", methods=["POST"])
    def assistant_retirer():
        """Un manager retire l'acces d'un chatteur DE SA SECTION : jamais celui d'un manager ni d'une autre section."""
        ligne, refuse = acces("manager")
        if refuse:
            return refuse
        identifiant = corps_json().get("acces")
        if type(identifiant) is not int:
            return reponse({"ok": False, "erreur": "demande"}, 400)
        section = assistant.scope(ligne)
        try:
            fait = avec_moteur(lambda moteur: assistant.revoke_in_section(
                moteur, time.time(), "manager:%d" % ligne["id"], identifiant, section))
        except PermissionError:
            return reponse({"ok": False, "erreur": "hors_section"}, 403)
        with _VERROU:
            _CACHE.clear()               # le jeton retire doit cesser de repondre tout de suite
        return reponse({"ok": True, "fait": fait, "acces": avec_moteur(
            lambda moteur: assistant.section_accesses(moteur, time.time(), section))})

    @app.route("/watchdog/extension.zip")
    def assistant_extension():
        try:
            octets = archive()
        except OSError:
            return reponse({"ok": False}, 404)
        return Response(octets, mimetype="application/zip", headers={
            "Content-Disposition": 'attachment; filename="youl4b-assistant-%s.zip"' % (version() or "0"),
            "Cache-Control": "no-store"})

    # --- le proprietaire, depuis la page (session du site, acces complet) -------------------------
    @app.route("/watchdog/chatteur/<int:membre>")
    def assistant_chatteur(membre):
        """La page d'un chatteur : ses temps de reponse conversation par conversation, ses avertissements, ses shifts."""
        if refus():
            return refus()
        import watchdog_resultats
        try:
            heures = max(1, min(72, int(request.args.get("heures") or 8)))
        except ValueError:
            heures = 8
        try:
            page = watchdog_resultats.page_chatteur(moteur_de_page, base, membre, heures)
        except Exception as probleme:
            return retour("Page du chatteur indisponible (%s)." % type(probleme).__name__)
        if page is None:
            return retour("Ce chatteur n'est rattaché à aucun modèle suivi : rien à montrer.")
        return Response(page, mimetype="text/html", headers={"Cache-Control": "no-store"})

    @app.route("/watchdog/assistant/code", methods=["POST"])
    def assistant_code():
        if refus():
            return refus()
        if not base.exists():
            return retour("Watchdog n'a encore rien relevé : pas de code possible pour l'instant.")
        role = "manager" if request.form.get("role") == "manager" else "chatter"

        def creer(moteur):
            if role == "manager":
                section = SECTIONS.get((request.form.get("section") or "").strip(), None)
                code = assistant.issue_code(moteur, time.time(), "site", "manager",
                                            label=request.form.get("nom"), platforms=section)
                return code, " ".join((request.form.get("nom") or "").split())[:60]
            membre = int(request.form.get("membre") or 0)
            code = assistant.issue_code(moteur, time.time(), "site", "chatter", user_id=membre)
            from mypuls_watchdog import report
            return code, report.member_label(moteur, membre)
        try:
            code, nom = avec_moteur(creer)
        except ValueError:
            return retour("Code non créé : nom ou chatteur manquant.")
        import watchdog_da
        page = (_PAGE_CODE.replace("__STYLE__", watchdog_da.CSS)
                .replace("__ROLE__", "manager" if role == "manager" else "chatteur")
                .replace("__CODE__", _html.escape(code)).replace("__NOM__", _html.escape(nom)))
        return Response(page, mimetype="text/html", headers={"Cache-Control": "no-store"})

    @app.route("/watchdog/assistant/planning", methods=["POST"])
    def assistant_planning():
        """Le proprietaire colle la liste des managers. Rend ce qui a ete reconnu ET ce qui ne l'a pas ete."""
        if refus():
            return refus()
        if not base.exists():
            return retour("Watchdog n'a encore rien relevé : pas de planning possible pour l'instant.")
        e = _html.escape
        if (request.form.get("action") or "") == "vider":
            if request.form.get("confirme") != "oui":
                return retour("Cocher la case pour vider le planning.")
            nombre = avec_moteur(lambda moteur: assistant.clear_roster(moteur, time.time(), "site"))
            with _VERROU:
                _CACHE.clear()
            return retour("Planning vidé : %d ligne(s) retirée(s). Les accès et les liaisons Discord restent." % nombre)
        texte = (request.form.get("texte") or "")[:60000]

        def importer(moteur):
            if not moteur.is_manager("site"):
                moteur.grant_manager("site", by="site-admin")       # meme acteur que les liaisons de la page
            return assistant.import_roster(moteur, time.time(), "site", texte)
        bilan = avec_moteur(importer)
        with _VERROU:
            _CACHE.clear()
        if not bilan["recognized"] and not bilan["unknown"]:
            return retour("Aucune ligne « Nom mypuls : … » trouvée dans le texte collé.")
        corps = '<p class="doux">%d personne(s) reconnue(s), %d liée(s) à leur compte Discord.</p>' % (
            len(bilan["recognized"]), bilan["linked"])
        if bilan["unknown"]:
            corps += ('<p class="avis"><b>%d ligne(s) non reconnue(s)</b> : %s. L\'e-mail ne correspond à aucun membre '
                      'de l\'équipe MyPuls relevé par Watchdog, et le nom ne désigne pas une seule personne. À vérifier '
                      'avec le manager, puis rejouer l\'import.</p>' % (
                          len(bilan["unknown"]), e(", ".join(bilan["unknown"]))))
        corps += ("<table><tr><th>Dans la liste</th><th>Dans MyPuls</th><th>Créneau</th><th>Repos</th><th>Note</th>"
                  "<th>Discord</th></tr>")
        for ligne in bilan["recognized"]:
            corps += "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                e(ligne["given"]), e(ligne["label"]), e(ligne["slot"] or "à préciser"), e(ligne["rest"] or "—"),
                e(ligne["note"]), "lié" if ligne["linked"] else "pas d'identifiant")
        corps += "</table>"
        if bilan["without_discord"]:
            corps += ('<p class="doux">Sans identifiant Discord (un pseudo a été donné au lieu du numéro) : %s. '
                      'Sans effet sur l\'assistant.</p>' % e(", ".join(bilan["without_discord"])))
        return _page_liste("Planning importé", corps)

    @app.route("/watchdog/assistant/codes", methods=["POST"])
    def assistant_codes():
        """Un code pour chaque chatteur du planning qui n'a pas encore l'extension. Montres une seule fois."""
        if refus():
            return refus()
        if not base.exists():
            return retour("Watchdog n'a encore rien relevé.")
        e = _html.escape
        codes = avec_moteur(lambda moteur: assistant.issue_missing_codes(moteur, time.time(), "site"))
        if not codes:
            return retour("Aucun code à créer : le planning est vide, ou tout le monde a déjà l'extension.")
        corps = ('<p class="doux">%d code(s), valables jusqu\'au retrait de l\'accès. <b>Cette page ne les réaffichera '
                 'pas</b> : les transmettre maintenant. Relancer « Créer les codes manquants » annule ceux-ci et en '
                 'crée de nouveaux.</p><table><tr><th>Chatteur</th><th>Créneau</th><th>Code</th></tr>' % len(codes))
        for nom, creneau, code in codes:
            corps += "<tr><td>%s</td><td>%s</td><td><code>%s</code></td></tr>" % (e(nom), e(creneau or "—"), e(code))
        return _page_liste("Codes des chatteurs", corps + "</table>")

    @app.route("/watchdog/assistant/effacer_chatteur", methods=["POST"])
    def assistant_effacer_chatteur():
        """Le proprietaire a lu le rapport d'un chatteur sur le site et le supprime (session du site, acces complet)."""
        if refus():
            return refus()
        try:
            membre = int(request.form.get("membre") or 0)
        except ValueError:
            membre = 0
        if request.form.get("confirmer") != "oui" or not base.exists():
            return retour("Rien n'a été supprimé.")
        compte = avec_moteur(lambda moteur: assistant.erase_member_report(moteur, time.time(), "site", membre))
        if compte is None:
            return retour("Chatteur introuvable : rien n'a été supprimé.")
        COMPTEURS["rapports_de_chatteur_effaces"] += 1
        with _VERROU:
            _CACHE.clear()
        return retour("Rapport supprimé : %d discussion(s) close(s), %d bilan(s) de shift, %d pause(s). Son compteur repart de maintenant."
                      % (compte["episodes"], compte["shifts"], compte["pauses"]))

    @app.route("/watchdog/assistant/revoquer", methods=["POST"])
    def assistant_revoquer():
        if refus():
            return refus()
        try:
            identifiant = int(request.form.get("acces") or 0)
        except ValueError:
            identifiant = 0
        fait = base.exists() and avec_moteur(
            lambda moteur: assistant.revoke(moteur, time.time(), "site", identifiant))
        with _VERROU:
            _CACHE.clear()
        return retour("Accès retiré : l'extension de cette personne ne répond plus." if fait else "Accès introuvable.")
