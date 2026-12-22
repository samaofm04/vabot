"""Ce que la liste des chatteurs affiche EN PLUS des ventes de la periode.

La page « Revenus chatteurs » sait deja lire les ventes (mypuls.fetch_team_stats).
Ce module ajoute ce qui sert a juger un chatteur d'un coup d'oeil : la periode
d'avant (pour le petit % de hausse ou de baisse), les messages et les PPV
envoyes, et la presence.

TOUT EST LU APRES LA PAGE, par /mypuls/chatters/complement.json. La page de
paie ne doit jamais attendre ni tomber parce qu'un chiffre de confort manque :
si un appel echoue ici, la colonne affiche « — », l'erreur est NOMMEE dans la
reponse, et les ventes comme la paie restent exactes.

Aucune ecriture : ce module ne fait que lire MyPuls -- et, depuis le
19/12/2026, Infloww pour les models que MyPuls ne voit pas (stats_equipe).
"""
import calendar
import html
import os
import threading
import time
from datetime import date, timedelta

from revenus_dates import transaction_hour

# Les frais des deux plateformes, pour passer du net au brut a l'affichage.
# MEMES VALEURS que OF_FEE / MYM_FEE du tableau de bord (web_upload.py) : la
# bascule Net / Brut doit donner le meme chiffre sur les deux ecrans.
# OnlyFans : MyPuls rend le brut, le net vaut brut x 0,80 (constate vente par
# vente le 18/11/2026). MYM : MyPuls ne rend QUE le net, le brut est calcule.
FRAIS_OF = 0.20
FRAIS_MYM = 0.26

# Les quatre shifts du menu « Shift » de la page. Une vente de la periode
# d'avant est rangee dans son shift ici, pour que le % suive le filtre.
CRENEAUX = ((2, 8), (8, 14), (14, 20), (20, 2))

# Le nom que la page donne aux ventes que MyPuls n'a rattachees a personne
# quand il ne leur en donne aucun (mypuls._team_stats_par_api). Les ventes des
# deux periodes doivent porter CE nom-la : sinon la ligne « non attribue »
# existe dans la liste mais aucune vente ne la retrouve, et elle disparait au
# premier filtre.
SANS_CHATTEUR = "(non attribué)"

_CACHE = {}
_VERROU = threading.Lock()
_TTL_OUVERTE = 600        # periode en cours : les chiffres bougent
_TTL_CLOSE = 3600         # periode terminee : ils ne bougent plus


def periode_precedente(debut: str, fin: str):
    """La periode a laquelle comparer, comme MyPuls le fait pour ses quinzaines.

    Une quinzaine se compare a la quinzaine d'avant (1-15 <-> 16-fin du mois
    precedent), un mois entier au mois d'avant. Toute autre plage se compare
    aux memes N jours juste avant. Sans ces deux cas, le 1-15 novembre (15
    jours) etait compare au 17-31 octobre : un jour de la quinzaine d'avant
    manquait, et tous les % sortaient un peu trop hauts.
    """
    d, f = date.fromisoformat(debut), date.fromisoformat(fin)
    dernier = calendar.monthrange(d.year, d.month)[1]
    meme_mois = (d.year, d.month) == (f.year, f.month)
    if meme_mois and d.day == 1 and f.day == 15:
        veille = d - timedelta(days=1)
        return veille.replace(day=16).isoformat(), veille.isoformat()
    if meme_mois and d.day == 16 and f.day == dernier:
        return d.replace(day=1).isoformat(), d.replace(day=15).isoformat()
    if meme_mois and d.day == 1 and f.day == dernier:
        veille = d - timedelta(days=1)
        return veille.replace(day=1).isoformat(), veille.isoformat()
    jours = (f - d).days + 1
    return (d - timedelta(days=jours)).isoformat(), (d - timedelta(days=1)).isoformat()


def creneau(heure: int) -> int:
    """Le rang du shift qui contient cette heure, ou -1 (heure illisible)."""
    if not isinstance(heure, int) or heure < 0:
        return -1
    for i, (a, b) in enumerate(CRENEAUX):
        if (a <= heure < b) if a < b else (heure >= a or heure < b):
            return i
    return -1


def est_usd(devise) -> bool:
    cs = str(devise or "").upper()
    return "USD" in cs or "$" in cs


def famille(libelle) -> str:
    """'p' (PPV vendu en message), 't' (pourboire), 'u' (media push),
    'd' (media a la demande), '' (autre).

    UNE SEULE regle pour les deux periodes et pour le navigateur : la page
    recoit cette lettre avec chaque vente (cle « k ») au lieu de reclasser le
    libelle de son cote. Deux classements du meme libelle finissent par
    diverger, et le % comparerait alors deux choses differentes.
    """
    import mypuls
    # « u » (media push) et « d » (media a la demande) : les deux cases que
    # le proprietaire a demandees le 18/11/2026 dans le bloc du haut. A cette
    # date l'API MyPuls ne les envoie PAS (21 558 ventes depuis 2024 : rien
    # que « Média privé » et « Pourboires »), alors que le site MyPuls les
    # montre a part. La regle est prete pour le jour ou elles arriveront :
    # elles iront dans leur case au lieu de grossir le total sans etre
    # rangees nulle part. Testees AVANT les familles classiques, pour qu'un
    # « Média push » ne soit jamais compte comme un PPV de conversation.
    nu = mypuls._sans_accent(str(libelle or ""))
    if "push" in nu:
        return "u"
    if "demande" in nu or "on demand" in nu or "on-demand" in nu:
        return "d"
    f = mypuls.categorie_transaction(libelle)
    return "p" if f == "Messages" else "t" if f == "Tips" else ""


