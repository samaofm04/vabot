# -*- coding: utf-8 -*-
"""models_vault.py — LA table des models du menu Vault (Tenues et Scripts).

Propriétaire, 30/12/2026 (dicté) : « pour intégrer les prochaines… je veux
plus que ce soit toi qui le fasses… je vais pouvoir faire ça
personnellement ». Lexie avait été branchée à la main ce jour-là, dans quatre
listes en dur : `tenues_site.MODELS` + `NOMS`, `scripts_site.SUR_OF` +
`SEULEMENT_OF`, `tenues_envoi.COMPTES`. Un oubli dans l'une, et la model
apparaissait dans Tenues mais pas dans Scripts, ou sous le mauvais compte
MyPuls. Elles lisent toutes cette table désormais.

Une entrée = une PERSONNE, avec ses comptes (MYM, OnlyFans, ou les deux) :

    {"cle": "lexie", "nom": "Lexie", "livraisons": "paloma", "masquee": false,
     "comptes": [{"plateforme": "onlyfans", "mypuls": 4729, "pseudo": "𝓁𝑒𝓍𝒾𝑒"}]}

- `cle` : le prénom en minuscules, jamais changé après coup. Les scripts du
  site sont rangés sous `cle` (MYM) et `cle-of` (OnlyFans) : la renommer
  perdrait ses scripts.
- `livraisons` : le nom des livraisons Telegram et du Drive (drive_queue,
  tenues_registre.json). Lexie y est « paloma ». Par défaut, la clé.
- `mypuls` : l'id de la créatrice sur MyPuls, choisi dans la liste. Sans lui,
  le compte se retrouve par son pseudo, comme avant.
- `masquee` : retirée de Vault, Tenues et Scripts, sans rien effacer.

Le MARCHÉ 🇫🇷 / 🇺🇸 n'est PAS ici : il vit dans marche.py, la table de la
Bibliothèque. Le formulaire l'écrit là-bas (marche.definir) ; un deuxième
drapeau ici aurait fini par dire autre chose que le premier.

Ajouter une model n'allume JAMAIS le tri automatique de ses photos
(data/tenues_drive.json, tenues_drive.py) : c'est une décision à part. Lexie
en particulier ne doit pas être triée tant que son âge n'est pas prouvé.

Tant que le fichier n'existe pas, la table vaut BASE, la liste du 30/12/2026 :
le site montre exactement ce qu'il montrait. Le premier enregistrement écrit la
liste entière.
"""
from __future__ import annotations

import io
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import safe_json

BOT_DIR = Path(__file__).resolve().parent
FICHIER = BOT_DIR / "data" / "models_vault.json"
PHOTOS = BOT_DIR / "data" / "models_vault"
PLATEFORMES = ("mym", "onlyfans")

#: La liste du 30/12/2026, telle que les listes en dur la donnaient. Les ids
#: MyPuls sont ceux de list_creators ce jour-là (Emma 1733… : ceux de
#: tenues_envoi.COMPTES pour MYM). Sarah n'a pas de compte : Tenues seulement,
#: comme avant.
BASE: List[Dict[str, Any]] = [
    {"cle": "emma", "nom": "Emma", "comptes": [{"plateforme": "mym", "pseudo": "Emmabrn", "mypuls": 1733}]},
    {"cle": "alicia", "nom": "Alicia", "comptes": [{"plateforme": "mym", "pseudo": "Alicia_valen", "mypuls": 2896}]},
    {"cle": "lola", "nom": "Lola", "comptes": [{"plateforme": "mym", "pseudo": "Lolatacrush", "mypuls": 1116},
                                               {"plateforme": "onlyfans", "pseudo": "Lola", "mypuls": 3673}]},
    {"cle": "amelia", "nom": "Amelia", "comptes": [{"plateforme": "mym", "pseudo": "Amelia_xoxo", "mypuls": 769},
                                                   {"plateforme": "onlyfans", "pseudo": "Amelia", "mypuls": 3106}]},
    {"cle": "julia", "nom": "Julia", "comptes": [{"plateforme": "mym", "pseudo": "Julia_dv", "mypuls": 679},
                                                 {"plateforme": "onlyfans", "pseudo": "Julia", "mypuls": 3109}]},
    {"cle": "lexie", "nom": "Lexie", "livraisons": "paloma", "comptes": [{"plateforme": "onlyfans", "pseudo": "Lexie", "mypuls": 4729}]},
    {"cle": "lia", "nom": "Lia", "comptes": [{"plateforme": "onlyfans", "pseudo": "Lia", "mypuls": 3992}]},
    {"cle": "sarah", "nom": "Sarah", "comptes": []},
]

