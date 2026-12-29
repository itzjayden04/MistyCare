
"""
AIstyCARE - Persistent Memory Database Schema

Defines foundational database entities:

1. Conversation
2. ConversationMessage
3. MemoryEntry
"""

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    ForeignKey,
    Index,
    DateTime,
    Float
)

from sqlalchemy.orm import relationship

from database.models import ModelBase


# ==========================================
# CONVERSATION MODEL
# ==========================================

class Conversation(ModelBase):

    """
    Represents a conversation session.
    """

    __tablename__ = "mistycare_conversations"

    title = Column(
        String(200),
        nullable=True
    )

    status = Column(
        String(50),
        nullable=False,
        default="ACTIVE"
    )

    messages = relationship(
        "ConversationMessage",
        back_populates="conversation",
        cascade="all, delete-orphan"
    )


# ==========================================
# CONVERSATION MESSAGE MODEL
# ==========================================

class ConversationMessage(ModelBase):

    """
    Represents a message within a conversation.
    """

    __tablename__ = "mistycare_messages"

    conversation_id = Column(
        Integer,
        ForeignKey(
            "mistycare_conversations.id",
            ondelete="CASCADE"
        ),
        nullable=False
    )

    role = Column(
        String(50),
        nullable=False
    )

    content = Column(
        Text,
        nullable=False
    )

    conversation = relationship(
        "Conversation",
        back_populates="messages"
    )


# ==========================================
# PERSISTENT MEMORY MODEL
# ==========================================

class MemoryEntry(ModelBase):

    """
    Represents a persistent memory entry.

    Memory entries can be categorized and
    enabled or disabled.
    """

    __tablename__ = "mistycare_memory_entries"

    category = Column(
        String(100),
        nullable=False,
        default="GENERAL"
    )

    content = Column(
        Text,
        nullable=False
    )

    source = Column(
        String(100),
        nullable=True
    )

    is_active = Column(
        Boolean,
        nullable=False,
        default=True
    )


# ==========================================
# REMINDER MODEL
# ==========================================

