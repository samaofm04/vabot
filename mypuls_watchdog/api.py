"""Client en lecture seule de l'API officielle MyPuls (https://mypuls.app/api/doc).

Uniquement des GET. Les contenus de message que certaines routes renvoient sont
ecartes ici meme : rien d'autre que des metadonnees ne sort de ce module.
"""
from collections import deque
from datetime import datetime, timezone
import json
import time
import urllib.error
import urllib.parse
import urllib.request


BASE_URL = 'https://mypuls.app'
# Le repartiteur de MyPuls sert sa page web, code 200, aux clients qui s'annoncent
# comme des robots (constat du tableau de bord de l'agence). L'appel reste
# authentifie par la cle : ce n'est pas un deguisement.
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/120.0 Safari/537.36 MyPulsWatchdog/0.9')


class ApiError(Exception):
    def __init__(self, code, status=None, retry_after=None):
        super().__init__(code)
        self.code, self.status, self.retry_after = code, status, retry_after


def parse_time(value):
    """ISO 8601 -> secondes Unix. Une date illisible rend None, jamais une heure inventee."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None
    if moment.tzinfo is None:
        # L'API date en heure de Paris quand elle ne precise pas ; sans fuseau on refuse de deviner.
        return None
    return moment.timestamp()


def iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')


def urllib_transport(method, url, headers, timeout):
    request = urllib.request.Request(url, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers.items()), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers.items()), error.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ApiError('network') from None


def email_digest(email):
    """Empreinte d'une adresse, insensible a la casse et aux espaces. Sert a comparer, pas a retrouver."""
    import hashlib
    return hashlib.sha256(email.strip().lower().encode('utf-8')).hexdigest()


