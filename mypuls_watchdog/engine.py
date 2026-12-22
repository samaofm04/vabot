"""Moteur metier : un seul chronometre, une seule source de verite, dans une SQLite.

Source : la liste « sans reponse » de l'API MyPuls, relevee createur par createur.
Regles conservees du projet d'origine :
- l'ancre d'un episode ne bouge pas quand le fan ecrit encore ;
- une absence dans une liste partielle ne cloture rien ;
- une occurrence par episode, regle et seuil, meme apres redemarrage ;
- une cloture manuelle ne fabrique aucune reponse et ne touche que SON episode ;
- une preuve insuffisante donne « a verifier », jamais un rappel nominatif.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import json
import sqlite3
import time


RULE = 'reminder-v1'
MANAGER_RULE = 'manager-v1'      # la notification du manager, a la meme echeance
TOLERANCE = 2.0          # ecart d'horodatage tolere entre deux routes de l'API
LIST_LAG = 45.0          # MyPuls recalcule la liste toutes les 45 s au plus
HOLDER_DAYS = 30         # au-dela, on ne sait plus qui tenait une conversation
CLOSE_REASONS = {'no_reply_required', 'resolved_elsewhere', 'test_complete'}

SCHEMA = '''
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS creators(creator_id INTEGER PRIMARY KEY, pseudo TEXT, platform TEXT,
    active INTEGER NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS members(user_id INTEGER PRIMARY KEY, is_owner INTEGER NOT NULL, active_now INTEGER NOT NULL,
    last_activity_at REAL, creators TEXT NOT NULL, present INTEGER NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS polls(id INTEGER PRIMARY KEY, creator_id INTEGER NOT NULL, started_at REAL NOT NULL,
    finished_at REAL NOT NULL, status TEXT NOT NULL, row_count INTEGER NOT NULL, since REAL, error TEXT);
CREATE INDEX IF NOT EXISTS polls_by_creator ON polls(creator_id, started_at);
CREATE TABLE IF NOT EXISTS coverage_gaps(id INTEGER PRIMARY KEY, creator_id INTEGER NOT NULL,
    start REAL NOT NULL, end REAL NOT NULL);
CREATE TABLE IF NOT EXISTS episodes(
    id TEXT PRIMARY KEY, creator_id INTEGER NOT NULL, chat_ref TEXT NOT NULL, fan_id INTEGER, fan_name TEXT,
    anchor_at REAL NOT NULL, anchor_basis TEXT NOT NULL, anchor_low REAL,
    first_seen_at REAL NOT NULL, last_seen_at REAL NOT NULL, last_fan_message_at REAL NOT NULL,
    fan_bursts INTEGER NOT NULL DEFAULT 1, unread INTEGER, state TEXT NOT NULL,
    absent_polls INTEGER NOT NULL DEFAULT 0, absent_since REAL, evidence_wanted INTEGER NOT NULL DEFAULT 0,
    evidence_from REAL,
    verified_at REAL, last_responder INTEGER,
    closed_at REAL, response_at REAL, response_low REAL, response_high REAL, response_basis TEXT,
    response_author INTEGER, response_author_basis TEXT, flags TEXT NOT NULL DEFAULT '[]');
CREATE UNIQUE INDEX IF NOT EXISTS one_open_episode ON episodes(creator_id, chat_ref) WHERE state='open';
CREATE INDEX IF NOT EXISTS episodes_by_anchor ON episodes(anchor_at);
CREATE INDEX IF NOT EXISTS episodes_by_closed ON episodes(closed_at);
-- Retrouver les conversations d'un fan, et les reponses d'un membre, sans relire toute la table. Le fan d'abord :
-- un index qui commencerait par le modele detournerait les lectures « attentes ouvertes de ce modele ».
CREATE INDEX IF NOT EXISTS episodes_of_fan ON episodes(fan_id, creator_id, anchor_at);
CREATE INDEX IF NOT EXISTS episodes_by_response ON episodes(response_author, response_at);
CREATE TABLE IF NOT EXISTS occurrences(id INTEGER PRIMARY KEY, episode_id TEXT NOT NULL, rule TEXT NOT NULL,
    threshold INTEGER NOT NULL, due_at REAL NOT NULL, decided_at REAL NOT NULL, decision TEXT NOT NULL,
    reason TEXT, target_user INTEGER, target_basis TEXT, correction TEXT, candidates TEXT,
    UNIQUE(episode_id, rule, threshold));
CREATE INDEX IF NOT EXISTS occurrences_by_due ON occurrences(rule, due_at);
CREATE TABLE IF NOT EXISTS activity(creator_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    last_sent_at REAL NOT NULL, PRIMARY KEY(creator_id, user_id));
-- Qui a ecrit en dernier a quel fan. MyPuls ne donne pas l'assignation : c'est ce qui en tient lieu.
CREATE TABLE IF NOT EXISTS holders(creator_id INTEGER NOT NULL, fan_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    last_sent_at REAL NOT NULL, PRIMARY KEY(creator_id, fan_id));
CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, occurrence_id INTEGER NOT NULL UNIQUE,
    idempotency_key TEXT NOT NULL UNIQUE, channel TEXT NOT NULL, recipient TEXT NOT NULL, state TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL,
    next_attempt_at REAL NOT NULL DEFAULT 0, remote_ref TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS links(id INTEGER PRIMARY KEY, mypuls_user INTEGER NOT NULL, recipient TEXT NOT NULL,
    method TEXT NOT NULL, actor TEXT NOT NULL, created_at REAL NOT NULL, revoked_at REAL, revoked_by TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_link ON links(mypuls_user) WHERE revoked_at IS NULL;
CREATE TABLE IF NOT EXISTS managers(actor TEXT PRIMARY KEY, creators TEXT NOT NULL, granted_at REAL NOT NULL,
    revoked_at REAL);
CREATE TABLE IF NOT EXISTS manager_actions(action_id TEXT PRIMARY KEY, episode_id TEXT NOT NULL, actor TEXT NOT NULL,
    kind TEXT NOT NULL, reason TEXT NOT NULL, at REAL NOT NULL, facts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS simulated_messages(idempotency_key TEXT PRIMARY KEY, recipient TEXT NOT NULL,
    body TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at REAL NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
    details TEXT NOT NULL);
-- L'assistant (extension) : acces par code puis jeton (empreintes seulement), shifts, alertes montrees.
CREATE TABLE IF NOT EXISTS assistant_access(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, digest TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL, user_id INTEGER, label TEXT NOT NULL, platforms TEXT, created_at REAL NOT NULL,
    created_by TEXT NOT NULL, expires_at REAL, used_at REAL, revoked_at REAL, last_seen_at REAL);
-- Les equipes d'un manager : un nom, et les chatteurs qu'il y range. « platforms » = sa section (NULL : toute l'agence).
CREATE TABLE IF NOT EXISTS assistant_teams(id INTEGER PRIMARY KEY, name TEXT NOT NULL, platforms TEXT, created_at REAL NOT NULL,
    created_by TEXT NOT NULL, owner TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assistant_team_members(team_id INTEGER NOT NULL, user_id INTEGER NOT NULL, added_at REAL NOT NULL,
    PRIMARY KEY(team_id, user_id));
CREATE TABLE IF NOT EXISTS assistant_shifts(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, started_at REAL NOT NULL,
    last_seen_at REAL NOT NULL, ended_at REAL, end_basis TEXT, summary TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_shift ON assistant_shifts(user_id) WHERE ended_at IS NULL;
CREATE TABLE IF NOT EXISTS assistant_alerts(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, kind TEXT NOT NULL,
    ref TEXT NOT NULL, creator_id INTEGER, at REAL NOT NULL, cleared_at REAL, facts TEXT NOT NULL,
    UNIQUE(user_id, kind, ref));
CREATE INDEX IF NOT EXISTS assistant_alerts_by_time ON assistant_alerts(at);
-- Conversations qu'un chatteur a ecartees de sa liste (« pas de reponse a donner »). mark = dernier message du fan
-- a ce moment-la : si le fan recrit, la conversation revient.
CREATE TABLE IF NOT EXISTS assistant_dismissed(user_id INTEGER NOT NULL, episode_id TEXT NOT NULL, at REAL NOT NULL,
    mark REAL NOT NULL, PRIMARY KEY(user_id, episode_id));
-- « Je la prends » : un chatteur s'attribue un sub non pris. Une marque de Watchdog, rien n'est ecrit chez MyPuls.
CREATE TABLE IF NOT EXISTS assistant_claims(episode_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, at REAL NOT NULL);
-- Ce que l'extension LIT dans la page MyPuls du chatteur (jamais un message ni un nom, des numeros) : a qui
-- chaque conversation est assignee, quel modele chaque chatteur a sous les yeux, et sous quel numero MyPuls
-- un navigateur est connecte quand ce n'est pas celui du membre appaire.
CREATE TABLE IF NOT EXISTS assistant_assignments(creator_id INTEGER NOT NULL, fan_id INTEGER NOT NULL,
    assignee INTEGER NOT NULL, user_id INTEGER, seen_at REAL NOT NULL, seen_by INTEGER NOT NULL,
    PRIMARY KEY(creator_id, fan_id));
CREATE TABLE IF NOT EXISTS assistant_watching(user_id INTEGER NOT NULL, creator_id INTEGER NOT NULL,
    seen_at REAL NOT NULL, PRIMARY KEY(user_id, creator_id));
CREATE TABLE IF NOT EXISTS assistant_web_ids(web_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL,
    learned_at REAL NOT NULL);
-- Ce que l'extension lit des messages que MyPuls pousse en direct a la page (jamais leur texte) : pour chaque
-- fan, quand son attente a commence (fan_at) et quand on lui a repondu (reply_at), a l'heure de MyPuls ;
-- fan_seen / reply_seen : quand le serveur l'a appris. L'API reste la verite ; ceci la devance d'une minute ou deux.
CREATE TABLE IF NOT EXISTS assistant_live(creator_id INTEGER NOT NULL, fan_id INTEGER NOT NULL, fan_at REAL,
    fan_seen REAL, reply_at REAL, reply_seen REAL, seen_by INTEGER NOT NULL, PRIMARY KEY(creator_id, fan_id));
-- Quand le chatteur a tape pour la derniere fois dans MyPuls, d'apres son extension : une heure, jamais une
-- touche ni un texte. seen_at : la derniere fois que l'extension l'a dit (elle sait le dire).
-- Quand la liste des fans d'un modele a ete lue pour la derniere fois dans une page MyPuls.
CREATE TABLE IF NOT EXISTS assistant_lists(creator_id INTEGER PRIMARY KEY, read_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS assistant_typing(user_id INTEGER PRIMARY KEY, typed_at REAL, seen_at REAL NOT NULL);
-- Ses pauses d'ecriture pendant un shift : du dernier signe d'activite a la reprise.
CREATE TABLE IF NOT EXISTS assistant_pauses(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL,
    started_at REAL NOT NULL, ended_at REAL, UNIQUE(user_id, started_at));
-- Les relais entre chatteurs. kind : 'reply' = un collegue (helper) a repondu a un fan assigne a un autre (owner) ;
-- 'handoff' = l'assignation est passee d'owner a helper ; 'release' = l'assignation d'owner a ete retiree.
-- owner_on_shift : l'assigne etait-il en shift a ce moment-la. waited : l'attente du fan avant la reponse.
CREATE TABLE IF NOT EXISTS assistant_relays(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, creator_id INTEGER NOT NULL,
    fan_id INTEGER NOT NULL, owner INTEGER NOT NULL, helper INTEGER, at REAL NOT NULL,
    owner_on_shift INTEGER NOT NULL, waited REAL, episode_id TEXT, UNIQUE(kind, episode_id));
CREATE INDEX IF NOT EXISTS assistant_relays_by_time ON assistant_relays(at);
-- Les reponses deja regardees pour y chercher un relais : chacune ne l'est qu'une fois, a l'assignation du moment.
CREATE TABLE IF NOT EXISTS assistant_relays_checked(episode_id TEXT PRIMARY KEY, at REAL NOT NULL);
-- Les conversations qui attendaient DEJA quand un chatteur a commence son shift : elles ne sont pas a son compte.
-- shift_at : le debut de ce shift. resumed_at : le fan a recrit (ou il l'a reprise) depuis, elle repart de la.
-- late_at : reprise, elle a passe la limite a ce moment-la.
CREATE TABLE IF NOT EXISTS assistant_inherited(user_id INTEGER NOT NULL, episode_id TEXT NOT NULL, shift_at REAL NOT NULL,
    resumed_at REAL, late_at REAL, PRIMARY KEY(user_id, episode_id, shift_at));
-- Une assignation qu'une page MyPuls a vue SE FAIRE (pas une liste relue) : quand ce membre s'est vu assigner ce fan.
CREATE TABLE IF NOT EXISTS assistant_picked(user_id INTEGER NOT NULL, creator_id INTEGER NOT NULL, fan_id INTEGER NOT NULL,
    at REAL NOT NULL, PRIMARY KEY(user_id, creator_id, fan_id));
-- Empreinte de l'e-mail de chaque membre (jamais l'adresse) et planning fourni par le proprietaire.
CREATE TABLE IF NOT EXISTS member_keys(user_id INTEGER PRIMARY KEY, email_digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assistant_roster(user_id INTEGER PRIMARY KEY, label TEXT NOT NULL, slot_start INTEGER,
    slot_end INTEGER, note TEXT NOT NULL DEFAULT '', updated_at REAL NOT NULL, updated_by TEXT NOT NULL);
-- Jours de repos, regles par le manager : kind='weekly' (value '0' lundi .. '6' dimanche) ou 'date' ('AAAA-MM-JJ').
CREATE TABLE IF NOT EXISTS assistant_rest(user_id INTEGER NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL,
    set_at REAL NOT NULL, set_by TEXT NOT NULL, PRIMARY KEY(user_id, kind, value));
'''


@dataclass
class Snapshot:
    """Un releve de la liste « sans reponse » d'un createur."""
    creator_id: int
    started_at: float
    finished_at: float
    rows: list = field(default_factory=list)
    complete: bool = True
    since: float | None = None
    error: str | None = None


