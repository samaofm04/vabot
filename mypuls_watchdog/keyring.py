"""Client pour un trousseau : plusieurs cles, de plusieurs comptes MyPuls.

Observe sur le tableau de bord de l'agence : un createur n'est visible que par les
cles du compte auquel il est rattache. Avec une cle prise au hasard, la liste des
createurs et celle des membres changeraient d'un appel a l'autre, et un releve
tomberait sur 403 sans que rien ne soit casse. Ici :

- les listes (createurs, membres) sont demandees une fois PAR COMPTE et reunies ;
- un appel propre a un createur part avec une cle d'un compte qui le voit ;
- une cle qui prend un 429 est laissee au repos, une autre du meme compte repond.

Le trousseau n'appartient pas a ce module : `keys()` le relit a chaque appel, et
`note(key_id, event, retry_after)` previent son proprietaire (repos, comptage).
"""
from collections import deque
import re

from .api import ApiError, MyPulsClient

_CREATOR_PATH = re.compile(r'^creators/(\d+)(/|$)')
# Fautes propres a UNE cle : une autre peut repondre. Le reste (reseau, 503...) vaut pour toutes.
_KEY_FAULTS = ('rate_limited', 'unauthorized', 'forbidden', 'not_json')


class KeyringClient(MyPulsClient):
    def __init__(self, keys, *, note=None, attempts=4, polite=True, per_key_per_minute=None, **options):
        super().__init__('keyring', **options)
        self._keys, self._note, self._attempts = keys, note or (lambda *a, **k: None), attempts
        # polite : le trousseau sert d'abord a son proprietaire (le tableau de bord). Une cle qu'il a
        # mise au repos, ou qu'il sait fautive, n'est JAMAIS retentee d'ici : on declare un trou de
        # couverture plutot que de lui prendre du quota au moment ou il en manque.
        self._polite = polite
        # Part maximale du quota d'UNE cle (60/min chez MyPuls) que ce client s'autorise. Le plafond
        # global ne suffit pas : avec une seule cle au trousseau, il la viderait a lui seul.
        self._per_key, self._key_calls = per_key_per_minute, {}
        self._resting = {}            # key id -> jusqu'a quand (vue locale)
        self._turn = 0
        self._seen = {}               # compte -> {'creators': [...], 'users': [...]} : dernier bon etat
        self.coverage = {}            # creator_id -> {comptes qui le voient}
        self.skipped = {}             # compte jamais lu -> derniere raison (cle fautive, au repos...)
        self.presence_max_age = 300   # au-dela, une presence resservie de memoire ne vaut plus rien

    # --- cles --------------------------------------------------------------
    def _usable(self, accounts=None):
        now, rows = self.clock(), []
        for key in self._keys() or []:
            token = str(key.get('token') or '').strip()
            if not token:
                continue
            identifier = str(key.get('id') or token[-6:])
            account = str(key.get('account') or '').strip().lower() or 'key:' + identifier
            if accounts is not None and account not in accounts:
                continue
            rest = max(float(key.get('rest_until') or 0), self._resting.get(identifier, 0))
            recent = self._key_calls.get(identifier)
            while recent and now - recent[0] >= 60:
                recent.popleft()
            spent = self._per_key is not None and recent is not None and len(recent) >= self._per_key
            rows.append(dict(id=identifier, token=token, account=account, resting=rest > now or spent,
                             faulty=bool(key.get('faulty'))))
        if not rows:
            return []
        self._turn += 1
        shift = self._turn % len(rows)
        rows = rows[shift:] + rows[:shift]                      # rotation : jamais toujours la meme cle
        return sorted(rows, key=lambda row: (row['faulty'], row['resting']))     # tri stable

    def accounts(self):
        return sorted({row['account'] for row in self._usable()})

    def _get(self, path, params=None, accounts=None):
        if accounts is None:
            found = _CREATOR_PATH.match(path.lstrip('/'))
            creator = int(found.group(1)) if found else (params or {}).get('creator')
            if isinstance(creator, int) and self.coverage.get(creator):
                accounts = self.coverage[creator]
        candidates = self._usable(accounts)
        if not candidates:
            raise ApiError('token_missing')
        if self._polite:
            candidates = [key for key in candidates if not key['resting'] and not key['faulty']]
            if not candidates:
                raise ApiError('keys_resting')
        problem = None
        for key in candidates[:self._attempts]:
            self._key_calls.setdefault(key['id'], deque()).append(self.clock())
            try:
                data = self._fetch(key['token'], path, params)
            except ApiError as error:
                problem = error
                if error.code == 'rate_limited':
                    self._resting[key['id']] = self.clock() + max(1.0, min(300.0, error.retry_after or 60.0))
                if error.code in _KEY_FAULTS:
                    self._note(key['id'], error.code, error.retry_after)
                    continue
                raise
            self._note(key['id'], 'ok', None)
            return data
        raise problem

    # --- listes reunies ------------------------------------------------------
    def _per_account(self, path, kind, parse):
        """Une liste par compte. Rien de ce qui a deja ete vu ne disparait le temps d'une erreur.

        Un compte en echec garde son dernier bon etat : sans cela, ses membres et ses
        createurs sembleraient partis, et le moteur les traiterait comme tels.
        Un compte qui n'a JAMAIS repondu (cle fautive, ou au repos au demarrage) est
        laisse de cote et note dans `skipped` : il ne doit pas empecher de suivre les
        autres. Si aucun compte ne repond CETTE FOIS, c'est une erreur : resservir
        uniquement du passe ferait croire a l'appelant que ses donnees sont fraiches.

        Rend {compte: (lignes, age en secondes)} ; age 0 = lu a l'instant.
        """
        results, problem, now = {}, None, self.clock()
        for account in self.accounts():
            try:
                rows = parse(self._get(path, accounts={account}))
            except ApiError as error:
                problem = error
                if kind not in self._seen.get(account, {}):
                    self.skipped[account] = error.code
                    continue
                rows, read_at = self._seen[account][kind]
                results[account] = (rows, max(1.0, now - read_at))
            else:
                self.skipped.pop(account, None)
                self._seen.setdefault(account, {})[kind] = (rows, now)
                results[account] = (rows, 0.0)
        if not any(age == 0 for _, age in results.values()):
            raise problem or ApiError('token_missing')
        return results

    def creators(self):
        merged, coverage = {}, {}
        for account, (rows, _) in self._per_account('creators', 'creators', self.parse_creators).items():
            for row in rows:
                merged[row['creator_id']] = row
                coverage.setdefault(row['creator_id'], set()).add(account)
        self.coverage = coverage
        return list(merged.values())

    def users(self):
        merged = {}
        for rows, age in self._per_account('users', 'users', self.parse_users).values():
            for row in rows:
                if age > self.presence_max_age:
                    # Liste trop ancienne pour dire qui est la : on garde le membre, pas sa presence.
                    row = dict(row, active_now=False)
                known = merged.get(row['user_id'])
                if known is None:
                    merged[row['user_id']] = dict(row, creators=list(row['creators']))
                    continue
                known['is_owner'] = known['is_owner'] or row['is_owner']
                known['active_now'] = known['active_now'] or row['active_now']
                moments = [m for m in (known['last_activity_at'], row['last_activity_at']) if m is not None]
                known['last_activity_at'] = max(moments) if moments else None
                attached = {c['creator_id'] for c in known['creators']}
                known['creators'] += [c for c in row['creators'] if c['creator_id'] not in attached]
        return list(merged.values())
