"""Boucle de collecte : releves par createur, preuves, decisions, envois.

Rien ici n'ecrit dans MyPuls. Chaque echec d'appel devient un releve en erreur,
donc un trou de couverture visible, jamais une liste vide prise pour « tout est repondu ».
"""
import time

from .api import ApiError
from .delivery import deliver
from .engine import Snapshot


class Collector:
    def __init__(self, engine, client, channel, clock=time.time):
        self.engine, self.client, self.channel, self.clock = engine, client, channel, clock
        self._creators_at = self._members_at = self._polled_at = float('-inf')
        self._sent_read = {}          # creator_id -> fin de la derniere lecture complete des envois
        self.errors = {}
        engine.recover_interrupted_sends()

    def _error(self, where, problem):
        key = '%s:%s' % (where, problem.code)
        self.errors[key] = self.errors.get(key, 0) + 1

    def refresh(self, now):
        config = self.engine.config
        if now - self._creators_at >= config.creators_refresh_seconds:
            try:
                self.engine.update_creators(self.client.creators(), now)
                self._creators_at = now
            except ApiError as problem:
                self._error('creators', problem)
        if now - self._members_at >= config.members_refresh_seconds:
            try:
                self.engine.update_members(self.client.users(), now)
                self._members_at = now
            except ApiError as problem:
                self._error('users', problem)

    def poll(self, creator_id):
        since = self.clock() - self.engine.config.window_hours * 3600
        started = self.clock()
        try:
            rows, complete = self.client.unanswered(creator_id, since)
        except ApiError as problem:
            self._error('unanswered', problem)
            return self.engine.ingest(Snapshot(creator_id, started, self.clock(), error=problem.code))
        return self.engine.ingest(Snapshot(creator_id, started, self.clock(), rows, complete, since))

    def evidence(self, now):
        """Messages envoyes par l'equipe : preuve des reponses, et qui travaille sur quel createur."""
        config = self.engine.config
        wanted = self.engine.evidence_requests(now)
        if config.activity_tracking:
            for creator in self.engine.watched_creators():
                creator_id = creator['creator_id']
                last = self._sent_read.get(creator_id)
                if last is not None and now - last < config.activity_refresh_seconds and creator_id not in wanted:
                    continue
                # Reprise large au premier passage, puis seulement ce qui a pu arriver depuis.
                start = (last if last is not None else now - config.working_window_seconds) - 120
                wanted[creator_id] = min(start, wanted.get(creator_id, start))
        for creator_id, start in wanted.items():
            if self.client.budget_left() < 3:
                self._error('team_messages', ApiError('budget'))
                continue
            try:
                messages, complete = self.client.team_messages(creator_id, start, now + 60)
            except ApiError as problem:
                self._error('team_messages', problem)
                continue
            if config.activity_tracking:
                self.engine.record_activity(creator_id, messages, now, complete)
                if complete:
                    self._sent_read[creator_id] = now
            self.engine.apply_sent_messages(creator_id, messages, now, complete)

    def decisions(self, now):
        verdicts = []
        for episode in self.engine.due(now):
            verdict = self.engine.decide(episode['id'], now)
            if verdict == 'need_precheck' and episode['fan_id'] is not None:
                try:
                    messages = self.client.fan_messages(episode['creator_id'], episode['fan_id'])
                except ApiError as problem:
                    self._error('fan_messages', problem)
                else:
                    still_open = self.engine.apply_detail(episode['id'], messages, now)
                    verdict = self.engine.decide(still_open, now) if still_open else 'closed_by_precheck'
            verdicts.append((episode['id'], verdict))
        return verdicts

    def cycle(self, poll=True):
        """Un tour complet. poll=False : seulement decisions et envois (entre deux releves)."""
        now = self.clock()
        self.refresh(now)
        if poll:
            for creator in self.engine.watched_creators():
                if self.client.budget_left() < 3:
                    # Quota presque epuise : mieux vaut un trou de couverture declare qu'un 429 sur la cle.
                    self.engine.ingest(Snapshot(creator['creator_id'], now, now, error='budget'))
                    continue
                self.poll(creator['creator_id'])
            self._polled_at = now
            self.evidence(self.clock())
        self.engine.finalize(self.clock())
        verdicts = self.decisions(self.clock())
        delivered = deliver(self.engine, self.channel, self.clock())
        self.engine._set_meta('collector_heartbeat', repr(self.clock()))
        return dict(verdicts=verdicts, deliveries=delivered)

    def run(self, should_stop, sleep=time.sleep):
        config = self.engine.config
        while not should_stop():
            started = self.clock()
            self.cycle(poll=started - self._polled_at >= config.poll_interval_seconds)
            if should_stop():
                break
            sleep(max(1.0, config.tick_seconds - (self.clock() - started)))
