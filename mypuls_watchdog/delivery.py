"""Livraison des rappels : file persistante, cle d'idempotence, reprise controlee.

L'occurrence (le fait metier) et son envoi (la tentative) sont deux lignes
distinctes de la meme SQLite. Un envoi peut-etre parti est marque incertain et
verifie avant toute nouvelle tentative.
"""
from datetime import datetime
import json
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

from .engine import MANAGER_RULE, RULE


class DeliveryFailed(Exception):
    def __init__(self, code, retryable=False, retry_after=None):
        super().__init__(code)
        self.code, self.retryable, self.retry_after = code, retryable, retry_after


class DeliveryUncertain(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class SimulationChannel:
    """N'envoie rien : range le texte dans la base, pour voir ce qui serait parti."""
    name = 'simulation'

    def __init__(self, engine):
        self.engine = engine

    def send(self, recipient, text, key, mention=None):
        self.engine.db.execute('INSERT OR IGNORE INTO simulated_messages VALUES (?,?,?,?)',
                               (key, recipient, text, self.engine.clock()))
        return 'simulation:' + key

    def verify(self, recipient, key):
        return bool(self.engine.db.execute('SELECT 1 FROM simulated_messages WHERE idempotency_key=?',
                                           (key,)).fetchone())


def discord_transport(method, url, headers, body, timeout):
    request = urllib.request.Request(url, method=method, headers=headers, data=body)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
    except urllib.error.URLError as error:
        # Connexion refusee ou nom introuvable : rien n'est parti. Le reste est ambigu.
        reason = getattr(error, 'reason', None)
        if isinstance(reason, (ConnectionRefusedError,)) or 'getaddrinfo' in str(reason):
            raise DeliveryFailed('network_unreachable', retryable=True) from None
        raise DeliveryUncertain('network_ambiguous') from None
    except (TimeoutError, OSError):
        raise DeliveryUncertain('network_ambiguous') from None


class DiscordChannel:
    """Message prive (« user:<id> ») ou salon restreint (« channel:<id> ») par l'API REST de Discord.

    Aucune connexion permanente : un bot deja en ligne ailleurs avec le meme jeton
    n'est pas derange. Non verifie en reel a ce jour.
    """
    name = 'discord'
    API = 'https://discord.com/api/v10'

    def __init__(self, token, transport=discord_transport, timeout=15):
        self._token, self.transport, self.timeout = token, transport, timeout
        self._dm = {}

    def _call(self, method, path, payload=None):
        headers = {'Authorization': 'Bot ' + self._token, 'Content-Type': 'application/json',
                   'User-Agent': 'DiscordBot (https://mypuls.app, 0.9) MyPulsWatchdog'}
        body = json.dumps(payload).encode() if payload is not None else None
        status, raw = self.transport(method, self.API + path, headers, body, self.timeout)
        try:
            data = json.loads(raw.decode('utf-8')) if raw else {}
        except (ValueError, UnicodeDecodeError):
            data = {}
        return status, data

    def _channel(self, recipient):
        kind, _, identifier = recipient.partition(':')
        if not identifier.isdigit() or kind not in ('user', 'channel'):
            raise DeliveryFailed('recipient_invalid')
        if kind == 'channel':
            return identifier
        if identifier not in self._dm:
            # Ouvrir un canal prive est idempotent chez Discord : le rejouer est sans effet.
            try:
                status, data = self._call('POST', '/users/@me/channels', {'recipient_id': identifier})
            except DeliveryUncertain:
                raise DeliveryFailed('dm_channel_unavailable', retryable=True) from None
            if status != 200 or 'id' not in data:
                raise DeliveryFailed('dm_channel_refused_%d' % status, retryable=status in (429, 500, 502, 503))
            self._dm[identifier] = str(data['id'])
        return self._dm[identifier]

    def send(self, recipient, text, key, mention=None):
        channel = self._channel(recipient)
        # Personne n'est notifie par accident : seule la mention voulue, d'un seul compte, est autorisee.
        allowed = {'parse': [], 'users': [mention]} if mention else {'parse': []}
        status, data = self._call('POST', '/channels/%s/messages' % channel,
                                  {'content': text, 'nonce': key, 'enforce_nonce': True,
                                   'allowed_mentions': allowed})
        if status in (200, 201) and 'id' in data:
            return 'discord:' + str(data['id'])
        if status == 429:
            raise DeliveryFailed('rate_limited', retryable=True, retry_after=float(data.get('retry_after') or 5))
        if status >= 500:
            raise DeliveryUncertain('discord_%d' % status)
        raise DeliveryFailed('discord_%d' % status)

    def verify(self, recipient, key):
        """Le message porte sa reference : on la cherche dans les derniers messages du canal."""
        try:
            channel = self._channel(recipient)
            status, data = self._call('GET', '/channels/%s/messages?limit=25' % channel)
        except (DeliveryFailed, DeliveryUncertain):
            return None
        if status != 200 or not isinstance(data, list):
            return None
        return any(key in str(message.get('content', '')) for message in data if isinstance(message, dict))


def compose(engine, row, now):
    """Texte d'une alerte. Aucun contenu du fan ; le pseudo du fan seulement si l'agence l'a choisi.

    Deux destinataires, deux textes : le chatteur (« reponds »), le manager (« voici qui, ou, depuis quand »).
    """
    from .report import member_label
    episode, creator = row['episode'], row['creator']
    model = (creator['pseudo'] if creator and creator['pseudo'] else 'Modèle %d' % episode['creator_id'])
    if engine.config.reminder_shows_fan_name and episode['fan_name']:
        fan = 'Fan ' + episode['fan_name']
    else:
        fan = 'Conversation E-' + episode['id'][:6].upper()
    minutes = max(1, int((now - episode['anchor_at']) // 60))
    moment = datetime.fromtimestamp(episode['anchor_at'], ZoneInfo(engine.config.timezone))
    received = '%d h %02d' % (moment.hour, moment.minute)
    head = '%s · %s · message reçu à %s, sans réponse depuis %d min' % (model, fan, received, minutes)
    if row.get('rule') == MANAGER_RULE:
        reminder = row.get('reminder')
        if row['target_user'] is not None:
            outcome = {'send': 'alerte envoyée', 'held': 'alerte retenue (envois coupés ou destinataire hors test)'}.get(
                reminder['decision'] if reminder else None, 'pas de compte Discord lié, non prévenu')
            who = 'Chatteur : %s · %s.' % (member_label(engine, row['target_user'], episode['creator_id']), outcome)
        else:
            names = [member_label(engine, user, episode['creator_id']) for user in row.get('candidates') or []]
            if len(names) > 1:
                who = 'Plusieurs chatteurs sur ce modèle : %s. Personne n\'a été désigné.' % ', '.join(names)
            elif names:
                who = 'Sur ce modèle : %s (non désigné).' % names[0]
            else:
                who = 'Aucun chatteur au travail ni présent sur ce modèle.'
        return '⏱ %s. %s (réf. %s)' % (head, who, row['idempotency_key'])
    in_channel = str(row.get('recipient') or '').startswith('channel:')
    if row['target_user'] is None:
        names = [member_label(engine, user, episode['creator_id']) for user in row.get('candidates') or []]
        ask = "Personne n'est identifié sur cette conversation : qui peut y répondre ?"
        if in_channel and names:
            ask = 'Sur ce modèle : %s. Qui prend cette conversation ?' % ', '.join(names)
    else:
        ask = ("Merci d'y répondre au plus vite, ou de signaler au manager qu'aucune réponse n'est nécessaire. "
               'Les dépassements figurent au rapport.')
        if in_channel:
            # Dans un salon commun, il faut dire a qui l'alerte s'adresse.
            who = '<@%s>' % row['mention'] if row.get('mention') else member_label(
                engine, row['target_user'], episode['creator_id'])
            head = '%s · %s' % (who, head)
    return '%s. La limite de %d min est dépassée. %s (réf. %s)' % (
        head, engine.config.threshold_seconds // 60, ask, row['idempotency_key'])


def deliver(engine, channel, now=None):
    """Traite la file. Rend le decompte par etat final."""
    now = engine.clock() if now is None else now
    config, counts = engine.config, {}

    def mark(outbox_id, state, **changes):
        with engine.tx():
            engine.db.execute('UPDATE outbox SET state=?, updated_at=?%s WHERE id=?'
                              % ''.join(', %s=?' % k for k in changes), (state, now, *changes.values(), outbox_id))
        counts[state] = counts.get(state, 0) + 1

    rows = engine.db.execute('''SELECT x.*, o.episode_id, o.due_at, o.target_user, o.rule, o.candidates FROM outbox x
        JOIN occurrences o ON o.id=x.occurrence_id WHERE o.rule IN (?,?) AND x.state IN ('pending','retry','uncertain')
        ORDER BY x.id''', (RULE, MANAGER_RULE)).fetchall()
    for row in rows:
        episode = engine.episode(row['episode_id'])
        if row['channel'] != channel.name:
            mark(row['id'], 'cancelled', error='channel_changed')
            continue
        if row['state'] == 'uncertain':
            verdict = channel.verify(row['recipient'], row['idempotency_key'])
            if verdict is True:
                mark(row['id'], 'delivered', error=None)
                continue
            if verdict is None:
                counts['uncertain'] = counts.get('uncertain', 0) + 1
                continue
            # Verifie absent : la tentative precedente n'a pas abouti, on peut reprendre.
        if episode['state'] != 'open':
            mark(row['id'], 'cancelled', error='episode_closed')
            continue
        if now > row['due_at'] + config.late_limit_seconds + 300:
            mark(row['id'], 'cancelled', error='too_late')
            continue
        if not engine.sends_enabled():
            continue        # coupe-circuit : la ligne attend, rien ne part
        if config.allowed_recipients and row['recipient'] not in config.allowed_recipients:
            mark(row['id'], 'cancelled', error='recipient_not_allowed')
            continue
        if row['attempts'] >= config.delivery_max_attempts:
            mark(row['id'], 'failed', error=row['error'] or 'attempts_exhausted')
            continue
        if row['state'] == 'retry' and now < row['next_attempt_at']:
            continue
        creator = engine.db.execute('SELECT * FROM creators WHERE creator_id=?', (episode['creator_id'],)).fetchone()
        reminder = engine.db.execute('SELECT decision, reason FROM occurrences WHERE episode_id=? AND rule=?',
                                     (row['episode_id'], RULE)).fetchone()
        mention = None
        if row['rule'] == RULE and row['target_user'] is not None and row['recipient'].startswith('channel:'):
            link = engine.active_link(row['target_user'])
            kind, _, account = (link['recipient'] if link else '').partition(':')
            mention = account if kind == 'user' and account.isdigit() else None
        text = compose(engine, dict(episode=episode, creator=creator, target_user=row['target_user'],
                                    idempotency_key=row['idempotency_key'], rule=row['rule'], reminder=reminder,
                                    candidates=json.loads(row['candidates'] or '[]'),
                                    recipient=row['recipient'], mention=mention), now)
        # « sending » est ecrit AVANT l'appel : une coupure ici laisse une trace incertaine, pas un doublon.
        with engine.tx():
            engine.db.execute("UPDATE outbox SET state='sending', attempts=attempts+1, updated_at=? WHERE id=?",
                              (now, row['id']))
        try:
            reference = channel.send(row['recipient'], text, row['idempotency_key'], mention=mention)
        except DeliveryUncertain as problem:
            mark(row['id'], 'uncertain', error=problem.code)
        except DeliveryFailed as problem:
            if problem.retryable and row['attempts'] + 1 < config.delivery_max_attempts:
                mark(row['id'], 'retry', error=problem.code,
                     next_attempt_at=now + (problem.retry_after or 15 * (row['attempts'] + 1)))
            else:
                mark(row['id'], 'failed', error=problem.code)
        else:
            mark(row['id'], 'delivered', remote_ref=reference, error=None)
    return counts
