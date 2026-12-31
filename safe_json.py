"""safe_json.py — écriture/lecture ROBUSTE des fichiers de données JSON.

Pourquoi : partout dans le projet on écrivait `PATH.write_text(json.dumps(...))`.
Ce motif a deux défauts qui coûtent des données :

1. **Écriture non atomique** — le fichier est tronqué à zéro puis rempli. Si le
   process meurt entre les deux (le VPS redémarre à CHAQUE déploiement), il
   reste un JSON incomplet. Le chargeur, qui fait `except: return {}`, croit
   alors à une base vide… et la première sauvegarde suivante grave ce vide.
2. **Aucune protection contre l'écriture concurrente** — deux threads (poller
   Sheets, requêtes web, scrape) écrivent le même fichier en même temps.

Ici : écriture atomique (tmp + fsync + os.replace), verrou par fichier, et une
copie `.prev` qui permet de récupérer l'état précédent si le fichier principal
devient illisible.

Usage :
    import safe_json
    safe_json.write_text(PATH, json.dumps(data, indent=2, ensure_ascii=False))
    data = safe_json.load(PATH, default={})
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

# Un verrou par chemin de fichier (créé à la demande).
_LOCKS: dict = {}
_LOCKS_GUARD = threading.Lock()

# Fichiers de cache régénérables : pas de copie .prev (inutile, et ça double les
# écritures sur des fichiers qui bougent souvent).
_CACHE_HINTS = ("cache", "_state", "status", "health", "lastgood", "counters")


def _lock_for(path: Path) -> threading.RLock:
    key = str(path)
    # Le verrou deja cree se lit sans passer par _LOCKS_GUARD (une lecture de
    # dictionnaire est atomique) : le 30/12/2026, serveur bride, tout le site
    # faisait la queue sur ce verrou unique et ne repondait plus.
    lk = _LOCKS.get(key)
    if lk is not None:
        return lk
    with _LOCKS_GUARD:
        lk = _LOCKS.get(key)
        if lk is None:
            lk = _LOCKS[key] = threading.RLock()
        return lk


def _is_cache(path: Path) -> bool:
    n = path.name.lower()
    return any(h in n for h in _CACHE_HINTS)


# ── La bibliothèque des captions (data/captions.json) ─────────────────────
# Le 23/10/2026, tests_site.py lancé DANS le dossier de prod du VPS a réécrit
# data/captions.json en « {} » : 86 captions de 17 identités perdues, .prev
# compris, et « Reel + caption » répondait « Aucune caption active » partout
# jusqu'au 31/10. Aucune action du site ne vide plus d'une identité à la fois
# (retirer une identité, vider sa liste, la renommer) : une écriture qui fait
# disparaître TOUTES les captions de CAPTIONS_EFFACEMENT_MAX identités ou plus
# est refusée, et dite au journal. Ici, pas dans le site : tout le monde écrit
# par safe_json (site, identite_admin, favoris, scripts, tests).
_CAPTIONS_NOM = "captions.json"
CAPTIONS_EFFACEMENT_MAX = 2
#: Les identités de test se créent et s'effacent ensemble : hors du compte.
_CAPTIONS_TEST = "_tst"


def _identites_avec_captions(lib: Any):
    """Les identités qui ont au moins une caption écrite, ou None si `lib`
    n'est pas une bibliothèque {identité: {"items": [...]}} (celle de Noctus,
    data/noctus/captions.json, est une liste)."""
    if not isinstance(lib, dict):
        return None
    return {str(k) for k, b in lib.items()
            if not str(k).startswith(_CAPTIONS_TEST) and isinstance(b, dict)
            and isinstance(b.get("items"), list)
            and any(isinstance(i, dict) and str(i.get("text") or "").strip()
                    for i in b["items"])}


def _captions_effacees(p: Path, text: str) -> list:
    """Les identités dont `text` effacerait toutes les captions, comparé à
    `p` (à son .prev si `p` est illisible). [] quand rien ne se compare."""
    avant = None
    for f in (p, p.with_suffix(p.suffix + ".prev")):
        try:
            avant = _identites_avec_captions(json.loads(f.read_text(encoding="utf-8")))
            break
        except (OSError, ValueError):
            continue
    if not avant:
        return []
    try:
        apres = _identites_avec_captions(json.loads(text))
    except ValueError:
        apres = None
    # un texte qui n'est plus une bibliothèque les efface toutes
    return sorted(avant - (apres or set()))


# ── Un fichier qu'on n'a pas le DROIT de lire n'est pas un fichier vide ────
# Le 08/11/2026, un script lancé en root par ssh a réécrit
# data/stats_trust_cle.json en root:root 0600 : le bot (utilisateur vabot) ne
# pouvait plus le lire. load() le traitait comme un fichier abîmé : il rendait
# la valeur par défaut — l'appelant fabriquait alors un contenu neuf et
# l'écrivait PAR-DESSUS (os.replace passe : le dossier, lui, est au bot) — ou,
# pire, il remettait la copie .prev, plus ancienne, à la place de la version
# la plus récente. Dix lignes « illisible (Permission denied) — tentative
# .prev » ce jour-là ; la clé n'a tenu que parce qu'aucun .prev lisible
# n'existait. Désormais : ni repli sur .prev, ni écriture par-dessus, et une
# ALERTE qui dit quoi faire. Rendre le fichier au bot (chown) remet tout en
# marche sans rien perdre.
_INTERDITS_DITS: dict = {}
#: Une alerte par fichier et par minute : un fichier lu à chaque page ne doit
#: pas noyer le journal.
INTERDIT_REDIT_S = 60


def _illisible_faute_de_droits(p: Path) -> bool:
    """`p` existe, c'est un fichier, et ce processus n'a pas le droit de le lire."""
    try:
        return p.is_file() and not os.access(p, os.R_OK)
    except OSError:
        return False


def _dire_interdit(p: Path, quoi: str, detail: Any = "") -> None:
    cle, maintenant = (str(p), quoi), time.time()
    if maintenant - _INTERDITS_DITS.get(cle, 0.0) < INTERDIT_REDIT_S:
        return
    _INTERDITS_DITS[cle] = maintenant
    if quoi == "lecture":
        print(f"[safe_json] ALERTE : {p.name} existe mais ce processus n'a pas le droit de le "
              f"lire ({detail}) — pris pour absent, RIEN ne sera écrit par-dessus ; rendre le "
              f"fichier à l'utilisateur du bot (chown) : {p}", flush=True)
    else:
        print(f"[safe_json] ALERTE : écriture de {p.name} REFUSÉE — le fichier existe mais ce "
              f"processus n'a pas le droit de le lire, l'écraser perdrait son contenu ; rendre "
              f"le fichier à l'utilisateur du bot (chown) : {p}", flush=True)


def write_text(path, text: str | bytes, backup: bool | None = None) -> bool:
    """Écrit `text` de façon ATOMIQUE. Retourne True si écrit.

    backup=None (défaut) : copie `.prev` sauf pour les fichiers de cache.
    Refuse (False) une bibliothèque de captions qui en perdrait trop d'un
    coup (voir plus haut), et un fichier existant que ce processus n'a pas le
    droit de lire (voir juste au-dessus).

    `text` peut être des OCTETS, déjà encodés en UTF-8 : ils sont écrits tels
    quels. Pour un gros fichier assemblé morceau par morceau (le cache des
    stats Instagram, 13 Mo), passer par une chaîne coûtait un décodage puis
    un ré-encodage complets à chaque écriture. Même fonction, pour que le
    verrou, l'écriture atomique et les garde-fous restent au même endroit.
    """
    p = Path(path)
    with _lock_for(p):
        if _illisible_faute_de_droits(p):
            _dire_interdit(p, "ecriture")
            return False
        if p.name == _CAPTIONS_NOM:
            try:
                perdues = _captions_effacees(p, text)
            except Exception as e:                           # noqa: BLE001
                # le garde ne bloque jamais une écriture sur sa propre panne
                print(f"[safe_json] garde des captions indisponible ({type(e).__name__}: {e})",
                      flush=True)
                perdues = []
            if len(perdues) >= CAPTIONS_EFFACEMENT_MAX:
                print(f"[safe_json] ALERTE {p} : écriture REFUSÉE, elle effaçait toutes les "
                      f"captions de {len(perdues)} identités ({', '.join(perdues[:10])}"
                      f"{'…' if len(perdues) > 10 else ''}) — fichier gardé tel quel",
                      flush=True)
                return False
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            if backup is None:
                backup = not _is_cache(p)
            if backup and p.exists() and p.stat().st_size > 1:
                try:
                    shutil.copy2(p, p.with_suffix(p.suffix + ".prev"))
                except Exception:
                    pass
            tmp = p.with_suffix(p.suffix + ".tmp")
            with (open(tmp, "wb") if isinstance(text, (bytes, bytearray))
                  else open(tmp, "w", encoding="utf-8")) as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(str(tmp), str(p))
            return True
        except Exception as e:
            print(f"[safe_json] échec écriture {p.name} : {e}", flush=True)
            return False


def write(path, data: Any, indent: int | None = 2, ensure_ascii: bool = False,
          backup: bool | None = None) -> bool:
    """Sérialise puis écrit atomiquement."""
    return write_text(path, json.dumps(data, indent=indent, ensure_ascii=ensure_ascii),
                      backup=backup)


def load(path, default: Any = None) -> Any:
    """Lit un JSON. Si le fichier est illisible/tronqué, tente `.prev` avant de
    rendre `default` — et signale le repli dans les logs (au lieu de faire
    croire silencieusement à un fichier vide).

    Un fichier que ce processus n'a pas le DROIT de lire n'est pas abîmé : pas
    de repli sur `.prev` (il remettrait une vieille version par-dessus), on
    rend `default` et write_text refusera d'écrire par-dessus."""
    p = Path(path)
    with _lock_for(p):
        if p.exists():
            try:
                txt = p.read_text(encoding="utf-8")
                if txt.strip():
                    return json.loads(txt)
            except PermissionError as e:
                _dire_interdit(p, "lecture", e)
                return default
            except Exception as e:
                print(f"[safe_json] ATTENTION : {p.name} illisible ({e}) — tentative .prev", flush=True)
        prev = p.with_suffix(p.suffix + ".prev")
        if prev.exists():
            try:
                data = json.loads(prev.read_text(encoding="utf-8"))
                print(f"[safe_json] OK : {p.name} restauré depuis {prev.name}", flush=True)
                try:
                    write_text(p, json.dumps(data, indent=2, ensure_ascii=False), backup=False)
                except Exception:
                    pass
                return data
            except Exception:
                pass
        return default