def agreger_ventes(transactions) -> list:
    """Les ventes d'une periode, resserrees : une ligne par (chatteur, model,
    shift) -> [chatteur, model, shift, usd, total, ppv, tips, nb_ppv].

    Le detail vente par vente de la periode d'avant ne sert a rien a l'ecran ;
    l'envoyer doublerait le poids de la page. Cette forme garde exactement ce
    qu'il faut pour que le % suive les filtres (plateforme, model, shift).
    Les montants restent dans la devise de la vente : c'est le navigateur qui
    convertit, avec le meme taux et la meme bascule Net / Brut que le reste.
    """
    par = {}
    for t in transactions or []:
        cle = ((str(t.get("chatter") or "").strip() or SANS_CHATTEUR).lower(), str(t.get("creator") or ""),
               creneau(transaction_hour(t.get("date", ""))), 1 if est_usd(t.get("currency")) else 0)
        ligne = par.setdefault(cle, [0.0, 0.0, 0.0, 0])
        try:
            montant = float(t.get("amount") or 0)
        except (TypeError, ValueError):
            continue
        ligne[0] += montant
        k = famille(t.get("type"))
        if k == "p":
            ligne[1] += montant
            ligne[3] += 1
        elif k == "t":
            ligne[2] += montant
    return [[c[0], c[1], c[2], c[3], round(v[0], 2), round(v[1], 2), round(v[2], 2), v[3]]
            for c, v in par.items()]


def comptes() -> dict:
    """{pseudo: identifiant} des comptes des creatrices, par l'API d'abord.

    La page tenait cette liste de mypuls.list_creators(), qui lit le site de
    MyPuls avec le cookie. Constate en ligne le 18/11/2026 : elle revenait
    VIDE sur le serveur, sans erreur. Deux effets, aucun message : plus une
    seule photo de model sur la page (pastilles en initiales), et les messages
    ne pouvaient pas etre lus compte par compte. L'API, elle, connait les 13
    comptes : on part d'elle, et le cookie ne fait que completer.
    """
    import mypuls
    liste = {}
    try:
        for c in mypuls.api_creators_cached() or []:
            if isinstance(c, dict) and c.get("pseudo") and c.get("id") is not None:
                liste[str(c["pseudo"])] = c["id"]
    except Exception:
        pass
    try:
        r = mypuls.list_creators()
        if r.get("ok"):
            for nom, cid in (r.get("creators") or {}).items():
                liste.setdefault(str(nom), cid)
    except Exception:
        pass
    return liste


#: Les messages d'un compte sur une periode, gardes a part du complement : ils
#: coutent un appel par compte, et la meme periode d'avant sert a plusieurs
#: ecrans. Periode terminee : 6 h. Periode en cours : 15 minutes.
_CACHE_MESSAGES = {}


def _messages_d_un_compte(debut, fin, compte):
    cle = (str(debut), str(fin), str(compte))
    with _VERROU:
        vu = _CACHE_MESSAGES.get(cle)
        if vu and time.time() - vu[0] < (21600 if str(fin) < date.today().isoformat() else 900):
            return vu[1], ""
    lignes, erreur = _lire_messages_d_un_compte(debut, fin, compte)
    if lignes is not None:
        with _VERROU:
            _CACHE_MESSAGES[cle] = (time.time(), lignes)
    return lignes, erreur


def _lire_messages_d_un_compte(debut, fin, compte):
    import mypuls
    r = mypuls.api_team_messages_stats(debut, fin, creator=str(compte))
    if not r.get("ok"):
        return None, r.get("error") or "messages indisponibles"
    lignes = {}
    for m in r.get("par_chatteur") or []:
        nom = str(m.get("user") or "").strip().lower()
        if not nom:
            continue
        try:
            lignes[nom] = [int(m.get("total_messages") or 0), int(m.get("ppv_messages") or 0)]
        except (TypeError, ValueError):
            continue
    return lignes, ""


