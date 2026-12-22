"""Presentation of chatter revenue, using the existing data and payment forms.

This module does not write chatter metadata or crypto images. The browser moves
the existing controls into the expandable view, preserving their actions.
"""
import json
from datetime import date
from pathlib import Path
from urllib.parse import quote
from revenus_dates import transaction_hour

_HERE = Path(__file__).resolve().parent
_CSS = (_HERE / 'revenus_ui.css').read_text(encoding='utf-8')
_JS = (_HERE / 'revenus_ui.js').read_text(encoding='utf-8')
# Changer de periode sur place : pose avant tous les scripts de la section.
_PERIODE_JS = (_HERE / 'revenus_periode.js').read_text(encoding='utf-8')
DEBUT_SCRIPTS = '<script>' + _PERIODE_JS + '</script>'
FIN_SCRIPTS = '<script>window.__mpFinScripts && window.__mpFinScripts();</script>'
_CHART_JS = (_HERE / 'revenus_chart.js').read_text(encoding='utf-8')
# Onglets Managers et Mini-boss : le script ne pose rien tant que la route
# /mypuls/managers.json ne lui a pas repondu (acces complets seulement).
_MGR_CSS = (_HERE / 'revenus_managers.css').read_text(encoding='utf-8')
_MGR_JS = (_HERE / 'revenus_managers.js').read_text(encoding='utf-8')
# La page en anglais (21/12/2026) : traduit ce que les trois scripts ci-dessus
# ecrivent, a chaque changement. Pose EN DERNIER : il traduit leur premier rendu.
_EN_JS = (_HERE / 'revenus_en.js').read_text(encoding='utf-8')


def _pour_script(valeur):
    """JSON a poser dans un <script> : rien qui puisse le refermer."""
    return (json.dumps(valeur, ensure_ascii=False)
            .replace('&', '\\u0026').replace('<', '\\u003c')
            .replace('>', '\\u003e').replace('\u2028', '\\u2028')
            .replace('\u2029', '\\u2029'))


def _adresses_validees():
    """{adresse: {par, qui, date}} : les adresses que le chatteur a confirmees
    (adresses_validees.py). Vide si le module manque : la case reste decochee,
    rien ne casse."""
    try:
        import adresses_validees
        return adresses_validees.toutes()
    except Exception as e:                                   # noqa: BLE001
        print(f"[revenus] adresses confirmees illisibles : {type(e).__name__}: {e}", flush=True)
        return {}


def _proprietaires():
    try:
        import adresses_validees
        return adresses_validees.proprietaires()
    except Exception as e:                                   # noqa: BLE001
        print(f"[revenus] proprietaires d'adresse illisibles : {type(e).__name__}: {e}", flush=True)
        return {}


def _noms_managers():
    try:
        import revenus_managers
        return sorted({str(p.get("nom")) for p in revenus_managers.personnes() if p.get("nom")}, key=str.lower)
    except Exception:                                        # noqa: BLE001
        return []


def qui_recoit():
    """{adresse: {"personnes": [noms], "manager": nom ou ""}} pour les adresses
    portees par PLUSIEURS personnes. Proprietaire, 21/12/2026 : « par defaut,
    c'est recoit lui-meme, mais si ca capte que plusieurs personnes ont la
    meme adresse, ca dit que ca recoit par quelqu'un et ca me met en gros ce
    quelqu'un c'est qui » — Erad, Roronoa, Romuald et Sandy partagent celle de
    Ghost. Une meme personne a souvent deux fiches (nom et e-mail MyPuls) :
    comptee une fois, par son nom affiche. Jamais l'e-mail."""
    try:
        import mypuls
        from revenus_names import chatter_display_names
        noms = chatter_display_names(mypuls.load_config().get("creators_cache") or {})
        par, vus_discord = {}, {}
        for cle, f in (mypuls._load_chatters() or {}).items():
            if not isinstance(f, dict):
                continue
            adr = str(mypuls.get_chatter_meta(cle).get("crypto_address") or "").strip()
            if not adr:
                continue
            nom = next((str(n) for n in (noms.get(cle), f.get("discord_nom"), f.get("original_name"), cle)
                        if n and "@" not in str(n)), "")
            if nom:
                import unicodedata
                cle_p = unicodedata.normalize("NFKD", nom.strip().lower()).encode("ascii", "ignore").decode()
                dc = str(f.get("discord") or "").strip().lower()
                # deux fiches du meme Discord = une seule personne
                cle_p = vus_discord.setdefault(dc, cle_p) if dc else cle_p
                par.setdefault(adr, {}).setdefault(cle_p, nom.strip())
        managers = {}
        try:
            import revenus_managers
            for p in revenus_managers.personnes():
                adr = str(p.get("crypto_address") or "").strip()
                if adr and p.get("nom"):
                    managers[adr] = str(p["nom"])
                    par.setdefault(adr, {})
        except Exception as e:                               # noqa: BLE001
            print(f"[revenus] adresses des managers illisibles : {type(e).__name__}: {e}", flush=True)
        return {adr: {"personnes": sorted(d.values(), key=str.lower), "manager": managers.get(adr, "")}
                for adr, d in par.items() if len(d) > 1 or (adr in managers and d)}
    except Exception as e:                                   # noqa: BLE001
        print(f"[revenus] qui recoit illisible : {type(e).__name__}: {e}", flush=True)
        return {}