class MyPulsClient:
    def __init__(self, token, *, transport=urllib_transport, clock=time.time, max_per_minute=50,
                 base_url=BASE_URL, timeout=20):
        if not token:
            raise ApiError('token_missing')
        self._token, self.transport, self.clock = token, transport, clock
        self.max_per_minute, self.base_url, self.timeout = max_per_minute, base_url, timeout
        self._calls = deque()
        self._paused_until = 0.0
        self.counters = {'calls': 0, 'errors': 0}

    # --- quota -----------------------------------------------------------
    def budget_left(self):
        now = self.clock()
        while self._calls and now - self._calls[0] >= 60:
            self._calls.popleft()
        if now < self._paused_until:
            return 0
        return max(0, self.max_per_minute - len(self._calls))

    def _get(self, path, params=None):
        try:
            return self._fetch(self._token, path, params)
        except ApiError as problem:
            if problem.code == 'rate_limited':
                self._paused_until = self.clock() + max(1.0, min(300.0, problem.retry_after or 60.0))
            raise

    def _fetch(self, token, path, params=None):
        """Un appel GET avec UNE cle. Compte dans le budget local, leve ApiError sinon."""
        if self.budget_left() <= 0:
            # Refuser ici plutot que bruler le quota de la cle, partage avec les autres routes.
            raise ApiError('budget')
        self._calls.append(self.clock())
        self.counters['calls'] += 1
        url = self.base_url + '/api/v1/' + path.lstrip('/')
        if params:
            url += '?' + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        headers = {'X-API-TOKEN': token, 'Accept': 'application/json', 'User-Agent': USER_AGENT}
        try:
            status, response_headers, body = self.transport('GET', url, headers, self.timeout)
        except ApiError:
            self.counters['errors'] += 1
            raise
        lowered = {str(k).lower(): v for k, v in response_headers.items()}
        if status != 200:
            self.counters['errors'] += 1
            retry = None
            try:
                retry = float(lowered.get('retry-after'))
            except (TypeError, ValueError):
                pass
            if status == 429:
                raise ApiError('rate_limited', status, retry)
            code = {401: 'unauthorized', 402: 'subscription_inactive', 403: 'forbidden',
                    503: 'unavailable'}.get(status, 'http_%d' % status)
            raise ApiError(code, status, retry)
        try:
            data = json.loads(body.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            # Une page HTML en 200 : le jeton n'en est pas un, ou le repartiteur a hoquete.
            self.counters['errors'] += 1
            raise ApiError('not_json', status) from None
        if not isinstance(data, dict):
            self.counters['errors'] += 1
            raise ApiError('unexpected_shape', status)
        return data

    @staticmethod
    def _rows(data):
        rows = data.get('data')
        if not isinstance(rows, list):
            raise ApiError('unexpected_shape')
        return [row for row in rows if isinstance(row, dict)]

    # --- routes ----------------------------------------------------------
    def session(self):
        data = self._get('session')
        return {'authenticated': data.get('authenticated') is True,
                'roles': [r for r in data.get('roles') or [] if isinstance(r, str)],
                'creators_count': data.get('creators_count'),
                'creator_ids': [c for c in data.get('creator_ids') or [] if isinstance(c, int)]}

    def creators(self):
        return self.parse_creators(self._get('creators'))

    def users(self):
        return self.parse_users(self._get('users'))

    @classmethod
    def parse_creators(cls, data):
        return [{'creator_id': row.get('id'), 'pseudo': row.get('pseudo'), 'platform': row.get('platform'),
                 'active': bool(row.get('active'))}
                for row in cls._rows(data) if isinstance(row.get('id'), int)]

    @classmethod
    def parse_users(cls, data):
        members = []
        for row in cls._rows(data):
            if not isinstance(row.get('user_id'), int):
                continue
            attachments = [{'creator_id': c.get('creator_id'), 'pseudo': c.get('pseudo') or '',
                            'roles': [r for r in c.get('roles') or [] if isinstance(r, str)]}
                           for c in row.get('creators') or [] if isinstance(c, dict)
                           and isinstance(c.get('creator_id'), int)]
            # L'e-mail ne sort pas du client. Son EMPREINTE, si : elle permet de reconnaitre un membre dans
            # une liste fournie par le proprietaire (planning) sans jamais garder l'adresse.
            email = row.get('email')
            members.append({'user_id': row['user_id'], 'is_owner': bool(row.get('is_owner')),
                            'email_digest': email_digest(email) if isinstance(email, str) and '@' in email else None,
                            'active_now': bool(row.get('is_active_now')),
                            'last_activity_at': parse_time(row.get('last_activity_at')),
                            'creators': attachments})
        return members

    def unanswered(self, creator_id, since=None, max_pages=8):
        """Conversations ou le fan a ecrit en dernier. Rend (lignes, complet).

        complet=False des qu'une page manque : une liste partielle ne permet
        aucune cloture.
        """
        rows, page, complete = [], 1, False
        while page <= max_pages:
            data = self._get('creators/%d/conversations/unanswered' % creator_id,
                             {'since': iso(since) if since is not None else None, 'page': page, 'per_page': 200})
            for row in self._rows(data):
                reference = row.get('chat_ref')
                if reference is None:
                    continue
                rows.append({'chat_ref': str(reference),
                             'fan_id': row.get('fan_id') if isinstance(row.get('fan_id'), int) else None,
                             'fan_name': row.get('fan_name') if isinstance(row.get('fan_name'), str) else None,
                             'last_fan_message_at': parse_time(row.get('last_fan_message_at')),
                             'unread': row.get('unread') if isinstance(row.get('unread'), bool) else None})
            pagination = data.get('pagination') if isinstance(data.get('pagination'), dict) else {}
            if not pagination.get('has_more'):
                complete = True
                break
            page += 1
        return rows, complete

    def fan_messages(self, creator_id, fan_id, limit=30):
        """Derniers messages d'une conversation, SANS leur contenu."""
        data = self._get('creators/%d/fans/%d/messages' % (creator_id, fan_id), {'limit': limit})
        messages = []
        for row in self._rows(data):
            if row.get('from') not in ('fan', 'creator'):
                continue
            sender = row.get('sender_user_id')
            messages.append({'id': str(row.get('id')), 'at': parse_time(row.get('at')), 'from': row['from'],
                             'sender_user_id': sender if isinstance(sender, int) else None})
        return messages

    def team_messages(self, creator_id, start, end, max_pages=5):
        """Messages envoyes par l'equipe sur un createur, SANS leur contenu. Rend (messages, complet)."""
        messages, page, complete = [], 1, False
        while page <= max_pages:
            data = self._get('team/messages', {'creator': creator_id, 'chatter': 'all', 'type': 'all',
                                               'start': iso(start), 'end': iso(end), 'page': page, 'per_page': 200})
            for row in self._rows(data):
                sender = row.get('sender_user_id')
                messages.append({'fan_id': row.get('fan_id') if isinstance(row.get('fan_id'), int) else None,
                                 'sent_at': parse_time(row.get('sent_at')),
                                 'sender_user_id': sender if isinstance(sender, int) else None})
            pagination = data.get('pagination') if isinstance(data.get('pagination'), dict) else {}
            if not pagination.get('has_more'):
                complete = True
                break
            page += 1
        return messages, complete