def messages(debut: str, fin: str, comptes: dict) -> dict:
    """Messages et PPV envoyes par chatteur, compte par compte.

    Rend {lignes: [[chatteur, model, messages, ppv_envoyes]], par_compte, erreurs, notes}.
    `erreurs` : une panne passagere (la reponse ne sera pas gardee, on retentera).
    `notes` : un constat stable sur ce que MyPuls rend — il s'affiche, et la
    reponse est gardee quand meme. Sans cette difference, un MyPuls qui ignore
    le filtre par compte aurait relance une trentaine d'appels a chaque
    ouverture de la page, pour retomber sur le meme constat.

    POURQUOI COMPTE PAR COMPTE. La page filtre par plateforme (MYM / OF US /
    OF FR). Un total « tous comptes » sous un filtre donnerait un golden ratio
    faux pour tout chatteur qui travaille des deux cotes.

    ET POURQUOI ON LE VERIFIE. Rien ne garantit que MyPuls respecte le filtre
    par compte sur cet appel : s'il l'ignorait, chaque compte rendrait le total
    et la somme serait multipliee par le nombre de comptes, sans une erreur. On
    relit donc le total « tous comptes » et on compare. Si la somme des comptes
    ne le recoupe pas, on rend le total seul (model « * ») et `par_compte` vaut
    False : la page le DIT au lieu d'afficher un chiffre gonfle.
    """
    tout, err = _messages_d_un_compte(debut, fin, "all")
    if tout is None:
        return {"lignes": [], "par_compte": False, "erreurs": ["Messages : " + err], "notes": []}
    noms = [(nom, cid) for nom, cid in (comptes or {}).items() if cid is not None]
    erreurs, notes, lignes, somme = [], [], [], 0
    if noms:
        # UN APPEL A LA FOIS, pas une rafale. Lances a quatre de front, ces
        # appels (un par compte, pour deux periodes) arrivaient par paquets
        # d'une trentaine en quelques secondes, en plus de ceux de la page. Le
        # 18/11/2026, le repartiteur de MyPuls s'est mis a rendre des pages a
        # la place des donnees, des cles ont ete ecartees, et la page de paie
        # est tombee. Ce complement est un confort : il peut prendre dix
        # secondes, il ne doit pas couter la page.
        rendus = []
        for _nom, _cid in noms:
            rendus.append(_messages_d_un_compte(debut, fin, _cid))
            if rendus[-1][0] is None:
                break                     # MyPuls refuse : inutile d'insister sur les comptes suivants
        rendus += [(None, "non lu")] * (len(noms) - len(rendus))
        for (nom, _cid), (par_chatteur, e) in zip(noms, rendus):
            if par_chatteur is None:
                if e != "non lu":             # le premier refus suffit a le dire
                    erreurs.append("Messages de %s : %s" % (nom, e))
                continue
            for chatteur, (nb, ppv) in par_chatteur.items():
                if nb or ppv:
                    lignes.append([chatteur, nom, nb, ppv])
                    somme += nb
    total = sum(v[0] for v in tout.values())
    recoupe = bool(lignes) and not erreurs and abs(somme - total) <= max(5, 0.02 * total)
    if not recoupe:
        if not noms:
            erreurs.append("Messages : liste des comptes indisponible, total tous comptes affiche")
        elif not erreurs:
            notes.append("Messages et PPV envoyés : le détail par compte (%d messages) ne recoupe pas "
                         "le total (%d), le total tous comptes est affiché" % (somme, total))
        lignes = [[c, "*", v[0], v[1]] for c, v in tout.items() if v[0] or v[1]]
    return {"lignes": lignes, "par_compte": recoupe, "erreurs": erreurs, "notes": notes}


def presence(ventes_des_deux_periodes) -> dict:
    """{chatteur: [en_ligne, derniere_activite]} depuis la liste de l'equipe.

    L'API ne nomme ses membres que par un identifiant ; c'est la vente qui
    porte a la fois l'identifiant et le nom du chatteur. Un chatteur sans
    aucune vente sur les deux periodes n'a donc pas de presence ici — il n'est
    de toute facon pas dans la liste.
    """
    import mypuls
    r = mypuls.api_users()
    if not r.get("ok"):
        return {"lignes": {}, "erreurs": ["Présence : " + str(r.get("error") or "indisponible")]}
    par_id = {}
    for m in r.get("membres") or []:
        if isinstance(m, dict) and m.get("user_id") is not None:
            par_id[str(m.get("user_id"))] = [bool(m.get("is_active_now")),
                                              str(m.get("last_activity_at") or "")]
    lignes = {}
    for t in ventes_des_deux_periodes or []:
        nom = str(t.get("chatter") or "").strip().lower()
        uid = t.get("attributed_user_id")
        if nom and uid is not None and nom not in lignes and str(uid) in par_id:
            lignes[nom] = par_id[str(uid)]
    return {"lignes": lignes, "erreurs": []}


def models_a_completer(comptes: dict, lignes_mypuls, deja: list) -> list:
    """Les comptes MyPuls sans messages MyPuls qu'Infloww connait (Lia) : voir
    revenus_infloww.models_a_completer. Infloww ne se lit QUE par cette porte
    (tests_site le verrouille) : la regle vit la-bas, pas ici."""
    import revenus_infloww
    return revenus_infloww.models_a_completer(comptes, lignes_mypuls, deja)