#: Le verrou d'ecriture de la base, vu par ce processus : combien de transactions, le temps passe a ATTENDRE le
#: verrou (un autre ecrivait) et le plus long temps a le TENIR. Des nombres, pour juger une lenteur de loin.
LOCKS = {'transactions': 0, 'wait_ms': 0, 'wait_max_ms': 0, 'long_waits': 0, 'held_max_ms': 0}


def _count_lock(asked, got):
    waited, held = int((got - asked) * 1000), int((time.perf_counter() - got) * 1000)
    LOCKS['transactions'] += 1
    LOCKS['wait_ms'] += waited
    LOCKS['wait_max_ms'] = max(LOCKS['wait_max_ms'], waited)
    LOCKS['long_waits'] += waited >= 500
    LOCKS['held_max_ms'] = max(LOCKS['held_max_ms'], held)


class Engine:
    def __init__(self, path, config, clock=time.time):
        self.config, self.clock = config, clock
        self.db = sqlite3.connect(str(path), isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        if str(path) != ':memory:':
            self.db.execute('PRAGMA journal_mode=WAL')
        try:
            self.db.executescript(SCHEMA)
            # Bases creees avant l'ajout d'une colonne : on la pose, sans rien reecrire d'autre.
            def has_candidates():
                return 'candidates' in {row['name'] for row in self.db.execute('PRAGMA table_info(occurrences)')}
            if not has_candidates():
                try:
                    self.db.execute('ALTER TABLE occurrences ADD COLUMN candidates TEXT')
                except sqlite3.OperationalError:
                    # Une page ouverte au meme instant a pu la poser avant nous : ce n'est une panne
                    # que si la colonne manque toujours.
                    if not has_candidates():
                        raise
            with self.tx():
                sealed = self.meta('agency')
                if sealed is None:
                    self._set_meta('agency', config.agency)
                    # Une instance neuve n'envoie rien tant qu'on ne l'a pas demande.
                    self._set_meta('sends_enabled', '0')
                    self._set_meta('created_at', repr(self.clock()))
                elif sealed != config.agency:
                    # Une base appartient a UNE agence : on ne l'ouvre pas sous un autre nom.
                    raise ValueError('agency_mismatch')
        except BaseException:
            self.db.close()
            raise

    def recover_interrupted_sends(self):
        """Un envoi interrompu en plein vol a peut-etre abouti : a verifier avant toute relance.

        Appele par le collecteur seul (il tient le verrou du dossier). Une commande
        de consultation ouverte en parallele ne doit pas requalifier un envoi en cours.
        """
        with self.tx():
            self.db.execute("UPDATE outbox SET state='uncertain', error='interrupted', updated_at=? "
                            "WHERE state='sending'", (self.clock(),))

    def close(self):
        self.db.close()

    @contextmanager
    def tx(self):
        asked = time.perf_counter()
        self.db.execute('BEGIN IMMEDIATE')
        got = time.perf_counter()
        try:
            yield
        except BaseException:
            self.db.execute('ROLLBACK')
            _count_lock(asked, got)
            raise
        else:
            self.db.execute('COMMIT')
            _count_lock(asked, got)

    # --- petits outils ---------------------------------------------------
    def meta(self, key, default=None):
        row = self.db.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
        return row['value'] if row else default

    def _set_meta(self, key, value):
        self.db.execute('INSERT INTO meta VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                        (key, value))

    def _audit(self, who, action, **details):
        self.db.execute('INSERT INTO audit(at,actor,action,details) VALUES (?,?,?,?)',
                        (self.clock(), who, action, json.dumps(details, sort_keys=True)))

    def _flag(self, episode, flag):
        flags = set(json.loads(episode['flags']))
        if flag not in flags:
            flags.add(flag)
            self.db.execute('UPDATE episodes SET flags=? WHERE id=?', (json.dumps(sorted(flags)), episode['id']))

    def episode(self, episode_id):
        return self.db.execute('SELECT * FROM episodes WHERE id=?', (episode_id,)).fetchone()

    def sends_enabled(self):
        return self.meta('sends_enabled') == '1'

    def set_sends(self, enabled, actor):
        """Coupe-circuit : les episodes continuent, seuls les envois s'arretent."""
        with self.tx():
            self._set_meta('sends_enabled', '1' if enabled else '0')
            self._audit(actor, 'sends_enabled' if enabled else 'sends_disabled')

    # --- referentiels ----------------------------------------------------
    def update_creators(self, creators, now):
        with self.tx():
            for creator in creators:
                self.db.execute('''INSERT INTO creators VALUES (?,?,?,?,?) ON CONFLICT(creator_id) DO UPDATE SET
                    pseudo=excluded.pseudo, platform=excluded.platform, active=excluded.active,
                    updated_at=excluded.updated_at''',
                    (creator['creator_id'], creator.get('pseudo'), creator.get('platform'),
                     int(bool(creator.get('active'))), now))

    def update_members(self, members, now):
        with self.tx():
            self.db.execute('UPDATE members SET present=0, active_now=0')
            for member in members:
                self.db.execute('''INSERT INTO members VALUES (?,?,?,?,?,1,?) ON CONFLICT(user_id) DO UPDATE SET
                    is_owner=excluded.is_owner, active_now=excluded.active_now,
                    last_activity_at=excluded.last_activity_at, creators=excluded.creators, present=1,
                    updated_at=excluded.updated_at''',
                    (member['user_id'], int(member['is_owner']), int(member['active_now']),
                     member.get('last_activity_at'), json.dumps(member['creators']), now))
                if member.get('email_digest'):
                    self.db.execute('INSERT OR REPLACE INTO member_keys VALUES (?,?)',
                                    (member['user_id'], member['email_digest']))
            self._set_meta('members_updated_at', repr(now))

    def watched_creators(self):
        rows = self.db.execute('SELECT * FROM creators WHERE active=1 ORDER BY creator_id').fetchall()
        wanted, excluded = self.config.creators, set(self.config.excluded_creators)
        # Telegram (beta) rend une liste vide « qui ne veut pas dire tout est repondu » : on ne le suit pas.
        return [row for row in rows if row['platform'] in ('mym', 'onlyfans') and row['creator_id'] not in excluded
                and (wanted is None or row['creator_id'] in wanted)]

    def prune(self, now, keep_days=14):
        """Le journal des releves grossit d'une ligne par createur et par minute : on n'en garde que l'utile.

        Les episodes, occurrences, envois et actions ne sont jamais purges ici.
        """
        limit = now - keep_days * 86400
        with self.tx():
            # Le dernier bon releve de chaque createur reste, meme ancien : il date la couverture.
            removed = self.db.execute('''DELETE FROM polls WHERE started_at<? AND id NOT IN
                (SELECT MAX(id) FROM polls WHERE status='ok' GROUP BY creator_id)''', (limit,)).rowcount
            self.db.execute('DELETE FROM simulated_messages WHERE at<?', (limit,))
        return removed

    # --- sections de managers, effacement du rapport ----------------------
    def manager_room(self, creator_id):
        """Le salon ou part la notification de ce createur : le sien, celui de sa plateforme, ou le commun."""
        config = self.config
        own = config.manager_channels.get(str(creator_id))
        if own:
            return own
        row = self.db.execute('SELECT platform FROM creators WHERE creator_id=?', (creator_id,)).fetchone()
        return config.manager_channels_by_platform.get(row['platform'] if row else None) or config.manager_channel

    def report_floor(self, creator_id):
        """Instant du dernier effacement pour ce createur : rien d'anterieur ne compte plus au rapport."""
        return float(self.meta('report_from:%d' % creator_id, '0'))

    def erase_report(self, now, actor, platforms=None):
        """Le manager a releve son rapport : on efface ce qui l'a nourri, et le compteur repart de `now`.

        Sont supprimes, pour les createurs vises : les episodes clos, leurs decisions, leurs envois, les
        textes simules. LES ATTENTES ENCORE OUVERTES RESTENT : les effacer les ferait redecouvrir au releve
        suivant et re-alerter. Leur depassement deja signale ne compte plus au rapport suivant.
        Rend le decompte ; inscrit au journal QUI a efface, jamais quoi.
        """
        creators = [row['creator_id'] for row in self.db.execute('SELECT creator_id, platform FROM creators')
                    if platforms is None or row['platform'] in platforms]
        counts = dict(creators=len(creators), episodes=0, decisions=0)
        with self.tx():
            for creator_id in creators:
                closed = [row['id'] for row in self.db.execute(
                    "SELECT id FROM episodes WHERE creator_id=? AND state!='open'", (creator_id,))]
                for start in range(0, len(closed), 400):
                    part = closed[start:start + 400]
                    marks = ','.join('?' * len(part))
                    self.db.execute('''DELETE FROM simulated_messages WHERE idempotency_key IN
                        (SELECT idempotency_key FROM outbox WHERE occurrence_id IN
                            (SELECT id FROM occurrences WHERE episode_id IN (%s)))''' % marks, part)
                    self.db.execute('''DELETE FROM outbox WHERE occurrence_id IN
                        (SELECT id FROM occurrences WHERE episode_id IN (%s))''' % marks, part)
                    counts['decisions'] += self.db.execute(
                        'DELETE FROM occurrences WHERE episode_id IN (%s)' % marks, part).rowcount
                    self.db.execute('DELETE FROM manager_actions WHERE episode_id IN (%s)' % marks, part)
                    counts['episodes'] += self.db.execute(
                        'DELETE FROM episodes WHERE id IN (%s)' % marks, part).rowcount
                self.db.execute('DELETE FROM coverage_gaps WHERE creator_id=? AND end<=?', (creator_id, now))
                self.db.execute('DELETE FROM assistant_alerts WHERE creator_id=? AND cleared_at IS NOT NULL',
                                (creator_id,))
                self._set_meta('report_from:%d' % creator_id, repr(now))
            # Alertes de tendance ou d'inactivite et bilans de shift : ceux des membres qui ne travaillent
            # QUE sur les createurs effaces (un chatteur a cheval sur deux sections garde les siens).
            watched = {row['creator_id'] for row in self.watched_creators()}
            for member in self.db.execute('SELECT user_id, creators FROM members').fetchall():
                attached = {a['creator_id'] for a in json.loads(member['creators'])} & watched
                if attached and attached <= set(creators):
                    self.db.execute('DELETE FROM assistant_alerts WHERE user_id=? AND creator_id IS NULL '
                                    'AND cleared_at IS NOT NULL', (member['user_id'],))
                    self.db.execute('DELETE FROM assistant_shifts WHERE user_id=? AND ended_at IS NOT NULL',
                                    (member['user_id'],))
                    self.db.execute('DELETE FROM assistant_pauses WHERE user_id=? AND ended_at IS NOT NULL',
                                    (member['user_id'],))
            self._audit(actor, 'report_erased', platforms=sorted(platforms) if platforms else 'all', **counts)
        return counts

    # --- releves ---------------------------------------------------------
    def last_ok_poll(self, creator_id):
        return self.db.execute("SELECT * FROM polls WHERE creator_id=? AND status='ok' ORDER BY started_at DESC LIMIT 1",
                               (creator_id,)).fetchone()

    def ingest(self, snapshot):
        summary = dict(opened=0, updated=0, absent=0, expired=0, skipped=0, resumed=False)
        status = 'error' if snapshot.error else 'ok' if snapshot.complete else 'partial'
        with self.tx():
            previous = self.last_ok_poll(snapshot.creator_id)
            self.db.execute('INSERT INTO polls(creator_id,started_at,finished_at,status,row_count,since,error) '
                            'VALUES (?,?,?,?,?,?,?)', (snapshot.creator_id, snapshot.started_at, snapshot.finished_at,
                                                       status, len(snapshot.rows), snapshot.since, snapshot.error))
            if status == 'error':
                return summary
            resumed = previous is None or snapshot.started_at - previous['finished_at'] > self.config.coverage_gap_seconds
            summary['resumed'] = resumed
            if resumed and previous is not None and status == 'ok':
                self.db.execute('INSERT INTO coverage_gaps(creator_id,start,end) VALUES (?,?,?)',
                                (snapshot.creator_id, previous['finished_at'], snapshot.started_at))
            anchor_low = None if resumed else previous['started_at'] - LIST_LAG
            present = set()
            for row in snapshot.rows:
                moment = row.get('last_fan_message_at')
                if moment is None or moment > snapshot.finished_at + 120:
                    # Sans heure source fiable, pas d'ancre : on compte, on n'invente pas.
                    summary['skipped'] += 1
                    continue
                present.add(row['chat_ref'])
                episode = self.db.execute("SELECT * FROM episodes WHERE creator_id=? AND chat_ref=? AND state='open'",
                                          (snapshot.creator_id, row['chat_ref'])).fetchone()
                if episode and moment > episode['last_fan_message_at'] and episode['absent_polls'] > 0:
                    # Sortie de la liste puis revenue avec un message plus recent : une reponse est
                    # passee entre deux releves. L'ancien episode se ferme, un nouveau s'ouvre.
                    self._close(episode, 'gone_unverified', snapshot.finished_at, low=episode['last_seen_at'],
                                high=snapshot.started_at, basis='estimated', evidence_wanted=1)
                    episode = None
                if episode:
                    changes = dict(last_seen_at=snapshot.started_at, unread=row.get('unread'),
                                   fan_id=row.get('fan_id') or episode['fan_id'],
                                   fan_name=row.get('fan_name') or episode['fan_name'])
                    if moment > episode['last_fan_message_at']:
                        changes.update(last_fan_message_at=moment, fan_bursts=episode['fan_bursts'] + 1)
                        if self.config.closure_evidence == 'team_messages' and episode['fan_id'] is not None:
                            # Le fan a recrit. Dans un echange vif, une reponse a pu passer entre deux
                            # releves sans que la conversation quitte la liste : on demande la preuve.
                            start = episode['last_seen_at'] - 120
                            changes.update(evidence_wanted=1,
                                           evidence_from=min(start, episode['evidence_from'] or start))
                    if episode['absent_polls']:
                        changes.update(absent_polls=0, absent_since=None)
                        self._flag(episode, 'list_flap')
                    self._update(episode['id'], **changes)
                    summary['updated'] += 1
                    continue
                mark = self.db.execute('SELECT MAX(last_fan_message_at) AS mark FROM episodes '
                                       'WHERE creator_id=? AND chat_ref=?',
                                       (snapshot.creator_id, row['chat_ref'])).fetchone()['mark']
                if mark is not None and moment <= mark:
                    # Meme message fan qu'un episode deja clos (reponse vue, ou cloture manuelle) :
                    # seul un NOUVEAU message du fan ouvre l'episode suivant.
                    continue
                self._open(snapshot.creator_id, row, anchor=moment, basis='observed', anchor_low=anchor_low,
                           seen=snapshot.started_at, flags=['seen_after_gap'] if resumed else [])
                summary['opened'] += 1
            if status != 'ok':
                return summary
            for episode in self.db.execute("SELECT * FROM episodes WHERE creator_id=? AND state='open'",
                                           (snapshot.creator_id,)).fetchall():
                if episode['chat_ref'] in present:
                    continue
                if snapshot.since is not None and episode['last_fan_message_at'] < snapshot.since:
                    # Hors de la fenetre demandee : la liste ne dit plus rien d'elle.
                    self._close(episode, 'expired', snapshot.finished_at)
                    summary['expired'] += 1
                else:
                    self._update(episode['id'], absent_polls=episode['absent_polls'] + 1,
                                 absent_since=episode['absent_since'] or snapshot.started_at)
                    summary['absent'] += 1
        return summary

    def _update(self, episode_id, **changes):
        if changes:
            self.db.execute('UPDATE episodes SET %s WHERE id=?' % ','.join(k + '=?' for k in changes),
                            (*changes.values(), episode_id))

    def _open(self, creator_id, row, *, anchor, basis, anchor_low, seen, flags, last_fan=None):
        identity = hashlib.sha256(json.dumps([self.config.agency, creator_id, row['chat_ref'], repr(anchor)]
                                             ).encode()).hexdigest()[:12]
        self.db.execute('''INSERT INTO episodes(id,creator_id,chat_ref,fan_id,fan_name,anchor_at,anchor_basis,
            anchor_low,first_seen_at,last_seen_at,last_fan_message_at,unread,state,flags)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'open',?)''',
            (identity, creator_id, row['chat_ref'], row.get('fan_id'), row.get('fan_name'), anchor, basis,
             anchor_low, seen, seen, last_fan if last_fan is not None else anchor, row.get('unread'),
             json.dumps(sorted(flags))))
        return identity

    def _close(self, episode, state, now, *, response_at=None, low=None, high=None, basis=None, author=None,
               author_basis=None, evidence_wanted=0):
        self._update(episode['id'], state=state, closed_at=now, response_at=response_at, response_low=low,
                     response_high=high, response_basis=basis, response_author=author,
                     response_author_basis=author_basis, evidence_wanted=evidence_wanted, absent_polls=0,
                     absent_since=None, evidence_from=episode['evidence_from'] if evidence_wanted else None)
        # Un rappel devenu inutile ne part pas.
        self.db.execute('''UPDATE outbox SET state='cancelled', error='episode_closed', updated_at=?
            WHERE state IN ('pending','retry') AND occurrence_id IN (SELECT id FROM occurrences WHERE episode_id=?)''',
            (now, episode['id']))
        self._correct(episode['id'], response_at, low, high)

    def _correct(self, episode_id, response_at, low, high):
        """Reponse datee au plus tard a l'echeance : le bilan le dit, meme si le rappel est parti."""
        # Toutes les decisions prises a l'echeance, envoyees ou non : un depassement compte au rapport
        # meme sans rappel, il doit donc pouvoir etre corrige de la meme facon.
        for occurrence in self.db.execute('''SELECT * FROM occurrences WHERE episode_id=?
                AND (decision IN ('send','held') OR reason IN ('recipient_not_linked','no_active_chatter',
                    'several_active_chatters','several_working_chatters','working_chatter_not_routable'))''',
                                          (episode_id,)).fetchall():
            due, correction = occurrence['due_at'], None
            if response_at is not None and response_at <= due:
                correction = 'response_before_due'
            elif response_at is None and high is not None and high <= due:
                correction = 'response_before_due'
            elif response_at is None and low is not None and low <= due:
                correction = 'response_timing_uncertain'
            self.db.execute('UPDATE occurrences SET correction=? WHERE id=?', (correction, occurrence['id']))

    # --- preuves complementaires ------------------------------------------
    def apply_detail(self, episode_id, messages, now):
        """Etat reel d'une conversation juste avant un rappel. Rend l'episode encore ouvert, ou None."""
        with self.tx():
            episode = self.episode(episode_id)
            if not episode or episode['state'] != 'open':
                return None
            dated = sorted((m for m in messages if m.get('at') is not None), key=lambda m: m['at'])
            if not dated:
                self._flag(episode, 'detail_inconclusive')
                return episode_id
            creator_side = [m for m in dated if m['from'] == 'creator']
            last_creator = creator_side[-1] if creator_side else None
            responder = next((m['sender_user_id'] for m in reversed(creator_side)
                              if m['sender_user_id'] is not None), None)
            anchor = episode['anchor_at']
            replies = [m for m in creator_side if m['at'] > anchor]
            if dated[-1]['from'] == 'creator':
                if not replies:
                    # Le detail est en retard sur la liste : on ne conclut rien.
                    self._flag(episode, 'detail_inconclusive')
                    return episode_id
                self._close(episode, 'answered', now, response_at=replies[0]['at'], basis='verified',
                            author=replies[0]['sender_user_id'],
                            author_basis='mypuls_sender' if replies[0]['sender_user_id'] is not None
                            else 'automatic_or_external')
                return None
            waiting = [m for m in dated if m['from'] == 'fan' and (last_creator is None or m['at'] > last_creator['at'])]
            if not waiting:
                # Message du fan et reponse dates de la meme seconde : l'ordre n'est pas etabli, on ne conclut rien.
                self._flag(episode, 'detail_inconclusive')
                return episode_id
            true_anchor = waiting[0]['at']
            basis = 'verified' if last_creator is not None else 'verified_window_limited'
            if replies:
                # Une reponse est passee apres notre ancre, puis le fan a recrit : deux episodes.
                first = replies[0]
                self._close(episode, 'answered', now, response_at=first['at'], basis='verified',
                            author=first['sender_user_id'],
                            author_basis='mypuls_sender' if first['sender_user_id'] is not None
                            else 'automatic_or_external')
                row = dict(chat_ref=episode['chat_ref'], fan_id=episode['fan_id'], fan_name=episode['fan_name'],
                           unread=episode['unread'])
                identity = self._open(episode['creator_id'], row, anchor=true_anchor, basis=basis, anchor_low=None,
                                      seen=max(true_anchor, episode['first_seen_at']), flags=[],
                                      last_fan=max(dated[-1]['at'], episode['last_fan_message_at']))
                self._update(identity, verified_at=now, last_responder=responder, last_seen_at=episode['last_seen_at'])
                return identity
            changes = dict(verified_at=now, last_responder=responder, anchor_basis=basis)
            if true_anchor < anchor - TOLERANCE:
                # Le fan avait ecrit plus tot que le message vu au premier releve.
                changes['anchor_at'] = true_anchor
            self._update(episode_id, **changes)
            return episode_id

    def evidence_requests(self, now):
        """Createurs dont une disparition attend sa preuve : {creator_id: debut de la fenetre}."""
        if self.config.closure_evidence != 'team_messages':
            return {}
        rows = self.db.execute('''SELECT creator_id, MIN(COALESCE(evidence_from, last_seen_at-180)) AS start
            FROM episodes WHERE fan_id IS NOT NULL AND ((state='open' AND absent_polls>0) OR evidence_wanted=1)
            GROUP BY creator_id''').fetchall()
        return {row['creator_id']: row['start'] for row in rows}

    def record_activity(self, creator_id, messages, now, complete=True):
        """Qui envoie des messages sur ce createur : c'est ce que le proprietaire appelle « travailler ».

        On ne garde que la date du dernier envoi par membre, jamais les messages.
        """
        latest, holders = {}, {}
        for message in messages:
            sender, sent = message.get('sender_user_id'), message.get('sent_at')
            if sender is not None and sent is not None:
                latest[sender] = max(sent, latest.get(sender, sent))
                fan = message.get('fan_id')
                if fan is not None and sent >= holders.get(fan, (sent, None))[0]:
                    holders[fan] = (sent, sender)
        with self.tx():
            for sender, sent in latest.items():
                self.db.execute('''INSERT INTO activity VALUES (?,?,?) ON CONFLICT(creator_id, user_id) DO UPDATE SET
                    last_sent_at=MAX(last_sent_at, excluded.last_sent_at)''', (creator_id, sender, sent))
            # Le dernier membre a avoir ecrit a un fan « tient » sa conversation (un envoi automatique n'y change rien).
            for fan, (sent, sender) in holders.items():
                self.db.execute('''INSERT INTO holders VALUES (?,?,?,?) ON CONFLICT(creator_id, fan_id) DO UPDATE SET
                    user_id=excluded.user_id, last_sent_at=excluded.last_sent_at
                    WHERE excluded.last_sent_at>=holders.last_sent_at''', (creator_id, fan, sender, sent))
            if complete:
                # Une lecture partielle ne dit pas qui travaille : on ne la date pas.
                self._set_meta('activity_at:%d' % creator_id, repr(now))
                if now - float(self.meta('holders_purged_at', '0')) >= 6 * 3600:
                    self.db.execute('DELETE FROM holders WHERE last_sent_at<?', (now - HOLDER_DAYS * 86400,))
                    self._set_meta('holders_purged_at', repr(now))

    def holder(self, episode):
        """Le membre qui tient cette conversation : le dernier de l'equipe a avoir ecrit a ce fan. None si personne.

        La lecture de la conversation (faite a l'approche du seuil) prime ; avant elle, les envois deja lus.
        """
        if episode['last_responder'] is not None:
            return episode['last_responder']
        if episode['fan_id'] is None:
            return None
        row = self.db.execute('SELECT user_id FROM holders WHERE creator_id=? AND fan_id=?',
                              (episode['creator_id'], episode['fan_id'])).fetchone()
        return row['user_id'] if row is not None else None

    def activity_since(self, creator_id):
        """Quand la lecture des envois de ce createur a abouti pour la derniere fois (ou None)."""
        value = self.meta('activity_at:%d' % creator_id)
        return float(value) if value is not None else None

    def apply_sent_messages(self, creator_id, messages, now, complete=True):
        """Messages envoyes par l'equipe : date exacte et auteur des reponses attendues."""
        by_fan = {}
        for message in messages:
            if message.get('fan_id') is not None and message.get('sent_at') is not None:
                by_fan.setdefault(message['fan_id'], []).append(message)
        closed = 0
        with self.tx():
            for episode in self.db.execute('''SELECT * FROM episodes WHERE creator_id=? AND fan_id IS NOT NULL
                    AND ((state='open' AND absent_polls>0) OR evidence_wanted=1)''', (creator_id,)).fetchall():
                if episode['state'] == 'open' and episode['absent_polls'] == 0:
                    # Toujours dans la liste, mais le fan a recrit : une reponse s'est-elle glissee avant ?
                    between = sorted((m for m in by_fan.get(episode['fan_id'], [])
                                      if episode['anchor_at'] < m['sent_at'] < episode['last_fan_message_at']),
                                     key=lambda m: m['sent_at'])
                    if between:
                        first = between[0]
                        self._close(episode, 'answered', now, response_at=first['sent_at'], basis='verified',
                                    author=first['sender_user_id'],
                                    author_basis='mypuls_sender' if first['sender_user_id'] is not None
                                    else 'automatic_or_external')
                        row = dict(chat_ref=episode['chat_ref'], fan_id=episode['fan_id'],
                                   fan_name=episode['fan_name'], unread=episode['unread'])
                        # La vraie ancre du nouvel episode est entre la derniere reponse et ce message.
                        self._open(creator_id, row, anchor=episode['last_fan_message_at'], basis='observed',
                                   anchor_low=between[-1]['sent_at'], seen=episode['last_seen_at'], flags=[])
                        closed += 1
                    elif complete:
                        self._update(episode['id'], evidence_wanted=0, evidence_from=None)
                    continue
                limit = (episode['response_high'] or now) + TOLERANCE
                replies = sorted((m for m in by_fan.get(episode['fan_id'], [])
                                  if episode['anchor_at'] < m['sent_at'] <= limit), key=lambda m: m['sent_at'])
                if not replies:
                    continue
                first = replies[0]
                self._close(episode, 'answered', episode['closed_at'] or now, response_at=first['sent_at'],
                            basis='verified', author=first['sender_user_id'],
                            author_basis='mypuls_sender' if first['sender_user_id'] is not None
                            else 'automatic_or_external')
                closed += 1
        return closed

    def finalize(self, now):
        """Clot les disparitions confirmees dont la preuve n'est pas venue a temps."""
        closed = 0
        deadline = self.config.closure_evidence_deadline_seconds
        with self.tx():
            for episode in self.db.execute("SELECT * FROM episodes WHERE state='open' AND absent_polls>=?",
                                           (self.config.absence_confirmations,)).fetchall():
                waiting_evidence = (self.config.closure_evidence != 'none' and episode['fan_id'] is not None
                                    and now - episode['absent_since'] < deadline)
                if waiting_evidence:
                    continue
                # « Repondu, ou sorti du perimetre » : MyPuls ne distingue pas, nous non plus.
                self._close(episode, 'gone_unverified', now, low=episode['last_seen_at'],
                            high=episode['absent_since'], basis='estimated')
                closed += 1
            self.db.execute('''UPDATE episodes SET evidence_wanted=0
                WHERE evidence_wanted=1 AND state!='open' AND closed_at<?''', (now - deadline,))
        return closed

    # --- seuil et decision -------------------------------------------------
    def due(self, now):
        return self.db.execute('''SELECT e.* FROM episodes e WHERE e.state='open' AND e.anchor_at+?<=?
            AND NOT EXISTS (SELECT 1 FROM occurrences o WHERE o.episode_id=e.id AND o.rule=? AND o.threshold=?)
            ORDER BY e.anchor_at''', (self.config.threshold_seconds, now, RULE, self.config.threshold_seconds)).fetchall()

    def _candidates(self, creator_id):
        excluded, roles = set(self.config.routing_excluded_users), set(self.config.routing_roles)
        result = []
        for member in self.db.execute('SELECT * FROM members WHERE present=1 AND is_owner=0').fetchall():
            if member['user_id'] in excluded:
                continue
            for attachment in json.loads(member['creators']):
                if attachment['creator_id'] == creator_id and (not roles or roles & set(attachment['roles'])):
                    result.append(member)
                    break
        return result

    def _working(self, creator_id, candidates, now):
        """Membres qui ont envoye un message sur ce createur recemment. None si on ne le sait pas."""
        if not self.config.activity_tracking:
            return None
        read_at = self.activity_since(creator_id)
        # Deux lectures manquees d'affilee : on ne sait plus qui travaille, on retombe sur la presence.
        if read_at is None or now - read_at > (2 * self.config.activity_refresh_seconds
                                               + self.config.poll_interval_seconds):
            return None
        recent = {row['user_id'] for row in self.db.execute(
            'SELECT user_id FROM activity WHERE creator_id=? AND last_sent_at>=?',
            (creator_id, now - self.config.working_window_seconds))}
        return [m for m in candidates if m['user_id'] in recent]

    def suspects(self, episode, now):
        """Pour le manager : les membres au travail sur ce createur, a defaut ceux qui y sont presents."""
        candidates = self._candidates(episode['creator_id'])
        working = self._working(episode['creator_id'], candidates, now)
        people = working if working else [m for m in candidates if m['active_now']]
        return sorted(m['user_id'] for m in people)

    def route(self, episode, now):
        """Qui prevenir. Un routage, pas une imputation : (user_id, preuve) ou (None, raison).

        MyPuls ne dit pas a qui une conversation est assignee. On regarde d'abord qui
        TRAVAILLE sur le createur (a envoye un message recemment) ; si personne n'y
        envoie rien, qui y est present.
        """
        updated = float(self.meta('members_updated_at', '0'))
        if now - updated > 3 * self.config.members_refresh_seconds:
            return None, 'members_stale'
        candidates = self._candidates(episode['creator_id'])
        working = self._working(episode['creator_id'], candidates, now)
        if working:
            if ('last_responder_active' in self.config.routing_policy and episode['last_responder'] is not None
                    and any(m['user_id'] == episode['last_responder'] for m in working)):
                return episode['last_responder'], 'last_responder_working'
            if 'single_active' in self.config.routing_policy and len(working) == 1:
                return working[0]['user_id'], 'single_working'
            # Plusieurs au travail, et rien ne dit lequel tient cette conversation : on ne designe personne.
            return None, 'several_working_chatters' if len(working) > 1 else 'working_chatter_not_routable'
        active = [m for m in candidates if m['active_now']]
        for policy in self.config.routing_policy:
            if (policy == 'last_responder_active' and episode['last_responder'] is not None
                    and any(m['user_id'] == episode['last_responder'] for m in active)):
                return episode['last_responder'], policy
            if policy == 'single_active' and len(active) == 1:
                return active[0]['user_id'], policy
        return None, 'no_active_chatter' if not active else 'several_active_chatters'

    def active_link(self, mypuls_user):
        return self.db.execute('SELECT * FROM links WHERE mypuls_user=? AND revoked_at IS NULL',
                               (mypuls_user,)).fetchone()

    def decide(self, episode_id, now):
        """Toutes les verifications d'un rappel, puis UNE occurrence. Rend le verdict."""
        config = self.config
        with self.tx():
            episode = self.episode(episode_id)
            if not episode or episode['state'] != 'open':
                return 'not_open'
            due = episode['anchor_at'] + config.threshold_seconds
            if now < due:
                return 'not_due'
            if self.db.execute('SELECT 1 FROM occurrences WHERE episode_id=? AND rule=? AND threshold=?',
                               (episode_id, RULE, config.threshold_seconds)).fetchone():
                return 'already_decided'

            def record(decision, reason, target=None, basis=None, recipient=None, rule=RULE, candidates=None):
                cursor = self.db.execute('''INSERT INTO occurrences(episode_id,rule,threshold,due_at,decided_at,
                    decision,reason,target_user,target_basis,candidates) VALUES (?,?,?,?,?,?,?,?,?,?)''',
                    (episode_id, rule, config.threshold_seconds, due, now, decision, reason, target, basis,
                     json.dumps(candidates) if candidates is not None else None))
                if decision == 'send':
                    key = ('R-' if rule == RULE else 'M-') + hashlib.sha256(json.dumps(
                        [config.agency, episode_id, rule, config.threshold_seconds]).encode()).hexdigest()[:8].upper()
                    self.db.execute('''INSERT INTO outbox(occurrence_id,idempotency_key,channel,recipient,state,
                        created_at,updated_at) VALUES (?,?,?,?,'pending',?,?)''',
                        (cursor.lastrowid, key, config.channel, recipient, now, now))
                return decision if decision != 'not_sent' else 'not_sent:' + reason

            def finish(decision, reason, target=None, basis=None, recipient=None):
                """Le depassement est etabli : la decision du rappel, PUIS la notification du manager.

                Le manager est prevenu que le chatteur le soit ou non — c'est justement quand
                personne n'est designe qu'il doit le savoir.
                """
                verdict = record(decision, reason, target, basis, recipient, candidates=people)
                where = self.manager_room(episode['creator_id'])
                if where and (people or config.manager_alert_unstaffed):
                    if config.allowed_recipients and where not in config.allowed_recipients:
                        record('held', 'recipient_not_allowed', target, basis, rule=MANAGER_RULE, candidates=people)
                    elif not self.sends_enabled():
                        record('held', 'sends_disabled', target, basis, rule=MANAGER_RULE, candidates=people)
                    else:
                        record('send', None, target, basis, where, rule=MANAGER_RULE, candidates=people)
                return verdict

            late = now > due + config.late_limit_seconds
            if episode['first_seen_at'] > due:
                # Decouvert apres le seuil (demarrage, reprise) : aucun rappel retroactif.
                return record('not_sent', 'discovered_after_threshold')
            if episode['absent_polls'] > 0:
                return 'wait:left_list'
            poll = self.last_ok_poll(episode['creator_id'])
            fresh = (poll is not None and now - poll['finished_at'] <= config.freshness_seconds
                     and episode['last_seen_at'] >= poll['started_at'])
            if not fresh:
                return record('not_sent', 'coverage_stale') if late else 'wait:coverage_stale'
            if config.precheck == 'fan_messages' and (episode['verified_at'] is None
                                                     or now - episode['verified_at'] > config.freshness_seconds):
                return record('not_sent', 'precheck_unavailable') if late else 'need_precheck'
            if late:
                return record('not_sent', 'late')
            target, basis = self.route(episode, now)
            people = self.suspects(episode, now)
            recipient = None
            if target is not None:
                link = self.active_link(target)
                if config.chatter_channel:
                    # Salon commun : l'alerte y part toujours, la liaison ne sert qu'a mentionner le chatteur.
                    recipient = config.chatter_channel
                elif link is None:
                    return finish('not_sent', 'recipient_not_linked', target, basis)
                else:
                    recipient = link['recipient']
            else:
                recipient = config.team_channels.get(str(episode['creator_id']))
                if recipient is None and config.chatter_channel and people:
                    # Plusieurs chatteurs sur le modele : on le dit dans leur salon, sans designer personne.
                    recipient = config.chatter_channel
                if recipient is None:
                    # Personne d'identifiable : « a verifier » dans le bilan, sans rappel nominatif.
                    return finish('not_sent', basis)
                basis = 'team_channel:' + basis
            if config.allowed_recipients and recipient not in config.allowed_recipients:
                return finish('held', 'recipient_not_allowed', target, basis)
            if not self.sends_enabled():
                return finish('held', 'sends_disabled', target, basis)
            return finish('send', None, target, basis, recipient)

    # --- manager -----------------------------------------------------------
    def grant_manager(self, actor, creators='*', by='local-admin'):
        """Administration locale de confiance, pas une API ouverte."""
        with self.tx():
            self.db.execute('''INSERT INTO managers VALUES (?,?,?,NULL) ON CONFLICT(actor) DO UPDATE SET
                creators=excluded.creators, granted_at=excluded.granted_at, revoked_at=NULL''',
                (actor, json.dumps(creators), self.clock()))
            self._audit(by, 'manager_granted', subject=actor, creators=creators)

    def revoke_manager(self, actor, by='local-admin'):
        with self.tx():
            self.db.execute('UPDATE managers SET revoked_at=? WHERE actor=? AND revoked_at IS NULL',
                            (self.clock(), actor))
            self._audit(by, 'manager_revoked', subject=actor)

    def is_manager(self, actor, creator_id=None):
        row = self.db.execute('SELECT creators FROM managers WHERE actor=? AND revoked_at IS NULL', (actor,)).fetchone()
        if not row:
            return False
        scope = json.loads(row['creators'])
        return scope == '*' or creator_id is None or creator_id in scope

    def _require_manager(self, actor, creator_id, action):
        if not self.is_manager(actor, creator_id):
            with self.tx():
                self._audit(actor, 'refused', attempted=action, creator=creator_id)
            raise PermissionError('manager_required')

    def close_no_reply(self, actor, episode_id, reason, action_id):
        """« Clore sans reponse necessaire ». Ne ferme que cet episode, une seule fois."""
        if reason not in CLOSE_REASONS:
            raise ValueError('invalid_reason')
        facts = json.dumps(dict(episode=episode_id, actor=actor, kind='close_no_reply', reason=reason), sort_keys=True)
        episode = self.episode(episode_id)
        if episode is None:
            raise LookupError('episode_unknown')
        self._require_manager(actor, episode['creator_id'], 'close_no_reply')
        with self.tx():
            previous = self.db.execute('SELECT facts FROM manager_actions WHERE action_id=?', (action_id,)).fetchone()
            if previous:
                if previous['facts'] != facts:
                    raise ValueError('action_identity_conflict')
                return 'duplicate'
            episode = self.episode(episode_id)
            if episode['state'] != 'open':
                # Bouton perime : l'episode vise est deja clos, le suivant n'est pas touche.
                raise ValueError('episode_not_open')
            now = self.clock()
            self._close(episode, 'closed_manual', now)
            self.db.execute('INSERT INTO manager_actions VALUES (?,?,?,?,?,?,?)',
                            (action_id, episode_id, actor, 'close_no_reply', reason, now, facts))
            self._audit(actor, 'close_no_reply', episode=episode_id, reason=reason)
            return 'applied'

    def link(self, actor, mypuls_user, recipient, method='manager_confirmation'):
        """Liaison de routage, revocable. Ne donne aucun droit d'acces."""
        self._require_manager(actor, None, 'link')
        with self.tx():
            if not self.db.execute('SELECT 1 FROM members WHERE user_id=?', (mypuls_user,)).fetchone():
                # On ne lie qu'un compte reellement observe dans l'equipe, jamais un numero saisi au hasard.
                raise LookupError('member_not_observed')
            now = self.clock()
            self.db.execute('UPDATE links SET revoked_at=?, revoked_by=? WHERE mypuls_user=? AND revoked_at IS NULL',
                            (now, actor, mypuls_user))
            self.db.execute('INSERT INTO links(mypuls_user,recipient,method,actor,created_at) VALUES (?,?,?,?,?)',
                            (mypuls_user, recipient, method, actor, now))
            self._audit(actor, 'link_created', mypuls_user=mypuls_user, method=method)

    def unlink(self, actor, mypuls_user):
        self._require_manager(actor, None, 'unlink')
        with self.tx():
            self.db.execute('UPDATE links SET revoked_at=?, revoked_by=? WHERE mypuls_user=? AND revoked_at IS NULL',
                            (self.clock(), actor, mypuls_user))
            self._audit(actor, 'link_revoked', mypuls_user=mypuls_user)
