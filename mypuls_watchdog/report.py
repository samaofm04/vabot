"""Bilan manager : agrege depuis la base, dans le fuseau de l'agence.

Trois choses restent separees : le temps d'attente de la conversation, l'auteur
de la reponse quand MyPuls le donne, et les rappels. Aucune ne vaut sanction.
"""
from datetime import datetime
import json
from statistics import median
from zoneinfo import ZoneInfo

from .engine import RULE


REASONS = {
    'discovered_after_threshold': 'découvert après le seuil (démarrage ou reprise)',
    'coverage_stale': 'couverture interrompue au moment du seuil',
    'precheck_unavailable': 'vérification préalable impossible',
    'late': 'seuil dépassé depuis trop longtemps',
    'no_active_chatter': 'aucun chatteur actif sur ce modèle',
    'several_active_chatters': 'plusieurs chatteurs actifs, responsable non identifiable',
    'members_stale': "liste des membres de l'équipe trop ancienne",
    'recipient_not_linked': 'chatteur identifié mais compte de messagerie non lié',
    'sends_disabled': 'envois coupés',
    'recipient_not_allowed': 'destinataire hors de la liste de test',
}
CLOSE_LABELS = {'no_reply_required': 'aucune réponse nécessaire', 'resolved_elsewhere': 'résolu ailleurs',
                'test_complete': 'fin de test'}