def load_reglages(path, default: Any = None, interrupteurs: tuple = ("mode",)) -> Any:
    """Comme load(), pour un fichier qui porte un INTERRUPTEUR (« mode », ou les
    cles d'`interrupteurs`, « a.b » pour une cle rangee dans « a ») : il ne vient jamais de la copie `.prev`.

    Pourquoi : le 31/12/2026, sur huit fonctions en essai, effacer ou abîmer le
    réglage pour couper RALLUMAIT la fonction. La copie disait encore « reel »,
    et load() la remettait même à la place du fichier. Ici, fichier absent,
    vide ou abîmé : les autres réglages (seuils, salons, choix) sont repris de
    la copie, sans l'interrupteur — l'appelant retombe donc sur essai — et rien
    n'est réécrit sur le disque. Un contenu qui n'est pas un objet (une liste)
    est un fichier abîmé : pris tel quel, l'appelant perdait aussi ses salons."""
    p = Path(path)
    with _lock_for(p):
        try:
            txt = p.read_text(encoding="utf-8")
            d = json.loads(txt) if txt.strip() else None
            if isinstance(d, dict):
                return d
            souci: Any = "vide" if d is None else f"contient {type(d).__name__}, pas un objet"
        except FileNotFoundError:
            souci = ""                      # pas encore réglé, ou effacé exprès : rien à dire
        except PermissionError as e:
            _dire_interdit(p, "lecture", e)
            return default
        except (OSError, ValueError) as e:
            souci = e
        if souci:
            cle, maintenant = (str(p), "reglage"), time.time()
            if maintenant - _INTERDITS_DITS.get(cle, 0.0) >= INTERDIT_REDIT_S:
                _INTERDITS_DITS[cle] = maintenant
                print(f"[safe_json] ATTENTION : réglage {p.name} illisible ({souci}) — pris pour "
                      f"coupé, la copie .prev ne rallume rien", flush=True)
        try:
            d = json.loads(p.with_suffix(p.suffix + ".prev").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default
        if not isinstance(d, dict):
            return default
        for cle in interrupteurs:
            *chemin, fin = cle.split(".")
            la: Any = d
            for k in chemin:
                la = la.get(k) if isinstance(la, dict) else None
            if isinstance(la, dict):
                la.pop(fin, None)
        return d


def reglage_perdu(path) -> bool:
    """Vrai si ce réglage a existé et ne se lit plus : fichier abîmé, vide, d'un
    autre type, ou effacé en laissant sa copie `.prev`. Faux s'il n'a jamais été
    réglé.

    Pour les fonctions ALLUMÉES PAR DÉFAUT : chez elles, « rien à lire » veut
    dire « allumé », et un réglage qui disait « coupé » se rallumait en se
    perdant."""
    p = Path(path)
    with _lock_for(p):
        try:
            return not isinstance(json.loads(p.read_text(encoding="utf-8")), dict)
        except FileNotFoundError:
            return p.with_suffix(p.suffix + ".prev").exists()
        except (OSError, ValueError):
            return True


def garder_trace(path) -> None:
    """Apres le PREMIER enregistrement d'un reglage suivi par reglage_perdu() :
    la copie `.prev` n'existe qu'a partir du deuxieme. Regle une seule fois puis
    efface, il passait donc pour « jamais regle » et la fonction se rallumait."""
    p = Path(path)
    prev = p.with_suffix(p.suffix + ".prev")
    with _lock_for(p):
        if p.exists() and not prev.exists():
            try:
                write_text(prev, p.read_text(encoding="utf-8"), backup=False)
            except OSError as e:
                print(f"[safe_json] trace de {p.name} non gardee : {e}", flush=True)


_LUS: dict = {}
_LUS_GUARD = threading.Lock()


def _signature(p: Path):
    st = p.stat()
    return (st.st_mtime_ns, st.st_size, st.st_ino)


def load_cached(path, default: Any = None) -> Any:
    """Comme load(), mais l'objet décodé est GARDÉ tant que le fichier n'a pas
    changé (date, taille, inode). Tous les lecteurs reçoivent le MÊME objet :
    ne jamais le modifier — pour écrire, passer par load().

    Pourquoi : le 20/12/2026 la page d'accueil mettait 30 s à sortir. Trois
    tâches de fond tenaient le verrou de l'interpréteur 67 % du temps, toutes à
    redécoder un fichier entier à chaque appel d'une boucle (bangers.json,
    3,9 Mo, une fois PAR REEL pour n'y lire que le seuil ; tickets.json,
    865 Ko, une fois par fiche de menu). Le décodage JSON ne rend pas le
    verrou : les requêtes du site attendaient leur tour.

    La signature est relue APRÈS la lecture : un fichier remplacé pendant
    qu'on le lisait n'est pas rangé sous l'ancienne."""
    p = Path(path)
    cle = str(p)
    try:
        sig = _signature(p)
    except OSError:
        with _LUS_GUARD:
            _LUS.pop(cle, None)
        return load(p, default)
    with _LUS_GUARD:
        vu = _LUS.get(cle)
    if vu is not None and vu[0] == sig:
        return vu[1]
    data = load(p, default)
    try:
        stable = _signature(p) == sig
    except OSError:
        stable = False
    if stable:
        with _LUS_GUARD:
            _LUS[cle] = (sig, data)
    return data


def load_or_prev(path):
    """Comme json.loads(path.read_text()) mais avec le filet .prev.

    LEVE si rien n'est lisible (les appelants ont deja un try/except qui
    retombe sur leur valeur par defaut) : on ne fait donc jamais croire a un
    fichier vide alors qu'une sauvegarde existe.
    """
    import json as _j
    from pathlib import Path as _P
    p = _P(path)
    txt = p.read_text(encoding="utf-8")     # laisse remonter FileNotFoundError
    try:
        return _j.loads(txt)
    except Exception:
        prev = p.with_suffix(p.suffix + ".prev")
        data = _j.loads(prev.read_text(encoding="utf-8"))
        print(f"[safe_json] OK : {p.name} illisible -> restauré depuis {prev.name}", flush=True)
        try:
            write_text(p, _j.dumps(data, indent=2, ensure_ascii=False), backup=False)
        except Exception:
            pass
        return data