def complement(debut: str, fin: str, comptes: dict, ventes: list = None, frais: bool = False) -> dict:
    """Tout ce que la liste lit apres coup, en une reponse.

    `ventes` : les ventes de la periode affichee, deja lues par la page (elles
    ne servent ici qu'a relier un chatteur a son identifiant d'equipe).
    """
    try:
        avant = periode_precedente(debut, fin)
    except ValueError:
        return {"ok": False, "erreurs": ["Période illisible : %s → %s" % (debut, fin)]}
    # Au-dela de 90 jours (« Annee », « Tout »), pas de comparaison : la
    # periode d'avant serait aussi longue (pour « Tout », elle remonterait a
    # 1913), et MyPuls refuse les periodes de plus de 92 jours. On le DIT ;
    # les colonnes de comparaison affichent « — ».
    try:
        longue = (date.fromisoformat(fin) - date.fromisoformat(debut)).days >= 90
    except ValueError:
        longue = False
    if longue:
        return {"ok": True, "avant": None, "ventes_avant": None, "messages": None, "messages_avant": None,
                "presence": {}, "erreurs": [], "frais": {"of": FRAIS_OF, "mym": FRAIS_MYM},
                "creneaux": [list(c) for c in CRENEAUX],
                "notes": ["Période de plus de 90 jours : pas de comparaison avec la période d’avant, "
                          "ni messages, PPV envoyés et posts (MyPuls ne les rend que par tranches de 92 jours)."]}
    cle = (debut, fin, tuple(sorted((str(k), str(v)) for k, v in (comptes or {}).items())))
    close = fin < date.today().isoformat()
    with _VERROU:
        vu = None if frais and not close else _CACHE.get(cle)
        if vu and time.time() - vu[0] < (_TTL_CLOSE if close else _TTL_OUVERTE):
            return vu[1]
    import mypuls
    erreurs = []
    rep = {"ok": True, "avant": list(avant), "frais": {"of": FRAIS_OF, "mym": FRAIS_MYM},
           "creneaux": [list(c) for c in CRENEAUX]}

    # MEME PORTE que la page (stats_equipe) : sans les ventes Infloww de la
    # periode d'avant, le % d'un chatteur Infloww comparerait ses ventes a zero.
    prec = stats_equipe(avant[0], avant[1], use_cache=True)
    if prec.get("ok"):
        ventes_avant = prec.get("transactions") or []
        rep["ventes_avant"] = agreger_ventes(ventes_avant)
    else:
        ventes_avant = []
        rep["ventes_avant"] = None
        erreurs.append("Période d'avant : " + str(prec.get("error") or "indisponible"))

    notes = []
    for nom, d0, d1 in (("messages", debut, fin), ("messages_avant", avant[0], avant[1])):
        m = messages(d0, d1, comptes)
        rep[nom] = m["lignes"] if (m["lignes"] or not m["erreurs"]) else None
        rep[nom + "_par_compte"] = m["par_compte"]
        erreurs.extend(m["erreurs"])
        notes.extend(n for n in m["notes"] if n not in notes)
    rep["notes"] = notes

    # Les models lues chez Infloww : leurs messages et PPV envoyes PAR MODEL
    # (Infloww refuse le detail par chatteur a la cle). Sans eux, l'« Unlock
    # ratio » divisait les PPV debloques d'Emy, Khloe… par les seuls PPV
    # envoyes chez MyPuls (21/12/2026 : « je n'arrive pas a le voir »).
    import revenus_infloww
    cur = stats_equipe(debut, fin, use_cache=True)
    for nom, res_periode, (d0, d1), cle_mp in (("messages_models", cur, (debut, fin), "messages"),
                                                ("messages_models_avant", prec, avant, "messages_avant")):
        lues = list(((res_periode or {}).get("infloww") or {}).get("creatrices") or [])
        completees = models_a_completer(comptes, rep.get(cle_mp), lues)
        lues += completees
        try:
            m = revenus_infloww.messages_models(lues, date.fromisoformat(d0), date.fromisoformat(d1))
        except Exception as e:                       # noqa: BLE001
            m = {"lignes": [], "erreurs": ["Messages Infloww : %s" % str(e)[:60]]}
        rep[nom] = m["lignes"]
        erreurs.extend(x for x in m["erreurs"] if x not in erreurs)
        if nom == "messages_models":
            # Leurs ventes MyPuls n'ont pas de chatteur : les PPV debloques
            # PAR UN CHATTEUR de l'« Unlock ratio » viennent d'Infloww.
            try:
                d = revenus_infloww.debloques_attribues(completees, date.fromisoformat(d0),
                                                        date.fromisoformat(d1))
            except Exception as e:                   # noqa: BLE001
                d = {"lignes": [], "erreurs": ["PPV débloqués Infloww : %s" % str(e)[:60]]}
            rep["debloques_models"] = d["lignes"]
            erreurs.extend(x for x in d["erreurs"] if x not in erreurs)

    p = presence(list(ventes or []) + list(ventes_avant))
    rep["presence"] = p["lignes"]
    erreurs.extend(p["erreurs"])

    rep["erreurs"] = erreurs
    # Une reponse amputee n'est pas gardee : la prochaine ouverture retente,
    # au lieu de servir « indisponible » pendant une heure pour un 429 passager.
    if not erreurs:
        with _VERROU:
            _CACHE[cle] = (time.time(), rep)
    return rep


def quinzaines(jour: date) -> list:
    """[(debut, fin)] de la quinzaine en cours et de la precedente, bornes
    entieres : les memes dates que les deux raccourcis de la page, sinon la
    preparation remplirait une memoire que personne ne lit."""
    from calendar import monthrange
    d = jour.replace(day=1 if jour.day <= 15 else 16)
    f = jour.replace(day=15 if jour.day <= 15 else monthrange(jour.year, jour.month)[1])
    fp = d - timedelta(days=1)
    dp = fp.replace(day=1 if fp.day <= 15 else 16)
    return [(d.isoformat(), f.isoformat()), (dp.isoformat(), fp.isoformat())]


