"""Display-only chatter names from the exact email/name pairs in team pages."""
from concurrent.futures import ThreadPoolExecutor
from html import unescape
import json
from pathlib import Path
import re
import threading
import time

_CACHE_FILE = Path(__file__).resolve().parent / 'data/mypuls_chatter_names.json'
_REFRESH_LOCK = threading.Lock()
_LAST_ATTEMPT = 0.0


def parse_team_names(source):
    names = {}
    tables = re.findall(r'''<table\b[^>]*class=["'][^"']*\btable-team\b[^"']*["'][^>]*>(.*?)</table>''', source, re.S | re.I)
    for table in tables:
        for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', table, re.S | re.I):
            name = re.search(r'<h6\b[^>]*>(.*?)</h6>', row, re.S | re.I)
            email = re.search(r'<small\b[^>]*>([^<]*@[^<]*)</small>', row, re.S | re.I)
            if name and email:
                label = unescape(re.sub(r'<[^>]*>', '', name[1])).strip()
                key = unescape(email[1]).strip().lower()
                if label and '@' not in label:
                    names[key] = label
    return names


def _read_cache():
    try:
        data = json.loads(_CACHE_FILE.read_text())
        return data if isinstance(data.get('names'), dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def refresh_chatter_names(creators):
    """Read team pages only. Never change membership, payments or crypto."""
    global _LAST_ATTEMPT
    if not _REFRESH_LOCK.acquire(blocking=False):
        return _read_cache().get('names', {})
    try:
        _LAST_ATTEMPT = time.time()
        import mypuls
        ids = sorted({int(cid) for cid in creators.values() if str(cid).isdigit()})
        def fetch(cid):
            try:
                session = mypuls._make_session()
                if session is None:
                    return {}
                with session:
                    response = session.get(f'{mypuls.BASE_URL}/creator/{cid}/params', timeout=15)
                return parse_team_names(response.text) if response.status_code == 200 else {}
            except Exception:
                return {}
        cache = _read_cache()
        names = dict(cache.get('names', {}))
        found = {}
        with ThreadPoolExecutor(max_workers=3) as pool:
            for result in pool.map(fetch, ids):
                found.update(result)
        if found:
            names.update(found)
            _CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            temporary = _CACHE_FILE.with_suffix('.tmp')
            temporary.write_text(json.dumps({'updated_at':time.time(),'names':names}, ensure_ascii=False))
            temporary.chmod(0o600)
            temporary.replace(_CACHE_FILE)
        return names
    finally:
        _REFRESH_LOCK.release()


_PAIE_FILE = _CACHE_FILE.with_name('paie_equipes.json')
_ANNUAIRE_FILE = _CACHE_FILE.with_name('paie_equipes_annuaire_cache.json')


def _read_json(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _fallback_names():
    """email -> nom, pris dans la paie puis dans l'annuaire MyPuls (/users).

    Sans ca, un chatteur arrive apres le dernier releve des pages d'equipe
    s'affichait sous son e-mail : ces pages demandent le cookie MyPuls, mort
    sur le serveur depuis le 27/10, et Itokiana Mickael n'apparaissait que
    sous « aikymatihanina » dans les revenus chatteurs (21/12). La paie et
    l'annuaire, eux, sont tenus par l'API."""
    names = {}
    for member in (_read_json(_ANNUAIRE_FILE) or {}).values():
        if isinstance(member, dict):
            email = str(member.get('email') or '').strip().lower()
            label = str(member.get('pseudo') or '').strip()
            if email and label and '@' not in label:
                names[email] = label
    # La paie passe devant l'annuaire : c'est le nom que l'agence a choisi.
    for member in ((_read_json(_PAIE_FILE).get('members')) or {}).values():
        if isinstance(member, dict):
            email = str(member.get('email') or '').strip().lower()
            label = str(member.get('pseudo') or '').strip()
            if email and label and '@' not in label:
                names[email] = label
    return names


def chatter_display_names(creators):
    cache = _read_cache()
    if time.time() - max(cache.get('updated_at', 0), _LAST_ATTEMPT) > 3600:
        threading.Thread(target=refresh_chatter_names, args=(dict(creators),), daemon=True).start()
    # Les pages d'equipe gardent la main la ou elles ont un nom : les noms
    # deja affiches ne changent pas, seuls les e-mails nus en recoivent un.
    names = _fallback_names()
    names.update(cache.get('names', {}))
    return names
