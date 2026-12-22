"""L'assistant du chatteur et le tableau du manager, servis a l'extension du navigateur.

Decision de l'agence : plutot que de remplir Discord, chaque chatteur active une extension
pendant qu'il chatte. Elle lui montre ses attentes et ses alertes ; le manager voit, en direct,
qui a recu quelle alerte, puis le bilan de chaque shift.

Rien ici n'appelle MyPuls : tout se lit dans la base que le collecteur tient deja a jour.
Quatre alertes. Les deux premieres portent sur une conversation qui a depasse la limite
(depassement ETABLI par le moteur) et ne se melangent jamais :
  « attente »      une conversation que CE chatteur tient (il est le dernier a avoir ecrit au fan) ;
  « sub non pris » un fan que personne ne tient : il regarde tous ceux qui travaillent sur le modele ;
  « tendance »     trop de depassements sur la derniere demi-heure ;
  « inactivite »   plus aucun message envoye alors que des conversations attendent.
"""
from datetime import datetime, timedelta
import hashlib
import json
import re
import secrets
from statistics import median
from zoneinfo import ZoneInfo

from . import report
from .api import email_digest
from .engine import RULE

#: Sans 0/O ni 1/I : un code se dicte et se recopie.
ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
ROLES = ('chatter', 'manager')
PLATFORMS = ('mym', 'onlyfans')
KINDS = {'wait': 1, 'free': 1, 'trend': 2, 'quiet': 2, 'idle': 3}


def _digest(secret):
    return hashlib.sha256(secret.encode('utf-8')).hexdigest()


