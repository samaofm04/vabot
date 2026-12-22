"""Les resultats de Watchdog, pour le proprietaire : la page d'ensemble et la page d'un chatteur.

Avant, /watchdog/ empilait un bilan en texte, les reglages du bot Discord et les
alertes simulees : il fallait tout lire pour savoir comment l'equipe repondait.
La page se lit maintenant comme le tableau du manager dans l'extension :

  1. des tuiles : les resultats de toute l'equipe sur la periode choisie ;
  2. le tableau des acces, une ligne par personne, avec ses resultats et le
     bouton pour retirer l'acces ; cliquer une ligne ouvre la page du chatteur ;
  3. ce qui se passe en ce moment, modele par modele ;
  4. de quoi donner un acces (extension, codes) et le planning.

Rien n'est calcule ici : tout vient de mypuls_watchdog.assistant (team_view,
member_report), les memes chiffres que ceux que voit le manager. Ce module ne
fait que les poser sur la grille de watchdog_da. Tout texte venu des donnees
(noms, pseudos des fans) passe par html.escape.
"""

import html as _html
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import watchdog_da

e = _html.escape

PERIODES = ((1, "1 h"), (8, "8 h"), (24, "24 h"), (72, "3 j"))
VERDICTS = {"bon": ("Bon rythme", "oui"), "moyen": ("À surveiller", "mi"), "mauvais": ("Trop lent", "non")}
GENRES = {"wait": "sa conversation", "free": "sub non pris", "trend": "rythme", "quiet": "n'écrit plus", "idle": "inactivité"}
FINS = {"chatter": "terminé par lui", "lost": "extension fermée", "revoked": "accès retiré"}
SECTIONS = {"mym": "MYM", "onlyfans": "OnlyFans"}
TIRET = '<span class="doux">—</span>'