def prechauffer(jour: date = None) -> list:
    """Lit d'avance ce que la page des revenus lit apres coup.

    Proprietaire, 22/12/2026 : les tips et l'« Unlock ratio » « mettent des
    points », trop longtemps. A froid, le complement fait un appel par compte
    et par periode, l'un apres l'autre (plus de 45 s mesurees) ; une fois lu,
    il se rend en moins d'une seconde. Le site l'appelle toutes les 9 minutes,
    un peu avant que la memoire de la periode en cours expire (_TTL_OUVERTE)."""
    rendu = []
    jour = jour or date.today()
    hier = (jour - timedelta(days=1)).isoformat()
    # « Hier » et « 7 j » ensuite : les deux autres raccourcis de tous les jours.
    # Pas 30 j ni Mois : trop lourds a relire toutes les 9 minutes.
    for debut, fin in quinzaines(jour) + [(hier, hier), ((jour - timedelta(days=6)).isoformat(), jour.isoformat())]:
        cur = stats_equipe(debut, fin, use_cache=True)
        ventes = (cur.get("transactions") or []) if cur.get("ok") else []
        rep = complement(debut, fin, comptes(), ventes, frais=True)
        rendu.append((debut, fin, not rep.get("erreurs")))
    return rendu


SEGMENTS = ("all", "mym", "of_us", "of_fr")


def posts(debut: str, fin: str, taux: float, exclure=()) -> dict:
    """Le revenu des POSTS de la periode, par segment : {segment: [net, brut]},
    en dollars. Pour la case « Posts » du bloc du haut.

    LE MEME CHIFFRE QUE LA CASE « Posts » DU DASHBOARD, parce qu'il sort de la
    meme fonction (mypuls.api_overview : API MyPuls + Infloww) et du meme
    calcul du brut. Le proprietaire a demande cette case le 18/11/2026 en
    montrant le Dashboard : un second calcul aurait fini par afficher deux
    « Posts » differents pour la meme periode.

    Ce n'est PAS une vente de chatteur (un post se vend sur le fil, sans
    conversation) : le journal des ventes n'en contient aucune, et ce montant
    n'entre ni dans le total du bloc ni dans la paie.

    Au-dela de 90 jours, rien : MyPuls refuse les periodes de plus de 92 jours.
    """
    import mypuls
    try:
        if (date.fromisoformat(fin) - date.fromisoformat(debut)).days >= 90:
            return {"lignes": None, "erreurs": [], "partiel": False}
    except ValueError:
        return {"lignes": None, "erreurs": ["Posts : période illisible"], "partiel": False}
    if not mypuls.api_configured():
        return {"lignes": None, "erreurs": ["Posts : aucune clé d'API MyPuls"], "partiel": False}
    # UN COMPTE A LA FOIS, avant l'agregat. api_overview precharge les
    # creatrices a six de front ; c'est supportable depuis le Dashboard, mais
    # cette page vient deja de lire les ventes et lit les messages au meme
    # moment : le 18/11/2026, une rafale partie d'ici a fait ecarter 8 cles
    # sur 11. Les releves lus ici restent 5 minutes en memoire, l'agregat
    # qui suit ne refait donc aucun appel.
    try:
        for c in (mypuls.api_creators_cached() or []):
            if c.get("active"):
                mypuls.api_creator_stats_cached(c.get("id"), debut, fin)
    except Exception:
        pass                          # l'agregat sait lire ce qui manque
    lignes, erreurs, partiel = {}, [], False
    for seg in SEGMENTS:
        try:
            ov = mypuls.api_overview(debut, fin, taux, exclude=exclure, segment=seg)
        except Exception as e:                       # noqa: BLE001
            ov = {"ok": False, "error": "%s : %s" % (type(e).__name__, e)}
        if not ov.get("ok"):
            return {"lignes": None, "partiel": False,
                    "erreurs": ["Posts : " + str(ov.get("error") or "indisponible")[:120]]}
        net = float((ov.get("types") or {}).get("Posts") or 0)
        brut = (float((ov.get("types_of") or {}).get("Posts") or 0) / (1 - FRAIS_OF)
                + float((ov.get("types_mym") or {}).get("Posts") or 0) / (1 - FRAIS_MYM))
        lignes[seg] = [round(net, 2), round(brut, 2)]
        if seg == "all" and ov.get("errors"):
            # Une creatrice dont la lecture a RATE : le chiffre est un minimum,
            # on le dit. Les « manquantes » n'en sont pas : ce sont des
            # creatrices que MyPuls ne voit plus du tout (deux le 18/11/2026,
            # et la case affichait « ≥ » en permanence pour un chiffre
            # identique a celui du Dashboard, qui les signale deja lui-meme).
            partiel = True
    return {"lignes": lignes, "erreurs": erreurs, "partiel": partiel}


# ───────────── MyPuls + Infloww : les ventes de la page ─────────────
#
# DECISION DU PROPRIETAIRE, 19/12/2026 (« branche inflow stp », puis « a part
# pour Lia ou il y a deja MyPuls »). En OF US la page ne montrait que Lia :
# Emy, Khloe, Jessye, Luna et Lexie sont chattees dans Infloww, que MyPuls ne
# voit pas -- 1 442 ventes, 38 418 $ bruts du 20/11 au 19/12, absentes sans un
# mot. Leurs ventes sont lues chez Infloww (revenus_infloww.ventes_chatteurs)
# et AJOUTEES a celles de MyPuls, a la meme forme : le graphique, les filtres,
# la liste des chatteurs et la paie les lisent sans une regle de plus.
#
# Une model visible chez MyPuls reste a MyPuls (Lia) : rien n'est compte deux
# fois. C'est le tri du dashboard (revenus_infloww._trier), pas un second.
#
# NE LISENT PAS INFLOWW, volontairement : la paie des managers et mini-boss
# (un mini-boss au perimetre « OnlyFans » verrait sa paie changer sans l'avoir
# decide), le registre Excel et le Google Sheet. A faire sur demande, chiffree.