_VERROU = threading.RLock()
_DIT: Dict[str, bool] = {}


class Refus(ValueError):
    """Une demande du formulaire que la table ne peut pas suivre, dite en clair."""


def slug(nom: Any) -> str:
    t = unicodedata.normalize("NFKD", str(nom or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", t.lower())


def _propre(e: Dict[str, Any]) -> Dict[str, Any]:
    cle = slug(e.get("cle") or e.get("nom"))
    comptes = []
    for c in e.get("comptes") or []:
        if not isinstance(c, dict) or c.get("plateforme") not in PLATEFORMES:
            continue
        if any(x["plateforme"] == c["plateforme"] for x in comptes):
            continue                                   # un compte par plateforme
        try:
            mp = int(c.get("mypuls")) if c.get("mypuls") not in (None, "") else None
        except (TypeError, ValueError):
            mp = None
        comptes.append({"plateforme": c["plateforme"], "pseudo": str(c.get("pseudo") or e.get("nom") or cle), "mypuls": mp})
    comptes.sort(key=lambda c: PLATEFORMES.index(c["plateforme"]))   # MYM d'abord, comme avant
    return {"cle": cle, "nom": str(e.get("nom") or cle.capitalize()).strip(),
            "livraisons": slug(e.get("livraisons")) or cle, "masquee": bool(e.get("masquee")),
            "comptes": comptes}


def toutes() -> List[Dict[str, Any]]:
    """Toute la table, masquées comprises, dans l'ordre d'ajout."""
    d = safe_json.load_cached(FICHIER, None)
    l = d.get("models") if isinstance(d, dict) else None
    if not isinstance(l, list):
        if d is not None and not _DIT.get("illisible"):
            # un fichier illisible ne doit pas vider le Vault sans le dire
            _DIT["illisible"] = True
            print(f"[models-vault] {FICHIER.name} illisible : la liste de base sert", flush=True)
        l = BASE
    out, vues = [], set()
    for e in l:
        if isinstance(e, dict) and slug(e.get("cle") or e.get("nom")) and slug(e.get("cle") or e.get("nom")) not in vues:
            p = _propre(e)
            vues.add(p["cle"])
            out.append(p)
    return out


def visibles() -> List[Dict[str, Any]]:
    return [e for e in toutes() if not e["masquee"]]


def une(cle: str) -> Optional[Dict[str, Any]]:
    return next((e for e in toutes() if e["cle"] == slug(cle)), None)


def par_livraisons(livraisons: str) -> Optional[Dict[str, Any]]:
    """L'entrée d'un nom de livraisons Telegram (« paloma » → Lexie)."""
    k = slug(livraisons)
    return next((e for e in toutes() if e["livraisons"] == k), None)


def compte(e: Optional[Dict[str, Any]], plateforme: str) -> Optional[Dict[str, Any]]:
    return next((c for c in (e or {}).get("comptes") or [] if c["plateforme"] == plateforme), None)


# ----------------------------------------------------------- l'écriture ----

def _ecrire(l: List[Dict[str, Any]]) -> None:
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    if not safe_json.write(FICHIER, {"models": l, "maj": int(time.time())}, indent=2):
        raise Refus("Enregistrement impossible sur le disque.")


def enregistrer(champs: Dict[str, Any], comptes_mypuls: Optional[Dict[int, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Ajoute ou modifie une model. `champs` : nom, cle (vide = nouvelle),
    livraisons, marche, mym, onlyfans (ids MyPuls, vides = pas ce compte).
    `comptes_mypuls` : la liste de MyPuls (id → nom, plateforme), pour
    vérifier que l'id choisi est bien un compte de cette plateforme."""
    nom = re.sub(r"\s+", " ", str(champs.get("nom") or "")).strip()
    if not slug(nom):
        raise Refus("Il faut un nom.")
    if len(nom) > 40:
        raise Refus("Nom trop long (40 caractères au plus).")
    cle_demandee = slug(champs.get("cle"))
    mk = str(champs.get("marche") or "").lower()
    if mk not in ("fr", "us"):
        raise Refus("Choisis le marché : 🇫🇷 ou 🇺🇸.")
    with _VERROU:
        l = toutes()
        avant = next((e for e in l if e["cle"] == cle_demandee), None) if cle_demandee else None
        if cle_demandee and not avant:
            raise Refus("Cette model n'existe plus : recharge la page.")
        cle = avant["cle"] if avant else slug(nom)
        # par la clé ET par le nom : une model renommée (Luna → Luna B) garde
        # sa clé, et une nouvelle « Luna B » aurait fait deux boutons pareils
        x = next((e for e in l if e is not avant and (slug(e["nom"]) == slug(nom) or (not avant and e["cle"] == cle))), None)
        if x:
            raise Refus(f"« {x['nom']} » existe déjà" + (" (masquée : clique sur Afficher)." if x["masquee"] else "."))
        comptes = []
        for pf in PLATEFORMES:
            v = str(champs.get(pf) or "").strip()
            if not v:
                continue
            try:
                i = int(v)
            except ValueError:
                raise Refus(f"Id MyPuls {pf} illisible : {v[:20]}")
            pseudo = nom
            if comptes_mypuls is not None:
                c = comptes_mypuls.get(i)
                if not c:
                    raise Refus(f"Le compte MyPuls {i} n'existe pas (ou cette clé ne le voit pas).")
                if _plateforme(c) != pf:
                    raise Refus(f"Le compte MyPuls {i} ({c.get('nom')}) n'est pas un compte {'MYM' if pf == 'mym' else 'OnlyFans'}.")
                pseudo = str(c.get("nom") or nom)
            elif avant and compte(avant, pf):
                pseudo = compte(avant, pf)["pseudo"]
            autre = next((e for e in l if e["cle"] != cle and any(c["mypuls"] == i for c in e["comptes"])), None)
            if autre:
                raise Refus(f"Le compte MyPuls {i} est déjà celui de {autre['nom']}.")
            comptes.append({"plateforme": pf, "pseudo": pseudo, "mypuls": i})
        if not comptes and not (avant and not avant["comptes"]):
            # Sarah (Tenues seulement) garde le droit de n'avoir aucun compte ;
            # une nouvelle sans compte ne se verrait nulle part dans Scripts.
            raise Refus("Choisis au moins un compte MyPuls (OnlyFans ou MYM).")
        e = _propre({"cle": cle, "nom": nom, "livraisons": champs.get("livraisons") or (avant or {}).get("livraisons") or cle,
                     "masquee": (avant or {}).get("masquee", False), "comptes": comptes})
        if avant:
            l = [e if x["cle"] == cle else x for x in l]
        else:
            l.append(e)
        _ecrire(l)
    import marche
    if marche.de(cle) != mk:
        marche.definir(cle, mk)
    return e


def masquer(cle: str, masquee: bool) -> Dict[str, Any]:
    with _VERROU:
        l = toutes()
        e = next((x for x in l if x["cle"] == slug(cle)), None)
        if not e:
            raise Refus("Model inconnue.")
        e["masquee"] = bool(masquee)
        _ecrire(l)
    return e


def retirer(cle: str) -> None:
    """Retire une entrée de la table, pour une model ajoutée par erreur. Ses
    fichiers (scripts, photo) restent sur le disque : le site n'efface rien."""
    with _VERROU:
        l = toutes()
        if not any(x["cle"] == slug(cle) for x in l):
            raise Refus("Model inconnue.")
        _ecrire([x for x in l if x["cle"] != slug(cle)])


# --------------------------------------------------------------- la photo ----

def photo(cle: str) -> Optional[Path]:
    f = PHOTOS / f"{slug(cle)}.jpg"
    return f if f.exists() else None


def poser_photo(cle: str, octets: bytes) -> None:
    """Carré 900 px en JPEG, comme les fiches des models (fiches_modeles)."""
    from PIL import Image, ImageOps
    if not une(cle):
        raise Refus("Model inconnue.")
    if len(octets) > 15 * 1024 * 1024:
        raise Refus("Photo trop lourde (15 Mo au plus).")
    try:
        with Image.open(io.BytesIO(octets)) as im:
            carre = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (900, 900))
    except Exception:                                          # noqa: BLE001
        raise Refus("Ce fichier n'est pas une photo lisible (JPG, PNG, WEBP).")
    b = io.BytesIO()
    carre.save(b, "JPEG", quality=92)
    PHOTOS.mkdir(parents=True, exist_ok=True)
    if not safe_json.write_text(PHOTOS / f"{slug(cle)}.jpg", b.getvalue(), backup=False):
        raise Refus("Photo non enregistrée.")


def photo_url(cle: str) -> str:
    f = photo(cle)
    return f"/vault/models/photo/{slug(cle)}?v={int(f.stat().st_mtime)}" if f else ""


def tete_url(cle: str) -> str:
    """Pour la liste du formulaire : la photo posée ici, sinon celle de la
    fiche Discord (MYM), la même que montre Scripts."""
    import fiches_modeles
    return photo_url(cle) or (f"/scripts/photo/{slug(cle)}" if (fiches_modeles.PHOTOS / f"{slug(cle)}.jpg").exists() else "")


# ---------------------------------------------------------------- l'écran ----

def _plateforme(c: Dict[str, Any]) -> str:
    """acces_mypuls dit « MYM » / « OF » ; le formulaire, mym / onlyfans."""
    p = str(c.get("plateforme") or "").upper()
    return "mym" if p.startswith("MYM") else "onlyfans" if p.startswith("OF") else p.lower()


def etat(comptes: Callable[[], Dict[int, Dict[str, Any]]]) -> Dict[str, Any]:
    import marche
    souci, cs = "", {}
    try:
        cs = comptes() or {}
    except Exception as e:                                     # noqa: BLE001
        souci = f"MyPuls ne répond pas ({str(e)[:120]}) : la liste des comptes manque."
    pris = {c["mypuls"]: e["nom"] for e in toutes() for c in e["comptes"] if c["mypuls"]}
    return {"models": [{**e, "marche": marche.de(e["cle"]), "photo": tete_url(e["cle"])} for e in toutes()],
            "comptes": sorted(({"id": i, "nom": str(c.get("nom") or i), "plateforme": _plateforme(c), "pris": pris.get(i, "")}
                               for i, c in cs.items()), key=lambda c: (c["plateforme"], slug(c["nom"]))),
            "erreur": souci}


_CSS = (
    ".mvt{--f:#0b0b0d;--c:#151518;--c2:#1c1c20;--b:#2a2a2f;--t:#f4f4f5;--d:#a1a1aa;--o:#f97341;--ot:#160a05;--v:#4ade80;--r:#f87171;"
    "color:var(--t);font-size:14px;line-height:1.45;max-width:980px;text-align:left;padding-bottom:40px}"
    "body.light .mvt{--f:#fff;--c:#fff;--c2:#f5f5f6;--b:#dfdfe3;--t:#18181b;--d:#5f5f68;--v:#15803d;--r:#dc2626}"
    ".mvt *{box-sizing:border-box}.mvt.occ{cursor:progress;opacity:.7}.mvt .sp{flex:1}.mvt small{color:var(--d);font-weight:500}"
    ".mvt .mvt-t{margin:0 0 4px;font-size:22px;color:var(--t)}.mvt h3{margin:0 0 12px;font-size:15px;color:var(--t)}"
    ".mvt .mvt-n{color:var(--d);margin:0 0 14px;font-size:13px}"
    ".mvt .mvt-bloc{background:var(--c);border:1px solid var(--b);border-radius:12px;padding:16px;margin-bottom:16px}"
    ".mvt .mvt-g{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px 16px;margin-bottom:12px}"
    ".mvt .mvt-g>label,.mvt .mvt-ch{display:flex;flex-direction:column;gap:5px;margin:0;padding:0;font-weight:600;font-size:13px;color:var(--t)}"
    ".mvt .ch{display:block;width:100%;margin:0;background:var(--f);border:1px solid var(--b);border-radius:8px;color:var(--t);font:inherit;padding:9px 11px;height:auto;box-shadow:none}"
    ".mvt select.ch{appearance:auto}"
    ".mvt .mvt-mk{display:flex;gap:10px}.mvt .mvt-r{display:inline-flex;align-items:center;gap:7px;margin:0;border:1px solid var(--b);border-radius:8px;padding:8px 14px;font-weight:600;cursor:pointer;background:var(--f)}"
    ".mvt .mvt-r input{margin:0;width:auto}"
    ".mvt .mvt-a{display:flex;gap:8px}"
    ".mvt .bt{display:inline-flex;align-items:center;justify-content:center;gap:6px;background:var(--c);border:1px solid var(--b);border-radius:8px;padding:7px 12px;"
    "font:inherit;font-weight:600;color:var(--t);cursor:pointer;white-space:nowrap;width:auto;margin:0;box-shadow:none;text-transform:none}.mvt .bt:hover{background:var(--c2)}"
    ".mvt .bt.p{background:var(--o);border-color:var(--o);color:var(--ot)}"
    ".mvt .mvt-l{border-top:1px solid var(--b);padding:10px 0}.mvt .mvt-l:first-of-type{border-top:0}.mvt .mvt-l .mvt-f{margin-top:12px}"
    ".mvt .mvt-h{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.mvt .mvt-h b{font-size:15px}"
    ".mvt .mvt-h img,.mvt .ini{width:36px;height:36px;border-radius:50%;object-fit:cover;flex:none}"
    ".mvt .ini{display:inline-flex;align-items:center;justify-content:center;background:var(--c2);border:1px solid var(--b);font-weight:700;color:var(--d)}"
    ".mvt .mvt-c{font-size:12px;border:1px solid var(--b);border-radius:20px;padding:2px 9px;color:var(--d)}.mvt .mvt-vide{font-style:italic}"
    ".mvt .mvt-cachee{opacity:.55}"
    ".mvt .mvt-m{border-radius:8px;padding:10px 12px;margin-bottom:14px;border:1px solid var(--b)}"
    ".mvt .mvt-m.bon{color:var(--v);border-color:var(--v)}.mvt .mvt-m.mal{color:var(--r);border-color:var(--r)}"
)


def rendu_html() -> str:
    """La coquille : models_vault_app.js dessine tout depuis /vault/models/etat,
    après chaque enregistrement aussi. Rien à rebrancher si l'onglet est
    réinjecté."""
    v = int((BOT_DIR / "models_vault_app.js").stat().st_mtime)
    return (f'<style>{_CSS}</style><div id="mvt-root" class="mvt"><div style="padding:30px;color:#888">Un instant…</div></div>'
            f'<script src="/vault/models/app.js?v={v}" defer></script>')


def register(app, deps: Dict[str, Any]) -> None:
    """deps : is_admin, comptes (acces_mypuls.comptes). Toutes les routes sont
    réservées aux accès complets ; leurs POST sont aussi dans
    _ADMIN_ONLY_WRITE de web_upload, pour qu'un ajout futur à l'allow-list ne
    les ouvre pas par mégarde."""
    from flask import abort, jsonify, request, send_file

    def _json(faire):
        if not deps["is_admin"]():
            r = jsonify({"ok": False, "erreur": "Réservé aux administrateurs."})
            r.status_code = 403
            return r
        try:
            r = jsonify({"ok": True, **(faire() or {})})
        except Refus as e:
            r = jsonify({"ok": False, "erreur": str(e)})
        except Exception as e:                                 # noqa: BLE001
            print(f"[models-vault] {request.path} : {type(e).__name__} {e}", flush=True)
            r = jsonify({"ok": False, "erreur": f"Le site n'y arrive pas ({type(e).__name__})."})
            r.status_code = 500
        r.headers["Cache-Control"] = "no-store"
        return r

    def _comptes():
        return deps["comptes"]()

    @app.route("/vault/models/app.js")
    def models_vault_app_js():
        if not deps["is_admin"]():
            return "", 403
        return send_file(str(BOT_DIR / "models_vault_app.js"), mimetype="text/javascript", conditional=True)

    @app.route("/vault/models/etat")
    def models_vault_etat():
        return _json(lambda: etat(_comptes))

    @app.route("/vault/models/photo/<cle>")
    def models_vault_photo(cle):
        # vue de Tenues et de Scripts : pas réservée aux admins
        if not deps["is_auth"]():
            abort(404)
        f = photo(cle)
        if not f:
            abort(404)
        return send_file(str(f), mimetype="image/jpeg", conditional=True, max_age=3600)

    @app.route("/vault/models/enregistrer", methods=["POST"])
    def models_vault_enregistrer():
        def faire():
            try:
                cs = _comptes()
            except Exception as e:                             # noqa: BLE001
                raise Refus(f"MyPuls ne répond pas ({str(e)[:120]}) : réessaie dans une minute.")
            e = enregistrer(request.form.to_dict(), cs)
            f = request.files.get("photo")
            if f and f.filename:
                poser_photo(e["cle"], f.read())
            return {"model": e["cle"], **etat(lambda: cs)}
        return _json(faire)

    @app.route("/vault/models/masquer", methods=["POST"])
    def models_vault_masquer():
        def faire():
            masquer(str(request.form.get("cle") or ""), request.form.get("masquee") == "1")
            return etat(_comptes)
        return _json(faire)

