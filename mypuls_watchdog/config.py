"""Reglages d'une instance mono-agence. Aucun secret ici : les cles vivent ailleurs."""
from dataclasses import dataclass, field, fields
import json
from pathlib import Path


@dataclass
class Config:
    agency: str = 'agence'
    timezone: str = 'Europe/Paris'
    # Premier rappel a 7 minutes depuis l'ancre. Decision du proprietaire, reglable.
    threshold_seconds: int = 420
    # Second seuil (escalade manager) : desactive tant que le proprietaire n'a pas choisi.
    escalation_seconds: int | None = None
    # MyPuls recalcule la liste « sans reponse » toutes les 45 s au plus et la
    # prevoit pour un appel toutes les 1 a 5 minutes par createur.
    poll_interval_seconds: int = 60
    tick_seconds: int = 15
    freshness_seconds: int = 150
    coverage_gap_seconds: int = 200
    late_limit_seconds: int = 180
    window_hours: int = 24
    # Une disparition de la liste ne cloture qu'apres N releves complets d'affilee.
    absence_confirmations: int = 2
    closure_evidence: str = 'team_messages'        # ou 'none'
    closure_evidence_deadline_seconds: int = 600
    precheck: str = 'fan_messages'                 # ou 'list_only'
    routing_policy: list = field(default_factory=lambda: ['last_responder_active', 'single_active'])
    routing_roles: list = field(default_factory=list)          # vide = tous les membres non proprietaires
    routing_excluded_users: list = field(default_factory=list)
    creators: list | None = None                   # None = tous les createurs actifs du perimetre
    excluded_creators: list = field(default_factory=list)
    team_channels: dict = field(default_factory=dict)          # {"<creator_id>": "channel:<id>"}
    # Salon commun des chatteurs (decision du proprietaire) : chaque alerte y est postee, avec une mention
    # du chatteur s'il est lie a un compte Discord. Sans ce salon : message prive au chatteur lie.
    chatter_channel: str | None = None
    # Ou le manager recoit chaque depassement : un salon pour tous, ou un par createur.
    manager_channel: str | None = None
    manager_channels: dict = field(default_factory=dict)       # {"<creator_id>": "channel:<id>"}
    # Une section de managers par plateforme (decision du proprietaire) : {"mym": "channel:<id>", "onlyfans": ...}.
    # Ordre de choix : le salon du createur, sinon celui de sa plateforme, sinon le salon commun.
    manager_channels_by_platform: dict = field(default_factory=dict)
    # Le proprietaire veut suivre les chatteurs « pendant qu'ils travaillent » : un modele sans personne
    # dessus (la nuit, par exemple) compte au rapport mais ne sonne pas chez le manager.
    manager_alert_unstaffed: bool = False
    # « Au travail » = a envoye un message sur ce createur dans cette fenetre (definition du proprietaire).
    activity_tracking: bool = True
    working_window_seconds: int = 900
    # Une lecture des envois par createur toutes les deux minutes suffit pour une fenetre d'un quart d'heure,
    # et coute moitie moins d'appels qu'une lecture a chaque releve.
    activity_refresh_seconds: int = 120
    reminder_shows_fan_name: bool = True
    # --- L'assistant du chatteur (extension du navigateur) ---
    assistant_trend_window_seconds: int = 1800     # « ces trente dernieres minutes »
    assistant_trend_exceeded: int = 3              # depassements dans la fenetre : le temps de reponse « n'est pas bon »
    assistant_idle_seconds: int = 600              # sans message envoye, avec des attentes : alerte d'inactivite
    assistant_shift_lost_seconds: int = 1200       # extension muette : le shift est clos a sa derniere nouvelle
    assistant_code_hours: int = 48                 # sans effet depuis le 22/12 (codes permanents) ; garde pour les reglages deja ecrits
    assistant_old_wait_seconds: int = 86400        # une attente plus vieille est rangee a part, sans alerte
    assistant_free_alert_gap_seconds: int = 1800   # subs non pris : UNE alerte, au plus une par demi-heure
    assistant_assignment_ttl_seconds: int = 86400  # une assignation lue dans MyPuls et jamais revue : oubliee
    assistant_watching_seconds: int = 180          # le modele affiche : vrai tant que l'extension le redit
    assistant_live_wait_seconds: int = 240         # un fan vu ecrire en direct : montre en attendant que l'API le confirme
    assistant_live_reply_seconds: int = 300        # une reponse vue en direct : l'attente est cachee en attendant l'API
    assistant_list_fresh_seconds: int = 600        # liste d'un modele lue depuis moins longtemps : ses assignations sont sues
    # 0 : les pauses d'ecriture ne sont pas suivies (decision du proprietaire, 18/12 : « il n'y a pas vraiment de
    # pauses », un chatteur qui s'eloigne previent son manager et des collegues prennent le relais). Une duree
    # en secondes (120) remet l'alerte « tu n'ecris plus » et le decompte des pauses.
    assistant_quiet_seconds: int = 0
    assistant_long_pause_seconds: int = 300        # une pause d'ecriture de cette duree est signalee au manager
    assistant_score_bad_percent: int = 80          # note (reponses a temps, en %) sous laquelle le rythme est « trop lent »...
    assistant_score_bad_slow: int = 2              # ... a partir de ce nombre de reponses lentes
    channel: str = 'simulation'                    # 'simulation' ou 'discord'
    # Tant que cette liste n'est pas vide, aucun envoi ne part vers un autre destinataire.
    allowed_recipients: list = field(default_factory=list)
    max_requests_per_minute: int = 50
    members_refresh_seconds: int = 120
    creators_refresh_seconds: int = 900
    delivery_max_attempts: int = 3

    def validate(self):
        if self.closure_evidence not in {'team_messages', 'none'}:
            raise ValueError('closure_evidence')
        if self.precheck not in {'fan_messages', 'list_only'}:
            raise ValueError('precheck')
        if self.channel not in {'simulation', 'discord'}:
            raise ValueError('channel')
        if not set(self.routing_policy) <= {'last_responder_active', 'single_active'}:
            raise ValueError('routing_policy')
        for name in ('threshold_seconds', 'poll_interval_seconds', 'tick_seconds', 'freshness_seconds',
                     'coverage_gap_seconds', 'late_limit_seconds', 'window_hours', 'absence_confirmations',
                     'max_requests_per_minute', 'working_window_seconds', 'activity_refresh_seconds',
                     'assistant_trend_window_seconds', 'assistant_trend_exceeded', 'assistant_idle_seconds',
                     'assistant_shift_lost_seconds', 'assistant_code_hours',
                     'assistant_old_wait_seconds', 'assistant_free_alert_gap_seconds',
                     'assistant_assignment_ttl_seconds', 'assistant_watching_seconds',
                     'assistant_live_wait_seconds', 'assistant_live_reply_seconds',
                     'assistant_list_fresh_seconds', 'assistant_long_pause_seconds',
                     'assistant_score_bad_percent', 'assistant_score_bad_slow'):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise ValueError(name)
        if type(self.assistant_quiet_seconds) is not int or self.assistant_quiet_seconds < 0:
            raise ValueError('assistant_quiet_seconds')       # 0 : les pauses d'ecriture ne sont pas suivies
        if self.escalation_seconds is not None and self.escalation_seconds <= self.threshold_seconds:
            raise ValueError('escalation_seconds')
        return self


def load(path):
    """Un reglage inconnu est refuse : une faute de frappe ne doit pas passer pour un reglage applique."""
    path = Path(path)
    if not path.exists():
        return Config().validate()
    data = json.loads(path.read_text(encoding='utf-8'))
    known = {f.name for f in fields(Config)}
    unknown = set(data) - known
    if unknown:
        raise ValueError('reglage inconnu : ' + ', '.join(sorted(unknown)))
    return Config(**data).validate()


def save(path, config):
    from dataclasses import asdict
    path = Path(path)
    temporary = path.with_suffix('.pending')
    text = json.dumps(asdict(config), ensure_ascii=False, indent=2)
    temporary.write_text(text, encoding='utf-8')         # fichier voisin, puis remplacement : jamais de reglages tronques
    temporary.replace(path)