#: Ce que la page attend d'Infloww avant de s'afficher sans lui. Une longue
#: periode (« Tout » = un an chez Infloww) demande des centaines d'appels : la
#: lecture continue en tache de fond et la page le DIT, au lieu de tomber sur
#: le delai du serveur.
ATTENTE_INFLOWW_S = 20
_INFLOWW = {}             # (debut, fin) -> (heure, releve)
_INFLOWW_EN_COURS = {}    # (debut, fin) -> fil de lecture
_INFLOWW_ATTENDUS = set()  # periodes dont la page est partie sans Infloww
_INFLOWW_TTL = 300        # un releve complet
_INFLOWW_TTL_ERREUR = 30  # un releve en erreur : la page suivante reessaie
#: Rappels lances quand une lecture finit APRES le depart de la page : le site
#: y accroche l'oubli de sa page gardee en memoire, pour que le rechargement
#: suivant montre Infloww au lieu de la note « encore en lecture ».
APRES_INFLOWW = []


def _lire_infloww(debut: str, fin: str, noms_vus: tuple) -> dict:
    import mypuls
    import revenus_infloww
    comptes_mp = mypuls.api_creators_cached() or []
    if not comptes_mp:
        # Sans la liste des comptes MyPuls, plus rien ne dit qu'une model est
        # deja lue chez lui : la lire aussi chez Infloww la compterait deux fois.
        return {"transactions": [], "creatrices": [],
                "erreurs": ["liste des comptes MyPuls indisponible : Infloww n'est pas lu"]}
    # Les models OnlyFans de MyPuls, PLUS celles dont la periode porte des
    # ventes : le pseudo de Lia chez Infloww (« aileney ») n'est pas celui de
    # la table, seul son NOM empeche de la lire des deux cotes.
    of_mypuls = [(c.get("id"), c.get("pseudo")) for c in comptes_mp if c.get("platform") == "onlyfans"]
    of_mypuls += [(None, n) for n in noms_vus]
    return revenus_infloww.ventes_chatteurs(
        [c.get("id") for c in comptes_mp if c.get("active")],
        date.fromisoformat(debut), date.fromisoformat(fin), (), of_mypuls)


def _releve_infloww(debut: str, fin: str, noms_vus: tuple, attente: float):
    """(releve ou None, encore en lecture). Un seul lecteur par periode."""
    cle = (debut, fin)

    def frais():
        vu = _INFLOWW.get(cle)
        if not vu:
            return None
        duree = _INFLOWW_TTL_ERREUR if vu[1].get("erreurs") else _INFLOWW_TTL
        return vu[1] if time.time() - vu[0] < duree else None

    def lire():
        try:
            rel = _lire_infloww(debut, fin, noms_vus)
        except Exception as e:                   # noqa: BLE001
            # Une panne ici ne doit pas emporter MyPuls : on la DIT.
            rel = {"transactions": [], "creatrices": [],
                   "erreurs": ["Infloww : %s %s" % (type(e).__name__, str(e)[:80])]}
        with _VERROU:
            _INFLOWW[cle] = (time.time(), rel)
            _INFLOWW_EN_COURS.pop(cle, None)
            parti = cle in _INFLOWW_ATTENDUS
            _INFLOWW_ATTENDUS.discard(cle)
        if parti:
            for rappel in list(APRES_INFLOWW):
                try:
                    rappel()
                except Exception:
                    pass

    with _VERROU:
        rel = frais()
        if rel is not None:
            return rel, False
        fil = _INFLOWW_EN_COURS.get(cle)
        if fil is None or not fil.is_alive():
            fil = threading.Thread(target=lire, name="infloww-chatteurs", daemon=True)
            _INFLOWW_EN_COURS[cle] = fil
            fil.start()
    fil.join(attente)
    with _VERROU:
        rel = frais()
        if rel is None:
            _INFLOWW_ATTENDUS.add(cle)
    return rel, rel is None