def qr_des_adresses(fiches=None):
    """{adresse: QR en SVG} pour chaque adresse de paiement enregistree.

    Proprietaire, 16/12/2026 : « pour les chatteurs fais comme pour les VA, le
    QR code ». Le dessin sort de qr_code.py, le meme que celui des VA.

    Range par ADRESSE, pas par chatteur : la page affiche l'adresse que lui
    donne __mpCryptoData et cherche ici le dessin de CETTE adresse. Deux tables
    rangees par nom auraient pu se contredire (une fiche retrouvee sous un
    ancien nom d'un cote et pas de l'autre) et montrer le QR d'un autre.

    Une adresse dont le QR ne se dessine pas n'est pas ecartee en silence :
    elle est comptee dans le journal, et la page l'ecrit en toutes lettres.
    """
    try:
        import qr_code
        if fiches is None:
            import mypuls
            fiches = mypuls._load_chatters()
    except Exception as e:                                   # noqa: BLE001
        print(f"[revenus] QR des adresses indisponibles : {type(e).__name__}: {e}", flush=True)
        return {}
    dessins, rates = {}, []
    try:
        import mypuls as _mp
        momo = _mp.MOBILE_MONEY
    except Exception:                                        # noqa: BLE001
        momo = None
    for fiche in (fiches or {}).values():
        adresse = str(fiche.get('crypto_address') or '') if isinstance(fiche, dict) else ''
        if not adresse.strip() or adresse in dessins:
            continue
        # Mobile money : un numero de telephone, pas une adresse a scanner.
        # La page l'ecrit en entier et le copie d'un clic (revenus_ui.js).
        if momo and str(fiche.get('crypto_type') or '').strip().upper() == momo:
            continue
        try:
            dessins[adresse] = qr_code.svg(adresse.strip())
        except Exception as e:                               # noqa: BLE001
            rates.append(f"{adresse[:6]}… ({type(e).__name__})")
    if rates:
        print(f"[revenus] {len(rates)} adresse(s) sans QR, ecrites en clair sur la page : "
              + ', '.join(rates), flush=True)
    return dessins


def logos_adresse():
    """Les logos USDC, Solana et Ethereum de la case « Adresse » : les fichiers
    et les adresses des pages des VA (stats_va, tickets_discord), une seule
    table. Un logo absent n'est pas cite : la page garde alors la pastille."""
    try:
        import stats_va
        import tickets_discord as tk
        logos = {'usdc': stats_va._logo_url(tk.USDC_ICONE)}
        for reseau, fiche in tk.USDC_EMOJIS.items():
            logos[str(reseau)] = stats_va._logo_url(fiche[1])
    except Exception as e:                                   # noqa: BLE001
        print(f"[revenus] logos des adresses indisponibles : {type(e).__name__}: {e}", flush=True)
        return {}
    return {nom: url for nom, url in logos.items() if url}


def render_revenus_ui(creators, segments=None, chatter_names=None, photos=None):
    # « ?j=<jour> » : l'adresse change chaque jour. La route gardait 24 h dans
    # le navigateur meme une reponse cassee (page de connexion servie comme une
    # image, le 18/11/2026) ; sans ce jeton, les photos des models seraient
    # restees en initiales un jour entier apres le retour du cookie.
    jour = date.today().isoformat()
    avatars = {str(name): '/mypuls/avatar/' + quote(str(cid), safe='') + '?j=' + jour
               for name, cid in (creators or {}).items() if cid is not None}
    # Les models sans compte MyPuls (lues chez Infloww) arrivent avec l'adresse
    # de leur photo toute faite ; elle passe devant celle d'un ancien compte.
    avatars.update({str(nom): str(url) for nom, url in (photos or {}).items() if url})
    payload = (json.dumps(avatars, ensure_ascii=False)
               .replace('&', '\\u0026').replace('<', '\\u003c')
               .replace('>', '\\u003e').replace('\u2028', '\\u2028')
               .replace('\u2029', '\\u2029'))
    segment_payload = (json.dumps(segments or {}, ensure_ascii=False)
                       .replace('&', '\\u0026').replace('<', '\\u003c')
                       .replace('>', '\\u003e').replace('\u2028', '\\u2028')
                       .replace('\u2029', '\\u2029'))
    names_payload = (json.dumps(chatter_names or {}, ensure_ascii=False)
                     .replace('&', '\\u0026').replace('<', '\\u003c')
                     .replace('>', '\\u003e').replace('\u2028', '\\u2028')
                     .replace('\u2029', '\\u2029'))
    return ('<style>' + _CSS + _MGR_CSS + '</style>'
            '<script>window.__mpCreatorAvatars=' + payload + ';</script>'
            '<script>window.__mpCreatorSegments=' + segment_payload + ';</script>'
            '<script>window.__mpChatterNames=' + names_payload + ';</script>'
            '<script>window.__mpAdresseQr=' + _pour_script(qr_des_adresses()) + ';</script>'
            '<script>window.__mpAdresseLogos=' + _pour_script(logos_adresse()) + ';</script>'
            '<script>window.__mpAdressesValidees=' + _pour_script(_adresses_validees()) + ';</script>'
            + '<script>window.__mpAdresseQui=' + _pour_script(qui_recoit()) + ';</script>'
            + '<script>window.__mpAdresseProprio=' + _pour_script(_proprietaires()) + ';window.__mpManagersNoms=' + _pour_script(_noms_managers()) + ';</script>'
            '<script>' + _JS + '</script>'
            '<script>' + _CHART_JS + '</script>'
            '<script>' + _MGR_JS + '</script>'
            '<script>' + _EN_JS + '</script>')