# --- de petites briques ---------------------------------------------------------------------------
def duree(secondes):
    if secondes is None:
        return "—"
    secondes = max(0, int(secondes))
    if secondes < 60:
        return "%d s" % secondes
    minutes = secondes // 60
    if minutes < 60:
        return "%d min" % minutes
    if minutes < 48 * 60:
        return "%d h %02d" % (minutes // 60, minutes % 60)
    return "%d j %d h" % (minutes // 1440, (minutes % 1440) // 60)


def _couleur(secondes, seuil):
    """La couleur d'un temps de reponse : celle de l'extension (vert, bientot la limite, hors limite)."""
    if secondes is None:
        return "vide"
    return "vert" if secondes < 0.7 * seuil else "orange" if secondes < seuil else "rouge"


def _heure(instant, fuseau, jour=False):
    if instant is None:
        return "—"
    return datetime.fromtimestamp(instant, fuseau).strftime("%d/%m %H:%M" if jour else "%H:%M")


def _tuile(valeur, intitule, classe, precision):
    return '<div class="tuile c-2 m-4 s-6 %s"><b>%s</b><span>%s</span><small>%s</small></div>' % (
        classe, e(str(valeur)), e(intitule), e(precision))


def _puce(texte, classe=""):
    return '<span class="etat %s">%s</span>' % (classe, e(texte))


def _verdict(valeur):
    return _puce(*VERDICTS[valeur]) if valeur in VERDICTS else TIRET


def _nombre(valeur, alerte=False):
    if not valeur:
        return TIRET if valeur is None else '<span class="doux">0</span>'
    return '<b class="vif">%d</b>' % valeur if alerte else "%d" % valeur


def segment(heures, adresse):
    """Le choix de la periode : des liens, pas un formulaire, pour que la page se partage telle quelle."""
    return '<span class="segment">%s</span>' % "".join(
        '<a class="bouton petit %s" href="%s?heures=%d">%s</a>' % (
            "choisi" if heures == nombre else "", adresse, nombre, libelle) for nombre, libelle in PERIODES)


def _periode(heures):
    return dict(PERIODES).get(heures, "%d h" % heures)


def _temps(secondes, seuil):
    """Un temps de reponse et sa barre, rapportee a la limite : on compare les lignes d'un coup d'oeil."""
    part = max(2, min(100, int(100 * secondes / seuil))) if seuil else 0
    classe = {"vert": "", "orange": "mi", "rouge": "hors"}[_couleur(secondes, seuil)]
    return '<div class="temps"><span>%s</span><span class="barre %s"><i style="width:%d%%"></i></span></div>' % (
        duree(secondes), classe, part)


def _rangee(niveau, titre, texte, droite, sous):
    return ('<div class="rangee %s"><i class="point"></i><div class="qui"><b>%s</b><span>%s</span></div>'
            '<div class="quand"><b>%s</b><span>%s</span></div></div>' % (niveau, e(titre), e(texte), e(droite), e(sous)))


def _carte(colonnes, titre, cote, corps, ancre=""):
    return '<section class="carte %s"%s><header class="carte-tete"><h3>%s</h3><span class="doux">%s</span></header>%s</section>' % (
        colonnes, ' id="%s"' % ancre if ancre else "", e(titre), cote, corps)


# --- la page d'ensemble ---------------------------------------------------------------------------
def _lire(moteur_de_page, base, heures):
    """Tout ce que la page montre, lu en une seule ouverture de la base. (donnees, erreur)."""
    if not base.exists():
        return None, "Watchdog n'a encore rien relevé : les résultats apparaîtront au premier tour de collecte."
    from mypuls_watchdog import assistant
    try:
        moteur = moteur_de_page()
        try:
            maintenant = time.time()
            return dict(vue=assistant.team_view(moteur, maintenant, None, heures),
                        acces=assistant.accesses(moteur, maintenant),
                        planning=assistant.roster_table(moteur, maintenant),
                        membres={p["user_id"]: p for p in assistant.roster(moteur)},
                        fuseau=ZoneInfo(moteur.config.timezone), maintenant=maintenant), None
        finally:
            moteur.close()
    except Exception as probleme:
        # Dit, jamais avale : une page vide sans explication ferait croire que personne ne travaille.
        return None, "Résultats indisponibles pour le moment (%s). Recharger la page dans quelques secondes." % (
            type(probleme).__name__)


def _tuiles(vue, heures):
    total, rapport, seuil = vue["totals"], vue["report"], vue["threshold"]
    reponses = sum(p["period"]["answers"] for p in vue["people"])
    moyenne = (sum(p["period"]["average"] * p["period"]["answers"] for p in vue["people"] if p["period"]["answers"])
               / reponses) if reponses else None
    alertes = rapport["alerts"]
    nombre_alertes = sum(alertes.values())
    return "".join((
        _tuile(total["on_shift"], "en shift", "vert" if total["on_shift"] else "vide",
               "%d sans assistant · %d absent(s)" % (total["without_assistant"], total["absent"])),
        _tuile(rapport["answers"], "réponses", "" if rapport["answers"] else "vide", "sur %s" % _periode(heures)),
        _tuile(duree(moyenne), "temps moyen", _couleur(moyenne, seuil), "limite %s" % duree(seuil)),
        _tuile(rapport["exceeded"], "hors limite", "rouge" if rapport["exceeded"] else "vide",
               "dont %d sub(s) non pris" % rapport["exceeded_free"]),
        _tuile(nombre_alertes, "avertissements", "orange" if nombre_alertes else "vide",
               "%d conv. · %d non pris · %d rythme" % (alertes["wait"], alertes["free"], alertes["trend"] + alertes["idle"])),
        _tuile(total["open"], "en attente", "rouge" if total["over"] else "" if total["open"] else "vide",
               "%d hors limite · %d de plus de 24 h" % (total["over"], total.get("old", 0)))))


def _chiffres_ligne(personne):
    """Les cinq cellules de resultat d'une ligne. Sans activite sur la periode : des tirets, pas des zeros."""
    if personne is None:
        return '<td class="num">%s</td>' % TIRET * 4 + "<td>%s</td>" % TIRET
    periode = personne["period"]
    return ('<td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td>%s</td>' % (
        _nombre(periode["answers"]), e(duree(periode["average"])) if periode["answers"] else TIRET,
        _nombre(periode["exceeded"], True), _nombre(sum(personne["alerts"].values())), _verdict(periode["verdict"])))


def _tableau_acces(donnees, heures):
    vue, maintenant, fuseau = donnees["vue"], donnees["maintenant"], donnees["fuseau"]
    personnes = {p["user_id"]: p for p in vue["people"]}
    rang = {p["user_id"]: i for i, p in enumerate(vue["people"])}
    chatteurs = [a for a in donnees["acces"] if a["role"] == "chatter"]
    # Les extensions d'abord, du rythme le plus inquietant au plus calme ; les codes en attente ensuite.
    chatteurs.sort(key=lambda a: (a["kind"] != "token", rang.get(a["user_id"], 10 ** 6), (a["label"] or "").lower()))
    managers = [a for a in donnees["acces"] if a["role"] == "manager"]
    equipes = {a["user_id"] for a in chatteurs}
    sans = [p for p in vue["people"] if p["user_id"] not in equipes]

    def modeles(identifiant):
        noms = (donnees["membres"].get(identifiant) or {}).get("models") or []
        return e(", ".join(noms[:3]) + (" +%d" % (len(noms) - 3) if len(noms) > 3 else "")) or TIRET

    def retirer(identifiant):
        return ('<form method="post" action="/watchdog/assistant/revoquer"><input type="hidden" name="acces" value="%d">'
                '<button type="submit" class="petit">Retirer</button></form>' % identifiant)

    def ligne(identifiant, nom, etat, action, chiffres):
        adresse = "/watchdog/chatteur/%d?heures=%d" % (identifiant, heures)
        return ('<tr class="lien" data-href="%s"><td class="nom"><a href="%s">%s</a></td><td>%s</td><td>%s</td>%s'
                '<td class="fin">%s</td></tr>' % (adresse, adresse, e(nom), modeles(identifiant), etat, chiffres, action))

    lignes, deja = "", set()
    for a in chatteurs:
        personne = personnes.get(a["user_id"])
        if a["kind"] == "code":
            etat = (_puce("déconnecté, son code reste valable") if a["used"]
                    else _puce("code remis, pas encore utilisé", "mi"))
        elif personne is not None and personne["state"] == "shift":
            etat = _puce("en shift depuis %s" % _heure(personne["shift_started_at"], fuseau), "oui")
        elif personne is not None and personne["state"] == "absent":
            etat = _puce("absent de son créneau", "non")
        elif personne is not None and personne["state"] == "sans_assistant":
            etat = _puce("chatte sans l'assistant", "mi")
        elif personne is not None and personne["state"] == "repos":
            etat = _puce("jour de repos")
        elif a["last_seen_at"] and maintenant - a["last_seen_at"] < 180:
            etat = _puce("extension ouverte")
        else:
            etat = _puce("hors shift")
        # Deux acces pour la meme personne (son extension et un nouveau code) : ses chiffres une seule fois.
        chiffres = _chiffres_ligne(personne if a["user_id"] not in deja else None)
        deja.add(a["user_id"])
        lignes += ligne(a["user_id"], a["label"] or "membre n° %d" % a["user_id"], etat, retirer(a["id"]), chiffres)
    if sans:
        lignes += '<tr class="sous"><td colspan="9">Actifs sur la période, sans extension</td></tr>'
        for personne in sans:
            code = ('<form method="post" action="/watchdog/assistant/code"><input type="hidden" name="role" value="chatter">'
                    '<input type="hidden" name="membre" value="%d"><button type="submit" class="petit">Créer un code</button>'
                    '</form>' % personne["user_id"])
            lignes += ligne(personne["user_id"], personne["label"], _puce(
                "chatte sans extension" if personne["state"] == "sans_assistant" else
                "absent de son créneau" if personne["state"] == "absent" else "sans extension",
                "non" if personne["state"] in ("sans_assistant", "absent") else ""), code, _chiffres_ligne(personne))
    if managers:
        lignes += '<tr class="sous"><td colspan="9">Managers</td></tr>'
        for a in managers:
            section = " + ".join(SECTIONS.get(p, p) for p in a["platforms"]) if a["platforms"] else "toute l'agence"
            if a["kind"] == "code":
                etat = (_puce("déconnecté, son code reste valable") if a["used"]
                    else _puce("code remis, pas encore utilisé", "mi"))
            elif a["last_seen_at"] and maintenant - a["last_seen_at"] < 180:
                etat = _puce("tableau ouvert", "oui")
            else:
                etat = _puce("extension installée")
            lignes += ('<tr><td class="nom"><b>%s</b></td><td>%s</td><td>%s</td><td colspan="5"></td>'
                       '<td class="fin">%s</td></tr>' % (e(a["label"] or "manager"), e(section), etat, retirer(a["id"])))
    if not lignes:
        return '<p class="vide">Aucun accès pour le moment. Remettre un code plus bas pour commencer.</p>'
    return ('<div class="defile"><table><tr><th>Nom</th><th>Modèles</th><th>État</th><th class="num">Réponses</th>'
            '<th class="num">Temps moyen</th><th class="num">Hors limite</th><th class="num">Avert.</th><th>Rythme</th>'
            '<th></th></tr>%s</table></div>' % lignes)


def _en_ce_moment(donnees):
    vue, fuseau = donnees["vue"], donnees["fuseau"]
    if vue["models"]:
        modeles = ('<div class="defile"><table><tr><th>Modèle</th><th class="num">Attente</th><th class="num">Hors limite</th>'
                   '<th class="num">Non pris</th><th class="num">Depuis</th></tr>%s</table></div>' % "".join(
                       '<tr><td class="nom"><b>%s</b><small>%s</small></td><td class="num">%s</td><td class="num">%s</td>'
                       '<td class="num">%s</td><td class="num">%s</td></tr>' % (
                           e(m["model"]), e(SECTIONS.get(m["platform"], "")), _nombre(m["open"]), _nombre(m["over"], True),
                           _nombre(m["free"]), e(duree(m["oldest"])) if m["oldest"] is not None else TIRET)
                       for m in vue["models"]))
    else:
        modeles = '<p class="vide">Aucun modèle suivi pour le moment.</p>'
    fil = "".join(_rangee("n%d%s" % (f["level"], "" if f["active"] else " calme"), f["label"], f["text"], _heure(f["at"], fuseau),
                          GENRES.get(f["kind"], "") + (" · en cours" if f["active"] else " · réglée"))
                  for f in vue["feed"][:8]) or '<p class="vide">Aucun avertissement sur la période.</p>'
    total = vue["totals"]
    relais = "".join(_rangee("n2" if r["case"] == "late" else "calme", r["word"].capitalize(), r["text"], _heure(r["at"], fuseau), "")
                     for r in (vue.get("relays") or [])[:8]) or '<p class="vide">Aucun relais relevé sur la période.</p>'
    return (_carte("c-12", "Relais entre chatteurs", "%d sur la période" % vue.get("relay_count", 0),
                   '<div class="rangees">%s</div>' % relais)
            + _carte("c-6 m-12", "Par modèle", "%d en attente · %d sub(s) non pris" % (total["open"], total["free"]), modeles)
            + _carte("c-6 m-12", "Derniers avertissements", "%d en cours" % total["active_alerts"],
                     '<div class="rangees">%s</div>' % fil))


def _donner(donnees, version):
    membres = sorted((donnees or {}).get("membres", {}).values(), key=lambda p: p["label"].lower()) if donnees else []
    options = "".join('<option value="%d">%s%s</option>' % (p["user_id"], e(p["label"]), " · a déjà l'extension" if p["paired"] else "")
                      for p in membres) or '<option value="">aucun membre relevé</option>'
    return ("""<section class="carte c-4 m-12">
<header class="carte-tete"><h3>L'extension</h3><span class="doux">version %s</span></header>
<div class="carte-corps">
<p>Dans Chrome : décompresser le fichier, ouvrir <b>chrome://extensions</b>, activer « Mode développeur », puis
« Charger l'extension non empaquetée » et choisir le dossier.</p>
<div class="actions"><a class="bouton fort" href="/watchdog/extension.zip">Télécharger youl4b-assistant.zip</a></div>
</div>
</section>
<section class="carte c-8 m-12">
<header class="carte-tete"><h3>Un code par personne</h3><span class="doux">valable jusqu'au retrait de l'accès</span></header>
<div class="carte-corps">
<p>La personne le saisit dans l'extension. Un manager peut ensuite remettre lui-même les codes de ses chatteurs
depuis son tableau.</p>
<div class="deux">
<form method="post" action="/watchdog/assistant/code" class="champs seul"><input type="hidden" name="role" value="chatter">
<label>Chatteur <select name="membre">%s</select></label>
<div class="actions"><button type="submit" class="fort">Code chatteur</button></div></form>
<form method="post" action="/watchdog/assistant/code" class="champs"><input type="hidden" name="role" value="manager">
<label>Manager <input name="nom" maxlength="60" placeholder="son nom" required></label>
<label>Section <select name="section"><option value="mym">MYM</option><option value="onlyfans">OnlyFans</option>
<option value="">Toute l'agence</option></select></label>
<div class="actions large"><button type="submit">Code manager</button></div></form>
</div>
</div>
</section>""" % (e(version or "?"), options))


def _planning(donnees):
    planning = (donnees or {}).get("planning") or []
    if planning:
        oui = lambda valeur: "oui" if valeur else "—"
        prevu = ('<div class="defile"><table><tr><th>Chatteur</th><th>Créneau</th><th>Repos</th><th>Note</th>'
                 "<th>Extension</th><th>Discord</th><th>Attendu</th></tr>%s</table></div>" % "".join(
                     "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                         e(l["label"]), e(l["slot"] or "à préciser"), e(l["rest"] or "—"), e(l["note"]), oui(l["paired"]),
                         oui(l["linked"]), oui(l["expected"])) for l in planning))
        compte = "%d chatteur(s), dont %d sans extension" % (len(planning), sum(1 for l in planning if not l["paired"]))
    else:
        prevu, compte = '<p class="vide">Aucun planning pour le moment.</p>', ""
    return ("""<section class="carte c-5 m-12">
<header class="carte-tete"><h3>Importer le planning</h3><span class="doux">heures de l'agence (Paris)</span></header>
<div class="carte-corps">
<p>Coller ici la liste des managers telle quelle (« Chatter du salon 14h à 20h », puis pour chacun « Nom mypuls »,
son e-mail et « Nom discord »). Chaque personne est reconnue par son e-mail MyPuls ; l'e-mail n'est pas gardé.
Le manager voit alors qui est attendu et absent, et le chatteur est invité à activer son assistant à l'heure de son
créneau. Rejouer l'import met à jour sans doublon.</p>
<form method="post" action="/watchdog/assistant/planning" class="champs seul">
<textarea name="texte" rows="6" aria-label="Liste des managers" placeholder="🔴 Chatter du salon 14h à 20h   Nom mypuls: …   e-mail   Nom discord: <@…>" required></textarea>
<div class="actions"><button type="submit" class="fort">Importer la liste</button></div></form>
<p class="petit">Les <b>jours de repos</b> se règlent par le manager, dans son tableau (bouton « Planning ») ; un jour
écrit à côté du créneau (« 02-08 / mercredi ») est pris comme jour de repos.</p>
</div>
<div class="carte-corps">
<div class="actions">
<form method="post" action="/watchdog/assistant/codes"><button type="submit">Créer les codes manquants</button></form>
</div>
<form method="post" action="/watchdog/assistant/planning" class="actions"><input type="hidden" name="action" value="vider">
<label class="coche"><input type="checkbox" name="confirme" value="oui" required> Vider le planning</label>
<button type="submit" class="rouge">Vider</button></form>
</div>
</section>""" + _carte("c-7 m-12", "Planning en vigueur", e(compte), prevu))


def _groupe(ancre, titre, texte, cote=""):
    return '<header class="groupe" id="%s"><h2>%s %s</h2><p>%s</p></header>' % (ancre, e(titre), cote, e(texte))


def corps(moteur_de_page, base, heures, version):
    """Tout le contenu de /watchdog/, sous l'en-tete : des blocs poses sur la grille de 12 colonnes."""
    donnees, erreur = _lire(moteur_de_page, base, heures)
    if donnees is None:
        haut = '<p class="avis c-12">%s</p>' % e(erreur)
    else:
        vue = donnees["vue"]
        nombre = len(donnees["acces"])
        haut = ('<section class="tuiles" id="resultats" aria-label="Résultats de l\'équipe">%s</section>' % _tuiles(vue, heures)
                + _groupe("acces", "Accès et résultats", "Une ligne par personne, avec ses résultats sur %s. Cliquer une ligne "
                          "ouvre la page du chatteur : ses temps de réponse conversation par conversation, ses "
                          "avertissements et ses shifts." % _periode(heures),
                          _puce("%d en shift" % vue["totals"]["on_shift"], "oui" if vue["totals"]["on_shift"] else ""))
                + '<section class="carte c-12"><header class="carte-tete"><h3>Accès en vigueur</h3><span class="doux">%d accès'
                  '%s</span></header>%s</section>' % (
                      nombre, " · %d autre(s) chatteur(s) sans activité ni accès" % vue["others"] if vue["others"] else "",
                      _tableau_acces(donnees, heures))
                + _groupe("moment", "En ce moment", "Les conversations qui attendent, modèle par modèle, et les derniers "
                          "avertissements reçus par les chatteurs. Une attente de plus de 24 heures est rangée à part : elle "
                          "ne compte plus ici.")
                + _en_ce_moment(donnees))
    return (haut
            + _groupe("donner", "Donner un accès", "L'extension que le chatteur active pendant qu'il chatte : elle lui montre "
                      "ses attentes, ses avertissements et son temps de réponse. Elle ne lit rien dans MyPuls et n'y fait rien.")
            + _donner(donnees, version)
            + _groupe("planning", "Planning", "Qui est attendu, et quand. Il sert à repérer les absents et à inviter chaque "
                      "chatteur à activer son assistant à l'heure de son créneau.")
            + _planning(donnees))


RAIL = (("Suivi", (("#resultats", "Résultats"), ("#acces", "Accès"), ("#moment", "En ce moment"))),
        ("Mise en place", (("#donner", "Donner un accès"), ("#planning", "Planning"))))
RAIL_BAS = (("/watchdog/reglages", "Réglages Discord"), ("/", "← Tableau de bord"))


# --- la page d'un chatteur ------------------------------------------------------------------------
def page_chatteur(moteur_de_page, base, membre, heures):
    """La page ouverte en cliquant une ligne du tableau des acces. None si ce membre n'est pas suivi."""
    if not base.exists():
        return None
    from mypuls_watchdog import assistant
    moteur = moteur_de_page()
    try:
        maintenant = time.time()
        detail = assistant.member_report(moteur, maintenant, membre, None, heures)
        if detail is None:
            return None
        fuseau = ZoneInfo(moteur.config.timezone)
        fiche = next((p for p in assistant.roster(moteur) if p["user_id"] == membre), None) or {}
        creneau = next((l for l in assistant.roster_table(moteur, maintenant) if l["user_id"] == membre), None)
        acces = [a for a in assistant.accesses(moteur, maintenant) if a["role"] == "chatter" and a["user_id"] == membre]
    finally:
        moteur.close()
    stats, seuil, alertes = detail["stats"], detail["threshold"], detail["alert_counts"]
    suivies = bool(detail.get("quiet_after"))       # les pauses d'ecriture : eteintes par defaut (decision du 18/12)
    nombre_alertes = sum(alertes.values())

    tuiles = "".join((
        _tuile(duree(stats["average"]), "temps moyen", _couleur(stats["average"], seuil), "médiane %s" % duree(stats["median"])),
        _tuile(duree(stats["longest"]), "plus longue", _couleur(stats["longest"], seuil), "limite %s" % duree(seuil)),
        _tuile(stats["answers"], "réponses", "" if stats["answers"] else "vide", "sur %s" % _periode(heures)),
        # « vue / pas ouverte » : ce que MyPuls disait de la conversation au dernier releve. Affiche seulement
        # quand il le dit : sinon la tuile garde son ancienne precision.
        _tuile(stats["exceeded"], "hors limite", "rouge" if stats["exceeded"] else "vide",
               "%d vue(s) · %d pas ouverte(s) · %d non pris" % (
                   stats.get("exceeded_seen", 0), stats.get("exceeded_unseen", 0), stats["exceeded_free"])
               if stats.get("exceeded_seen") or stats.get("exceeded_unseen")
               else "dont %d sub(s) non pris" % stats["exceeded_free"]),
        _tuile(nombre_alertes, "avertissements", "orange" if nombre_alertes else "vide",
               "%d conv. · %d non pris · %d rythme" % (alertes["wait"], alertes["free"], alertes["trend"] + alertes["idle"])
               + (" · %d pause" % alertes.get("quiet", 0) if suivies else "")),
        _tuile(stats["dismissed"], "écartées", "" if stats["dismissed"] else "vide", "retirées de sa liste"),
        # La note : la part de ses reponses arrivees a temps. C'est d'elle que vient le badge.
        _tuile("%d %%" % stats["score"] if stats.get("score") is not None else "—", "note · à temps",
               {"bon": "vert", "moyen": "orange", "mauvais": "rouge"}.get(stats.get("verdict"), "vide"),
               "%d comptée(s) · %d lente(s)" % (stats.get("counted") or 0, stats["exceeded"]))))
    if suivies:
        tuiles += _tuile(stats.get("pauses") or 0, "pauses d'écriture",
                         "orange" if stats.get("pauses_long") else "" if stats.get("pauses") else "vide",
                         "%s au total · %d longue(s)" % (duree(stats.get("pause_total") or 0), stats.get("pauses_long") or 0)
                         if stats.get("pauses") else "aucune de plus de %s" % duree(detail.get("quiet_after", 120)))

    if detail["answered"]:
        conversations = ('<div class="defile haut"><table><tr><th>Fan</th><th>Modèle</th><th class="num">A écrit</th>'
                         '<th class="num">Répondu</th><th class="num">Temps de réponse</th></tr>%s</table></div>' % "".join(
                             '<tr><td class="nom"><b>%s</b></td><td>%s</td><td class="num">%s</td><td class="num">%s</td>'
                             '<td class="num">%s</td></tr>' % (
                                 e(c["fan"]), e(c["model"]), _heure(c["since"], fuseau, heures > 24), _heure(c["at"], fuseau),
                                 _temps(c["waited"], seuil)) for c in detail["answered"]))
    else:
        conversations = '<p class="vide">Aucune réponse de sa part sur la période.</p>'

    if detail["models"]:
        modeles = ('<div class="defile"><table><tr><th>Modèle</th><th class="num">Rép.</th><th class="num">Moyen</th>'
                   '<th class="num" title="Ses réponses arrivées après la limite">Tardives</th></tr>%s</table></div>' % "".join(
                       '<tr><td class="nom"><b>%s</b><small>plus longue : %s</small></td><td class="num">%d</td>'
                       '<td class="num">%s</td><td class="num">%s</td></tr>' % (
                           e(m["model"]), e(duree(m["longest"])), m["answers"], e(duree(m["average"])),
                           _nombre(m["over"], True))
                       for m in detail["models"]))
    else:
        modeles = '<p class="vide">Aucune réponse sur la période.</p>'

    etats = {"open": "attend encore", "answered": "a fini par répondre", "closed": "sortie de la liste"}
    # Une attente de plus de 24 heures est rangee a part chez le chatteur : ici aussi, elle ne clignote plus.
    ancienne = lambda l: l["state"] == "open" and l["waited"] >= detail.get("old_after", 86400)
    retards = "".join(_rangee(
        "n1" if l["state"] == "open" and not ancienne(l) else "calme", "%s · %s" % (l["fan"], l["model"]),
        ("sa conversation" + (", vue sans réponse" if l.get("seen") is True else ", pas ouverte"
                              if l.get("seen") is False else "")
         if l["group"] == "mine" else "sub non pris") + " · le fan a écrit à %s" % _heure(
            l["since"], fuseau, l["waited"] >= 43200),
        duree(l["waited"]), "répondu par un collègue" if l["by_other"] else
        "rangée à part, plus de 24 h" if ancienne(l) else etats[l["state"]])
        for l in detail["late"]) or '<p class="vide">Aucun dépassement de la limite sur la période.</p>'

    avertissements = "".join(_rangee(
        "n%d%s" % (a["level"], "" if a["active"] else " calme"), GENRES.get(a["kind"], a["kind"]).capitalize(), a["text"],
        _heure(a["at"], fuseau, heures > 24), "en cours" if a["active"] else "réglée")
        for a in detail["warnings"]) or '<p class="vide">Aucun avertissement sur la période.</p>'

    if detail["shifts"]:
        lignes = ""
        for s in detail["shifts"]:
            bilan = s["summary"] or {}
            recues = sum((bilan.get("alerts") or {}).values())
            lignes += ('<tr><td>%s</td><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td>'
                       '<td class="num">%s</td><td class="num">%s</td><td>%s</td><td>%s</td></tr>' % (
                           _heure(s["started_at"], fuseau, True), _heure(s["ended_at"], fuseau),
                           e(duree(s["ended_at"] - s["started_at"])), _nombre(bilan.get("answers") or 0),
                           e(duree(bilan.get("average"))), _nombre(bilan.get("exceeded") or 0, True), _nombre(recues),
                           _verdict(bilan.get("verdict")), e(FINS.get(s["basis"], s["basis"] or ""))))
        shifts = ('<div class="defile"><table class="serre"><tr><th>Début</th><th>Fin</th><th class="num">Durée</th><th class="num">Réponses</th>'
                  '<th class="num">Moyen</th><th class="num">Hors limite</th><th class="num">Avert.</th><th>Rythme</th>'
                  '<th>Clôture</th></tr>%s</table></div>' % lignes)
    else:
        shifts = '<p class="vide">Aucun shift terminé sur les 7 derniers jours.</p>'

    ecartees = "".join(_rangee("calme", "%s · %s" % (d["fan"], d["model"]), "retirée de sa liste à %s" % _heure(d["at"], fuseau),
                               duree(d["waited"]), "d'attente à ce moment")
                       for d in detail["dismissed"]) or '<p class="vide">Aucune conversation écartée sur la période.</p>'

    # Les moments ou il a arrete d'ecrire : ni frappe dans MyPuls, ni message envoye.
    longue = detail.get("long_pause", 300)
    pauses = "".join(_rangee(
        "n2" if p["long"] else "calme",
        "de %s %s" % (_heure(p["started_at"], fuseau, heures > 24),
                      "· toujours en cours" if p["open"] else "à %s" % _heure(p["ended_at"], fuseau)),
        "longue pause : plus de %s" % duree(longue) if p["long"] else "courte pause", duree(p["duration"]), "sans écrire")
        for p in detail.get("pauses") or []) or (
            '<p class="vide">Aucune pause de plus de %s sur la période.</p>' % e(duree(detail.get("quiet_after", 120))))
    # Ses relais : ce qu'il a repondu a la place d'un collegue, ce qu'un collegue a repondu a sa place.
    relais = "".join(_rangee("n2" if r["case"] == "late" else "calme", r["word"].capitalize(), r["text"],
                             _heure(r["at"], fuseau, heures > 24), "")
                     for r in detail.get("relays") or []) or '<p class="vide">Aucun relais relevé sur la période.</p>'
    # Le rapport lu, on le supprime : deux gestes (deplier, puis confirmer), sans script.
    supprimer = ('<details class="supprimer"><summary class="petit">Supprimer ce rapport</summary>'
                 '<p class="doux">Ses bilans de shift, ses alertes réglées et les discussions closes auxquelles il a '
                 'répondu seront supprimés définitivement. Son shift en cours et ses attentes ouvertes restent suivis.%s</p>'
                 '<form method="post" action="/watchdog/assistant/effacer_chatteur"><input type="hidden" name="membre" value="%d">'
                 '<input type="hidden" name="confirmer" value="oui"><button type="submit" class="petit">Oui, supprimer définitivement'
                 '</button></form></details>' % (
                     " Dernière remise à zéro : %s." % e(_heure(detail["erased_at"], fuseau, True)) if detail.get("erased_at") else "",
                     membre))

    if detail["shift_started_at"]:
        etat = _puce("en shift depuis %s" % _heure(detail["shift_started_at"], fuseau), "oui")
    elif any(a["kind"] == "token" for a in acces):
        etat = _puce("hors shift")
    elif acces:
        etat = (_puce("déconnecté, son code reste valable") if acces[0]["used"]
                else _puce("code remis, pas encore utilisé", "mi"))
    else:
        etat = _puce("sans extension", "non")
    sous = " · ".join(filter(None, (
        "Modèles : " + ", ".join(fiche.get("models") or []) if fiche.get("models") else "",
        "créneau " + creneau["slot"] if creneau and creneau["slot"] else "",
        "repos " + creneau["rest"] if creneau and creneau["rest"] else "")))
    # Le resume en phrases, le meme que le bouton « Rapport » du tableau des managers : a selectionner et a copier.
    resume = detail.get("summary") or {}
    texte = resume.get("text") or ""
    en_phrases = ('<div class="carte-corps"><p>Toutes les observations de la période, en phrases : à relire, ou à copier dans le '
                  'rapport de fin de shift.</p><textarea readonly rows="%d" aria-label="Résumé des observations">%s</textarea></div>' % (
                      min(22, max(8, texte.count("\n") + 2)), e(texte))) if texte else '<p class="vide">Résumé indisponible.</p>'
    adresse = "/watchdog/chatteur/%d" % membre
    tete = ('<div><a class="fil" href="/watchdog/?heures=%d">← Watchdog</a><h1>%s</h1><p class="page-sous">%s</p></div>'
            '<div class="outils">%s%s%s</div>' % (
                heures, e(detail["label"]), e(sous or "Chatteur"), etat,
                _verdict(stats["verdict"]) if stats["verdict"] in VERDICTS else "", segment(heures, adresse)))
    contenu = ('<section class="tuiles" id="resume" aria-label="Résultats du chatteur">%s</section>' % tuiles
               + _carte("c-12", "Résumé des observations", e(_periode(heures)), en_phrases, "rapport")
               + _carte("c-8 m-12", "Temps de réponse par conversation", "%d réponse(s) · limite %s" % (
                   len(detail["answered"]), duree(seuil)), conversations, "conversations")
               + _carte("c-4 m-12", "Par modèle", "", modeles)
               + _carte("c-6 m-12", "Hors limite", "%d sur %s" % (len(detail["late"]), _periode(heures)),
                        '<div class="rangees haut">%s</div>' % retards, "retards")
               + _carte("c-6 m-12", "Avertissements reçus", "%d sur %s" % (len(detail["warnings"]), _periode(heures)),
                        '<div class="rangees haut">%s</div>' % avertissements, "avertissements")
               + _carte("c-6 m-12", "Relais entre chatteurs", "%d sur %s" % (len(detail.get("relays") or []), _periode(heures)),
                        '<div class="rangees haut">%s</div>' % relais, "relais")
               + (_carte("c-6 m-12", "A arrêté d'écrire", "%d sur %s" % (len(detail.get("pauses") or []), _periode(heures)),
                         '<div class="rangees haut">%s</div>' % pauses, "pauses") if suivies else "")
               + _carte("c-6 m-12", "Rapport lu ?", "", supprimer, "supprimer")
               + _carte("c-8 m-12", "Shifts terminés", "7 derniers jours", shifts, "shifts")
               + _carte("c-4 m-12", "Conversations écartées", "%d" % len(detail["dismissed"]),
                        '<div class="rangees">%s</div>' % ecartees))
    rail = watchdog_da.rail(
        (("Chatteur", (("#resume", "Résumé"), ("#rapport", "Rapport"), ("#conversations", "Conversations"), ("#retards", "Hors limite"),
                       ("#avertissements", "Avertissements"), ("#relais", "Relais")) + ((("#pauses", "Pauses"),) if suivies else ())
          + (("#shifts", "Shifts"),)),),
        (("/watchdog/?heures=%d" % heures, "← Watchdog"),))
    return watchdog_da.page("%s · Watchdog" % detail["label"], rail, tete, contenu)