def fusionner(res: dict, releve: dict) -> dict:
    """Les stats MyPuls (fetch_team_stats) + un releve Infloww -> la meme forme.

    Pur : `res` n'est PAS modifie (il est garde en memoire par mypuls et servi a
    d'autres pages). Les totaux, la ventilation par devise et le graphique sont
    refaits par mypuls._assembler_stats, le SEUL endroit qui les calcule.
    """
    import mypuls
    try:
        from ventes_export import est_non_attribue
    except Exception:
        def est_non_attribue(_n):
            return False
    ajout = list(releve.get("transactions") or [])
    resume = {k: releve.get(k) for k in ("creatrices", "erreurs", "a_rattacher", "a_classer",
                                         "exclues", "ecartees", "hors_messagerie", "depuis")}
    resume["nb"] = len(ajout)
    if not ajout:
        return dict(res, infloww=resume)

    chatters = [dict(c) for c in res.get("chatters") or []]
    par_nom = {str(c.get("name") or "").strip().lower(): c for c in chatters}
    noms_mypuls = {k for k, c in par_nom.items() if not c.get("non_attribue")}
    homonymes = []
    for t in ajout:
        nom = (t.get("chatter") or "").strip()
        cle = (nom or SANS_CHATTEUR).lower()
        c = par_nom.get(cle)
        if c is None:
            c = {"non_attribue": (not nom) or est_non_attribue(nom),
                 "name": nom or SANS_CHATTEUR,
                 "presence": "", "reactivity": "", "proposed": 0, "sold": 0,
                 "conv_rate": "", "ca_ppv": 0.0, "ca_tips": 0.0,
                 "ca_total": 0.0, "nb_ventes": 0,
                 "nb_medias_prives": 0, "nb_pourboires": 0}
            par_nom[cle] = c
            chatters.append(c)
        elif nom and cle in noms_mypuls and nom not in homonymes:
            # Meme nom des deux cotes : la ligne est commune, donc la paie
            # aussi. Deux personnes differentes ? La page le DIT.
            homonymes.append(nom)
        montant = float(t.get("amount") or 0)
        c["ca_total"] = float(c.get("ca_total") or 0) + montant
        c["nb_ventes"] = int(c.get("nb_ventes") or 0) + 1
        fam = mypuls.categorie_transaction(t.get("type"))
        if fam == "Messages":
            c["ca_ppv"] = float(c.get("ca_ppv") or 0) + montant
            c["nb_medias_prives"] = int(c.get("nb_medias_prives") or 0) + 1
        elif fam == "Tips":
            c["ca_tips"] = float(c.get("ca_tips") or 0) + montant
            c["nb_pourboires"] = int(c.get("nb_pourboires") or 0) + 1
    for c in chatters:
        for champ in ("ca_total", "ca_ppv", "ca_tips"):
            c[champ] = round(float(c.get(champ) or 0), 2)
    resume["homonymes"] = homonymes

    # Les plus recentes d'abord, comme MyPuls : l'onglet « Transactions »
    # montre les 50 premieres.
    from revenus_dates import transaction_datetime

    def quand(t):
        d = transaction_datetime(t.get("date"))
        return d.replace(tzinfo=None).isoformat() if d else ""
    transactions = sorted(list(res.get("transactions") or []) + ajout, key=quand, reverse=True)

    totaux = res.get("totals") or {}
    refait = mypuls._assembler_stats(transactions, chatters, totaux.get("period_start"),
                                     totaux.get("period_end"), res.get("diagnostic"))
    return dict(res, infloww=resume, **{k: v for k, v in refait.items() if k != "diagnostic"})


def stats_equipe(debut: str = "", fin: str = "", use_cache: bool = True,
                 attente: float = ATTENTE_INFLOWW_S) -> dict:
    """mypuls.fetch_team_stats, PLUS les ventes des models lues chez Infloww.

    LA porte de la page Revenus chatteurs (page, periode d'avant, complement) :
    trois lectures qui ne passeraient pas par la meme porte compareraient des
    totaux avec Infloww a des totaux sans.

    Rend la forme de fetch_team_stats, avec en plus `infloww` : ce qui a ete
    ajoute, ce qui manque et pourquoi (note_infloww_html l'ecrit sur la page).
    MyPuls en panne : sa reponse est rendue telle quelle. Infloww en panne ou
    trop long : les chiffres MyPuls seuls, et la raison DITE.
    """
    import mypuls
    res = mypuls.fetch_team_stats(debut, fin, use_cache=use_cache)
    # Le banc d'essai ne lit jamais Infloww (meme regle que
    # mypuls._complement_infloww) : la cle du poste est reelle, et un test qui
    # bouche MyPuls verrait sinon s'ajouter les vraies ventes du jour.
    if not res.get("ok") or os.environ.get("VABOT_BANC_ESSAI"):
        return res
    totaux = res.get("totals") or {}
    d0, d1 = str(totaux.get("period_start") or debut), str(totaux.get("period_end") or fin)
    try:
        date.fromisoformat(d0), date.fromisoformat(d1)
    except ValueError:
        return res
    noms_vus = tuple(sorted({str(t.get("creator") or "") for t in res.get("transactions") or []
                             if est_usd(t.get("currency")) and t.get("creator")}))
    releve, en_cours = _releve_infloww(d0, d1, noms_vus, attente)
    if releve is None:
        return dict(res, infloww={"en_cours": en_cours, "creatrices": [], "erreurs": [], "nb": 0})
    return fusionner(res, releve)


def segments_infloww(res: dict) -> dict:
    """{nom de la model: segment} pour les models venues d'Infloww : sans lui,
    le filtre « OF US » de la page les cacherait (aucun compte MyPuls ne les
    range)."""
    return {str(c.get("nom")): str(c.get("segment") or "of_fr")
            for c in ((res or {}).get("infloww") or {}).get("creatrices") or [] if c.get("nom")}


def comptes_infloww(res: dict) -> dict:
    """{nom: id MyPuls} des models Infloww que la table du site rattache a un
    ancien compte MyPuls (Emy, Jessye, Khloe) : leur photo deposee sur le site
    se retrouve par cet id."""
    return {str(c.get("nom")): c.get("id_mypuls")
            for c in ((res or {}).get("infloww") or {}).get("creatrices") or []
            if c.get("nom") and c.get("id_mypuls") is not None}


