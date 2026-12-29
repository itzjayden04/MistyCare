
"""
AIstyCARE Database Package
"""

from database.database import (
    Base,
    engine,
    SessionLocal,
    DatabaseManager,
    initialize_database
)

from database.models import (
    ModelBase,
    TimestampMixin
)

from database.session_manager import (
    transactional_session,
    managed_session
)

from database.repository import BaseRepository

# Import schema models so they are registered
# with SQLAlchemy metadata.
from database.schema import (
    Conversation,
    ConversationMessage,
    MemoryEntry,
    Reminder,
    ReminderEvent,
    SafetyEvent,
    SafetyEventAudit,
    MonthlyReport,
    DataManagementAudit,
    QuietHoursSetting,
    CommunicationStyleSetting,
    ProactiveEngagementSetting,
    ProactiveEngagementEvent,
    PatrolConfiguration,
    FamiliarPerson,
    SafetyEscalation,
    SafetyContactAttempt,
    NightMonitoringSetting,
    TopicPreferenceSetting,
    DiagnosticEvent,
    RuntimeSession,
    MaintenanceEvent,
)


__all__ = [

    "Base",

    "engine",

    "SessionLocal",

    "DatabaseManager",

    "initialize_database",

    "ModelBase",

    "TimestampMixin",

    "transactional_session",

    "managed_session",

    "BaseRepository",

    "Conversation",

    "ConversationMessage",

    "MemoryEntry",

    "Reminder",

    "ReminderEvent",

    "SafetyEvent",

    "SafetyEventAudit",

    "MonthlyReport",

    "DataManagementAudit",

    "QuietHoursSetting",

    "CommunicationStyleSetting",

    "ProactiveEngagementSetting",

    "ProactiveEngagementEvent",

    "PatrolConfiguration",

    "FamiliarPerson",

    "SafetyEscalation",

    "SafetyContactAttempt",

    "NightMonitoringSetting",

    "TopicPreferenceSetting",

    "DiagnosticEvent",

    "RuntimeSession",

    "MaintenanceEvent",

]