def duration(seconds):
    minutes = int(max(0, seconds) // 60)
    if minutes < 60:
        return '%d min' % minutes
    return '%d h %02d' % divmod(minutes, 60)


def member_label(engine, user_id, creator_id=None):
    row = engine.db.execute('SELECT creators FROM members WHERE user_id=?', (user_id,)).fetchone()
    if not row:
        return 'ancien membre n° %d' % user_id
    attachments = json.loads(row['creators'])
    for attachment in attachments:
        if attachment['creator_id'] == creator_id and attachment['pseudo']:
            return attachment['pseudo']
    return next((a['pseudo'] for a in attachments if a['pseudo']), 'membre n° %d' % user_id)


def build(engine, start, end, now):
    db = engine.db
    threshold = engine.config.threshold_seconds
    creators, chatters = [], {}
    known = {row['creator_id']: row for row in db.execute('SELECT * FROM creators')}
    ids = sorted({row['creator_id'] for row in db.execute('SELECT DISTINCT creator_id FROM polls')}
                 | {row['creator_id'] for row in engine.watched_creators()})
    for creator_id in ids:
        info = known.get(creator_id)
        episodes = db.execute('''SELECT * FROM episodes WHERE creator_id=? AND anchor_at<?
            AND (state='open' OR closed_at>=?) ORDER BY anchor_at''', (creator_id, end, start)).fetchall()
        counts = dict(open=0, answered=0, gone_unverified=0, closed_manual=0, expired=0)
        delays, opened, manual, uncertain = [], [], [], 0
        reminders = dict(delivered=0, pending=0, failed=0, uncertain=0, cancelled=0, held=0, corrected=0)
        not_sent = {}
        for episode in episodes:
            counts[episode['state']] += 1
            flags = json.loads(episode['flags'])
            if flags or episode['state'] == 'gone_unverified':
                uncertain += 1
            if episode['state'] == 'answered':
                wait = episode['response_at'] - episode['anchor_at']
                delays.append(wait)
                author = episode['response_author']
                if author is not None:
                    entry = chatters.setdefault(author, dict(answered=[], reminders=0, creators=set()))
                    entry['answered'].append(wait)
                    entry['creators'].add(creator_id)
            occurrence = db.execute('''SELECT o.*, x.state AS delivery, x.error AS delivery_error FROM occurrences o
                LEFT JOIN outbox x ON x.occurrence_id=o.id WHERE o.episode_id=? AND o.rule=?''',
                (episode['id'], RULE)).fetchone()
            label = None
            if occurrence:
                if occurrence['decision'] == 'send':
                    state = {'retry': 'pending', 'sending': 'uncertain'}.get(occurrence['delivery'], occurrence['delivery'])
                    reminders[state] += 1
                    label = {'delivered': 'rappel livré', 'pending': 'rappel en file', 'failed': 'rappel en échec',
                             'uncertain': 'rappel incertain', 'cancelled': 'rappel annulé'}[state]
                    if occurrence['correction']:
                        reminders['corrected'] += 1
                    if state == 'delivered' and occurrence['target_user'] is not None:
                        chatters.setdefault(occurrence['target_user'], dict(answered=[], reminders=0, creators=set()))
                        chatters[occurrence['target_user']]['reminders'] += 1
                        chatters[occurrence['target_user']]['creators'].add(creator_id)
                elif occurrence['decision'] == 'held':
                    reminders['held'] += 1
                    label = 'rappel retenu : ' + REASONS.get(occurrence['reason'], occurrence['reason'])
                else:
                    not_sent[occurrence['reason']] = not_sent.get(occurrence['reason'], 0) + 1
                    label = 'à vérifier : ' + REASONS.get(occurrence['reason'], occurrence['reason'])
            if episode['state'] == 'open':
                opened.append(dict(id=episode['id'], fan=episode['fan_name'], anchor_at=episode['anchor_at'],
                                   waited=now - episode['anchor_at'], reminder=label, flags=flags,
                                   leaving=episode['absent_polls'] > 0))
            if episode['state'] == 'closed_manual':
                action = db.execute('SELECT * FROM manager_actions WHERE episode_id=? ORDER BY at DESC LIMIT 1',
                                    (episode['id'],)).fetchone()
                manual.append(dict(id=episode['id'], at=episode['closed_at'], actor=action['actor'] if action else None,
                                   reason=action['reason'] if action else None,
                                   waited=episode['closed_at'] - episode['anchor_at']))
        last_ok = engine.last_ok_poll(creator_id)
        last_any = db.execute('SELECT * FROM polls WHERE creator_id=? ORDER BY started_at DESC LIMIT 1',
                              (creator_id,)).fetchone()
        first_ok = db.execute("SELECT MIN(started_at) AS at FROM polls WHERE creator_id=? AND status='ok'",
                              (creator_id,)).fetchone()['at']
        gaps = [(row['start'], row['end']) for row in db.execute(
            'SELECT * FROM coverage_gaps WHERE creator_id=? AND end>? AND start<? ORDER BY start',
            (creator_id, start, end))]
        if last_ok is not None and now - last_ok['finished_at'] > engine.config.coverage_gap_seconds and now <= end:
            gaps.append((last_ok['finished_at'], None))       # trou en cours
        creators.append(dict(
            creator_id=creator_id, pseudo=info['pseudo'] if info and info['pseudo'] else 'Modèle %d' % creator_id,
            platform=info['platform'] if info else None, counts=counts, total=len(episodes),
            delays=dict(count=len(delays), median=median(delays) if delays else None,
                        longest=max(delays) if delays else None,
                        over_threshold=sum(1 for d in delays if d > threshold)),
            open=sorted(opened, key=lambda e: e['anchor_at']), manual=manual, reminders=reminders, not_sent=not_sent,
            uncertain=uncertain, last_ok=last_ok['finished_at'] if last_ok else None,
            last_error=last_any['error'] if last_any and last_any['status'] == 'error' else None,
            observed_since=first_ok, gaps=gaps))
    people = []
    for user_id, entry in chatters.items():
        creator_id = next(iter(entry['creators']), None)
        people.append(dict(user_id=user_id, label=member_label(engine, user_id, creator_id),
                           linked=engine.active_link(user_id) is not None, answered=len(entry['answered']),
                           median=median(entry['answered']) if entry['answered'] else None,
                           reminders=entry['reminders']))
    people.sort(key=lambda p: (-p['answered'], p['label']))
    return dict(start=start, end=end, now=now, threshold=threshold, sends_enabled=engine.sends_enabled(),
                channel=engine.config.channel, creators=creators, chatters=people)


def render(report, timezone_name='Europe/Paris', show_fan_names=True, open_limit=15):
    zone = ZoneInfo(timezone_name)

    def clock(seconds, with_day=False):
        moment = datetime.fromtimestamp(seconds, zone)
        text = '%d h %02d' % (moment.hour, moment.minute)
        return moment.strftime('%d/%m ') + text if with_day else text

    lines = ['Bilan Watchdog · %s → %s (%s)' % (clock(report['start'], True), clock(min(report['end'], report['now']), True),
                                                timezone_name),
             'Seuil du rappel : %s · Canal : %s · Envois : %s' % (
                 duration(report['threshold']), report['channel'], 'actifs' if report['sends_enabled'] else 'COUPÉS')]
    for creator in report['creators']:
        counts, reminders = creator['counts'], creator['reminders']
        lines.append('')
        lines.append('■ %s' % creator['pseudo'])
        if creator['last_ok'] is None:
            lines.append('  Aucune observation réussie%s.' % (' (dernière erreur : %s)' % creator['last_error']
                                                              if creator['last_error'] else ''))
        else:
            lines.append('  Dernière observation à %s%s.' % (
                clock(creator['last_ok']), ' · erreur en cours : %s' % creator['last_error'] if creator['last_error'] else ''))
        if creator['observed_since'] is not None and creator['observed_since'] > report['start']:
            lines.append('  Observation commencée à %s : rien n\'est connu avant.' % clock(creator['observed_since'], True))
        for start, end in creator['gaps']:
            lines.append('  Couverture interrompue de %s à %s.' % (clock(start), clock(end) if end else 'maintenant'))
        lines.append('  Sur %d épisode(s) : %d répondu(s), %d clos sans réponse nécessaire, %d ouvert(s), '
                     '%d sorti(s) de la liste sans preuve de réponse, %d hors fenêtre.' % (
                         creator['total'], counts['answered'], counts['closed_manual'], counts['open'],
                         counts['gone_unverified'], counts['expired']))
        delays = creator['delays']
        if delays['count']:
            lines.append('  Délais de réponse vérifiés : médiane %s, plus long %s, %d au-delà du seuil.' % (
                duration(delays['median']), duration(delays['longest']), delays['over_threshold']))
        lines.append('  Rappels : %d livré(s), %d en file, %d en échec, %d incertain(s), %d annulé(s), %d retenu(s).' % (
            reminders['delivered'], reminders['pending'], reminders['failed'], reminders['uncertain'],
            reminders['cancelled'], reminders['held']))
        if reminders['corrected']:
            lines.append('  %d rappel(s) à corriger : la réponse datait d\'avant l\'échéance ou reste incertaine.'
                         % reminders['corrected'])
        for reason, count in sorted(creator['not_sent'].items()):
            lines.append('  À vérifier sans rappel nominatif : %d · %s.' % (count, REASONS.get(reason, reason)))
        if creator['uncertain']:
            lines.append('  %d cas incertain(s) (données incomplètes).' % creator['uncertain'])
        for episode in creator['open'][:open_limit]:
            name = episode['fan'] if show_fan_names and episode['fan'] else 'conversation'
            extra = [episode['reminder']] if episode['reminder'] else []
            if episode['leaving']:
                extra.append('sortie de la liste en cours de confirmation')
            lines.append('  ⏳ E-%s · %s · attend depuis %s (depuis %s)%s' % (
                episode['id'][:6].upper(), name, duration(episode['waited']), clock(episode['anchor_at']),
                ' · ' + ' · '.join(extra) if extra else ''))
        if len(creator['open']) > open_limit:
            lines.append('  … et %d autre(s) attente(s) ouverte(s), plus récentes.' % (len(creator['open']) - open_limit))
        for action in creator['manual'][-open_limit:]:
            lines.append('  ✔ E-%s · clos à %s par %s (%s) après %s d\'attente.' % (
                action['id'][:6].upper(), clock(action['at']), action['actor'],
                CLOSE_LABELS.get(action['reason'], action['reason']), duration(action['waited'])))
    if report['chatters']:
        lines.append('')
        lines.append('Par chatteur (auteur donné par MyPuls ; ce n\'est pas une évaluation individuelle)')
        for person in report['chatters']:
            lines.append('  %s%s : %d réponse(s)%s, %d rappel(s) reçu(s).' % (
                person['label'], '' if person['linked'] else ' (non lié)', person['answered'],
                ' · médiane %s' % duration(person['median']) if person['median'] is not None else '',
                person['reminders']))
    if not report['creators']:
        lines.append('Aucun modèle observé pour le moment.')
    return '\n'.join(lines)