def _minutes(seconds):
    return int(max(0, seconds) // 60)


# --- acces : un code permanent, echange contre un jeton que personne ne voit ---------------------
# Decision du proprietaire (22/12) : un code reste valable jusqu'a ce qu'on RETIRE l'acces. Il sert donc aussi a
# revenir (nouvel ordinateur, deconnexion, donnees du navigateur effacees). Contrepartie : retirer un acces coupe
# tout ce qui permettrait de revenir, le code comme les appareils connectes. « expires_at » vide = permanent ;
# les codes d'avant gardent leur echeance de 48 heures et leur usage unique.
_LIVE_CODE = "kind='code' AND revoked_at IS NULL AND (expires_at IS NULL OR (used_at IS NULL AND expires_at>=?))"


def _family(row):
    """Le code d'ou vient cet acces : un code et les appareils qu'il a connectes forment UN acces."""
    if row['kind'] == 'code':
        return row['id']
    origin = str(row['created_by'] or '')
    return int(origin[5:]) if origin.startswith('code:') and origin[5:].isdigit() else -row['id']


def issue_code(engine, now, actor, role, user_id=None, label=None, platforms=None):
    """Rend un code d'acces (XXXX-XXXX), valable jusqu'au retrait de l'acces.

    Seule son empreinte est gardee : la base ne permet pas de le retrouver. Un chatteur n'a qu'un code valable a
    la fois : en creer un nouveau annule le precedent, sans deconnecter ses appareils.
    """
    if role not in ROLES:
        raise ValueError('role')
    if role == 'chatter':
        if engine.db.execute('SELECT 1 FROM members WHERE user_id=?', (user_id,)).fetchone() is None:
            raise ValueError('unknown_member')
        label, platforms = report.member_label(engine, user_id), None
    else:
        label, user_id = ' '.join(str(label or '').split())[:60], None
        if not label:
            raise ValueError('label')
        if platforms is not None:
            platforms = sorted(set(platforms))
            if not platforms or not set(platforms) <= set(PLATFORMS):
                raise ValueError('platforms')
    code = ''.join(secrets.choice(ALPHABET) for _ in range(8))
    with engine.tx():
        if role == 'chatter':
            engine.db.execute("UPDATE assistant_access SET revoked_at=? WHERE kind='code' AND role='chatter' "
                              'AND user_id=? AND revoked_at IS NULL', (now, user_id))
        engine.db.execute('''INSERT INTO assistant_access(kind, digest, role, user_id, label, platforms, created_at,
            created_by, expires_at) VALUES ('code',?,?,?,?,?,?,?,NULL)''',
            (_digest(code), role, user_id, label, json.dumps(platforms) if platforms else None, now, actor))
        engine._audit(actor, 'assistant_code_issued', role=role, user_id=user_id)
    return code[:4] + '-' + code[4:]


def pair(engine, now, code, role=None):
    """Echange un code valide contre un jeton. None si le code est faux, remplace ou retire.

    « role » : le role attendu par celui qui echange (la page des managers n'accepte qu'un code manager).
    Un code de l'autre role est refuse SANS etre consomme : il reste valable la ou il devait servir.
    """
    code = ''.join(c for c in str(code or '').upper() if c in ALPHABET)
    if len(code) != 8:
        return None
    token = secrets.token_urlsafe(32)
    with engine.tx():
        row = engine.db.execute('SELECT * FROM assistant_access WHERE digest=? AND ' + _LIVE_CODE,
                                (_digest(code), now)).fetchone()
        if row is None:
            return None
        if role is not None and row['role'] != role:
            return None
        # Un code d'avant, utilise dans son delai, devient permanent lui aussi.
        engine.db.execute('UPDATE assistant_access SET used_at=COALESCE(used_at,?), expires_at=NULL WHERE id=?', (now, row['id']))
        engine.db.execute('''INSERT INTO assistant_access(kind, digest, role, user_id, label, platforms, created_at,
            created_by, last_seen_at) VALUES ('token',?,?,?,?,?,?,?,?)''',
            (_digest(token), row['role'], row['user_id'], row['label'], row['platforms'], now,
             'code:%d' % row['id'], now))
        engine._audit('code:%d' % row['id'], 'assistant_paired', role=row['role'], user_id=row['user_id'])
    return dict(token=token, role=row['role'], label=row['label'])


def authenticate(engine, now, token):
    """La ligne d'acces de ce jeton, ou None. Note au passage que l'extension est vivante."""
    if not token or len(token) > 200:
        return None
    row = engine.db.execute("SELECT * FROM assistant_access WHERE kind='token' AND digest=? AND revoked_at IS NULL",
                            (_digest(token),)).fetchone()
    if row is not None and now - (row['last_seen_at'] or 0) >= 60:
        with engine.tx():
            engine.db.execute('UPDATE assistant_access SET last_seen_at=? WHERE id=?', (now, row['id']))
    return row


def scope(access):
    """Les plateformes d'un manager : un ensemble, ou None pour toute l'agence."""
    return set(json.loads(access['platforms'])) if access['platforms'] else None


def sign_out(engine, now, actor, access_id):
    """Deconnecte UN appareil. Le code qui l'avait connecte reste valable : il permet de revenir."""
    with engine.tx():
        done = engine.db.execute("UPDATE assistant_access SET revoked_at=? WHERE id=? AND kind='token' AND revoked_at IS NULL",
                                 (now, access_id)).rowcount
        if done:
            engine._audit(actor, 'assistant_signed_out', access_id=access_id)
    return bool(done)


def revoke(engine, now, actor, access_id):
    """Retire un acces en entier : le code ET tous les appareils connectes. Ils cessent de repondre a l'appel suivant.

    Ne couper que l'appareil ne servirait a rien : le code, permanent, le reconnecterait aussitot.
    """
    with engine.tx():
        row = engine.db.execute('SELECT * FROM assistant_access WHERE id=? AND revoked_at IS NULL', (access_id,)).fetchone()
        if row is None:
            return False
        if row['role'] == 'chatter':
            engine.db.execute("UPDATE assistant_access SET revoked_at=? WHERE role='chatter' AND user_id=? "
                              'AND revoked_at IS NULL', (now, row['user_id']))
        else:
            family = _family(row)
            engine.db.execute("UPDATE assistant_access SET revoked_at=? WHERE revoked_at IS NULL AND (id IN (?,?) "
                              "OR (kind='token' AND created_by=?))", (now, row['id'], family, 'code:%d' % family))
        engine._audit(actor, 'assistant_access_revoked', access_id=access_id)
    return True


def accesses(engine, now):
    """Les acces en vigueur, une ligne par personne. Jamais de secret.

    « kind » : 'token' si au moins un appareil est connecte, 'code' sinon ; « used » : ce code a deja servi, la
    personne s'est deconnectee et peut revenir ; « code » : un code valable existe ; « devices » : appareils connectes.
    """
    groups = {}
    for row in engine.db.execute("SELECT * FROM assistant_access WHERE (kind='token' AND revoked_at IS NULL) OR ("
                                 + _LIVE_CODE + ') ORDER BY role DESC, label, created_at, id', (now,)):
        key = ('chatter', row['user_id']) if row['role'] == 'chatter' else ('manager', _family(row))
        groups.setdefault(key, []).append(row)
    lines = []
    for rows in groups.values():
        tokens, codes = [r for r in rows if r['kind'] == 'token'], [r for r in rows if r['kind'] == 'code']
        row = (tokens or codes)[-1]
        seen = [r['last_seen_at'] for r in tokens if r['last_seen_at']]
        lines.append(dict(id=row['id'], kind=row['kind'], role=row['role'], label=row['label'], user_id=row['user_id'],
                          platforms=json.loads(row['platforms']) if row['platforms'] else None,
                          created_at=min(r['created_at'] for r in rows),
                          expires_at=codes[-1]['expires_at'] if codes and not tokens else None,
                          last_seen_at=max(seen) if seen else None, devices=len(tokens), code=bool(codes),
                          used=bool(codes and codes[-1]['used_at'] is not None)))
    return lines


def issue_missing_codes(engine, now, actor):
    """Un code pour chaque chatteur du planning qui n'a pas encore l'extension. Rend [(nom, creneau, code)].

    Un code encore en attente pour la meme personne est annule par issue_code : un seul code valable a la fois.
    """
    paired = {row['user_id'] for row in engine.db.execute(
        "SELECT user_id FROM assistant_access WHERE kind='token' AND role='chatter' AND revoked_at IS NULL")}
    issued = []
    for row in engine.db.execute('SELECT * FROM assistant_roster ORDER BY slot_start IS NULL, slot_start, label').fetchall():
        if row['user_id'] in paired:
            continue
        try:
            issued.append((row['label'], slot_text(row), issue_code(engine, now, actor, 'chatter', row['user_id'])))
        except ValueError:
            continue                      # membre sorti de l'equipe MyPuls depuis l'import
    return issued


# --- planning : qui est attendu, et quand ------------------------------------------------------
_HEADER = re.compile(r'(\d{1,2})\s*h\s*(\d{2})?\s*(?:à|a|-|–|—)\s*(\d{1,2})\s*h\s*(\d{2})?', re.I)
_ENTRY = re.compile(r'nom\s*mypuls\s*:', re.I)
_DISCORD = re.compile(r'nom\s*discord\s*:', re.I)
_EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
_MENTION = re.compile(r'<@!?(\d{15,21})>')
_SHORT = re.compile(r'(?<!\d)(\d{1,2})\s*[-–]\s*(\d{1,2})(?!\d)')


def parse_roster(text):
    """Lit la liste telle que les managers l'ecrivent. Pur : ne touche a rien.

        🔴 Chatter du salon 14h à 20h
        Nom mypuls:Prenom  adresse@exemple  Nom discord: <@123456789012345678>

    Le creneau vient du titre qui precede ; un creneau ecrit dans le nom Discord (« 02-08 ») prime.
    """
    text = ' '.join(str(text or '').split())
    entries, slot, cursor = [], None, 0
    starts = [m for m in _ENTRY.finditer(text)]
    for index, match in enumerate(starts):
        header = None
        for header in _HEADER.finditer(text, cursor, match.start()):
            pass
        if header is not None:
            slot = (int(header.group(1)) % 24 * 60 + int(header.group(2) or 0),
                    int(header.group(3)) % 24 * 60 + int(header.group(4) or 0))
        end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        chunk = text[match.end():end]
        trailing = _HEADER.search(chunk)
        cursor = match.end()
        if trailing is not None:
            # Le titre de la section suivante est colle a la fin de cette ligne : il ne lui appartient pas.
            cut = chunk.rfind(' ', 0, max(0, chunk.rfind('salon', 0, trailing.start())))
            cut = chunk.rfind('🔴', 0, trailing.start()) if '🔴' in chunk[:trailing.start()] else cut
            chunk = chunk[:cut if cut > 0 else trailing.start()]
        who, discord = (_DISCORD.split(chunk, 1) + [''])[:2]
        email = _EMAIL.search(who)
        name = ' '.join(_EMAIL.sub(' ', who).split())[:60]
        mention = _MENTION.search(discord)
        own, note = slot, ''
        if mention is None:
            short = _SHORT.search(discord)
            if short is not None:
                own = (int(short.group(1)) % 24 * 60, int(short.group(2)) % 24 * 60)
                note = ' '.join(discord[short.end():].strip(' /').split())[:80]
        entries.append(dict(name=name, email=email.group(0) if email else None,
                            discord=mention.group(1) if mention else None, slot=own, note=note))
    return entries


def slot_text(row):
    if row['slot_start'] is None:
        return ''
    return '%d h%s – %d h%s' % (row['slot_start'] // 60, ' %02d' % (row['slot_start'] % 60) if row['slot_start'] % 60 else '',
                                row['slot_end'] // 60, ' %02d' % (row['slot_end'] % 60) if row['slot_end'] % 60 else '')


DAYS = ('lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche')
_DAY = re.compile(r'\b(lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)s?\b', re.I)


def _in_slot(engine, row, now):
    """Vrai si l'heure de l'agence tombe dans le creneau de ce membre. Un creneau peut passer minuit."""
    if row is None or row['slot_start'] is None:
        return False
    local = datetime.fromtimestamp(now, ZoneInfo(engine.config.timezone))
    minute, start, end = local.hour * 60 + local.minute, row['slot_start'], row['slot_end']
    return start <= minute < end if start < end else (minute >= start or minute < end)


def _shift_day(engine, row, now):
    """Le jour auquel appartient le creneau en cours ou a venir : celui ou il COMMENCE.

    Un creneau 20 h – 2 h du mercredi dure jusqu'au jeudi 2 h : a 1 h du matin le jeudi, on est
    encore dans le creneau du mercredi, et c'est le repos du mercredi qui compte.
    """
    local = datetime.fromtimestamp(now, ZoneInfo(engine.config.timezone))
    if row is not None and row['slot_start'] is not None and row['slot_start'] > row['slot_end'] \
            and local.hour * 60 + local.minute < row['slot_end']:
        local -= timedelta(days=1)
    return local.date()


def rest_of(engine, user_id, row, now):
    """Les repos d'un membre : ses jours de la semaine, et s'il est en repos pour le creneau du jour."""
    day = _shift_day(engine, row, now)
    weekly, today = [], False
    for rest in engine.db.execute('SELECT kind, value FROM assistant_rest WHERE user_id=?', (user_id,)):
        if rest['kind'] == 'weekly':
            weekly.append(int(rest['value']))
        elif rest['value'] == day.isoformat():
            today = True
    weekly.sort()
    return dict(weekly=weekly, today=today, resting=today or day.weekday() in weekly, day=DAYS[day.weekday()])


def _expected(engine, row, now):
    """Vrai si ce membre est attendu en ce moment : dans son creneau, et pas en repos."""
    return _in_slot(engine, row, now) and not rest_of(engine, row['user_id'], row, now)['resting']


def set_rest(engine, now, actor, user_id, weekly=None, today=None):
    """Le manager regle les repos d'un chatteur du planning. weekly remplace la liste ; today ajoute ou retire le jour meme."""
    row = _roster_row(engine, user_id)
    if row is None:
        raise LookupError('membre absent du planning')
    with engine.tx():
        if weekly is not None:
            days = sorted({int(day) for day in weekly})
            if any(day < 0 or day > 6 for day in days) or len(days) > 6:
                raise ValueError('jours de repos invalides')      # sept jours de repos : retirer la ligne du planning
            engine.db.execute("DELETE FROM assistant_rest WHERE user_id=? AND kind='weekly'", (user_id,))
            engine.db.executemany('INSERT INTO assistant_rest VALUES (?,?,?,?,?)',
                                  [(user_id, 'weekly', str(day), now, actor) for day in days])
        if today is not None:
            day = _shift_day(engine, row, now).isoformat()
            engine.db.execute("DELETE FROM assistant_rest WHERE user_id=? AND kind='date' AND value=?", (user_id, day))
            if today:
                engine.db.execute('INSERT INTO assistant_rest VALUES (?,?,?,?,?)', (user_id, 'date', day, now, actor))
        # Les repos d'un jour passe ne servent plus a rien.
        engine.db.execute("DELETE FROM assistant_rest WHERE kind='date' AND set_at<?", (now - 3 * 86400,))
        engine._audit(actor, 'assistant_rest_set', mypuls_user=user_id)
    return rest_of(engine, user_id, row, now)


def planning(engine, now, platforms=None):
    """Le planning d'une section, pour que son manager regle les repos."""
    section = {person['user_id'] for person in roster(engine, platforms)}
    lines = []
    for row in engine.db.execute('SELECT * FROM assistant_roster ORDER BY slot_start IS NULL, slot_start, label'):
        if row['user_id'] in section:
            rest = rest_of(engine, row['user_id'], row, now)
            lines.append(dict(user_id=row['user_id'], label=row['label'], slot=slot_text(row), note=row['note'],
                              weekly=rest['weekly'], rest_today=rest['today'], resting=rest['resting'], day=rest['day'],
                              in_slot=_in_slot(engine, row, now)))
    return lines


def _roster_row(engine, user_id):
    return engine.db.execute('SELECT * FROM assistant_roster WHERE user_id=?', (user_id,)).fetchone()


def import_roster(engine, now, actor, text):
    """Range la liste du proprietaire. Rend ce qui a ete reconnu et ce qui ne l'a pas ete : rien n'est ecarte en silence.

    Chaque ligne est rattachee a un membre MyPuls par l'empreinte de son e-mail, a defaut par un nom
    qui ne designe qu'une seule personne. L'e-mail lui-meme n'est jamais garde.
    """
    by_digest = {row['email_digest']: row['user_id'] for row in engine.db.execute('SELECT * FROM member_keys')}
    by_name = {}
    for member in engine.db.execute('SELECT user_id, creators FROM members WHERE present=1 AND is_owner=0'):
        for attachment in json.loads(member['creators']):
            if attachment['pseudo']:
                by_name.setdefault(attachment['pseudo'].strip().lower(), set()).add(member['user_id'])
    known = {row['user_id'] for row in engine.db.execute('SELECT user_id FROM members WHERE present=1')}
    result = dict(recognized=[], unknown=[], linked=0, without_slot=0, without_discord=[])
    seen = set()
    for entry in parse_roster(text):
        user_id = by_digest.get(email_digest(entry['email'])) if entry['email'] else None
        if user_id not in known:
            same = by_name.get(entry['name'].strip().lower(), set())
            user_id = next(iter(same)) if len(same) == 1 else None
        if user_id is None or user_id in seen:
            result['unknown'].append(entry['name'] or 'ligne sans nom')
            continue
        seen.add(user_id)
        label = report.member_label(engine, user_id)
        start, end = entry['slot'] if entry['slot'] else (None, None)
        with engine.tx():
            engine.db.execute('''INSERT INTO assistant_roster VALUES (?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                label=excluded.label, slot_start=excluded.slot_start, slot_end=excluded.slot_end, note=excluded.note,
                updated_at=excluded.updated_at, updated_by=excluded.updated_by''',
                (user_id, label, start, end, entry['note'], now, actor))
        days = sorted({DAYS.index(day.lower()) for day in _DAY.findall(entry['note'])})
        if days:
            # « 02-08 / mercredi » : le jour ecrit a cote du creneau est le jour de repos (precise par le proprietaire).
            set_rest(engine, now, actor, user_id, weekly=days)
        linked = False
        if entry['discord']:
            try:
                engine.link(actor, user_id, 'user:' + entry['discord'], method='planning')
                linked = True
                result['linked'] += 1
            except (LookupError, PermissionError, ValueError):
                linked = False
        else:
            result['without_discord'].append(label)
        result['without_slot'] += start is None
        row = _roster_row(engine, user_id)
        result['recognized'].append(dict(label=label, given=entry['name'], slot=slot_text(row), note=entry['note'],
                                         linked=linked, rest=rest_text(rest_of(engine, user_id, row, now)['weekly'])))
    with engine.tx():
        engine._audit(actor, 'assistant_roster_imported', recognized=len(result['recognized']),
                      unknown=len(result['unknown']))
    return result


def rest_text(weekly):
    return ', '.join(DAYS[day] for day in weekly)


def clear_roster(engine, now, actor):
    with engine.tx():
        engine.db.execute('DELETE FROM assistant_rest')
        removed = engine.db.execute('DELETE FROM assistant_roster').rowcount
        engine._audit(actor, 'assistant_roster_cleared', removed=removed)
    return removed


def roster_table(engine, now):
    """Le planning en vigueur, pour la page du proprietaire."""
    paired = {row['user_id'] for row in engine.db.execute(
        "SELECT user_id FROM assistant_access WHERE kind='token' AND role='chatter' AND revoked_at IS NULL")}
    return [dict(user_id=row['user_id'], label=row['label'], slot=slot_text(row), note=row['note'],
                 rest=rest_text(rest_of(engine, row['user_id'], row, now)['weekly']),
                 expected=_expected(engine, row, now), paired=row['user_id'] in paired,
                 linked=engine.active_link(row['user_id']) is not None)
            for row in engine.db.execute('SELECT * FROM assistant_roster ORDER BY slot_start IS NULL, slot_start, label')]


# --- shifts : le chatteur dit quand il commence et quand il finit ------------------------------
def _seen(row):
    """La conversation a-t-elle ete OUVERTE cote MyPuls ? None si l'API ne le dit pas.

    C'est l'etat « non lu » de la conversation au dernier releve : il dit qu'elle a ete ouverte sur le compte
    du modele, pas par qui. On l'attribue donc a celui qui la tient, jamais a un autre.
    """
    return None if row['unread'] is None else not row['unread']


def collection(engine, now):
    """Depuis quand le collecteur a tourne pour la derniere fois. « stale » : les listes ne sont plus a jour.

    Sans cela, une collecte arretee ne se voyait nulle part : l'extension montrait un panneau calme et
    le chatteur croyait que personne n'attendait.
    """
    beat = float(engine.meta('collector_heartbeat', '0') or 0)
    return dict(at=beat or None, stale=now - beat > max(180, 3 * engine.config.poll_interval_seconds))


def _open_shift(engine, user_id):
    return engine.db.execute('SELECT * FROM assistant_shifts WHERE user_id=? AND ended_at IS NULL',
                             (user_id,)).fetchone()


def _floors(engine, user_id):
    """Depuis quand le rapport de ce chatteur compte, apres un effacement par son manager.

    Rend ({modele: instant}, instant pour ce qui n'est lie a aucun modele : pauses, conversations ecartees).
    """
    try:
        data = json.loads(engine.meta('member_report_from:%d' % user_id, '') or '{}')
        return {int(key): float(value) for key, value in (data.get('creators') or {}).items()}, float(data.get('all') or 0)
    except (ValueError, TypeError, AttributeError):
        return {}, 0.0


def _tracks_pauses(engine):
    """Les pauses d'ecriture sont-elles suivies ? Non par defaut (assistant_quiet_seconds = 0)."""
    return engine.config.assistant_quiet_seconds > 0


def _hidden(engine, kind):
    """Une famille d'alertes qui ne se montre plus : « tu n'ecris plus », quand les pauses ne sont pas suivies.
    Les lignes deja en base restent ; elles ne sont plus lues."""
    return kind == 'quiet' and not _tracks_pauses(engine)


def _pauses(engine, user_id, start, end):
    """Ses pauses d'ecriture sur une periode : debut, fin (None si elle dure), duree comptee dans la periode."""
    config = engine.config
    if not _tracks_pauses(engine):
        return []
    start = max(start, _floors(engine, user_id)[1])
    rows = []
    for row in engine.db.execute(
            'SELECT * FROM assistant_pauses WHERE user_id=? AND started_at<=? AND (ended_at IS NULL OR ended_at>=?) '
            'ORDER BY started_at DESC', (user_id, end, start)):
        begin = max(row['started_at'], start)
        finish = min(row['ended_at'] if row['ended_at'] is not None else end, end)
        if finish <= begin:
            continue
        rows.append(dict(started_at=begin, ended_at=row['ended_at'], duration=finish - begin,
                         open=row['ended_at'] is None, long=finish - begin >= config.assistant_long_pause_seconds))
    return rows


def _close_pause(engine, user_id, at):
    """Ferme sa pause d'ecriture en cours. Trop courte pour en etre une (un envoi appris apres coup), elle est retiree."""
    row = engine.db.execute('SELECT * FROM assistant_pauses WHERE user_id=? AND ended_at IS NULL', (user_id,)).fetchone()
    if row is None:
        return
    if at - row['started_at'] < engine.config.assistant_quiet_seconds:
        engine.db.execute('DELETE FROM assistant_pauses WHERE id=?', (row['id'],))
        engine.db.execute("DELETE FROM assistant_alerts WHERE user_id=? AND kind='quiet' AND ref=?",
                          (user_id, 'Q%d' % int(row['started_at'])))
    else:
        engine.db.execute('UPDATE assistant_pauses SET ended_at=? WHERE id=?', (at, row['id']))
        # L'alerte reglee dit combien de temps la pause a dure, pas quand elle a sonne.
        engine.db.execute("UPDATE assistant_alerts SET facts=? WHERE user_id=? AND kind='quiet' AND ref=?",
                          (json.dumps(dict(quiet=at - row['started_at'], done=True)), user_id, 'Q%d' % int(row['started_at'])))


def _quiet(engine, user_id, shift, last_sent, now):
    """« Tu n'ecris plus » : en shift, ni frappe dans MyPuls ni message envoye depuis assistant_quiet_seconds.

    La frappe vient de son extension (une heure, jamais une touche) ; l'envoi, de l'API. Tant que son extension
    ne sait pas le dire (version plus ancienne), rien n'est suivi : pas de fausse pause. Inscrit l'alerte et la
    pause, ferme la pause a la reprise. Rend depuis quand il n'ecrit plus, None s'il ecrit.
    A appeler dans une transaction.
    """
    if not _tracks_pauses(engine):
        # Plus suivi : rien ne s'ouvre, et ce qui courait encore s'arrete la.
        engine.db.execute('DELETE FROM assistant_pauses WHERE user_id=? AND ended_at IS NULL', (user_id,))
        engine.db.execute("UPDATE assistant_alerts SET cleared_at=? WHERE user_id=? AND kind='quiet' AND cleared_at IS NULL",
                          (now, user_id))
        return None
    typing = engine.db.execute('SELECT * FROM assistant_typing WHERE user_id=?', (user_id,)).fetchone()
    ref = since = None
    if typing is not None and typing['seen_at'] >= shift['started_at']:
        active = max(typing['typed_at'] or 0, last_sent or 0, shift['started_at'])
        pause = engine.db.execute('SELECT started_at FROM assistant_pauses WHERE user_id=? AND ended_at IS NULL',
                                  (user_id,)).fetchone()
        if pause is not None and pause['started_at'] != active:
            _close_pause(engine, user_id, active)       # il a repris (ou envoye) a ce moment-la
        if now - active >= engine.config.assistant_quiet_seconds:
            engine.db.execute('INSERT OR IGNORE INTO assistant_pauses(user_id, started_at) VALUES (?,?)', (user_id, active))
            ref, since = 'Q%d' % int(active), active
            _raise(engine, user_id, 'quiet', ref, now, None, dict(quiet=now - active))
    else:
        _close_pause(engine, user_id, now)
    for row in engine.db.execute("SELECT id, ref FROM assistant_alerts WHERE user_id=? AND kind='quiet' "
                                 "AND cleared_at IS NULL", (user_id,)).fetchall():
        if row['ref'] != ref:
            engine.db.execute('UPDATE assistant_alerts SET cleared_at=? WHERE id=?', (now, row['id']))
    return since


def _late(engine, user_id, start, end, creator_ids=None):
    """Les depassements etablis au nom de ce chatteur sur une periode, hors conversations qu'il avait ecartees A TEMPS.

    A qui est le retard (decision du proprietaire, 18/12) :
      - la conversation est ASSIGNEE dans MyPuls (lu par une extension) : a son assigne, s'il etait en shift a
        l'echeance. Le collegue qui l'aide en repondant a sa place ne porte jamais ce retard, meme s'il est
        le dernier a avoir ecrit au fan ; et un assigne qui n'etait pas la n'en herite pas non plus (c'est
        le manager qui voit la conversation laissee) ;
      - aucune assignation connue : a celui que le moteur avait designe (le dernier a avoir ecrit au fan).
    Chaque ligne porte « own » : c'etait SA conversation (assignee a lui, ou il etait le dernier a ecrire).
    L'assignation qui compte est celle de L'ECHEANCE : un collegue qui reprend la conversation apres coup
    n'herite pas du retard, il reste a celui qui la tenait (les changements de main sont dans assistant_relays).
    Une conversation qui attendait deja quand il a commence son shift n'est pas a son compte (22/12) ; si le fan
    recrit pendant le shift, elle compte a partir de ce message-la (assistant_inherited).
    """
    inherited = _inherited_rows(engine, user_id)
    shifts = None
    floors = _floors(engine, user_id)[0]
    dismissed = None
    rows = []
    due = list(_due_rows(engine, start, end).get(user_id, ())) + _resumed_late(engine, user_id, inherited, start, end)
    for row, owner in due:
        if 'late_at' not in row and any(r['shift_at'] <= row['due_at'] for r in inherited.get(row['episode_id'], ())):
            continue                      # elle attendait deja quand il a commence son shift
        if owner is not None and row['target_user'] != user_id:
            if shifts is None:
                shifts = engine.db.execute('SELECT started_at, ended_at FROM assistant_shifts WHERE user_id=?', (user_id,)).fetchall()
            if not any(shift['started_at'] <= row['due_at'] and (shift['ended_at'] is None or shift['ended_at'] >= row['due_at'])
                       for shift in shifts):
                continue                  # assignee a lui, mais il n'etait pas en shift a l'echeance
        if row['due_at'] < floors.get(row['creator_id'], 0):
            continue                      # son manager a deja lu et efface ce rapport
        if creator_ids is not None and row['creator_id'] not in creator_ids:
            continue
        if dismissed is None:
            dismissed = {d['episode_id']: (d['at'], d['mark']) for d in engine.db.execute(
                'SELECT episode_id, at, mark FROM assistant_dismissed WHERE user_id=?', (user_id,))}
        dismissed_at, dismissed_mark = dismissed.get(row['episode_id'], (None, None))
        # Ecartee avant l'echeance, et le fan n'a pas recrit depuis : ce n'est pas un retard.
        if dismissed_at is not None and dismissed_at <= row['due_at'] and row['last_fan_message_at'] <= dismissed_mark:
            continue
        rows.append(dict(row, dismissed_at=dismissed_at, dismissed_mark=dismissed_mark,
                         own=owner == user_id or row['last_responder'] == user_id))
    return rows


def _inherited_rows(engine, user_id):
    """{conversation: ses lignes, du shift le plus ancien au plus recent} : ce qui attendait deja a ses debuts de shift."""
    found = {}
    for row in engine.db.execute('SELECT * FROM assistant_inherited WHERE user_id=? ORDER BY shift_at', (user_id,)):
        found.setdefault(row['episode_id'], []).append(row)
    return found


def _began(inherited, episode, at):
    """D'ou courait l'attente de ce fan POUR LUI a cet instant ; None si elle n'etait pas a son compte."""
    rows = [row for row in inherited.get(episode['id'], ()) if row['shift_at'] <= at]
    if not rows:
        return episode['anchor_at']
    if rows[-1]['resumed_at'] is not None:
        return min(rows[-1]['resumed_at'], at)
    # Le fan a recrit et il a repondu entre deux passages de son extension : la reprise n'a pas ete notee.
    last = episode['last_fan_message_at']
    return last if rows[-1]['shift_at'] <= last <= at else None


def _resumed_late(engine, user_id, inherited, start, end):
    """Les conversations d'avant son shift que le fan a relancees pendant, et qui ont passe la limite depuis."""
    rows = []
    for episode_id, marks in inherited.items():
        for mark in marks:
            if mark['late_at'] is None or not start <= mark['late_at'] <= end:
                continue
            episode = engine.db.execute('SELECT * FROM episodes WHERE id=?', (episode_id,)).fetchone()
            if episode is None or (episode['response_at'] is not None and episode['response_at'] < mark['late_at']):
                continue                  # effacee, ou la reponse etait partie avant la limite (l'API l'a dit apres)
            if mark['late_at'] < engine.report_floor(episode['creator_id']):
                continue
            rows.append((dict(episode, episode_id=episode_id, anchor_at=mark['resumed_at'], due_at=mark['late_at'],
                              late_at=mark['late_at'], target_user=user_id), user_id))
    return rows


def _inherit(engine, user_id, creators, shift, now):
    """Note les conversations qu'il tenait et qui attendaient DEJA au debut de ce shift. Rend {conversation: reprise ou None}.

    Demande du proprietaire (22/12) : un chatteur qui se connecte ne retrouve pas les discussions de son shift
    precedent, et elles ne comptent pas comme des conversations non prises en charge ; l'assistant ne suit que les
    nouvelles. Une ancienne redevient « nouvelle » quand le fan recrit, ou quand il se l'assigne pendant le shift :
    elle repart alors de ce moment. Les subs non pris ne sont pas concernes : leurs regles ne changent pas.
    A appeler dans une transaction.
    """
    start, assigned = shift['started_at'], _assigned(engine, now)
    known = {row['episode_id']: row['resumed_at'] for row in engine.db.execute(
        'SELECT episode_id, resumed_at FROM assistant_inherited WHERE user_id=? AND shift_at=?', (user_id, start))}
    picked = {(row['creator_id'], row['fan_id']): row['at'] for row in engine.db.execute(
        'SELECT * FROM assistant_picked WHERE user_id=? AND at>=?', (user_id, start))}
    claimed = {row['episode_id'] for row in engine.db.execute('SELECT episode_id FROM assistant_claims')}
    for creator in creators:
        for episode in engine.db.execute("SELECT * FROM episodes WHERE state='open' AND creator_id=? AND anchor_at<?",
                                         (creator['creator_id'], start)).fetchall():
            pick = picked.get((episode['creator_id'], episode['fan_id']))
            if episode['id'] not in known:
                if episode['id'] in claimed or pick is not None or _holder(engine, episode, assigned)[0] != user_id:
                    continue              # un sub non pris, ou une conversation qu'il a prise pendant ce shift
                engine.db.execute('INSERT INTO assistant_inherited(user_id, episode_id, shift_at) VALUES (?,?,?)',
                                  (user_id, episode['id'], start))
                known[episode['id']] = None
            if known[episode['id']] is None:
                again = episode['last_fan_message_at'] if episode['last_fan_message_at'] >= start else pick
                if again is not None:
                    engine.db.execute('UPDATE assistant_inherited SET resumed_at=? WHERE user_id=? AND episode_id=? AND shift_at=?',
                                      (again, user_id, episode['id'], start))
                    known[episode['id']] = again
    return known


def _left_before(engine):
    """{conversation: ceux qui la tenaient avant leur shift en cours, et a qui elle n'est donc pas montree}."""
    left = {}
    for row in engine.db.execute('''SELECT i.episode_id, i.user_id FROM assistant_inherited i JOIN assistant_shifts s
            ON s.user_id=i.user_id AND s.started_at=i.shift_at AND s.ended_at IS NULL WHERE i.resumed_at IS NULL'''):
        left.setdefault(row['episode_id'], set()).add(row['user_id'])
    return left


def _due_rows(engine, start, end):
    """Les depassements d'une periode, ranges par celui a qui ils reviennent : {membre: [(echeance, assigne)]}.

    Rien ici ne depend du chatteur qui regarde : la vue d'equipe le lit donc UNE fois pour tous ses membres (elle
    le relisait pour chacun, deux fois : sur un serveur charge, c'etait l'essentiel de son temps). « assigne » est
    le membre a qui MyPuls assignait la conversation a l'echeance, None si aucune assignation n'est connue ; la
    ligne revient alors a celui que le moteur avait designe.
    """
    memo = getattr(engine, '_memo', None)
    if memo is not None and ('due', start, end) in memo:
        return memo[('due', start, end)]
    assigned = _assigned(engine, end)
    moves = {}
    for row in engine.db.execute("SELECT creator_id, fan_id, owner, at FROM assistant_relays WHERE kind IN ('handoff','release') "
                                 'AND at>=? ORDER BY at', (start,)):
        moves.setdefault((row['creator_id'], row['fan_id']), []).append((row['at'], row['owner']))
    floors, by_member = {}, {}
    for row in engine.db.execute(
            '''SELECT o.*, e.creator_id, e.fan_id, e.last_responder, e.fan_name, e.anchor_at, e.state, e.response_at,
                      e.response_author, e.last_fan_message_at, e.unread
               FROM occurrences o JOIN episodes e ON e.id=o.episode_id
               WHERE o.rule=? AND o.due_at>=? AND o.due_at<=? ORDER BY o.due_at DESC''', (RULE, start, end)):
        if not report.exceeded(row):
            continue
        creator_id = row['creator_id']
        if creator_id not in floors:
            floors[creator_id] = engine.report_floor(creator_id)
        if row['due_at'] < floors[creator_id]:
            continue
        owner = assigned.get((creator_id, row['fan_id'])) if row['fan_id'] is not None else None
        for moved_at, before in moves.get((creator_id, row['fan_id']), ()):
            if moved_at > row['due_at']:
                owner = before            # elle a change de main apres l'echeance : a celui qui la tenait alors
                break
        # Assignee a un autre : ce n'est pas le retard de celui qui a aide, meme s'il est le dernier a avoir ecrit.
        by_member.setdefault(owner if owner is not None else row['target_user'], []).append((dict(row), owner))
    if memo is not None:
        memo[('due', start, end)] = by_member
    return by_member


def _stats(engine, user_id, start, end, creator_ids=None):
    """Reponses et depassements attribues a ce chatteur sur une periode."""
    floors, floor = _floors(engine, user_id)
    inherited, waits = _inherited_rows(engine, user_id), []
    for row in engine.db.execute(
            '''SELECT id, creator_id, anchor_at, last_fan_message_at, response_at FROM episodes WHERE state='answered'
               AND response_author=? AND response_at>=? AND response_at<=?''', (user_id, start, end)):
        if (creator_ids is None or row['creator_id'] in creator_ids) and row['response_at'] >= floors.get(row['creator_id'], 0):
            began = _began(inherited, row, row['response_at'])
            if began is not None:         # None : elle attendait deja avant son shift, ni pour lui ni contre lui
                waits.append(row['response_at'] - began)
    over = _late(engine, user_id, start, end, creator_ids)
    dismissed = engine.db.execute('SELECT COUNT(*) FROM assistant_dismissed WHERE user_id=? AND at>=? AND at<=?',
                                  (user_id, max(start, floor), end)).fetchone()[0]
    pauses = _pauses(engine, user_id, start, end)
    # La note : la part de ses reponses arrivees a temps. On compte ses reponses, plus les retards etablis a son
    # nom auxquels il n'a pas repondu lui-meme ; est « lente » chaque reponse (ou absence) qui porte un retard a
    # son nom. Repondre a un sub que personne n'avait pris depuis des heures ne fait donc pas baisser sa note.
    unanswered = sum(1 for row in over if not (row['state'] == 'answered' and row['response_author'] == user_id))
    counted = max(len(waits) + unanswered, len(over))
    # « dont subs non pris » : des fans qu'il ne tenait pas, mais qu'il etait seul a pouvoir prendre.
    return dict(answers=len(waits), median=median(waits) if waits else None,
                average=sum(waits) / len(waits) if waits else None,
                longest=max(waits) if waits else None, exceeded=len(over),
                exceeded_free=sum(1 for row in over if not row['own']),
                # Parmi SES conversations en retard : celles qui avaient ete ouvertes, et celles restees non lues.
                exceeded_seen=sum(1 for row in over if row['own'] and _seen(row) is True),
                exceeded_unseen=sum(1 for row in over if row['own'] and _seen(row) is False),
                dismissed=dismissed, counted=counted,
                score=int(100.0 * (counted - len(over)) / counted) if counted else None,
                pauses=len(pauses), pause_total=sum(p['duration'] for p in pauses),
                pause_longest=max(p['duration'] for p in pauses) if pauses else None,
                pauses_long=sum(1 for p in pauses if p['long']))


def _verdict(engine, stats):
    """Le badge, tire de la note (un ratio) : tout a temps = bon ; une reponse lente = a surveiller ;
    trop de reponses lentes en proportion = trop lent."""
    config = engine.config
    if not stats.get('counted'):
        return 'neutre'
    if not stats['exceeded']:
        return 'bon'
    if stats['score'] < config.assistant_score_bad_percent and stats['exceeded'] >= config.assistant_score_bad_slow:
        return 'mauvais'
    return 'moyen'


def _trend_bad(engine, stats):
    """La regle de l'alerte de tendance, inchangee : trois depassements dans la fenetre, ou une mediane hors limite."""
    config = engine.config
    return stats['exceeded'] >= config.assistant_trend_exceeded or (
        stats['answers'] >= 5 and stats['median'] >= config.threshold_seconds)


def start_shift(engine, user_id, now):
    with engine.tx():
        if _open_shift(engine, user_id) is None:
            engine.db.execute('INSERT INTO assistant_shifts(user_id, started_at, last_seen_at) VALUES (?,?,?)',
                              (user_id, now, now))
            engine.db.execute('DELETE FROM assistant_inherited WHERE shift_at<?', (now - 14 * 86400,))


def end_shift(engine, user_id, now, basis='chatter'):
    """Clot le shift et fige son bilan : il reste lisible par le manager apres la purge du detail."""
    shift = _open_shift(engine, user_id)
    if shift is None:
        return None
    end = min(now, shift['last_seen_at']) if basis == 'lost' else now
    with engine.tx():
        _close_pause(engine, user_id, end)
    summary = _stats(engine, user_id, shift['started_at'], end)
    summary['alerts'] = _alert_counts(engine, user_id, shift['started_at'], end)
    summary['verdict'] = _verdict(engine, summary)
    with engine.tx():
        engine.db.execute('UPDATE assistant_shifts SET ended_at=?, end_basis=?, summary=? WHERE id=?',
                          (end, basis, json.dumps(summary), shift['id']))
        engine.db.execute('UPDATE assistant_alerts SET cleared_at=? WHERE user_id=? AND cleared_at IS NULL',
                          (end, user_id))
        # Ce qu'il avait pris sans y repondre redevient un sub non pris pour ceux qui restent.
        engine.db.execute('DELETE FROM assistant_claims WHERE user_id=?', (user_id,))
    return summary


def expire_shifts(engine, now):
    """Extension fermee sans prevenir : le shift s'arrete a sa derniere nouvelle."""
    limit = now - engine.config.assistant_shift_lost_seconds
    for row in engine.db.execute('SELECT user_id FROM assistant_shifts WHERE ended_at IS NULL AND last_seen_at<?',
                                 (limit,)).fetchall():
        end_shift(engine, row['user_id'], now, basis='lost')


# --- ce que voit le chatteur -------------------------------------------------------------------
def _attached(engine, member, platforms=None):
    ids = {a['creator_id'] for a in json.loads(member['creators'])}
    return [c for c in engine.watched_creators()
            if c['creator_id'] in ids and (platforms is None or c['platform'] in platforms)]


def _sent(engine, user_id):
    return {row['creator_id']: row['last_sent_at'] for row in
            engine.db.execute('SELECT creator_id, last_sent_at FROM activity WHERE user_id=?', (user_id,))}


def _at_work(engine, creator_id, now):
    """Les membres au travail sur ce modele : ceux qui y envoient des messages, a defaut ceux qui y sont presents."""
    candidates = engine._candidates(creator_id)
    working = engine._working(creator_id, candidates, now)
    if working is None:
        working = [m for m in candidates if m['active_now']]
    return {m['user_id'] for m in working}


# --- ce que l'extension lit dans la page MyPuls ---------------------------------------------------
_MAX_ROWS = 12000


def _whole(value):
    return value if type(value) is int and 0 < value < 10 ** 18 else None


def observe(engine, user_id, now, model=None, snapshots=(), events=(), messages=(), typed=None):
    """Ce que l'extension du chatteur a LU dans sa page MyPuls : le modele affiche, et qui est assigne a quoi.

    Des numeros seulement (modele, fan, membre assigne) : jamais un message ni un nom. L'API de MyPuls ne
    donne pas l'assignation ; la page du chatteur, elle, la recoit. Un chatteur ne renseigne que les modeles
    auxquels il est rattache.
      snapshots  [(creator_id, [(fan_id, assigne ou 0, a_moi)])] : la liste que la page a recue. Une
                 conversation absente de la liste ne dit rien.
      events     [(creator_id, fan_id, assigne ou 0, a_moi)] : un changement pousse en direct.
    « a_moi » : MyPuls dit que la conversation est assignee au compte connecte dans CE navigateur. Elle est
    alors celle du chatteur appaire, meme si le numero MyPuls du navigateur n'est pas le sien (un essai du
    proprietaire avec le code d'un chatteur) ; ce numero est retenu pour reconnaitre les suivantes.
      messages   [(creator_id, fan_id, sortant, heure)] : un message que MyPuls vient de pousser a la page.
                 « sortant » : il part du compte du modele (une reponse) ; sinon c'est le fan qui ecrit.
                 Jamais le texte, ni qui l'a ecrit. Un message qui n'est pas de l'instant est ignore.
      typed      l'heure de sa derniere frappe dans MyPuls (0 : pas encore), ou None si l'extension ne le
                 dit pas. Une heure seulement : jamais une touche, jamais un texte.
    Rend dict(changed, moved, live) : assignations changees, si le modele affiche a change, et combien
    d'attentes viennent de commencer ou de recevoir une reponse d'apres ces messages. Avec « typed », le
    dict porte aussi « resumed » : il vient de reprendre apres une pause d'ecriture.
    """
    member = engine.db.execute('SELECT creators FROM members WHERE user_id=? AND present=1', (user_id,)).fetchone()
    if member is None:
        return dict(changed=0, moved=False, live=0)
    allowed = {a['creator_id'] for a in json.loads(member['creators'])}
    rows, budget, read, live_moves = [], _MAX_ROWS, set(), set()
    for snapshot in snapshots:
        creator, lines = _whole(snapshot[0]), snapshot[1]
        if creator not in allowed or not isinstance(lines, (list, tuple)):
            continue
        read.add(creator)
        for line in lines[:budget]:
            rows.append((creator, line[0], line[1], bool(line[2])))
        budget = max(0, _MAX_ROWS - len(rows))
    for event in list(events)[:400]:
        if _whole(event[0]) in allowed:
            rows.append((event[0], event[1], event[2], bool(event[3])))
            live_moves.add((event[0], event[1]))
    changed, moved, resumed = 0, False, None
    with engine.tx():
        if typed is not None:
            at = min(float(typed), now) if type(typed) in (int, float) and now - 86400 <= typed <= now + 120 else 0
            before = engine.db.execute('SELECT typed_at FROM assistant_typing WHERE user_id=?', (user_id,)).fetchone()
            at = max(at, (before['typed_at'] or 0) if before is not None else 0)
            engine.db.execute('INSERT INTO assistant_typing VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET '
                              'typed_at=excluded.typed_at, seen_at=excluded.seen_at', (user_id, at, now))
            pause = engine.db.execute('SELECT started_at FROM assistant_pauses WHERE user_id=? AND ended_at IS NULL',
                                      (user_id,)).fetchone()
            resumed = pause is not None and at > pause['started_at']
        if _whole(model) in allowed:
            limit = now - engine.config.assistant_watching_seconds
            moved = engine.db.execute('SELECT 1 FROM assistant_watching WHERE user_id=? AND creator_id=? AND seen_at>=?',
                                      (user_id, model, limit)).fetchone() is None
            engine.db.execute('INSERT INTO assistant_watching VALUES (?,?,?) ON CONFLICT(user_id, creator_id) '
                              'DO UPDATE SET seen_at=excluded.seen_at', (user_id, model, now))
        members = {row['user_id'] for row in engine.db.execute('SELECT user_id FROM members')}
        learned = {row['web_id']: row['user_id'] for row in engine.db.execute('SELECT * FROM assistant_web_ids')}
        known = {}
        for creator in {row[0] for row in rows}:
            for row in engine.db.execute('SELECT fan_id, assignee, user_id FROM assistant_assignments WHERE creator_id=?',
                                         (creator,)):
                known[(creator, row['fan_id'])] = (row['assignee'], row['user_id'])
        moves = []
        for creator, fan, assignee, mine in rows:
            if _whole(fan) is None or (assignee != 0 and _whole(assignee) is None):
                continue
            before = known.get((creator, fan))                 # (numero assigne, membre) avant cette lecture
            if assignee == 0:
                if known.pop((creator, fan), None) is not None:
                    engine.db.execute('DELETE FROM assistant_assignments WHERE creator_id=? AND fan_id=?', (creator, fan))
                    changed += 1
                    if before[1]:
                        moves.append(('release', creator, fan, before[1], None))
                continue
            if mine:
                # Le numero MyPuls de ce navigateur : appris s'il n'est pas celui du membre, oublie s'il l'est.
                if assignee == user_id:
                    if learned.pop(assignee, None) is not None:
                        engine.db.execute('DELETE FROM assistant_web_ids WHERE web_id=?', (assignee,))
                elif learned.get(assignee) != user_id:
                    learned[assignee] = user_id
                    engine.db.execute('INSERT OR REPLACE INTO assistant_web_ids VALUES (?,?,?)', (assignee, user_id, now))
            owner = user_id if mine else learned.get(assignee, assignee if assignee in members else None)
            if known.get((creator, fan)) != (assignee, owner):
                changed += 1
                # Vue se faire en direct : il vient de l'avoir. Une liste relue ne dit pas de quand date le changement.
                if owner is not None and (creator, fan) in live_moves and (before is None or before[0] != assignee):
                    engine.db.execute('INSERT OR REPLACE INTO assistant_picked VALUES (?,?,?,?)', (owner, creator, fan, now))
                # Le NUMERO assigne a change, et ce n'est plus le meme membre : la conversation a change de main.
                # (Un numero qui se revele etre un autre membre n'est pas un changement de main.)
                if before is not None and before[1] and before[0] != assignee and owner != before[1]:
                    moves.append(('handoff', creator, fan, before[1], owner))
            known[(creator, fan)] = (assignee, owner)
            engine.db.execute('INSERT INTO assistant_assignments VALUES (?,?,?,?,?,?) ON CONFLICT(creator_id, fan_id) '
                              'DO UPDATE SET assignee=excluded.assignee, user_id=excluded.user_id, '
                              'seen_at=excluded.seen_at, seen_by=excluded.seen_by',
                              (creator, fan, assignee, owner, now, user_id))
        for kind, creator, fan, owner, helper in moves[:200]:
            engine.db.execute('INSERT INTO assistant_relays(kind, creator_id, fan_id, owner, helper, at, owner_on_shift) '
                              'VALUES (?,?,?,?,?,?,?)', (kind, creator, fan, owner, helper, now, int(_shift_at(engine, owner, now))))
        engine.db.execute('DELETE FROM assistant_assignments WHERE seen_at<?', (now - 7 * 86400,))
        engine.db.execute('DELETE FROM assistant_picked WHERE at<?', (now - 7 * 86400,))
        engine.db.execute('DELETE FROM assistant_watching WHERE seen_at<?', (now - 86400,))
        for creator in read:
            engine.db.execute('INSERT INTO assistant_lists VALUES (?,?) ON CONFLICT(creator_id) DO UPDATE SET '
                              'read_at=excluded.read_at', (creator, now))
        live = _hear(engine, user_id, now, allowed, messages)
    result = dict(changed=changed, moved=moved, live=live, handoffs=len(moves))
    if typed is not None:
        result['resumed'] = bool(resumed)
    return result


def _hear(engine, user_id, now, allowed, messages):
    """Retient, pour chaque fan, le debut de son attente et la derniere reponse, d'apres les messages vus en direct.

    Tant que le fan attend, ses messages suivants ne deplacent pas le debut de l'attente : c'est le premier
    reste sans reponse qui compte, comme pour l'API. Rend le nombre d'attentes commencees ou closes.
    """
    heard = []
    for message in list(messages)[:400]:
        try:
            creator, fan, outgoing, at = message[0], message[1], bool(message[2]), message[3]
        except (TypeError, IndexError, KeyError):
            continue
        if _whole(creator) not in allowed or _whole(fan) is None or type(at) not in (int, float):
            continue
        if not now - 900 <= at <= now + 120:
            continue                      # pas de l'instant (historique recharge, horloge folle) : l'API le dira
        heard.append((float(at), creator, fan, outgoing))
    flips = 0
    for at, creator, fan, outgoing in sorted(heard):
        row = engine.db.execute('SELECT fan_at, reply_at FROM assistant_live WHERE creator_id=? AND fan_id=?',
                                (creator, fan)).fetchone()
        fan_at, reply_at = (row['fan_at'], row['reply_at']) if row is not None else (None, None)
        waiting = fan_at is not None and (reply_at is None or fan_at > reply_at)
        if outgoing:
            if reply_at is not None and at <= reply_at:
                continue
            engine.db.execute('INSERT INTO assistant_live(creator_id, fan_id, reply_at, reply_seen, seen_by) VALUES (?,?,?,?,?) '
                              'ON CONFLICT(creator_id, fan_id) DO UPDATE SET reply_at=excluded.reply_at, '
                              'reply_seen=excluded.reply_seen, seen_by=excluded.seen_by', (creator, fan, at, now, user_id))
            if (waiting and at >= fan_at) or engine.db.execute(
                    "SELECT 1 FROM episodes WHERE state='open' AND creator_id=? AND fan_id=? AND last_fan_message_at<=?",
                    (creator, fan, at)).fetchone() is not None:
                flips += 1
        elif not waiting and (reply_at is None or at > reply_at):
            engine.db.execute('INSERT INTO assistant_live(creator_id, fan_id, fan_at, fan_seen, seen_by) VALUES (?,?,?,?,?) '
                              'ON CONFLICT(creator_id, fan_id) DO UPDATE SET fan_at=excluded.fan_at, '
                              'fan_seen=excluded.fan_seen, seen_by=excluded.seen_by', (creator, fan, at, now, user_id))
            flips += 1
    if heard:
        engine.db.execute('DELETE FROM assistant_live WHERE MAX(COALESCE(fan_seen, 0), COALESCE(reply_seen, 0))<?',
                          (now - 86400,))
    return flips


def _assigned(engine, now):
    """(modele, fan) -> le membre a qui MyPuls assigne la conversation ; 0 si ce n'est pas un membre reconnu."""
    memo = getattr(engine, '_memo', None)
    if memo is not None and ('assigned', now) in memo:
        return memo[('assigned', now)]
    limit = now - engine.config.assistant_assignment_ttl_seconds
    found = {(row['creator_id'], row['fan_id']): row['user_id'] or 0 for row in engine.db.execute(
        'SELECT creator_id, fan_id, user_id FROM assistant_assignments WHERE seen_at>=?', (limit,))}
    if memo is not None:
        memo[('assigned', now)] = found
    return found


def _holder(engine, episode, assigned):
    """(qui tient la conversation, lu dans MyPuls ?).

    Celui a qui MyPuls l'assigne, quand une extension l'a lu. Sinon le dernier de l'equipe a avoir ecrit au
    fan : c'est ce qui en tenait lieu avant, et ce qui reste vrai pour une conversation que personne ne
    s'est assignee.
    """
    key = (episode['creator_id'], episode['fan_id'])
    if episode['fan_id'] is not None and key in assigned:
        return assigned[key], True
    return engine.holder(episode), False


# --- les relais entre chatteurs ----------------------------------------------------------------
# Demande du proprietaire (18/12) : il n'y a pas de pauses ; un chatteur qui s'eloigne previent son manager et
# des collegues prennent le relais. Ce qu'il faut suivre et savoir lire : qui repond a un fan assigne a un
# autre, et quelle assignation change de main.
RELAY_KEPT = 7 * 86400
RELAY_WORDS = {'absent': 'relais d\'un absent', 'before': 'reste d\'avant son shift', 'late': 'rattrapage hors limite', 'help': 'coup de main',
               'handoff': 'assignation reprise', 'release': 'assignation retirée'}


def _shift_at(engine, user_id, at):
    """Ce membre etait-il en shift a cet instant ?"""
    return engine.db.execute('SELECT 1 FROM assistant_shifts WHERE user_id=? AND started_at<=? AND '
                             '(ended_at IS NULL OR ended_at>=?) LIMIT 1', (user_id, at, at)).fetchone() is not None


def _note_relays(engine, now):
    """Releve les reponses donnees par un collegue a un fan assigne a un autre. Rend combien il en a trouve.

    Chaque reponse n'est regardee qu'une fois, des que son auteur est connu, avec l'assignation lue A CE MOMENT-LA
    dans MyPuls : une assignation posee apres coup ne fait pas un relais. Au plus une passe toutes les quinze
    secondes, quel que soit le nombre de pages ouvertes.
    """
    try:
        last = float(engine.meta('relays_checked_at', 0) or 0)
    except (TypeError, ValueError):
        last = 0.0
    if now - last < 15:
        return 0
    # Toute premiere passe, a l'installation : les reponses deja closes sont marquees vues sans rien en deduire,
    # leur assignation d'alors n'est plus connue.
    first = not last
    assigned = _assigned(engine, now)
    found, inherited = 0, {}
    with engine.tx():
        engine._set_meta('relays_checked_at', repr(float(now)))
        for row in engine.db.execute(
                """SELECT e.id, e.creator_id, e.fan_id, e.anchor_at, e.last_fan_message_at, e.response_at, e.response_author FROM episodes e
                   LEFT JOIN assistant_relays_checked c ON c.episode_id=e.id
                   WHERE e.state='answered' AND e.closed_at>=? AND e.response_author IS NOT NULL
                     AND e.fan_id IS NOT NULL AND c.episode_id IS NULL""", (now - 7200,)).fetchall():
            engine.db.execute('INSERT OR IGNORE INTO assistant_relays_checked VALUES (?,?)', (row['id'], now))
            owner = assigned.get((row['creator_id'], row['fan_id']))
            if first or not owner or owner == row['response_author']:
                continue                  # pas assignee a un membre reconnu, ou c'est l'assigne qui a repondu
            at = row['response_at'] if row['response_at'] is not None else now
            # 0 : l'assigne n'etait pas en shift ; 1 : il l'etait ; 2 : il l'etait, mais ce fan attendait deja avant.
            presence, began = int(_shift_at(engine, owner, at)), row['anchor_at']
            if presence:
                if owner not in inherited:
                    inherited[owner] = _inherited_rows(engine, owner)
                began = _began(inherited[owner], row, at)
                if began is None:
                    presence, began = 2, row['anchor_at']
            found += engine.db.execute(
                'INSERT OR IGNORE INTO assistant_relays(kind, creator_id, fan_id, owner, helper, at, owner_on_shift, '
                "waited, episode_id) VALUES ('reply',?,?,?,?,?,?,?,?)",
                (row['creator_id'], row['fan_id'], owner, row['response_author'], at,
                 presence, max(0.0, at - began), row['id'])).rowcount
        engine.db.execute('DELETE FROM assistant_relays WHERE at<?', (now - RELAY_KEPT,))
        engine.db.execute('DELETE FROM assistant_relays_checked WHERE at<?', (now - 3 * 3600,))
    return found


def relays(engine, now, since, names, user_id=None):
    """Les relais d'une periode, du plus recent au plus ancien, chacun avec son interpretation et sa phrase.

    names : {modele: nom} des modeles de la section. user_id : seulement ceux qui concernent ce chatteur.
    « case » dit comment le lire :
      absent   un collegue a repondu, l'assigne n'etait pas en shift : un relais normal, l'assignation est restee
               au nom de quelqu'un qui n'est pas la ;
      before   un collegue a repondu a un fan qui attendait deja quand l'assigne a commence son shift : pas a son compte ;
      late     un collegue a repondu apres la limite alors que l'assigne etait en shift : il a rattrape un retard ;
      help     un collegue a repondu avant la limite alors que l'assigne etait en shift : un coup de main ;
      handoff  l'assignation est passee d'un membre a un autre ;
      release  l'assignation a ete retiree.
    """
    config = engine.config
    labels, fans = {}, {}

    def label(member):
        if not member:
            return 'un compte non reconnu'
        if member not in labels:
            labels[member] = report.member_label(engine, member)
        return labels[member]

    def fan(row):
        if not config.reminder_shows_fan_name:
            return 'un fan'
        if row['named']:
            return row['named']
        key = (row['creator_id'], row['fan_id'])
        if key not in fans:
            found = engine.db.execute('SELECT fan_name FROM episodes WHERE creator_id=? AND fan_id=? AND fan_name IS NOT NULL '
                                      'ORDER BY anchor_at DESC LIMIT 1', key).fetchone()
            fans[key] = found['fan_name'] if found else 'un fan'
        return fans[key]

    rows = []
    for row in engine.db.execute(
            """SELECT r.*, e.fan_name AS named FROM assistant_relays r LEFT JOIN episodes e ON e.id=r.episode_id
               WHERE r.at>=? AND r.at<=? ORDER BY r.at DESC, r.id DESC LIMIT 400""", (since, now)):
        if row['creator_id'] not in names or (user_id is not None and user_id not in (row['owner'], row['helper'])):
            continue
        before = row['owner_on_shift'] == 2 and row['kind'] == 'reply'
        on_shift, waited = bool(row['owner_on_shift']) and not before, row['waited']
        who, model, owner, helper = fan(row), names[row['creator_id']], label(row['owner']), label(row['helper'])
        if row['kind'] == 'reply':
            case = 'before' if before else 'absent' if not on_shift else 'late' if (waited or 0) >= config.threshold_seconds else 'help'
            said = {'absent': '%s a répondu à %s (%s), assigné à %s qui n\'était pas en shift — après %s d\'attente.',
                    'before': '%s a répondu à %s (%s), qui attendait %s depuis avant son shift — après %s d\'attente.',
                    'late': '%s a répondu à %s (%s) à la place de %s, pourtant en shift — après %s d\'attente, hors limite.',
                    'help': '%s a répondu à %s (%s) à la place de %s, en shift — après %s d\'attente.'}[case] % (
                        helper, who, model, owner, _span(waited or 0))
        elif row['kind'] == 'handoff':
            case = 'handoff'
            said = '%s (%s) est passé de %s à %s.%s' % (who, model, owner, helper,
                                                        '' if on_shift else ' %s n\'était pas en shift.' % owner)
        else:
            case = 'release'
            said = 'L\'assignation de %s (%s) à %s a été retirée.' % (who, model, owner)
        rows.append(dict(id=row['id'], at=row['at'], kind=row['kind'], case=case, word=RELAY_WORDS[case],
                         owner_id=row['owner'], owner=owner, helper_id=row['helper'], helper=helper if row['helper'] else None,
                         model=model, fan=who, waited=waited, on_shift=on_shift, text=said))
    return rows


def _relay_counts(rows, user_id, floor=0):
    """Ce que les relais disent d'un chatteur : ce qu'il a donne, ce qu'il a recu, ce qui a change de main.

    floor : rien d'avant l'effacement de son rapport par le manager.
    """
    rows = [r for r in rows if r['at'] >= floor]
    given = [r for r in rows if r['kind'] == 'reply' and r['helper_id'] == user_id]
    received = [r for r in rows if r['kind'] == 'reply' and r['owner_id'] == user_id]
    return dict(given=len(given), received=len(received),
                received_on_shift=sum(1 for r in received if r['on_shift']),
                received_late=sum(1 for r in received if r['case'] == 'late'),
                received_absent=sum(1 for r in received if r['case'] == 'absent'),
                received_before=sum(1 for r in received if r['case'] == 'before'),
                taken=sum(1 for r in rows if r['kind'] == 'handoff' and r['helper_id'] == user_id),
                lost=sum(1 for r in rows if r['kind'] == 'handoff' and r['owner_id'] == user_id),
                released=sum(1 for r in rows if r['kind'] == 'release' and r['owner_id'] == user_id))


def _on_shift(engine):
    return {row['user_id'] for row in engine.db.execute('SELECT user_id FROM assistant_shifts WHERE ended_at IS NULL')}


def _watching(engine, user_id, now):
    """Les modeles que ce chatteur a sous les yeux dans MyPuls, d'apres son extension."""
    limit = now - engine.config.assistant_watching_seconds
    return {row['creator_id'] for row in engine.db.execute(
        'SELECT creator_id FROM assistant_watching WHERE user_id=? AND seen_at>=?', (user_id, limit))}


def sensor_counts(engine, now):
    """Des chiffres, pour verifier de loin que la lecture de MyPuls marche. Aucun nom."""
    limit = now - engine.config.assistant_assignment_ttl_seconds
    row = engine.db.execute(
        """SELECT COUNT(*) AS total, SUM(a.user_id IS NOT NULL) AS known, MAX(a.seen_at) AS latest,
                  SUM(EXISTS(SELECT 1 FROM episodes e WHERE e.state='open' AND e.creator_id=a.creator_id
                             AND e.fan_id=a.fan_id)) AS waiting
           FROM assistant_assignments a WHERE a.seen_at>=?""", (limit,)).fetchone()
    watching = engine.db.execute('SELECT COUNT(DISTINCT user_id) FROM assistant_watching WHERE seen_at>=?',
                                 (now - engine.config.assistant_watching_seconds,)).fetchone()[0]
    heard = engine.db.execute('SELECT COUNT(*) FROM assistant_live WHERE fan_seen>=? OR reply_seen>=?',
                              (now - 3600, now - 3600)).fetchone()[0]
    return dict(assignments=row['total'], recognized=row['known'] or 0, on_open_waits=row['waiting'] or 0,
                age=None if row['latest'] is None else int(now - row['latest']), watching=watching, heard=heard,
                browsers_under_another_account=engine.db.execute('SELECT COUNT(*) FROM assistant_web_ids').fetchone()[0])


def _waits(engine, user_id, creators, now, free_on=None, watching=None, since=None, inherited=None):
    """Les conversations en attente qui regardent ce chatteur, rangees en deux familles qui ne se melangent pas.

    « mine »  il TIENT la conversation : MyPuls la lui assigne (lu par l'extension) ; a defaut d'assignation
              connue, il est le dernier de l'equipe a avoir ecrit a ce fan.
    « free »  sub non pris : personne ne tient ce fan, ou celui qui le tenait ne travaille plus sur le modele.
              Montre a tous ceux qui travaillent sur le modele.
    Une conversation tenue par un AUTRE chatteur au travail n'est pas montree : elle est a lui. Assignee
    dans MyPuls a quelqu'un d'autre — en shift ou non, reconnu ou non — elle n'est JAMAIS proposee a un
    chatteur (decision du proprietaire, 18/12) ; seul le manager la voit si son assigne n'est pas la.

    « old »   l'attente a plus de 24 heures (assistant_old_wait_seconds) : elle est rangee a part et ne
              declenche plus d'alerte. Un chatteur qui prend son shift n'herite pas des restes de la veille
              en rouge ; elle reste consultable dans sa propre section.

    free_on : les modeles dont on lui montre les subs non pris ; None = tous ceux auxquels il est rattache
    (decision du proprietaire, 18/12 : une seule liste pour tous ses modeles, qu'il en affiche un ou non).
    Ses conversations, elles, sont toujours montrees sur TOUS ses modeles.

    since : le debut de son shift. Ce qu'il avait ecarte AVANT ne compte plus : chaque shift repart de zero.
    inherited : ce qu'il tenait et qui attendait deja a ce moment-la (_inherit). Pas montre, sauf reprise : la
    conversation est alors nouvelle, et son attente court depuis la reprise.

    L'API de MyPuls a une a deux minutes de retard. Quand l'extension a vu passer les messages dans la page :
      - une reponse partie apres le dernier message du fan cache l'attente tout de suite (au plus
        assistant_live_reply_seconds : si l'API la montre toujours apres cela, c'est l'API qui a raison) ;
      - un fan qui vient d'ecrire et que l'API ne connait pas encore est montre tout de suite (« direct »),
        au plus assistant_live_wait_seconds : au-dela, c'est a l'API de le confirmer.
    """
    config, names = engine.config, {c['creator_id']: c['pseudo'] or 'Modèle %d' % c['creator_id'] for c in creators}
    set_aside = {row['episode_id']: row['mark'] for row in engine.db.execute(
        'SELECT episode_id, mark FROM assistant_dismissed WHERE user_id=? AND at>=?',
        (user_id, float('-inf') if since is None else since))}
    live = {(row['creator_id'], row['fan_id']): row for row in engine.db.execute(
        'SELECT * FROM assistant_live WHERE fan_seen>=? OR reply_seen>=?',
        (now - config.assistant_live_wait_seconds, now - config.assistant_live_reply_seconds))}
    free_on = set(names) if free_on is None else set(free_on)
    claims = {row['episode_id']: row for row in engine.db.execute('SELECT * FROM assistant_claims')}
    assigned = _assigned(engine, now)
    # Sait-on a qui MyPuls assigne les fans de ce modele ? Oui si sa liste vient d'etre lue, ou si une extension
    # l'affiche en ce moment (elle recoit alors chaque changement). Sinon un fan peut avoir ete assigne sans qu'on
    # le sache : il est propose quand meme, mais marque « unchecked » (a verifier dans MyPuls avant de le prendre).
    shown = {row['creator_id'] for row in engine.db.execute(
        'SELECT DISTINCT creator_id FROM assistant_watching WHERE seen_at>=?', (now - config.assistant_watching_seconds,))}
    listed = {row['creator_id']: row['read_at'] for row in engine.db.execute('SELECT * FROM assistant_lists')}
    checked = {c for c in names if listed.get(c, 0) >= now - config.assistant_list_fresh_seconds
               or (c in shown and listed.get(c, 0) >= now - config.assistant_assignment_ttl_seconds)}
    inherited, left = inherited or {}, _left_before(engine)
    waits = []
    for creator_id in names:
        at_work = _at_work(engine, creator_id, now)
        for episode in engine.db.execute(
                "SELECT * FROM episodes WHERE state='open' AND creator_id=? AND absent_polls=0 ORDER BY anchor_at",
                (creator_id,)).fetchall():
            if episode['last_fan_message_at'] <= set_aside.get(episode['id'], float('-inf')):
                continue                  # il l'a ecartee, et le fan n'a pas recrit depuis
            heard = live.get((creator_id, episode['fan_id']))
            if heard is not None and heard['reply_at'] is not None \
                    and heard['reply_seen'] >= now - config.assistant_live_reply_seconds \
                    and heard['reply_at'] >= episode['last_fan_message_at'] \
                    and (heard['fan_at'] is None or heard['reply_at'] >= heard['fan_at']):
                continue                  # on vient de lui repondre : vu dans la page, l'API le dira au prochain releve
            holder, pinned = _holder(engine, episode, assigned)
            # Assignee dans MyPuls a quelqu'un d'autre : elle est a lui, qu'il soit la ou non.
            elsewhere = pinned and holder != user_id
            claim, taken = claims.get(episode['id']), None
            if pinned and holder == user_id:
                pass                      # MyPuls la lui assigne : c'est la sienne, quoi qu'on ait declare ici
            elif claim is not None:
                if claim['user_id'] != user_id:
                    continue              # un collegue l'a prise : elle n'est plus a prendre
                if not elsewhere:
                    holder, taken = user_id, claim['at']
            mine = holder == user_id
            if not mine:
                if creator_id not in free_on or elsewhere:
                    continue              # sub d'un modele ou il n'est pas, ou conversation d'un collegue
                if holder in left.get(episode['id'], ()):
                    pass                  # elle ne lui est plus montree : comme s'il etait parti, elle reste a prendre
                else:
                    target, _basis = engine.route(episode, now)
                    if (target is not None and target != user_id) or holder in at_work:
                        continue
            occurrence = engine.db.execute('SELECT * FROM occurrences WHERE episode_id=? AND rule=?',
                                           (episode['id'], RULE)).fetchone()
            began = episode['anchor_at']
            if mine and taken is None and episode['id'] in inherited:
                if inherited[episode['id']] is None:
                    continue              # elle attendait deja quand il a commence : pas a son compte
                began = inherited[episode['id']]
            again = began != episode['anchor_at']
            waited = now - began
            old = waited >= config.assistant_old_wait_seconds
            alert = None
            if taken is not None:
                # Il l'a prise : la limite court pour lui depuis ce moment. Le fan, lui, attend depuis plus
                # longtemps, et le chrono de la ligne le montre.
                if not old and now - taken >= config.threshold_seconds:
                    alert = 'wait'
            elif again:
                # Le fan a recrit depuis son arrivee : la limite court depuis ce message, pas depuis l'ancienne attente.
                if not old and waited >= config.threshold_seconds:
                    alert = 'wait'
            elif pinned and mine:
                # Assignee a lui dans MyPuls : la limite est la sienne, quel que soit le routage du moteur.
                if not old and waited >= config.threshold_seconds and not (
                        occurrence is not None and occurrence['correction'] == 'response_before_due'):
                    alert = 'wait'
            elif not old and occurrence is not None and report.exceeded(occurrence):
                if mine and occurrence['target_user'] in (user_id, None):
                    alert = 'wait'
                elif not mine and (occurrence['target_user'] == user_id or (
                        occurrence['target_user'] is None
                        and user_id in json.loads(occurrence['candidates'] or '[]'))):
                    alert = 'free'
            waits.append(dict(
                id=episode['id'], creator_id=creator_id, model=names[creator_id],
                fan=(episode['fan_name'] or 'un fan') if config.reminder_shows_fan_name else 'un fan',
                anchor_at=began, waited=waited, ref='%s@%d' % (episode['id'], began) if again else episode['id'], again=again,
                group='old' if old else 'mine' if mine else 'free', mine=mine, old=old, alone=at_work <= {user_id},
                over=waited >= config.threshold_seconds, alert=alert, seen=_seen(episode), taken_at=taken,
                # assigned : MyPuls la lui assigne. here : elle est sur le modele qu'il a sous les yeux
                # (None tant que son extension ne dit pas quel modele il regarde).
                assigned=pinned and mine, fan_id=episode['fan_id'],
                unchecked=not mine and creator_id not in checked,
                here=(creator_id in watching) if watching else None))
        # Les fans qui viennent d'ecrire (vu dans la page) et que l'API ne montre pas encore.
        known = {row['fan_id'] for row in engine.db.execute(
            "SELECT fan_id FROM episodes WHERE state='open' AND creator_id=?", (creator_id,))}
        for (creator, fan_id), heard in live.items():
            if creator != creator_id or fan_id in known or heard['fan_at'] is None \
                    or heard['fan_seen'] < now - config.assistant_live_wait_seconds \
                    or (heard['reply_at'] is not None and heard['reply_at'] >= heard['fan_at']):
                continue
            prior = engine.db.execute('SELECT * FROM episodes WHERE creator_id=? AND fan_id=? ORDER BY anchor_at DESC LIMIT 1',
                                      (creator_id, fan_id)).fetchone()
            if prior is not None and prior['response_at'] is not None and prior['response_at'] >= heard['fan_at']:
                continue                  # l'API sait deja qu'on lui a repondu depuis
            if (creator_id, fan_id) in assigned:
                holder, pinned = assigned[(creator_id, fan_id)], True
            else:
                holder, pinned = engine.holder(prior if prior is not None else dict(
                    last_responder=None, creator_id=creator_id, fan_id=fan_id)), False
            mine = holder == user_id
            if (pinned and not mine) or (not mine and (creator_id not in free_on or holder in at_work)):
                continue                  # assignee a un autre, ou tenue par un collegue au travail
            name = prior['fan_name'] if prior is not None and config.reminder_shows_fan_name else None
            waits.append(dict(
                id='direct:%d:%d' % (creator_id, fan_id), creator_id=creator_id, model=names[creator_id],
                fan=name or 'Nouveau fan', unnamed=not name, anchor_at=heard['fan_at'],
                waited=max(0.0, now - heard['fan_at']), group='mine' if mine else 'free', mine=mine, old=False,
                alone=at_work <= {user_id}, over=False, alert=None, seen=None, taken_at=None,
                assigned=pinned and mine, fan_id=fan_id, here=(creator_id in watching) if watching else None,
                unchecked=not mine and creator_id not in checked,
                direct=True))
    return waits


def _raise(engine, user_id, kind, ref, now, creator_id, facts):
    """Inscrit une alerte une seule fois. Rend True si elle est nouvelle."""
    return bool(engine.db.execute(
        'INSERT OR IGNORE INTO assistant_alerts(user_id, kind, ref, creator_id, at, facts) VALUES (?,?,?,?,?,?)',
        (user_id, kind, ref, creator_id, now, json.dumps(facts, ensure_ascii=False))).rowcount)


def chatter_view(engine, user_id, now):
    """Tout ce que l'extension montre a un chatteur. Tient aussi le shift en vie et inscrit ses alertes."""
    config = engine.config
    member = engine.db.execute('SELECT * FROM members WHERE user_id=?', (user_id,)).fetchone()
    if member is None or not member['present']:
        return dict(known=False, now=now)
    expire_shifts(engine, now)
    _note_relays(engine, now)
    creators = _attached(engine, member)
    sent = _sent(engine, user_id)
    last_sent = max(sent.values()) if sent else None
    working = [c for c in creators if sent.get(c['creator_id'], 0) >= now - config.working_window_seconds]
    shift = _open_shift(engine, user_id)
    planned = _roster_row(engine, user_id)
    view = dict(known=True, now=now, label=report.member_label(engine, user_id), threshold=config.threshold_seconds,
                old_after=config.assistant_old_wait_seconds, collect=collection(engine, now),
                shift=None, working_without_shift=bool(working) and shift is None,
                planned=slot_text(planned) if planned is not None else '',
                expected_now=shift is None and _expected(engine, planned, now),
                rest_today=planned is not None and rest_of(engine, user_id, planned, now)['resting'],
                models=[c['pseudo'] or 'Modèle %d' % c['creator_id'] for c in creators], waits=[], alerts=[],
                last_sent_at=last_sent, stats=None, shift_stats=None, relays=[])
    if shift is None:
        return view
    # Une seule liste pour TOUS les modeles auxquels il est rattache, qu'il en affiche un ou non dans MyPuls :
    # ses conversations comme les subs que personne n'a pris. « watching » sert a dire ou il est, pas a filtrer.
    recent = [c for c in creators if sent.get(c['creator_id'], 0) >= now - 3600]
    watching = _watching(engine, user_id, now) & {c['creator_id'] for c in creators}
    with engine.tx():
        inherited = _inherit(engine, user_id, creators, shift, now)
    waits = _waits(engine, user_id, creators, now, None, watching, since=shift['started_at'], inherited=inherited)
    view['watching'] = [c['pseudo'] or 'Modèle %d' % c['creator_id'] for c in creators if c['creator_id'] in watching]
    # Combien de conversations MyPuls lui assigne, qu'elles attendent une reponse ou non : il s'en assigne une,
    # ce chiffre bouge aussitot, meme si le fan n'a rien ecrit depuis.
    mine_in_mypuls = [key for key, owner in _assigned(engine, now).items() if owner == user_id]
    view['assigned_total'] = sum(1 for creator_id, _fan in mine_in_mypuls if creator_id in {c['creator_id'] for c in creators})
    view['assignments_read'] = engine.db.execute(
        'SELECT MAX(seen_at) FROM assistant_assignments WHERE seen_by=?', (user_id,)).fetchone()[0]
    window = config.assistant_trend_window_seconds
    # Les trente dernieres minutes, sans remonter avant son shift : il repart de zero en se connectant.
    recently = max(now - window, shift['started_at'])
    with engine.tx():
        for wait in waits:                # avant les comptes : une reprise hors limite en fait partie
            if wait['alert'] == 'wait' and wait.get('again'):
                engine.db.execute('UPDATE assistant_inherited SET late_at=? WHERE user_id=? AND episode_id=? AND shift_at=? '
                                  'AND late_at IS NULL', (wait['anchor_at'] + config.threshold_seconds, user_id, wait['id'],
                                                          shift['started_at']))
    stats = _stats(engine, user_id, recently, now)
    with engine.tx():
        if now - shift['last_seen_at'] >= 30:
            engine.db.execute('UPDATE assistant_shifts SET last_seen_at=? WHERE id=?', (now, shift['id']))
        # 1. SES conversations qui ont depasse la limite : une alerte chacune. C'est ce qui compte d'abord.
        current = set()
        for wait in waits:
            if wait['alert'] == 'wait':
                current.add(wait['ref'])
                _raise(engine, user_id, 'wait', wait['ref'], now, wait['creator_id'],
                       dict(model=wait['model'], fan=wait['fan'], alone=wait['alone'], anchor_at=wait['anchor_at']))
        for row in engine.db.execute("SELECT id, ref FROM assistant_alerts WHERE user_id=? "
                                     "AND kind='wait' AND cleared_at IS NULL", (user_id,)).fetchall():
            if row['ref'] not in current:
                engine.db.execute('UPDATE assistant_alerts SET cleared_at=? WHERE id=?', (now, row['id']))
        # 1 bis. Les subs non pris hors limite : UNE seule alerte, qui porte leur nombre. Une alerte par fan
        # noyait les siennes (21 en un jour pour un seul chatteur) ; il deplie la liste s'il veut en prendre.
        free_over = [w for w in waits if w['alert'] == 'free']
        group = None
        for row in engine.db.execute("SELECT id, facts FROM assistant_alerts WHERE user_id=? AND kind='free' "
                                     "AND cleared_at IS NULL ORDER BY at DESC", (user_id,)).fetchall():
            if free_over and group is None and 'count' in json.loads(row['facts']):
                group = row['id']
            else:                         # plus aucun sub hors limite, ou alerte d'avant le regroupement
                engine.db.execute('UPDATE assistant_alerts SET cleared_at=? WHERE id=?', (now, row['id']))
        if free_over:
            facts = json.dumps(dict(count=len(free_over), models=sorted({w['model'] for w in free_over})[:4],
                                    alone=sum(1 for w in free_over if w['alone'])), ensure_ascii=False)
            if group is not None:
                engine.db.execute('UPDATE assistant_alerts SET facts=? WHERE id=?', (facts, group))
            else:
                latest = engine.db.execute("SELECT MAX(at) AS at FROM assistant_alerts WHERE user_id=? AND kind='free'",
                                           (user_id,)).fetchone()['at']
                if latest is None or now - latest >= config.assistant_free_alert_gap_seconds:
                    engine.db.execute('INSERT INTO assistant_alerts(user_id, kind, ref, creator_id, at, facts) '
                                      'VALUES (?,?,?,?,?,?)', (user_id, 'free', 'subs:%d' % int(now), None, now, facts))
        # 2. La tendance : une seule alerte par fenetre.
        latest = engine.db.execute("SELECT MAX(at) AS at FROM assistant_alerts WHERE user_id=? AND kind='trend'",
                                   (user_id,)).fetchone()['at']
        if _trend_bad(engine, stats) and (latest is None or now - latest >= window):
            _raise(engine, user_id, 'trend', str(int(now)), now, None,
                   dict(exceeded=stats['exceeded'], median=stats['median'], answers=stats['answers']))
        engine.db.execute("UPDATE assistant_alerts SET cleared_at=? WHERE user_id=? AND kind='trend' "
                          "AND cleared_at IS NULL AND at<?", (now, user_id, now - window))
        # 3. L'inactivite : seulement si l'on SAIT qui envoie quoi (lecture des envois recente).
        since = max(last_sent or 0, shift['started_at'])
        # Ses conversations, et les subs non pris qu'il est seul a pouvoir prendre.
        pending = [w for w in waits if not w['old'] and (w['mine'] or w['alone'] or len(working) <= 1)]
        fresh = all((engine.activity_since(c['creator_id']) or 0) >= now - 2 * config.activity_refresh_seconds
                    - config.poll_interval_seconds for c in (recent or creators))
        idle_ref = 'I%d' % int(since)
        if config.activity_tracking and fresh and creators and pending and now - since >= config.assistant_idle_seconds:
            _raise(engine, user_id, 'idle', idle_ref, now, None, dict(idle=now - since, pending=len(pending)))
        else:
            idle_ref = None
        for row in engine.db.execute("SELECT id, ref FROM assistant_alerts WHERE user_id=? AND kind='idle' "
                                     "AND cleared_at IS NULL", (user_id,)).fetchall():
            if row['ref'] != idle_ref:
                engine.db.execute('UPDATE assistant_alerts SET cleared_at=? WHERE id=?', (now, row['id']))
        # 4. « Tu n'ecris plus » : ni frappe ni envoi depuis deux minutes. Une pause datee, pour le rapport.
        quiet_since = _quiet(engine, user_id, shift, last_sent, now)
    by_wait = {wait.get('ref', wait['id']): wait for wait in waits}
    for row in engine.db.execute('''SELECT * FROM assistant_alerts WHERE user_id=? AND at>=?
            AND (cleared_at IS NULL OR cleared_at>=?) ORDER BY cleared_at IS NOT NULL, at DESC LIMIT 30''',
            (user_id, shift['started_at'], now - 900)):
        if _hidden(engine, row['kind']):
            continue
        facts = json.loads(row['facts'])
        if row['kind'] == 'wait' and row['cleared_at'] is None and row['ref'] in by_wait:
            facts['waited'] = by_wait[row['ref']]['waited']
        if row['kind'] == 'idle' and row['cleared_at'] is None:
            facts.update(idle=now - since, pending=len(pending))
        if row['kind'] == 'quiet' and row['cleared_at'] is None and quiet_since is not None:
            facts['quiet'] = now - quiet_since
        kind = _kind(row['kind'], facts)
        view['alerts'].append(dict(id=row['id'], kind=kind, level=KINDS[kind], at=row['at'],
                                   ref=row['ref'].split('@')[0] if kind == 'wait' else None,
                                   active=row['cleared_at'] is None, text=text(engine, kind, facts, now)))
    stats['verdict'] = _verdict(engine, stats)
    shift_stats = _stats(engine, user_id, shift['started_at'], now)
    shift_stats['verdict'] = _verdict(engine, shift_stats)
    shift_stats['alerts'] = _alert_counts(engine, user_id, shift['started_at'], now)
    view.update(shift=dict(started_at=shift['started_at']), waits=waits, stats=stats, shift_stats=shift_stats,
                dismissed=_set_aside(engine, user_id, shift['started_at']), relays=_relays_for(engine, user_id, creators, shift, now))
    return view


def _relays_for(engine, user_id, creators, shift, now):
    """Ce qu'un collegue a fait sur LES conversations de ce chatteur depuis le debut de son shift (deux heures au plus).

    Demande du proprietaire (18/12) : le chatteur doit l'apprendre lui aussi, avec un son a part. Un collegue a
    repondu a un fan qui lui est assigne, ou a repris son assignation. Dit a la deuxieme personne. Une assignation
    simplement retiree n'est pas annoncee : c'est le plus souvent son propre geste.
    """
    names = {c['creator_id']: c['pseudo'] or 'Modèle %d' % c['creator_id'] for c in creators}
    found = []
    for relay in relays(engine, now, max(shift['started_at'], now - 7200), names, user_id):
        if relay['owner_id'] != user_id or relay['kind'] == 'release' or relay['case'] == 'before' or relay['helper_id'] in (None, 0, user_id):
            continue
        if relay['kind'] == 'reply':
            said = '%s a répondu à %s (%s) à ta place, après %s d\'attente.' % (
                relay['helper'], relay['fan'], relay['model'], _span(relay['waited'] or 0))
        else:
            said = '%s a repris %s (%s), qui t\'était assigné.' % (relay['helper'], relay['fan'], relay['model'])
        found.append(dict(id=relay['id'], at=relay['at'], kind=relay['kind'], case=relay['case'], text=said))
    return found[:10]


# --- ecarter : « je n'ai pas a repondre a celle-ci » -------------------------------------------
def _set_aside(engine, user_id, since):
    """Combien de conversations encore en attente ce chatteur a ecartees PENDANT CE SHIFT (et qui n'ont pas bouge)."""
    return engine.db.execute(
        '''SELECT COUNT(*) FROM assistant_dismissed d JOIN episodes e ON e.id=d.episode_id
           WHERE d.user_id=? AND d.at>=? AND e.state='open' AND e.last_fan_message_at<=d.mark''',
        (user_id, since)).fetchone()[0]


def dismiss(engine, user_id, now, episode_id):
    """Le chatteur retire une conversation de sa liste. Elle revient si le fan recrit, et a son prochain shift.

    La ligne reste en base apres le shift : c'est elle qui dit, dans les rapports, qu'une conversation ecartee
    a temps n'etait pas un retard. Elle cesse seulement de cacher la conversation au shift suivant.

    Rien n'est ferme ni cache au manager : il voit combien chaque chatteur en ecarte. Ecartee AVANT la
    limite, elle ne compte pas comme un retard ; apres, le retard reste.
    """
    member = engine.db.execute('SELECT creators FROM members WHERE user_id=? AND present=1', (user_id,)).fetchone()
    episode = engine.db.execute("SELECT * FROM episodes WHERE id=? AND state='open'", (str(episode_id),)).fetchone()
    if member is None or episode is None or episode['creator_id'] not in {
            a['creator_id'] for a in json.loads(member['creators'])}:
        return False
    with engine.tx():
        engine.db.execute('INSERT INTO assistant_dismissed VALUES (?,?,?,?) ON CONFLICT(user_id, episode_id) DO UPDATE '
                          'SET at=excluded.at, mark=excluded.mark',
                          (user_id, episode['id'], now, episode['last_fan_message_at']))
        engine.db.execute("UPDATE assistant_alerts SET cleared_at=? WHERE user_id=? AND (ref=? OR ref LIKE ?) AND kind IN ('wait','free') "
                          "AND cleared_at IS NULL", (now, user_id, episode['id'], episode['id'] + '@%'))
        engine.db.execute('DELETE FROM assistant_dismissed WHERE at<?', (now - 7 * 86400,))
        # S'il l'avait prise, il la rend : elle redevient un sub non pris pour les autres.
        engine.db.execute('DELETE FROM assistant_claims WHERE episode_id=? AND user_id=?', (episode['id'], user_id))
    return True


def take(engine, user_id, now, episode_id):
    """« Je la prends » : le chatteur s'attribue un sub non pris. Rend True si la conversation est a lui.

    MyPuls ne donne pas l'assignation et rien n'est ecrit chez lui : c'est une marque de Watchdog. Elle range
    la conversation dans « Tes conversations » du preneur et la retire des subs non pris des autres et du
    manager. Elle tombe quand il l'ecarte, quand son shift se termine ou quand la conversation se ferme.
    Refusee sans shift ouvert, si un collegue l'a deja prise, ou si un collegue au travail la tient.
    """
    member = engine.db.execute('SELECT creators FROM members WHERE user_id=? AND present=1', (user_id,)).fetchone()
    episode = engine.db.execute("SELECT * FROM episodes WHERE id=? AND state='open'", (str(episode_id),)).fetchone()
    if member is None or episode is None or _open_shift(engine, user_id) is None or episode['creator_id'] not in {
            a['creator_id'] for a in json.loads(member['creators'])}:
        return False
    holder, pinned = _holder(engine, episode, _assigned(engine, now))
    if pinned and holder != user_id:
        return False                      # MyPuls l'assigne a quelqu'un d'autre : elle n'est pas a prendre
    with engine.tx():
        engine.db.execute("DELETE FROM assistant_claims WHERE episode_id NOT IN (SELECT id FROM episodes WHERE state='open')")
        claim = engine.db.execute('SELECT user_id FROM assistant_claims WHERE episode_id=?', (episode['id'],)).fetchone()
        if claim is not None:
            return claim['user_id'] == user_id
        if holder == user_id:
            return True                   # il la tient deja : rien a marquer
        if holder is not None and holder in _at_work(engine, episode['creator_id'], now):
            return False                  # un collegue au travail la tient : elle n'est pas a prendre
        engine.db.execute('INSERT INTO assistant_claims(episode_id, user_id, at) VALUES (?,?,?)',
                          (episode['id'], user_id, now))
        engine.db.execute('DELETE FROM assistant_dismissed WHERE user_id=? AND episode_id=?', (user_id, episode['id']))
    return True


def restore(engine, user_id):
    """Remet dans sa liste tout ce qu'il a ecarte pendant ce shift et qui attend encore."""
    shift = _open_shift(engine, user_id)
    with engine.tx():
        return engine.db.execute(
            "DELETE FROM assistant_dismissed WHERE user_id=? AND at>=? "
            "AND episode_id IN (SELECT id FROM episodes WHERE state='open')",
            (user_id, shift['started_at'] if shift is not None else float('inf'))).rowcount


def _kind(kind, facts):
    """Les alertes d'avant la separation portaient les subs non pris sous « wait », marques « shared »."""
    return 'free' if kind == 'wait' and facts.get('shared') else kind


def _alert_counts(engine, user_id, start, end):
    counts = {kind: 0 for kind in KINDS}
    for row in engine.db.execute('SELECT kind, facts FROM assistant_alerts WHERE user_id=? AND at>=? AND at<=?',
                                 (user_id, start, end)):
        if not _hidden(engine, row['kind']):
            counts[_kind(row['kind'], json.loads(row['facts']))] += 1
    return counts


def text(engine, kind, facts, now):
    """La phrase montree au chatteur (et au manager, dans le fil des alertes)."""
    limit = _minutes(engine.config.threshold_seconds)
    kind = _kind(kind, facts)
    if kind == 'free' and 'count' in facts:
        count, models = facts['count'], ', '.join(facts.get('models') or [])
        return '%d sub%s non pris sur tes modèles%s.%s Déplie « Subs non pris » si tu veux en prendre.' % (
            count, 's' if count > 1 else '', ' (%s)' % models if models else '',
            '' if not facts.get('alone') else ' Tu es seul à pouvoir %s prendre.' % ('le' if count == 1 else 'les')
            if facts['alone'] == count else ' Tu es seul à pouvoir en prendre %d.' % facts['alone'])
    if kind in ('wait', 'free'):
        waited = _minutes(facts['waited']) if 'waited' in facts else None
        since = ' depuis %d min' % waited if waited is not None else ''
        if kind == 'free':
            return '%s (%s) attend%s et personne ne l\'a pris. %s' % (
                facts['fan'], facts['model'], since,
                'Tu es seul sur ce modèle : prends-le.' if facts.get('alone') else 'Qui s\'en occupe ?')
        return 'Tu n\'as pas répondu à %s (%s)%s. La limite est de %d min.' % (
            facts['fan'], facts['model'], since, limit)
    if kind == 'trend':
        detail = '%d dépassement(s) de la limite de %d min' % (facts['exceeded'], limit)
        if facts.get('median') is not None:
            detail += ', médiane de réponse %d min' % _minutes(facts['median'])
        return 'Ton temps de réponse des %d dernières minutes n\'est pas bon : %s.' % (
            _minutes(engine.config.assistant_trend_window_seconds), detail)
    if kind == 'quiet' and facts.get('done'):
        return 'Tu n\'as rien écrit pendant %d min.' % max(1, _minutes(facts.get('quiet') or 0))
    if kind == 'quiet':
        return 'Tu n\'écris plus depuis %d min.' % max(1, _minutes(facts.get('quiet') or 0))
    return ('Tu n\'as plus envoyé de message depuis %d min alors que %d conversation(s) attendent sur tes modèles.'
            % (_minutes(facts['idle']), facts['pending']))


# --- ce que voit le manager --------------------------------------------------------------------
def roster(engine, platforms=None):
    """Les membres d'une section, pour leur remettre un code. Dit qui a deja l'extension."""
    paired = {row['user_id'] for row in engine.db.execute(
        "SELECT user_id FROM assistant_access WHERE kind='token' AND role='chatter' AND revoked_at IS NULL")}
    people = []
    for member in engine.db.execute('SELECT * FROM members WHERE present=1 AND is_owner=0').fetchall():
        creators = _attached(engine, member, platforms)
        if creators:
            people.append(dict(user_id=member['user_id'], label=report.member_label(engine, member['user_id']),
                               models=[c['pseudo'] or 'Modèle %d' % c['creator_id'] for c in creators],
                               paired=member['user_id'] in paired))
    return sorted(people, key=lambda p: p['label'].lower())


# --- les equipes : le manager range les chatteurs qui travaillent avec lui ---------------------------
TEAM_NAME_MAX, TEAMS_MAX = 40, 30


def _team_scope(platforms):
    """La section d'un manager, telle qu'elle est ecrite sur ses equipes (None : toute l'agence)."""
    return json.dumps(sorted(platforms)) if platforms is not None else None


def _team(engine, team_id, platforms):
    """La ligne d'une equipe que ce manager peut voir, ou None. Toute l'agence voit tout ; une section voit les siennes."""
    row = engine.db.execute('SELECT * FROM assistant_teams WHERE id=?', (team_id,)).fetchone() if type(team_id) is int else None
    if row is None or (platforms is not None and row['platforms'] != _team_scope(platforms)):
        return None
    return row


def teams(engine, platforms=None):
    """Les equipes visibles par ce manager, avec leurs membres (ceux qui sont encore dans sa section)."""
    people = {person['user_id']: person['label'] for person in roster(engine, platforms)}
    scope = _team_scope(platforms)
    result = []
    for row in engine.db.execute('SELECT * FROM assistant_teams ORDER BY LOWER(name), id'):
        if platforms is not None and row['platforms'] != scope:
            continue
        members = [dict(user_id=m['user_id'], label=people[m['user_id']]) for m in engine.db.execute(
            'SELECT user_id FROM assistant_team_members WHERE team_id=?', (row['id'],)) if m['user_id'] in people]
        result.append(dict(id=row['id'], name=row['name'], by=row['owner'], created_at=row['created_at'],
                           members=sorted(members, key=lambda m: m['label'].lower())))
    return result


def create_team(engine, now, actor, name, platforms=None, owner=''):
    """Cree une equipe. Rend son numero, ou None (nom vide, trop long apres nettoyage, ou trop d'equipes)."""
    name = ' '.join(str(name or '').split())[:TEAM_NAME_MAX]
    if not name:
        return None
    with engine.tx():
        if engine.db.execute('SELECT COUNT(*) FROM assistant_teams').fetchone()[0] >= TEAMS_MAX:
            return None
        team_id = engine.db.execute(
            'INSERT INTO assistant_teams(name, platforms, created_at, created_by, owner) VALUES (?,?,?,?,?)',
            (name, _team_scope(platforms), now, actor, str(owner or '')[:60])).lastrowid
        engine._audit(actor, 'assistant_team_created', team_id=team_id)
    return team_id


def delete_team(engine, now, actor, team_id, platforms=None):
    """Supprime une equipe et son rangement. Les chatteurs, leurs acces et leurs chiffres ne sont pas touches."""
    with engine.tx():
        if _team(engine, team_id, platforms) is None:
            return False
        engine.db.execute('DELETE FROM assistant_team_members WHERE team_id=?', (team_id,))
        engine.db.execute('DELETE FROM assistant_teams WHERE id=?', (team_id,))
        engine._audit(actor, 'assistant_team_deleted', team_id=team_id)
    return True


def set_team_member(engine, now, actor, team_id, user_id, present, platforms=None):
    """Met un chatteur de sa section dans une equipe, ou l'en retire. False si l'equipe ou le chatteur n'est pas a lui."""
    with engine.tx():
        if _team(engine, team_id, platforms) is None:
            return False
        if present:
            if user_id not in {person['user_id'] for person in roster(engine, platforms)}:
                return False
            engine.db.execute('INSERT OR IGNORE INTO assistant_team_members(team_id, user_id, added_at) VALUES (?,?,?)',
                              (team_id, user_id, now))
        else:
            engine.db.execute('DELETE FROM assistant_team_members WHERE team_id=? AND user_id=?', (team_id, user_id))
        engine._audit(actor, 'assistant_team_member', team_id=team_id, member=user_id, present=bool(present))
    return True


def team_view(engine, now, platforms=None, hours=8):
    """Le tableau du manager : qui chatte, les alertes des chatteurs, les subs non pris, le rapport de la periode."""
    # Le temps de cette vue, ce qui ne depend pas du chatteur (assignations, echeances de la periode) n'est lu
    # qu'une fois : rien de cela n'est ecrit pendant la vue.
    engine._memo = {}
    try:
        return _team_view(engine, now, platforms, hours)
    finally:
        engine._memo = None


def _team_view(engine, now, platforms, hours):
    config = engine.config
    expire_shifts(engine, now)
    _note_relays(engine, now)
    creators = [c for c in engine.watched_creators() if platforms is None or c['platform'] in platforms]
    ids = {c['creator_id'] for c in creators}
    names = {c['creator_id']: c['pseudo'] or 'Modèle %d' % c['creator_id'] for c in creators}
    since, window = now - hours * 3600, config.assistant_trend_window_seconds
    handed = relays(engine, now, since, names)
    seen = {row['user_id']: row['seen'] for row in engine.db.execute(
        "SELECT user_id, MAX(last_seen_at) AS seen FROM assistant_access WHERE kind='token' AND role='chatter' "
        "AND revoked_at IS NULL GROUP BY user_id")}
    people, labels, idle = [], {}, 0
    for member in engine.db.execute('SELECT * FROM members WHERE present=1 AND is_owner=0').fetchall():
        user_id = member['user_id']
        attached = [c for c in _attached(engine, member, platforms)]
        if not attached:
            continue
        labels[user_id] = report.member_label(engine, user_id)
        sent = {c: at for c, at in _sent(engine, user_id).items() if c in ids}
        last_sent = max(sent.values()) if sent else None
        working = [names[c] for c, at in sent.items() if at >= now - config.working_window_seconds]
        shift = _open_shift(engine, user_id)
        alerts = {kind: 0 for kind in KINDS}
        active = 0
        for row in engine.db.execute('SELECT kind, facts, cleared_at FROM assistant_alerts WHERE user_id=? AND at>=?',
                                     (user_id, since)):
            if _hidden(engine, row['kind']):
                continue
            alerts[_kind(row['kind'], json.loads(row['facts']))] += 1
            active += row['cleared_at'] is None
        stats = _stats(engine, user_id, now - window, now, ids)
        period = _stats(engine, user_id, since, now, ids)
        period['verdict'] = _verdict(engine, period)
        planned = _roster_row(engine, user_id)
        in_slot = _in_slot(engine, planned, now)
        resting = planned is not None and rest_of(engine, user_id, planned, now)['resting']
        expected = in_slot and not resting
        passed = _relay_counts(handed, user_id, _floors(engine, user_id)[1])
        if not (working or shift or in_slot or sum(alerts.values()) or period['exceeded'] or period['answers']
                or any(passed.values())):
            idle += 1
            continue
        people.append(dict(
            user_id=user_id, label=labels[user_id], working_on=sorted(working), last_sent_at=last_sent,
            planned=slot_text(planned) if planned is not None else '', expected=expected, resting=resting,
            # « absent » : attendu sur son creneau, sans shift ouvert et sans un seul message recent.
            # « repos » : c'est l'heure de son creneau, mais son manager l'a mis en repos ce jour-la.
            state='shift' if shift else 'sans_assistant' if working else 'absent' if expected
            else 'repos' if in_slot and resting else 'pause',
            shift_started_at=shift['started_at'] if shift else None, paired=user_id in seen,
            extension_seen_at=seen.get(user_id), alerts=alerts, active_alerts=active, stats=stats,
            period=period, verdict=_verdict(engine, stats), relays=passed))
    order = {'mauvais': 0, 'moyen': 1, 'bon': 2, 'neutre': 3}
    people.sort(key=lambda p: (order[p['verdict']], p['state'] != 'absent', -p['active_alerts'],
                               -sum(p['alerts'].values()), p['label'].lower()))
    # Les subs non pris, en direct : lus dans les attentes elles-memes, qu'un chatteur ait l'extension ou non.
    models, free, old = [], [], []
    claimed = {row['episode_id'] for row in engine.db.execute('SELECT episode_id FROM assistant_claims')}
    assigned, on_shift, left = _assigned(engine, now), _on_shift(engine), _left_before(engine)
    for creator in creators:
        creator_id = creator['creator_id']
        at_work = _at_work(engine, creator_id, now)
        every = engine.db.execute("SELECT * FROM episodes WHERE state='open' AND creator_id=? "
                                  "AND absent_polls=0", (creator_id,)).fetchall()
        # Plus de 24 heures : rangees a part. Elles ne gonflent ni les compteurs ni les subs non pris.
        open_rows = [row for row in every if now - row['anchor_at'] < config.assistant_old_wait_seconds]
        for row in every:
            if now - row['anchor_at'] >= config.assistant_old_wait_seconds:
                holder = _holder(engine, row, assigned)[0] or None
                old.append(dict(id=row['id'], model=names[creator_id], platform=creator['platform'],
                                fan=(row['fan_name'] or 'un fan') if config.reminder_shows_fan_name else 'un fan',
                                waited=now - row['anchor_at'], seen=_seen(row),
                                left_by=report.member_label(engine, holder) if holder is not None else None))
        waits, unheld = [now - row['anchor_at'] for row in open_rows], 0
        for row in open_rows:
            holder, pinned = _holder(engine, row, assigned)
            # D'avant le shift de celui qui la tient : il ne la voit pas, le manager doit la voir.
            before = holder in left.get(row['id'], ())
            if row['id'] in claimed or (not before and (holder in at_work or (pinned and holder in on_shift))):
                continue
            holder = holder or None         # 0 : assignee dans MyPuls a quelqu'un qu'on ne reconnait pas
            unheld += 1
            free.append(dict(
                id=row['id'], model=names[creator_id], platform=creator['platform'],
                fan=(row['fan_name'] or 'un fan') if config.reminder_shows_fan_name else 'un fan',
                waited=now - row['anchor_at'], over=now - row['anchor_at'] >= config.threshold_seconds,
                seen=_seen(row), assigned=pinned, before=before,
                # Celui qui tenait ce fan, s'il ne travaille plus sur le modele ; None si personne ne l'a jamais pris.
                left_by=report.member_label(engine, holder) if holder is not None else None,
                at_work=sorted(labels[u] for u in at_work if u in labels)))
        models.append(dict(model=names[creator_id], platform=creator['platform'], open=len(waits), free=unheld,
                           over=sum(1 for w in waits if w >= config.threshold_seconds),
                           oldest=max(waits) if waits else None))
    models.sort(key=lambda m: (-m['over'], -m['open'], m['model'].lower()))
    free.sort(key=lambda f: -f['waited'])
    old.sort(key=lambda f: f['waited'])
    # Le fil : les alertes qui portent sur le chatteur lui-meme. Les subs non pris ont leur propre liste.
    feed = []
    for row in engine.db.execute('SELECT * FROM assistant_alerts WHERE at>=? ORDER BY at DESC LIMIT 400', (since,)):
        if row['user_id'] not in labels or (row['creator_id'] is not None and row['creator_id'] not in ids):
            continue
        facts = json.loads(row['facts'])
        kind = _kind(row['kind'], facts)
        if kind == 'free' or _hidden(engine, kind):
            continue
        feed.append(dict(id=row['id'], at=row['at'], user_id=row['user_id'], label=labels[row['user_id']],
                         kind=kind, level=KINDS[kind], active=row['cleared_at'] is None,
                         text=text(engine, kind, facts, now)))
        if len(feed) == 60:
            break
    shifts = []
    for row in engine.db.execute('SELECT * FROM assistant_shifts WHERE ended_at IS NOT NULL AND ended_at>=? '
                                 'ORDER BY ended_at DESC LIMIT 100', (now - 86400,)):
        if row['user_id'] in labels:
            shifts.append(dict(user_id=row['user_id'], label=labels[row['user_id']], started_at=row['started_at'],
                               ended_at=row['ended_at'], basis=row['end_basis'], summary=json.loads(row['summary'])))
    summary = dict(answers=sum(p['period']['answers'] for p in people),
                   exceeded=sum(p['period']['exceeded'] for p in people),
                   exceeded_free=sum(p['period']['exceeded_free'] for p in people),
                   alerts={kind: sum(p['alerts'][kind] for p in people) for kind in KINDS}, shifts=len(shifts))
    return dict(now=now, threshold=config.threshold_seconds, hours=hours, old_after=config.assistant_old_wait_seconds,
                quiet_after=config.assistant_quiet_seconds, collect=collection(engine, now),
                platforms=sorted(platforms) if platforms is not None else None, people=people, others=idle,
                models=models, feed=feed, free=free[:40], old=old[:40], shifts=shifts, report=summary,
                # Les relais entre chatteurs : qui a repondu a la place de qui, quelle assignation a change de main.
                relays=handed[:60], relay_count=len(handed),
                totals=dict(on_shift=sum(1 for p in people if p['state'] == 'shift'),
                            without_assistant=sum(1 for p in people if p['state'] == 'sans_assistant'),
                            absent=sum(1 for p in people if p['state'] == 'absent'),
                            active_alerts=sum(p['active_alerts'] for p in people),
                            open=sum(m['open'] for m in models), over=sum(m['over'] for m in models),
                            free=len(free), free_over=sum(1 for f in free if f['over']), old=len(old)))


def member_report(engine, now, user_id, platforms=None, hours=8):
    """Le detail d'une ligne du rapport : a qui ce chatteur n'a pas repondu a temps, et depuis quand.

    None si ce membre n'est pas de la section. Rien n'y est juge : des faits dates, le manager decide.
    """
    if user_id not in {person['user_id'] for person in roster(engine, platforms)}:
        return None
    config = engine.config
    _note_relays(engine, now)
    creators = [c for c in engine.watched_creators() if platforms is None or c['platform'] in platforms]
    names = {c['creator_id']: c['pseudo'] or 'Modèle %d' % c['creator_id'] for c in creators}
    since = now - hours * 3600
    floors, floor = _floors(engine, user_id)
    after = max(since, floor)             # rien d'avant l'effacement de son rapport par le manager
    handed = relays(engine, now, after, names, user_id)
    fan = lambda row: (row['fan_name'] or 'un fan') if config.reminder_shows_fan_name else 'un fan'
    late = []
    for row in _late(engine, user_id, since, now, set(names)):
        answered = row['state'] == 'answered' and row['response_at'] is not None
        late.append(dict(
            fan=fan(row), model=names[row['creator_id']], since=row['anchor_at'],
            group='mine' if row['own'] else 'free', seen=_seen(row),
            # « answered » : il a fini par repondre (ou un collegue) ; « open » : le fan attend encore ; « closed » : sortie de la liste.
            state='answered' if answered else 'open' if row['state'] == 'open' else 'closed',
            waited=(row['response_at'] if answered else now if row['state'] == 'open' else row['due_at']) - row['anchor_at'],
            by_other=answered and row['response_author'] not in (None, user_id)))
    late.sort(key=lambda item: (item['state'] != 'open', -item['since']))
    alerts = []
    for row in engine.db.execute("SELECT * FROM assistant_alerts WHERE user_id=? AND at>=? AND kind IN ('trend','idle') "
                                 'ORDER BY at DESC LIMIT 20', (user_id, after)):
        alerts.append(dict(kind=row['kind'], at=row['at'], active=row['cleared_at'] is None,
                           text=text(engine, row['kind'], json.loads(row['facts']), now)))
    set_aside = []
    for row in engine.db.execute(
            '''SELECT d.at, e.fan_name, e.creator_id, e.anchor_at FROM assistant_dismissed d JOIN episodes e
               ON e.id=d.episode_id WHERE d.user_id=? AND d.at>=? ORDER BY d.at DESC LIMIT 40''', (user_id, after)):
        if row['creator_id'] in names:
            set_aside.append(dict(fan=fan(row), model=names[row['creator_id']], at=row['at'],
                                  waited=row['at'] - row['anchor_at']))
    # Conversation par conversation : en combien de temps il a repondu. Des faits, pas un jugement.
    answered, by_model, inherited = [], {}, _inherited_rows(engine, user_id)
    for row in engine.db.execute(
            '''SELECT id, creator_id, fan_name, anchor_at, last_fan_message_at, response_at FROM episodes WHERE state='answered'
               AND response_author=? AND response_at>=? AND response_at<=? ORDER BY response_at DESC''',
            (user_id, since, now)):
        if row['creator_id'] not in names or row['response_at'] < floors.get(row['creator_id'], 0):
            continue
        began = _began(inherited, row, row['response_at'])
        if began is None:
            continue                      # elle attendait deja avant son shift : pas a son compte
        waited = row['response_at'] - began
        over = waited >= config.threshold_seconds
        answered.append(dict(fan=fan(row), model=names[row['creator_id']], since=began,
                             at=row['response_at'], waited=waited, over=over))
        line = by_model.setdefault(row['creator_id'], dict(model=names[row['creator_id']], answers=0, total=0.0,
                                                           over=0, longest=0.0))
        line['answers'] += 1
        line['total'] += waited
        line['over'] += over
        line['longest'] = max(line['longest'], waited)
    models = sorted((dict(model=l['model'], answers=l['answers'], average=l['total'] / l['answers'], over=l['over'],
                          longest=l['longest']) for l in by_model.values()), key=lambda l: (-l['answers'], l['model'].lower()))
    # Tous ses avertissements de la periode, des quatre familles, du plus recent au plus ancien.
    warnings = []
    for row in engine.db.execute('SELECT * FROM assistant_alerts WHERE user_id=? AND at>=? ORDER BY at DESC LIMIT 120',
                                 (user_id, after)):
        if row['creator_id'] is not None and row['creator_id'] not in names:
            continue
        facts = json.loads(row['facts'])
        kind = _kind(row['kind'], facts)
        if _hidden(engine, kind):
            continue
        warnings.append(dict(kind=kind, level=KINDS[kind], at=row['at'], active=row['cleared_at'] is None,
                             cleared_at=row['cleared_at'], text=text(engine, kind, facts, now)))
    shifts = [dict(started_at=row['started_at'], ended_at=row['ended_at'], basis=row['end_basis'],
                   summary=json.loads(row['summary']))
              for row in engine.db.execute('SELECT * FROM assistant_shifts WHERE user_id=? AND ended_at IS NOT NULL '
                                           'AND ended_at>=? ORDER BY ended_at DESC LIMIT 14', (user_id, now - 7 * 86400))]
    stats = _stats(engine, user_id, since, now, set(names))
    stats['verdict'] = _verdict(engine, stats)
    shift = _open_shift(engine, user_id)
    detail = dict(user_id=user_id, label=report.member_label(engine, user_id), hours=hours, now=now,
                threshold=config.threshold_seconds, old_after=config.assistant_old_wait_seconds, stats=stats,
                late=late[:60], alerts=alerts, dismissed=set_aside,
                # Les moments ou il a arrete d'ecrire : dates, duree, « long » au-dela de assistant_long_pause_seconds.
                pauses=_pauses(engine, user_id, since, now)[:60], quiet_after=config.assistant_quiet_seconds,
                long_pause=config.assistant_long_pause_seconds, erased_at=floor or None,
                answered=answered[:120], models=models, warnings=warnings[:80], shifts=shifts,
                alert_counts=_alert_counts(engine, user_id, since, now),
                # Ses relais : ce qu'il a repondu a la place d'un collegue, ce qu'un collegue a repondu a sa place,
                # les assignations passees de l'un a l'autre.
                relays=handed[:80], relay_counts=_relay_counts(handed, user_id),
                shift_started_at=shift['started_at'] if shift else None)
    # Les memes faits, en phrases : ce que le manager relit pour ecrire son rapport de fin de shift.
    detail['summary'] = member_summary(engine, detail)
    return detail


def _span(seconds):
    """Une duree lisible : « 45 s », « 12 min », « 1 h 05 »."""
    seconds = max(0, int(seconds or 0))
    if seconds < 60:
        return '%d s' % seconds
    minutes = seconds // 60
    return '%d min' % minutes if minutes < 60 else '%d h %02d' % (minutes // 60, minutes % 60)


VERDICT_WORDS = {'bon': 'bon rythme', 'moyen': 'à surveiller', 'mauvais': 'trop lent'}
LATE_WORDS = {'open': 'attend encore', 'answered': 'répondu', 'closed': 'sortie de la liste sans réponse relevée'}


def member_summary(engine, detail):
    """Le resume des observations faites sur un chatteur, en phrases courtes.

    Tire du detail de son rapport, sans rien relire en base : les memes faits, dates a l'heure de l'agence.
    Rien n'y est juge au-dela de la note ; le manager l'interprete pour son rapport de fin de shift.
    Rend dict(title, sections=[dict(title, lines)], text) ; « text » est la version a copier.
    """
    zone = ZoneInfo(engine.config.timezone)
    local = lambda at: datetime.fromtimestamp(at, zone)
    hour = lambda at: local(at).strftime('%H:%M')
    stats, now = detail['stats'], detail['now']
    start = max(now - detail['hours'] * 3600, detail['erased_at'] or 0)
    same_day = local(start).date() == local(now).date()
    title = 'Rapport de %s — %s' % (detail['label'], 'le %s, de %s à %s' % (local(now).strftime('%d/%m'), hour(start), hour(now))
                                    if same_day else 'du %s au %s' % (local(start).strftime('%d/%m %H:%M'),
                                                                     local(now).strftime('%d/%m %H:%M')))
    plural = lambda count: 's' if count > 1 else ''
    limit = _span(detail['threshold'])
    counts = detail['alert_counts']
    own_late = stats['exceeded'] - stats['exceeded_free']
    still_open = sum(1 for item in detail['late'] if item['state'] == 'open' and item['group'] == 'mine')

    # --- presence --------------------------------------------------------------------------------
    presence = []
    if detail['shift_started_at']:
        presence.append('En shift depuis %s (%s).' % (hour(detail['shift_started_at']), _span(now - detail['shift_started_at'])))
    else:
        presence.append('Pas de shift en cours.')
    for shift in detail['shifts']:
        if shift['ended_at'] >= start:
            presence.append('Shift terminé : de %s à %s (%s).' % (hour(shift['started_at']), hour(shift['ended_at']),
                                                                 _span(shift['ended_at'] - shift['started_at'])))
    if detail['models']:
        presence.append('A répondu sur : %s.' % ', '.join('%s (%d)' % (m['model'], m['answers']) for m in detail['models']))
    if detail['erased_at'] and detail['erased_at'] > now - detail['hours'] * 3600:
        presence.append('Compteurs repartis de %s : le rapport précédent a été supprimé.' % hour(detail['erased_at']))

    # --- temps de reponse ------------------------------------------------------------------------
    answers = []
    if not stats['counted']:
        answers.append('Aucune réponse relevée sur la période.')
    else:
        if stats['answers']:
            answers.append('%d réponse%s · temps moyen %s · médiane %s · la plus longue %s.' % (
                stats['answers'], plural(stats['answers']), _span(stats['average']), _span(stats['median']), _span(stats['longest'])))
        else:
            answers.append('Aucune réponse envoyée sur la période.')
        answers.append('Note : %d %% de réponses à temps (%s) — %d comptée%s, %d lente%s. Limite : %s.' % (
            stats['score'], VERDICT_WORDS.get(stats.get('verdict'), 'pas de badge'), stats['counted'], plural(stats['counted']),
            stats['exceeded'], plural(stats['exceeded']), limit))
        for model in detail['models'] if len(detail['models']) > 1 else []:
            answers.append('— %s : %d réponse%s, moyenne %s%s.' % (
                model['model'], model['answers'], plural(model['answers']), _span(model['average']),
                ', %d hors limite' % model['over'] if model['over'] else ''))

    # --- hors limite ------------------------------------------------------------------------------
    late = []
    if not stats['exceeded']:
        late.append('Aucune conversation hors limite.')
    else:
        if own_late:
            late.append('%d conversation%s à lui hors limite%s.' % (
                own_late, plural(own_late), ', dont %d qui attend%s encore' % (still_open, 'ent' if still_open > 1 else '')
                if still_open else ''))
        if stats['exceeded_free']:
            late.append('%d sub%s non pris hors limite alors qu\'il pouvait %s prendre.' % (
                stats['exceeded_free'], plural(stats['exceeded_free']), 'les' if stats['exceeded_free'] > 1 else 'le'))
        for item in sorted(detail['late'], key=lambda item: -item['waited'])[:5]:
            late.append('— %s (%s) : %s, depuis %s, %s%s.' % (
                item['fan'], item['model'], _span(item['waited']), hour(item['since']),
                'répondu par un collègue' if item['by_other'] else LATE_WORDS[item['state']],
                '' if item['group'] == 'mine' else ' — sub non pris'))
        if len(detail['late']) > 5:
            late.append('… et %d autre%s, dans le détail.' % (len(detail['late']) - 5, plural(len(detail['late']) - 5)))

    # --- relais : qui a repondu a la place de qui, quelle assignation a change de main ------------
    moved, passed, me = detail.get('relays') or [], detail.get('relay_counts') or {}, detail['user_id']

    def by_colleague(rows, key):
        tally = {}
        for row in rows:
            tally[row[key] or 'un compte non reconnu'] = tally.get(row[key] or 'un compte non reconnu', 0) + 1
        return ', '.join('%s × %d' % (name, count) for name, count in sorted(tally.items(), key=lambda item: (-item[1], item[0])))

    handover = []
    given = [r for r in moved if r['kind'] == 'reply' and r['helper_id'] == me]
    received = [r for r in moved if r['kind'] == 'reply' and r['owner_id'] == me]
    taken = [r for r in moved if r['kind'] == 'handoff' and r['helper_id'] == me]
    lost = [r for r in moved if r['kind'] == 'handoff' and r['owner_id'] == me]
    released = [r for r in moved if r['kind'] == 'release' and r['owner_id'] == me]
    if given:
        handover.append('A répondu %d fois à un fan assigné à un collègue : %s.' % (len(given), by_colleague(given, 'owner')))
        away, slow = sum(1 for r in given if r['case'] == 'absent'), sum(1 for r in given if r['case'] == 'late')
        handover.append('— %d alors que le collègue n\'était pas en shift, %d pour rattraper un retard, %d en coup de main.' % (
            away, slow, sum(1 for r in given if r['case'] == 'help')))
        older = sum(1 for r in given if r['case'] == 'before')
        if older:
            handover.append('— %d que le collègue avait laissé%s avant son shift.' % (older, plural(older)))
    if received:
        handover.append('%d de ses fans assignés %s reçu la réponse d\'un collègue : %s.' % (
            len(received), 'ont' if len(received) > 1 else 'a', by_colleague(received, 'helper')))
        handover.append('— %d pendant son shift (dont %d après la limite), %d alors qu\'il n\'était pas en shift.' % (
            passed.get('received_on_shift', 0), passed.get('received_late', 0), passed.get('received_absent', 0)))
        if passed.get('received_before'):
            handover.append('— %d qui attendai%s déjà avant son shift.' % (
                passed['received_before'], 'ent' if passed['received_before'] > 1 else 't'))
    if taken:
        handover.append('A repris l\'assignation de %d fan%s : %s.' % (len(taken), plural(len(taken)), by_colleague(taken, 'owner')))
    if lost:
        handover.append('%d de ses fans %s à un collègue : %s.' % (
            len(lost), 'sont passés' if len(lost) > 1 else 'est passé', by_colleague(lost, 'helper')))
    if released:
        handover.append('%d de ses assignations %s.' % (len(released), 'ont été retirées' if len(released) > 1 else 'a été retirée'))
    if not handover:
        handover.append('Aucun relais relevé sur la période.')

    # --- pauses d'ecriture ------------------------------------------------------------------------
    pauses = []
    if not stats.get('pauses'):
        pauses.append('Aucune pause de plus de %s.' % _span(detail['quiet_after']))
    else:
        pauses.append('%d pause%s d\'écriture · %s au total · la plus longue %s.' % (
            stats['pauses'], plural(stats['pauses']), _span(stats['pause_total']), _span(stats['pause_longest'])))
        longs = [p for p in detail['pauses'] if p['long']]
        if not longs:
            pauses.append('Aucune pause longue (plus de %s).' % _span(detail['long_pause']))
        for pause in longs[:5]:
            pauses.append('— depuis %s, toujours en cours (%s).' % (hour(pause['started_at']), _span(pause['duration']))
                          if pause['open'] else
                          '— de %s à %s : %s sans écrire.' % (hour(pause['started_at']), hour(pause['ended_at']), _span(pause['duration'])))
        if len(longs) > 5:
            pauses.append('… et %d autre%s pause%s longue%s.' % ((len(longs) - 5,) + (plural(len(longs) - 5),) * 3))

    # --- alertes ----------------------------------------------------------------------------------
    tracked = bool(detail.get('quiet_after'))          # les pauses d'ecriture sont-elles suivies ?
    words = (('wait', 'conversation en attente'), ('free', 'subs non pris'), ('trend', 'rythme'),
             ('quiet', 'pause d\'écriture'), ('idle', 'inactivité'))
    total = sum(counts.get(kind, 0) for kind, _word in words)
    alerts = ['Aucune alerte reçue.' if not total else '%d alerte%s reçue%s : %s.' % (
        total, plural(total), plural(total), ', '.join('%s × %d' % (word, counts[kind]) for kind, word in words if counts.get(kind)))]
    if stats['dismissed']:
        alerts.append('%d conversation%s écartée%s de sa liste.' % ((stats['dismissed'],) + (plural(stats['dismissed']),) * 2))

    # --- a retenir : ce qui merite d'etre dit, dans l'ordre ou le manager en parlera ------------------
    keep = []
    if still_open:
        keep.append('%d conversation%s à lui attend%s encore hors limite.' % (
            still_open, plural(still_open), 'ent' if still_open > 1 else ''))
    if stats.get('verdict') == 'mauvais':
        keep.append('Temps de réponse à reprendre avec lui : %d %% de réponses à temps, %d lentes.' % (stats['score'], stats['exceeded']))
    elif stats.get('verdict') == 'moyen':
        keep.append('%d réponse%s lente%s sur %d (%d %% à temps).' % (
            stats['exceeded'], plural(stats['exceeded']), plural(stats['exceeded']), stats['counted'], stats['score']))
    elif stats.get('verdict') == 'bon':
        keep.append('Toutes ses réponses sont arrivées à temps (%d).' % stats['counted'])
    if stats.get('pauses_long'):
        keep.append('%d longue%s pause%s d\'écriture, la plus longue de %s.' % (
            (stats['pauses_long'],) + (plural(stats['pauses_long']),) * 2 + (_span(stats['pause_longest']),)))
    # Les relais, dits comme des faits : au manager de savoir si l'absence etait annoncee.
    if passed.get('received_on_shift'):
        keep.append('Des collègues ont répondu %d fois à ses fans pendant son shift%s.' % (
            passed['received_on_shift'], ' (dont %d après la limite)' % passed['received_late'] if passed.get('received_late') else ''))
    if passed.get('received_absent'):
        keep.append('%d de ses fans %s par des collègues alors qu\'il n\'était pas en shift : %s à son nom.' % (
            passed['received_absent'], 'ont été repris' if passed['received_absent'] > 1 else 'a été repris',
            'ces assignations sont restées' if passed['received_absent'] > 1 else 'cette assignation est restée'))
    if passed.get('given'):
        keep.append('A pris le relais %d fois sur des fans de collègues.' % passed['given'])
    if counts.get('trend'):
        keep.append('Alerte de rythme reçue %d fois.' % counts['trend'])
    if counts.get('idle'):
        keep.append('Inactivité signalée %d fois alors que des conversations attendaient.' % counts['idle'])
    # Ce qui sonne chez lui en ce moment : le rapport ne doit pas dire « rien a signaler » pendant qu'une alerte court.
    running = sum(1 for warning in detail['warnings'] if warning['active'])
    if running:
        keep.append('%d alerte%s en cours en ce moment.' % (running, plural(running)))
    if not keep:
        keep.append(('Pas de réponse lente ni de longue pause' if tracked else 'Pas de réponse lente')
                    + ' ; %d alerte%s reçue%s, voir plus bas.' % ((total,) + (plural(total),) * 2)
                    if total else ('Rien à signaler : aucune réponse ni pause relevée sur la période.' if tracked
                                   else 'Rien à signaler : aucune réponse relevée sur la période.') if not stats['counted']
                    else 'Rien à signaler.')

    sections = [dict(title='À retenir', lines=keep), dict(title='Présence', lines=presence),
                dict(title='Temps de réponse', lines=answers), dict(title='Hors limite', lines=late),
                dict(title='Relais', lines=handover)]
    if tracked:
        sections.append(dict(title='Pauses d\'écriture', lines=pauses))
    sections.append(dict(title='Alertes', lines=alerts))
    text = title + '\n' + ''.join('\n%s\n%s\n' % (section['title'].upper(), '\n'.join(
        line if line.startswith(('—', '…')) else '• ' + line for line in section['lines'])) for section in sections)
    return dict(title=title, sections=sections, text=text.rstrip('\n') + '\n')


def erase_member_report(engine, now, actor, user_id, platforms=None):
    """Le manager a lu le rapport de CE chatteur et le supprime : son compteur repart de `now`.

    Sont supprimes : ses bilans de shift termines, ses pauses d'ecriture terminees, ses alertes reglees, et les
    conversations closes auxquelles il a repondu (avec leurs decisions) — sauf celles qui portent le retard
    d'un collegue, dont le rapport n'a pas a changer. Ce qui est en cours reste : son shift ouvert, ses attentes
    ouvertes, ses alertes actives. Un chatteur a cheval sur deux sections garde ses bilans et ses pauses : seul
    ce qui tient aux modeles de la section est efface.
    None si ce membre n'est pas de la section. Inscrit au journal QUI a efface le rapport de qui, jamais quoi.
    """
    if user_id not in {person['user_id'] for person in roster(engine, platforms)}:
        return None
    watched = {c['creator_id'] for c in engine.watched_creators()}
    section = {c['creator_id'] for c in engine.watched_creators() if platforms is None or c['platform'] in platforms}
    member = engine.db.execute('SELECT creators FROM members WHERE user_id=?', (user_id,)).fetchone()
    whole = ({a['creator_id'] for a in json.loads(member['creators'])} & watched) <= section
    assigned = _assigned(engine, now)
    counts = dict(episodes=0, shifts=0, pauses=0, alerts=0)
    with engine.tx():
        doomed = []
        for row in engine.db.execute("SELECT id, creator_id, fan_id FROM episodes WHERE state!='open' "
                                     'AND response_author=?', (user_id,)).fetchall():
            if row['creator_id'] not in section:
                continue
            owner = assigned.get((row['creator_id'], row['fan_id'])) if row['fan_id'] is not None else None
            if any(report.exceeded(occurrence) and (owner not in (None, user_id) or (
                    owner is None and occurrence['target_user'] not in (None, user_id)))
                   for occurrence in engine.db.execute('SELECT * FROM occurrences WHERE episode_id=?', (row['id'],))):
                continue                  # le retard est celui d'un collegue : son rapport en a besoin
            doomed.append(row['id'])
        for start in range(0, len(doomed), 400):
            part = doomed[start:start + 400]
            marks = ','.join('?' * len(part))
            engine.db.execute('''DELETE FROM simulated_messages WHERE idempotency_key IN
                (SELECT idempotency_key FROM outbox WHERE occurrence_id IN
                    (SELECT id FROM occurrences WHERE episode_id IN (%s)))''' % marks, part)
            engine.db.execute('''DELETE FROM outbox WHERE occurrence_id IN
                (SELECT id FROM occurrences WHERE episode_id IN (%s))''' % marks, part)
            engine.db.execute('DELETE FROM occurrences WHERE episode_id IN (%s)' % marks, part)
            engine.db.execute('DELETE FROM manager_actions WHERE episode_id IN (%s)' % marks, part)
            engine.db.execute('DELETE FROM assistant_dismissed WHERE episode_id IN (%s)' % marks, part)
            engine.db.execute('DELETE FROM assistant_inherited WHERE episode_id IN (%s)' % marks, part)
            counts['episodes'] += engine.db.execute('DELETE FROM episodes WHERE id IN (%s)' % marks, part).rowcount
        ids = sorted(section)
        counts['alerts'] = engine.db.execute(
            'DELETE FROM assistant_alerts WHERE user_id=? AND cleared_at IS NOT NULL AND (creator_id IN (%s)%s)' % (
                ','.join('?' * len(ids)), ' OR creator_id IS NULL' if whole else ''), [user_id] + ids).rowcount
        if whole:
            counts['shifts'] = engine.db.execute('DELETE FROM assistant_shifts WHERE user_id=? AND ended_at IS NOT NULL',
                                                 (user_id,)).rowcount
            counts['pauses'] = engine.db.execute('DELETE FROM assistant_pauses WHERE user_id=? AND ended_at IS NOT NULL',
                                                 (user_id,)).rowcount
        floors, floor = _floors(engine, user_id)
        floors.update({creator_id: now for creator_id in section})
        engine._set_meta('member_report_from:%d' % user_id, json.dumps(dict(
            creators={str(key): value for key, value in floors.items()}, all=now if whole else floor)))
        engine._audit(actor, 'member_report_erased', member=user_id, **counts)
    return counts


def section_accesses(engine, now, platforms=None):
    """Les acces des chatteurs d'une section, une ligne par personne. Jamais de secret.

    Un manager de toute l'agence voit AUSSI les acces donnes a quelqu'un qui n'est plus rattache a un modele suivi
    (« out ») : sans cela ils restaient en service sans que personne ne les voie.
    """
    section = {person['user_id']: person for person in roster(engine, platforms)}
    on_shift = {row['user_id'] for row in engine.db.execute('SELECT user_id FROM assistant_shifts WHERE ended_at IS NULL')}
    lines = []
    for row in accesses(engine, now):
        person = section.get(row['user_id'])
        if row['role'] != 'chatter' or (person is None and platforms is not None):
            continue
        lines.append(dict(id=row['id'], kind=row['kind'], user_id=row['user_id'],
                          label=person['label'] if person else row['label'], models=person['models'] if person else [],
                          out=person is None, created_at=row['created_at'], expires_at=row['expires_at'],
                          last_seen_at=row['last_seen_at'], devices=row['devices'], used=row['used'],
                          on_shift=row['user_id'] in on_shift))
    lines.sort(key=lambda line: (line['kind'] != 'token', line['label'].lower()))
    return lines


def manager_accesses(engine, now, access):
    """Les acces des managers, en lecture : celui de toute l'agence les voit tous, une section voit les siens.

    Sans numero d'acces : seul le proprietaire retire un manager, depuis sa page.
    """
    platforms = scope(access)
    mine = _family(access)
    lines = []
    for row in accesses(engine, now):
        if row['role'] != 'manager' or (platforms is not None and not (row['platforms'] and set(row['platforms']) <= platforms)):
            continue
        lines.append(dict(kind=row['kind'], label=row['label'], platforms=row['platforms'], devices=row['devices'],
                          created_at=row['created_at'], expires_at=row['expires_at'], last_seen_at=row['last_seen_at'],
                          used=row['used'], me=row['kind'] == 'token' and mine == _family(engine.db.execute(
                              'SELECT * FROM assistant_access WHERE id=?', (row['id'],)).fetchone())))
    lines.sort(key=lambda line: (not line['me'], line['kind'] != 'token', line['label'].lower()))
    return lines


def revoke_in_section(engine, now, actor, access_id, platforms=None):
    """Un manager retire l'acces d'un chatteur DE SA SECTION. Leve PermissionError pour tout autre acces."""
    row = engine.db.execute('SELECT * FROM assistant_access WHERE id=? AND revoked_at IS NULL', (access_id,)).fetchone()
    if row is None:
        return False
    if row['role'] != 'chatter' or (platforms is not None and row['user_id'] not in {
            person['user_id'] for person in roster(engine, platforms)}):
        raise PermissionError('hors section')
    end_shift(engine, row['user_id'], now, basis='revoked')          # sans effet s'il n'est pas en shift
    return revoke(engine, now, actor, access_id)
