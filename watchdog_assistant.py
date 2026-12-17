"""Watchdog : les routes de l'assistant, l'extension que le chatteur active pendant qu'il chatte.

L'extension ne lit rien dans MyPuls et n'y fait rien : elle affiche ce que le serveur sait
deja (attentes, alertes, temps de reponse) et dit au serveur quand le shift commence et finit.

Acces : le proprietaire (ou un manager) remet un CODE a usage unique ; l'extension l'echange
contre un jeton qu'elle garde. Le serveur ne garde que des empreintes. Ces routes sont publiques
par necessite (l'extension n'a pas de session du site) : leur seule serrure est ce jeton.

    POST /watchdog/assistant/appairer   {code}            -> {jeton, role, nom}
    GET  /watchdog/assistant/moi                          -> la vue du chatteur
    POST /watchdog/assistant/shift      {action}          -> debut | fin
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
import threading
import time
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
_ESSAIS = {}                    # adresse -> [instants]
_ZIP = {"empreinte": None, "octets": b""}
COMPTEURS = {"appairages": 0, "codes_refuses": 0, "appels": 0, "jetons_refuses": 0}


def _en_cache(cle, calcul, duree=None):
    duree = DUREE_CACHE_S if duree is None else min(duree, DUREE_CACHE_S * 3)
    maintenant = time.time()
    with _VERROU:
        garde = _CACHE.get(cle)
        if garde and maintenant - garde[0] < duree:
            return garde[1]
    valeur = calcul()
    with _VERROU:
        if len(_CACHE) > 2000:
            _CACHE.clear()
        _CACHE[cle] = (maintenant, valeur)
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


# --- le bloc de la page du proprietaire ----------------------------------------------------------
def bloc(moteur_de_page, base, options_membres):
    """La section « Assistant » de /watchdog/ : telechargement, codes, acces en vigueur. Jamais de secret."""
    e = _html.escape
    acces, en_shift, planning = [], 0, []
    if base.exists():
        from mypuls_watchdog import assistant
        try:
            moteur = moteur_de_page()
            try:
                planning = assistant.roster_table(moteur, time.time())
                acces = assistant.accesses(moteur, time.time())
                en_shift = moteur.db.execute(
                    "SELECT COUNT(*) FROM assistant_shifts WHERE ended_at IS NULL").fetchone()[0]
            finally:
                moteur.close()
        except Exception:
            acces = []
    lignes = ""
    for a in acces:
        if a["kind"] == "code":
            etat = "code remis, pas encore utilisé"
        elif a["last_seen_at"] and time.time() - a["last_seen_at"] < 180:
            etat = "extension ouverte"
        else:
            etat = "extension installée"
        section = " + ".join(NOMS_SECTIONS[p] for p in a["platforms"]) if a["platforms"] else (
            "toute l'agence" if a["role"] == "manager" else "")
        lignes += ('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td><form method="post" '
                   'action="/watchdog/assistant/revoquer"><input type="hidden" name="acces" value="%d">'
                   '<button type="submit">Retirer</button></form></td></tr>' % (
                       e(a["label"]), "Manager" if a["role"] == "manager" else "Chatteur", e(section), etat, a["id"]))
    tableau = ("<table><tr><th>Nom</th><th>Rôle</th><th>Section</th><th>État</th><th></th></tr>%s</table>" % lignes
               if lignes else '<p class="petit">Aucun accès pour le moment.</p>')
    if planning:
        oui = lambda valeur: "oui" if valeur else "—"
        prevu = ("<table><tr><th>Chatteur</th><th>Créneau</th><th>Repos</th><th>Note</th><th>Extension</th>"
                 "<th>Discord lié</th><th>Attendu maintenant</th></tr>%s</table>" % "".join(
                     "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                         e(l["label"]), e(l["slot"] or "à préciser"), e(l["rest"] or "—"), e(l["note"]), oui(l["paired"]),
                         oui(l["linked"]), oui(l["expected"])) for l in planning))
        prevu += ('<p class="petit">%d chatteur(s) au planning, dont %d sans extension.</p>' % (
            len(planning), sum(1 for l in planning if not l["paired"])))
    else:
        prevu = '<p class="petit">Aucun planning pour le moment.</p>'
    return """<h2>Assistant du chatteur <span class="etat %s">%d en shift</span></h2>