#: Les photos des models lues chez Infloww, deposees a la main : Infloww n'en
#: donne aucune (/v1/creators : nom, pseudo, identifiant, rien d'autre), et
#: Luna comme Lexie n'ont aucun compte MyPuls sous lequel ranger la leur.
#: Proprietaire, 19/12/2026 : « tu n'utilises pas leur PP ».
PHOTOS_INFLOWW = "infloww_avatars"
#: Un autre dossier que data/infloww_avatars (les tests : jamais le vrai data/).
DOSSIER_PHOTOS_INFLOWW = None


def _fichier_photo_infloww(id_infloww):
    """Le fichier de la photo, ou None si l'identifiant n'est pas un nombre
    (il vient d'une adresse : rien d'autre qu'un nombre ne nomme un fichier)."""
    import mypuls
    cle = str(id_infloww or "").strip()
    if not cle.isdigit():
        return None
    return (DOSSIER_PHOTOS_INFLOWW or mypuls.DATA_DIR / PHOTOS_INFLOWW) / (cle + ".img")


def photo_infloww(id_infloww) -> dict:
    """{ok, content, content_type} de la photo deposee, ou {ok: False}."""
    chemin = _fichier_photo_infloww(id_infloww)
    try:
        octets = chemin.read_bytes() if chemin is not None and chemin.exists() else b""
    except OSError:
        octets = b""
    import mypuls
    genre = mypuls.type_image(octets)
    if not genre:
        return {"ok": False}
    return {"ok": True, "content": octets, "content_type": genre}


def photos_infloww(res: dict) -> dict:
    """{nom de la model: adresse de sa photo} pour celles qui en ont une de
    deposee. L'adresse porte la date du fichier : le navigateur garde une
    photo un jour entier, une photo remplacee doit se voir tout de suite."""
    out = {}
    for c in ((res or {}).get("infloww") or {}).get("creatrices") or []:
        chemin = _fichier_photo_infloww(c.get("id_infloww"))
        try:
            if not c.get("nom") or chemin is None or not chemin.exists():
                continue
            out[str(c["nom"])] = "/infloww/avatar/%s?v=%d" % (chemin.stem, int(chemin.stat().st_mtime))
        except OSError:
            continue
    return out


def _usd(v) -> str:
    return ("%.2f" % float(v or 0)).replace(".", ",") + " $"


def note_infloww_html(res: dict) -> str:
    """La note de la page sur ce qu'Infloww a apporte, ou pas. Jamais muet :
    une model absente sans raison ecrite, c'est la panne qu'on a mis des
    semaines a voir."""
    i = (res or {}).get("infloww")
    if not isinstance(i, dict):
        return ""
    gris = "<div style='margin:12px 0 0;font-size:12px;color:#888;line-height:1.45'>%s</div>"
    ambre = ("<div style='margin:12px 0 0;padding:10px 14px;border-radius:8px;font-size:12.5px;"
             "line-height:1.45;background:#3a2a08;border:1px solid #8a6a1a;color:#f0c24a'>%s</div>")
    e = html.escape
    out = []
    if i.get("en_cours"):
        out.append(ambre % ("Infloww est encore en lecture pour cette période : ses models "
                            "(Emy, Khloé, Jessye…) ne sont pas encore dans ces chiffres. "
                            "Recharge la page dans une minute."))
    if i.get("erreurs"):
        out.append(ambre % ("Infloww n’a pas tout rendu, des models manquent à ces chiffres : "
                            + e(" ; ".join(str(x) for x in i["erreurs"])[:400]) + "."))
    lues = [c for c in i.get("creatrices") or []]
    if lues:
        noms = ", ".join(e(str(c.get("nom"))) for c in sorted(lues, key=lambda c: -float(c.get("brut") or 0)))
        phrase = ("Lues chez Infloww (MyPuls ne les voit pas) : %s — %d vente%s. "
                  "Messages et PPV envoyés : Infloww ne les donne que par model, pas par chatteur — ils comptent dans le Total et l’Unlock ratio."
                  % (noms, int(i.get("nb") or 0), "s" if int(i.get("nb") or 0) > 1 else ""))
        hors = i.get("hors_messagerie") or {}
        if hors.get("nb"):
            phrase += (" Hors conversation, non comptés ici : %d vente%s, %s (posts, pourboires de profil)."
                       % (int(hors["nb"]), "s" if int(hors["nb"]) > 1 else "", _usd(hors.get("montant"))))
        if i.get("exclues"):
            phrase += " %d remboursée%s exclue%s." % ((int(i["exclues"]),) + (("s", "s") if int(i["exclues"]) > 1 else ("", "")))
        if i.get("ecartees"):
            phrase += " %d vente(s) dans une autre devise, non comptée(s)." % int(i["ecartees"])
        if i.get("depuis"):
            try:
                phrase += " Infloww ne garde qu’un an : lu depuis le %s." % date.fromisoformat(i["depuis"]).strftime("%d/%m/%Y")
            except ValueError:
                pass
        out.append(gris % phrase)
    if i.get("homonymes"):
        out.append(ambre % ("Même nom chez MyPuls et chez Infloww, lignes fusionnées : "
                            + e(", ".join(i["homonymes"])) + ". Si ce sont deux personnes, renomme l’une des deux."))
    if i.get("a_classer"):
        out.append(ambre % ("Marché inconnu pour " + e(", ".join(i["a_classer"]))
                            + " : rangée en OF FR en attendant."))
    return "".join(out)


def vider_cache():
    with _VERROU:
        _CACHE.clear()
        _CACHE_MESSAGES.clear()
        _INFLOWW.clear()
