"""Livraison des rappels : file persistante, cle d'idempotence, reprise controlee.

L'occurrence (le fait metier) et son envoi (la tentative) sont deux lignes
distinctes de la meme SQLite. Un envoi peut-etre parti est marque incertain et
verifie avant toute nouvelle tentative.
"""
import json
import urllib.error
import urllib.request

from .engine import RULE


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

    def send(self, recipient, text, key):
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

    def send(self, recipient, text, key):
        channel = self._channel(recipient)
        status, data = self._call('POST', '/channels/%s/messages' % channel,
                                  {'content': text, 'nonce': key, 'enforce_nonce': True,
                                   'allowed_mentions': {'parse': []}})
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
    """Texte du rappel. Aucun contenu du fan ; le pseudo du fan seulement si l'agence l'a choisi."""
    episode, creator = row['episode'], row['creator']
    model = (creator['pseudo'] if creator and creator['pseudo'] else 'Modèle %d' % episode['creator_id'])
    if engine.config.reminder_shows_fan_name and episode['fan_name']:
        fan = 'Fan ' + episode['fan_name']
    else:
        fan = 'Conversation E-' + episode['id'][:6].upper()
    minutes = max(1, int((now - episode['anchor_at']) // 60))
    if row['target_user'] is None:
        ask = "Personne n'est identifié sur cette conversation. Quelqu'un peut-il vérifier si une réponse est nécessaire ?"
    else:
        ask = 'Peux-tu vérifier si une réponse est nécessaire ?'
    return '%s · %s · Un fan attend depuis %d min. %s (réf. %s)' % (model, fan, minutes, ask, row['idempotency_key'])


def deliver(engine, channel, now=None):
    """Traite la file. Rend le decompte par etat final."""
    now = engine.clock() if now is None else now
    config, counts = engine.config, {}

    def mark(outbox_id, state, **changes):
        with engine.tx():
            engine.db.execute('UPDATE outbox SET state=?, updated_at=?%s WHERE id=?'
                              % ''.join(', %s=?' % k for k in changes), (state, now, *changes.values(), outbox_id))
        counts[state] = counts.get(state, 0) + 1

    rows = engine.db.execute('''SELECT x.*, o.episode_id, o.due_at, o.target_user FROM outbox x
        JOIN occurrences o ON o.id=x.occurrence_id WHERE o.rule=? AND x.state IN ('pending','retry','uncertain')
        ORDER BY x.id''', (RULE,)).fetchall()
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
        text = compose(engine, dict(episode=episode, creator=creator, target_user=row['target_user'],
                                    idempotency_key=row['idempotency_key']), now)
        # « sending » est ecrit AVANT l'appel : une coupure ici laisse une trace incertaine, pas un doublon.
        with engine.tx():
            engine.db.execute("UPDATE outbox SET state='sending', attempts=attempts+1, updated_at=? WHERE id=?",
                              (now, row['id']))
        try:
            reference = channel.send(row['recipient'], text, row['idempotency_key'])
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