<p>L'extension que le chatteur active pendant qu'il chatte : elle lui montre ses attentes, ses alertes et son temps de
réponse. Le manager y voit en direct qui a reçu quelle alerte, puis le bilan de chaque shift. Elle ne lit rien dans
MyPuls et n'y fait rien.</p>
<div class="bloc">
<p><b>1. L'extension</b> — <a href="/watchdog/extension.zip">télécharger youl4b-assistant.zip</a> (version %s).
Dans Chrome : décompresser le fichier, ouvrir <b>chrome://extensions</b>, activer « Mode développeur », puis
« Charger l'extension non empaquetée » et choisir le dossier.</p>
<p><b>2. Un code par personne</b> — valable une fois, pendant 48 heures. La personne le saisit dans l'extension.
Un manager peut ensuite remettre lui-même les codes de ses chatteurs depuis son tableau.</p>
<div class="ligne">
<form method="post" action="/watchdog/assistant/code"><input type="hidden" name="role" value="manager">
<label>Manager <input name="nom" size="18" maxlength="60" placeholder="son nom" required></label>
<label>Section <select name="section"><option value="mym">MYM</option><option value="onlyfans">OnlyFans</option>
<option value="">Toute l'agence</option></select></label>
<button type="submit" class="fort">Code manager</button></form>
<form method="post" action="/watchdog/assistant/code"><input type="hidden" name="role" value="chatter">
<label>Chatteur <select name="membre">%s</select></label>
<button type="submit">Code chatteur</button></form></div>
<p><b>3. Accès en vigueur</b></p>%s
<p><b>4. Planning des chatteurs</b> — coller ici la liste des managers telle quelle (« Chatter du salon 14h à 20h »,
puis pour chacun « Nom mypuls », son e-mail et « Nom discord »). Chaque personne est reconnue par son e-mail MyPuls ;
l'e-mail n'est pas gardé. Le manager voit alors qui est attendu et absent, et le chatteur est invité à activer son
assistant à l'heure de son créneau. Rejouer l'import met à jour sans doublon. Heures de l'agence (Paris).
Les <b>jours de repos</b> se règlent par le manager, dans son tableau (bouton « Planning ») ; un jour écrit à côté
du créneau (« 02-08 / mercredi ») est pris comme jour de repos.</p>
<form method="post" action="/watchdog/assistant/planning">
<textarea name="texte" rows="6" style="width:100%%;box-sizing:border-box" placeholder="🔴 Chatter du salon 14h à 20h   Nom mypuls: …   e-mail   Nom discord: <@…>" required></textarea>
<div class="ligne"><button type="submit" class="fort">Importer la liste</button></div></form>
<div class="ligne">
<form method="post" action="/watchdog/assistant/codes"><button type="submit">Créer les codes manquants</button></form>
<form method="post" action="/watchdog/assistant/planning"><input type="hidden" name="action" value="vider">
<label><input type="checkbox" name="confirme" value="oui" required> vider le planning</label>
<button type="submit">Vider</button></form></div>
%s
</div>""" % ("oui" if en_shift else "mi", en_shift, e(version() or "?"), options_membres, tableau, prevu)


_PAGE_CODE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Code d'accès</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<style>body{font:16px/1.5 system-ui,sans-serif;background:#0f1115;color:#e8e8ea;display:grid;place-items:center;
min-height:100vh;margin:0}main{max-width:460px;padding:28px;border:1px solid #2a2f3a;border-radius:14px;background:#161a22}
b{display:block;font:700 34px/1.2 ui-monospace,Consolas,monospace;letter-spacing:.12em;margin:14px 0;color:#7ee0a1}
a{color:#8ab4ff}p{margin:.5em 0}small{color:#9aa3b2}</style></head><body><main>
<p>Code d'accès pour <strong>__NOM__</strong> (__ROLE__)</p><b>__CODE__</b>
<p>À saisir dans l'extension. Il sert une seule fois et expire dans 48 heures.</p>
<p><small>Cette page ne le réaffichera pas : le noter ou le transmettre maintenant.</small></p>
<p><a href="/watchdog/">← Retour à Watchdog</a></p></main></body></html>"""