class Reminder(ModelBase):
    """A scheduled companion reminder and its latest delivery state."""

    __tablename__ = "mistycare_reminders"

    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    recurrence = Column(String(20), nullable=False, default="NONE")
    kind = Column(String(20), nullable=False, default="GENERAL")
    priority = Column(Integer, nullable=False, default=3)
    requires_presence = Column(Boolean, nullable=False, default=False)
    status = Column(String(20), nullable=False, default="ACTIVE")
    delivery_status = Column(String(20), nullable=False, default="PENDING")
    delivery_attempts = Column(Integer, nullable=False, default=0)
    next_attempt_at = Column(DateTime(timezone=True), nullable=True)
    last_dispatched_at = Column(DateTime(timezone=True), nullable=True)
    latest_acknowledgement = Column(String(20), nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    events = relationship(
        "ReminderEvent",
        back_populates="reminder",
        cascade="all, delete-orphan",
        order_by="ReminderEvent.id.asc()",
    )


class ReminderEvent(ModelBase):
    """Audit record for reminder lifecycle actions, excluding message text."""

    __tablename__ = "mistycare_reminder_events"

    reminder_id = Column(
        Integer,
        ForeignKey("mistycare_reminders.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type = Column(String(40), nullable=False)
    details = Column(String(500), nullable=True)
    reminder = relationship("Reminder", back_populates="events")


# ==========================================
# SAFETY EVENT MODELS
# ==========================================

class SafetyEvent(ModelBase):
    """A safety observation awaiting review; creation never confirms an emergency."""

    __tablename__ = "mistycare_safety_events"

    event_type = Column(String(80), nullable=False)
    severity = Column(String(20), nullable=False, default="LOW")
    confidence = Column(Float, nullable=False)
    source = Column(String(100), nullable=False)
    details = Column(Text, nullable=True)
    observed_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(30), nullable=False, default="NEEDS_REVIEW")
    review_outcome = Column(String(30), nullable=True)
    reviewed_by = Column(String(100), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    audit_entries = relationship(
        "SafetyEventAudit",
        back_populates="safety_event",
        cascade="all, delete-orphan",
        order_by="SafetyEventAudit.id.asc()",
    )


class SafetyEventAudit(ModelBase):
    """Append-only record of human review and event lifecycle changes."""

    __tablename__ = "mistycare_safety_event_audit"

    safety_event_id = Column(
        Integer,
        ForeignKey("mistycare_safety_events.id", ondelete="CASCADE"),
        nullable=False,
    )
    action = Column(String(40), nullable=False)
    actor = Column(String(100), nullable=True)
    note = Column(String(500), nullable=True)
    safety_event = relationship("SafetyEvent", back_populates="audit_entries")


class SafetyEscalation(ModelBase):
    """Human-requested simulation queue record linked to a reviewed event."""

    __tablename__ = "mistycare_safety_escalations"

    safety_event_id = Column(
        Integer,
        ForeignKey("mistycare_safety_events.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    priority = Column(Integer, nullable=False)
    status = Column(String(40), nullable=False, default="QUEUED_SIMULATION")
    attempt_count = Column(Integer, nullable=False, default=0)
    last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    acknowledged_by = Column(String(100), nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)


class SafetyContactAttempt(ModelBase):
    """Metadata-only simulated attempt to a symbolic contact slot."""

    __tablename__ = "mistycare_safety_contact_attempts"

    escalation_id = Column(
        Integer,
        ForeignKey("mistycare_safety_escalations.id", ondelete="CASCADE"),
        nullable=False,
    )
    contact_slot = Column(String(30), nullable=False)
    channel = Column(String(10), nullable=False)
    result = Column(String(30), nullable=False)
    actor = Column(String(100), nullable=False)


# ==========================================
# MONTHLY REPORT MODEL
# ==========================================

class MonthlyReport(ModelBase):
    """Stored, aggregated report payload for one calendar month."""

    __tablename__ = "mistycare_monthly_reports"

    year = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)
    report_json = Column(Text, nullable=False)
    includes_ai_summary = Column(Boolean, nullable=False, default=False)

    __table_args__ = (
        Index("uq_mistycare_monthly_report_period", "year", "month", unique=True),
    )


class DataManagementAudit(ModelBase):
    """Metadata-only audit entry for user data exports and mutations."""

    __tablename__ = "mistycare_data_management_audit"

    action = Column(String(40), nullable=False)
    entity_type = Column(String(40), nullable=False)
    entity_id = Column(Integer, nullable=True)
    actor = Column(String(40), nullable=False, default="LOCAL_API")


class QuietHoursSetting(ModelBase):
    """Persisted user-selected local quiet-hours window."""

    __tablename__ = "mistycare_quiet_hours_settings"

    enabled = Column(Boolean, nullable=False, default=False)
    start_local = Column(String(5), nullable=False, default="22:00")
    end_local = Column(String(5), nullable=False, default="07:00")


class CommunicationStyleSetting(ModelBase):
    """Explicit, allowlisted communication adaptations for companion replies."""

    __tablename__ = "mistycare_communication_style_settings"

    enabled = Column(Boolean, nullable=False, default=False)
    tone = Column(String(20), nullable=False, default="WARM")
    verbosity = Column(String(20), nullable=False, default="STANDARD")


class TopicPreferenceSetting(ModelBase):
    """Opt-in topic tags for contextual conversation adaptation."""

    __tablename__ = "mistycare_topic_preference_settings"

    enabled = Column(Boolean, nullable=False, default=False)
    topics_json = Column(Text, nullable=False, default="[]")


class ProactiveEngagementSetting(ModelBase):
    """Persisted user opt-in and rate policy for gentle companion check-ins."""

    __tablename__ = "mistycare_proactive_engagement_settings"

    enabled = Column(Boolean, nullable=False, default=False)
    interval_minutes = Column(Integer, nullable=False, default=240)
    daily_limit = Column(Integer, nullable=False, default=2)
    start_local = Column(String(5), nullable=False, default="10:00")
    end_local = Column(String(5), nullable=False, default="20:00")


class ProactiveEngagementEvent(ModelBase):
    """Metadata-only record of an attempted or dispatched check-in."""

    __tablename__ = "mistycare_proactive_engagement_events"

    event_type = Column(String(40), nullable=False, default="GENTLE_CHECK_IN")
    status = Column(String(20), nullable=False, default="CLAIMED")


class PatrolConfiguration(ModelBase):
    """Persisted patrol zone and schedule definitions; no sensor observations."""

    __tablename__ = "mistycare_patrol_configuration"

    zones_json = Column(Text, nullable=False, default="[]")
    schedule_json = Column(Text, nullable=False, default="[]")


class NightMonitoringSetting(ModelBase):
    """Persisted local night-monitoring window and review recommendation policy."""

    __tablename__ = "mistycare_night_monitoring_settings"

    enabled = Column(Boolean, nullable=False, default=False)
    start_local = Column(String(5), nullable=False, default="22:00")
    end_local = Column(String(5), nullable=False, default="07:00")
    alert_on_movement = Column(Boolean, nullable=False, default=True)
    alert_on_presence = Column(Boolean, nullable=False, default=True)


class FamiliarPerson(ModelBase):
    """User-managed familiarity alias, without biometric identifiers."""

    __tablename__ = "mistycare_familiar_people"

    alias = Column(String(80, collation="NOCASE"), nullable=False, unique=True)
    consent_confirmed = Column(Boolean, nullable=False, default=False)


class AssistantTaskRecord(ModelBase):
    """One block on Aisty's task timeline, stored as JSON so the plan survives restarts."""

    __tablename__ = "mistycare_assistant_tasks"

    task_id = Column(Integer, nullable=False, unique=True)
    status = Column(String(20), nullable=False)
    task_json = Column(Text, nullable=False)


class CareEntry(ModelBase):
    """One self-reported homecare record: water, meal, mood, sleep, pain, a reading, exercise or a game."""

    __tablename__ = "mistycare_care_entries"

    kind = Column(String(20), nullable=False)
    value = Column(Float, nullable=True)
    value2 = Column(Float, nullable=True)  # second number of a blood pressure reading
    text = Column(String(300), nullable=True)
    source = Column(String(20), nullable=False, default="DASHBOARD")
    occurred_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = (Index("idx_mistycare_care_kind_time", "kind", "occurred_at"),)


class CareNote(ModelBase):
    """Shopping and to-do items, and messages between the person and their family."""

    __tablename__ = "mistycare_care_notes"

    kind = Column(String(20), nullable=False)
    text = Column(String(500), nullable=False)
    status = Column(String(12), nullable=False, default="OPEN")
    sender = Column(String(60), nullable=True)

    __table_args__ = (Index("idx_mistycare_care_note_kind", "kind", "status"),)


class CareSetting(ModelBase):
    """Homecare settings and the emergency information card, stored as JSON by name."""

    __tablename__ = "mistycare_care_settings"

    name = Column(String(40), nullable=False, unique=True)
    value_json = Column(Text, nullable=False)


class DiagnosticEvent(ModelBase):
    """Metadata-only module health and error event; no exception text is stored."""

    __tablename__ = "mistycare_diagnostic_events"

    source_id = Column(String(80), nullable=False, unique=True)
    occurred_at = Column(String(40), nullable=False)
    kind = Column(String(20), nullable=False)
    module = Column(String(80), nullable=False)
    status = Column(String(20), nullable=False)
    error_type = Column(String(80), nullable=True)

    __table_args__ = (Index("idx_mistycare_diagnostic_recent", "created_at"),)


class RuntimeSession(ModelBase):
    """Application run interval; interrupted intervals have unknown end times."""

    __tablename__ = "mistycare_runtime_sessions"

    run_id = Column(String(64), nullable=False, unique=True)
    status = Column(String(20), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("idx_mistycare_runtime_started", "started_at"),)


class MaintenanceEvent(ModelBase):
    """Metadata-only record of an executed operational maintenance action."""

    __tablename__ = "mistycare_maintenance_events"

    action = Column(String(40), nullable=False)
    outcome = Column(String(20), nullable=False)

    __table_args__ = (Index("idx_mistycare_maintenance_created", "created_at"),)


# ==========================================
# DATABASE INDEXES
# ==========================================

Index(
    "idx_mistycare_message_conversation",
    ConversationMessage.conversation_id
)

Index(
    "idx_mistycare_memory_category",
    MemoryEntry.category
)

Index(
    "idx_mistycare_memory_active",
    MemoryEntry.is_active
)

Index(
    "idx_mistycare_reminders_due",
    Reminder.status,
    Reminder.delivery_status,
    Reminder.scheduled_at,
)

Index(
    "idx_mistycare_reminder_event_parent",
    ReminderEvent.reminder_id,
)

Index(
    "idx_mistycare_safety_events_review",
    SafetyEvent.status,
    SafetyEvent.observed_at,
)

Index(
    "idx_mistycare_safety_event_audit_parent",
    SafetyEventAudit.safety_event_id,
)

Index(
    "idx_mistycare_data_audit_created",
    DataManagementAudit.created_at,
)

Index(
    "idx_mistycare_proactive_event_rate",
    ProactiveEngagementEvent.created_at,
    ProactiveEngagementEvent.status,
)