_PAGE_LISTE = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>__TITRE__</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<style>body{font:15px/1.5 system-ui,sans-serif;background:#0f1115;color:#e8e8ea;margin:0;padding:28px}
main{max-width:760px;margin:0 auto;padding:24px;border:1px solid #2a2f3a;border-radius:14px;background:#161a22}
h1{font-size:19px;margin:0 0 6px}table{width:100%;border-collapse:collapse;margin:14px 0}
th{text-align:left;color:#9aa3b2;font-weight:500;font-size:13px;padding:0 10px 6px 0}
td{padding:7px 10px 7px 0;border-top:1px solid #2a2f3a}code{font:700 16px ui-monospace,Consolas,monospace;
letter-spacing:.08em;color:#7ee0a1;user-select:all}a{color:#8ab4ff}small,.doux{color:#9aa3b2}
.avis{padding:10px 12px;border-radius:10px;background:rgba(240,162,59,.12);border:1px solid rgba(240,162,59,.3);color:#f6c583}
</style></head><body><main><h1>__TITRE__</h1>__CORPS__<p><a href="/watchdog/">← Retour à Watchdog</a></p></main></body></html>"""


def _page_liste(titre, corps):
    from flask import Response
    return Response(_PAGE_LISTE.replace("__TITRE__", _html.escape(titre)).replace("__CORPS__", corps),
                    mimetype="text/html", headers={"Cache-Control": "no-store"})


def register(app, refus, retour, moteur_de_page, base, effacer_rapport):
    from flask import Response, jsonify, request
    from mypuls_watchdog import assistant

    def reponse(corps, code=200):
        rendu = jsonify(corps)
        rendu.status_code = code
        rendu.headers["Cache-Control"] = "no-store"
        return rendu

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
        code = str(corps_json().get("code") or "")[:40]
        resultat = avec_moteur(lambda moteur: assistant.pair(moteur, time.time(), code))
        if resultat is None:
            COMPTEURS["codes_refuses"] += 1
            return reponse({"ok": False, "erreur": "code_refuse"}, 403)
        COMPTEURS["appairages"] += 1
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
        return reponse({"ok": True, "nom": ligne["label"], "vue": vue})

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
        compte = effacer_rapport("manager:%d" % ligne["id"], section)
        with _VERROU:
            _CACHE.clear()
        return reponse({"ok": True, "discussions": compte["episodes"]})

    @app.route("/watchdog/assistant/ecarter", methods=["POST"])
    def assistant_ecarter():
        """Le chatteur retire une conversation de SA liste (elle revient si le fan recrit), ou remet tout."""
        ligne, refuse = acces("chatter")
        if refuse:
            return refuse
        demande = corps_json()
        attente, remettre = demande.get("attente"), demande.get("remettre")
        if remettre is not True and (not isinstance(attente, str) or not attente or len(attente) > 80):
            return reponse({"ok": False, "erreur": "demande"}, 400)

        def agir(moteur):
            maintenant = time.time()
            if remettre is True:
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
        return reponse({"ok": True, "acces": avec_moteur(
            lambda moteur: assistant.section_accesses(moteur, time.time(), assistant.scope(ligne)))})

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
        page = (_PAGE_CODE.replace("__ROLE__", "manager" if role == "manager" else "chatteur")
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
        corps = ('<p class="doux">%d code(s), valables une fois pendant 48 heures. <b>Cette page ne les réaffichera '
                 'pas</b> : les transmettre maintenant. Relancer « Créer les codes manquants » annule ceux-ci et en '
                 'crée de nouveaux.</p><table><tr><th>Chatteur</th><th>Créneau</th><th>Code</th></tr>' % len(codes))
        for nom, creneau, code in codes:
            corps += "<tr><td>%s</td><td>%s</td><td><code>%s</code></td></tr>" % (e(nom), e(creneau or "—"), e(code))
        return _page_liste("Codes des chatteurs", corps + "</table>")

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
