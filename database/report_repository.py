"""Aggregated monthly report queries and persistence."""

from datetime import datetime, timezone

from sqlalchemy import distinct, func

from database.schema import (
    ConversationMessage,
    DiagnosticEvent,
    MonthlyReport,
    Reminder,
    ReminderEvent,
    SafetyEvent,
    SafetyEventAudit,
    RuntimeSession,
    MaintenanceEvent,
)
from database.session_manager import transactional_session


class ReportRepository:
    """Query counts and event metadata only; never selects conversational text."""

    WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

    def collect_month_metrics(self, start_at, end_at, local_tz=None):
        local_tz = local_tz or datetime.now().astimezone().tzinfo
        with transactional_session() as session:
            messages_query = session.query(ConversationMessage).filter(
                ConversationMessage.created_at >= start_at,
                ConversationMessage.created_at < end_at,
            )
            total_messages = messages_query.count()
            conversation_count = session.query(
                func.count(distinct(ConversationMessage.conversation_id))
            ).filter(
                ConversationMessage.created_at >= start_at,
                ConversationMessage.created_at < end_at,
            ).scalar() or 0

            role_counts = {
                str(role).upper(): int(count)
                for role, count in session.query(
                    ConversationMessage.role,
                    func.count(ConversationMessage.id),
                ).filter(
                    ConversationMessage.created_at >= start_at,
                    ConversationMessage.created_at < end_at,
                ).group_by(ConversationMessage.role).all()
            }

            duration_rows = session.query(
                ConversationMessage.conversation_id,
                func.count(ConversationMessage.id),
                func.min(ConversationMessage.created_at),
                func.max(ConversationMessage.created_at),
            ).filter(
                ConversationMessage.created_at >= start_at,
                ConversationMessage.created_at < end_at,
            ).group_by(ConversationMessage.conversation_id).having(
                func.count(ConversationMessage.id) > 1
            ).all()
            durations = [
                max(0.0, (self._aware(end) - self._aware(begin)).total_seconds())
                for _, _, begin, end in duration_rows
            ]

            conversation_hours = self._hour_counts(
                session,
                ConversationMessage.created_at,
                ConversationMessage.created_at >= start_at,
                ConversationMessage.created_at < end_at,
            )

            safety_event_query = session.query(SafetyEvent).filter(
                SafetyEvent.observed_at >= start_at,
                SafetyEvent.observed_at < end_at,
            )
            safety_count = safety_event_query.count()
            safety_by_type = self._group_counts(
                session.query(SafetyEvent.event_type, func.count(SafetyEvent.id)).filter(
                    SafetyEvent.observed_at >= start_at,
                    SafetyEvent.observed_at < end_at,
                ).group_by(SafetyEvent.event_type).all()
            )
            safety_by_severity = self._group_counts(
                session.query(SafetyEvent.severity, func.count(SafetyEvent.id)).filter(
                    SafetyEvent.observed_at >= start_at,
                    SafetyEvent.observed_at < end_at,
                ).group_by(SafetyEvent.severity).all()
            )
            safety_by_status = self._group_counts(
                session.query(SafetyEvent.status, func.count(SafetyEvent.id)).filter(
                    SafetyEvent.observed_at >= start_at,
                    SafetyEvent.observed_at < end_at,
                ).group_by(SafetyEvent.status).all()
            )
            safety_audit_count = session.query(SafetyEventAudit).filter(
                SafetyEventAudit.created_at >= start_at,
                SafetyEventAudit.created_at < end_at,
            ).count()

            reminder_event_query = session.query(ReminderEvent).filter(
                ReminderEvent.created_at >= start_at,
                ReminderEvent.created_at < end_at,
            )
            reminder_events_by_type = self._group_counts(
                session.query(ReminderEvent.event_type, func.count(ReminderEvent.id)).filter(
                    ReminderEvent.created_at >= start_at,
                    ReminderEvent.created_at < end_at,
                ).group_by(ReminderEvent.event_type).all()
            )
            medication_acknowledgements = self._group_counts(
                session.query(ReminderEvent.details, func.count(ReminderEvent.id)).join(
                    Reminder,
                    Reminder.id == ReminderEvent.reminder_id,
                ).filter(
                    Reminder.kind == "MEDICATION",
                    ReminderEvent.event_type == "ACKNOWLEDGED",
                    ReminderEvent.created_at >= start_at,
                    ReminderEvent.created_at < end_at,
                ).group_by(ReminderEvent.details).all()
            )
            reminders_created = session.query(Reminder).filter(
                Reminder.created_at >= start_at,
                Reminder.created_at < end_at,
            ).count()
            reminder_hours = self._hour_counts(
                session,
                ReminderEvent.created_at,
                ReminderEvent.created_at >= start_at,
                ReminderEvent.created_at < end_at,
            )
            safety_hours = self._hour_counts(
                session,
                SafetyEvent.observed_at,
                SafetyEvent.observed_at >= start_at,
                SafetyEvent.observed_at < end_at,
            )

            runtime_records = session.query(RuntimeSession).filter(
                RuntimeSession.started_at < end_at,
                (RuntimeSession.ended_at.is_(None)) | (RuntimeSession.ended_at > start_at),
            ).all()
            maintenance_counts = self._group_counts(
                session.query(MaintenanceEvent.action, func.count(MaintenanceEvent.id)).filter(
                    MaintenanceEvent.created_at >= start_at,
                    MaintenanceEvent.created_at < end_at,
                ).group_by(MaintenanceEvent.action).all()
            )
            maintenance_outcomes = self._group_counts(
                session.query(MaintenanceEvent.outcome, func.count(MaintenanceEvent.id)).filter(
                    MaintenanceEvent.created_at >= start_at,
                    MaintenanceEvent.created_at < end_at,
                ).group_by(MaintenanceEvent.outcome).all()
            )
            # 6.1: medication reminders that passed without acknowledgement.
            medication_missed = session.query(ReminderEvent).join(
                Reminder, Reminder.id == ReminderEvent.reminder_id,
            ).filter(
                Reminder.kind == "MEDICATION",
                ReminderEvent.event_type == "MISSED",
                ReminderEvent.created_at >= start_at,
                ReminderEvent.created_at < end_at,
            ).count()
            escalations = session.query(ReminderEvent).filter(
                ReminderEvent.event_type == "ESCALATED",
                ReminderEvent.created_at >= start_at,
                ReminderEvent.created_at < end_at,
            ).count()

            # 6.3: engagement statistics (counts only).
            user_message_times = [
                self._aware(row[0]) for row in session.query(ConversationMessage.created_at).filter(
                    ConversationMessage.role == "USER",
                    ConversationMessage.created_at >= start_at,
                    ConversationMessage.created_at < end_at,
                ).all()
            ]
            active_days = len({t.astimezone(local_tz).date() for t in user_message_times})

            # 6.4: module errors and availability issues from diagnostics.
            start_iso = self._aware(start_at).astimezone(timezone.utc).isoformat()
            end_iso = self._aware(end_at).astimezone(timezone.utc).isoformat()
            errors_by_module = self._group_counts(
                session.query(DiagnosticEvent.module, func.count(DiagnosticEvent.id)).filter(
                    DiagnosticEvent.kind == "MODULE_ERROR",
                    DiagnosticEvent.occurred_at >= start_iso,
                    DiagnosticEvent.occurred_at < end_iso,
                ).group_by(DiagnosticEvent.module).all()
            )
            degraded_by_module = self._group_counts(
                session.query(DiagnosticEvent.module, func.count(DiagnosticEvent.id)).filter(
                    DiagnosticEvent.kind == "MODULE_STATUS",
                    DiagnosticEvent.status.in_(("WARNING", "ERROR", "UNHEALTHY")),
                    DiagnosticEvent.occurred_at >= start_iso,
                    DiagnosticEvent.occurred_at < end_iso,
                ).group_by(DiagnosticEvent.module).all()
            )

            # 6.5: weekday x hour heatmap in local time (counts of recorded events only).
            heatmap = {day: [0] * 24 for day in self.WEEKDAYS}
            local_hours = [0] * 24
            timestamp_sources = (
                (ConversationMessage.created_at, ConversationMessage.created_at),
                (SafetyEvent.observed_at, SafetyEvent.observed_at),
                (ReminderEvent.created_at, ReminderEvent.created_at),
            )
            for column, filter_column in timestamp_sources:
                for (value,) in session.query(column).filter(filter_column >= start_at, filter_column < end_at).all():
                    if value is None:
                        continue
                    local = self._aware(value).astimezone(local_tz)
                    heatmap[self.WEEKDAYS[local.weekday()]][local.hour] += 1
                    local_hours[local.hour] += 1
            offset = datetime.now(local_tz).utcoffset()
            busiest = max(range(24), key=lambda h: local_hours[h]) if any(local_hours) else None

            runtime_seconds = 0.0
            completed_runtime_sessions = 0
            interrupted_runtime_sessions = 0
            currently_running_sessions = 0
            for runtime_record in runtime_records:
                runtime_start = self._aware(runtime_record.started_at)
                clipped_start = max(runtime_start, self._aware(start_at))
                if runtime_record.status == "STOPPED" and runtime_record.ended_at is not None:
                    clipped_end = min(self._aware(runtime_record.ended_at), self._aware(end_at))
                    runtime_seconds += max(0.0, (clipped_end - clipped_start).total_seconds())
                    completed_runtime_sessions += 1
                elif runtime_record.status == "RUNNING":
                    runtime_seconds += max(0.0, (self._aware(end_at) - clipped_start).total_seconds())
                    currently_running_sessions += 1
                elif runtime_record.status == "INTERRUPTED":
                    interrupted_runtime_sessions += 1

            activity_by_hour = {
                f"{hour:02d}": {
                    "conversation_messages": conversation_hours.get(hour, 0),
                    "safety_observations": safety_hours.get(hour, 0),
                    "reminder_events": reminder_hours.get(hour, 0),
                }
                for hour in range(24)
            }

            return {
                "conversation_count": int(conversation_count),
                "message_count": int(total_messages),
                "messages_by_role": role_counts,
                "session_duration_seconds": {
                    "sample_count": len(durations),
                    "mean": round(sum(durations) / len(durations), 1) if durations else None,
                    "total": round(sum(durations), 1) if durations else 0.0,
                },
                "safety_observations": {
                    "total": int(safety_count),
                    "by_type": safety_by_type,
                    "by_severity": safety_by_severity,
                    "by_current_status": safety_by_status,
                    "audit_actions_recorded": int(safety_audit_count),
                },
                "reminders": {
                    "created": int(reminders_created),
                    "lifecycle_events": int(reminder_event_query.count()),
                    "events_by_type": reminder_events_by_type,
                    "medication_user_reported_acknowledgements": medication_acknowledgements,
                    "medication_missed": int(medication_missed),
                    "escalated_notices": int(escalations),
                },
                "engagement": {
                    "active_days": active_days,
                    "average_messages_per_conversation": (
                        round(total_messages / conversation_count, 1) if conversation_count else None
                    ),
                    "user_turns_without_reply": max(0, role_counts.get("USER", 0) - role_counts.get("ASSISTANT", 0)),
                    "busiest_local_hour": f"{busiest:02d}:00" if busiest is not None else None,
                },
                "activity_heatmap_local": {
                    "utc_offset_hours": round(offset.total_seconds() / 3600, 2) if offset else 0,
                    "weekday_by_hour": heatmap,
                    "note": "Counts of recorded conversation, safety and reminder events by local weekday and hour. Not occupancy, location or presence.",
                },
                "module_health": {
                    "errors_by_module": errors_by_module,
                    "degraded_status_reports_by_module": degraded_by_module,
                    "note": "From privacy-safe diagnostics (5,000-event retention); counts, not durations.",
                },
                "activity_by_hour_utc": activity_by_hour,
                "runtime_uptime": {
                    "known_uptime_seconds": round(runtime_seconds, 1),
                    "completed_sessions": completed_runtime_sessions,
                    "currently_running_sessions": currently_running_sessions,
                    "interrupted_sessions_with_unknown_end": interrupted_runtime_sessions,
                    "complete": interrupted_runtime_sessions == 0,
                },
                "maintenance_history": {
                    "available": True,
                    "tracked_action_count": sum(maintenance_counts.values()),
                    "by_action": maintenance_counts,
                    "by_outcome": maintenance_outcomes,
                    "tracked_actions": ["DATABASE_BACKUP", "DATABASE_BACKUP_VERIFY"],
                    "retention_limit": 5000,
                    "coverage_note": "Only database backup attempts are tracked; other maintenance actions are not recorded. History retains at most 5,000 events.",
                },
            }

    @staticmethod
    def _group_counts(rows):
        return {str(key or "UNKNOWN"): int(count) for key, count in rows}

    @staticmethod
    def _hour_counts(session, timestamp_column, *filters):
        rows = session.query(
            func.strftime("%H", timestamp_column),
            func.count(),
        ).filter(*filters).group_by(func.strftime("%H", timestamp_column)).all()
        result = {}
        for hour, count in rows:
            try:
                result[int(hour)] = int(count)
            except (TypeError, ValueError):
                continue
        return result

    @staticmethod
    def _aware(value):
        from datetime import timezone

        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

    def save(self, year, month, payload_json, includes_ai_summary):
        with transactional_session() as session:
            report = session.query(MonthlyReport).filter_by(
                year=year,
                month=month,
            ).one_or_none()
            if report is None:
                report = MonthlyReport(year=year, month=month)
                session.add(report)
            report.report_json = payload_json
            report.includes_ai_summary = includes_ai_summary
            session.flush()
            return {
                "id": report.id,
                "year": report.year,
                "month": report.month,
                "generated_at": report.updated_at,
                "includes_ai_summary": report.includes_ai_summary,
            }

    def get(self, year, month):
        with transactional_session() as session:
            report = session.query(MonthlyReport).filter_by(
                year=year,
                month=month,
            ).one_or_none()
            if report is None:
                return None
            return {
                "id": report.id,
                "year": report.year,
                "month": report.month,
                "generated_at": report.updated_at,
                "includes_ai_summary": report.includes_ai_summary,
                "report_json": report.report_json,
            }

    def list_reports(self, limit=36):
        with transactional_session() as session:
            reports = session.query(MonthlyReport).order_by(
                MonthlyReport.year.desc(),
                MonthlyReport.month.desc(),
            ).limit(limit).all()
            return [
                {
                    "id": report.id,
                    "year": report.year,
                    "month": report.month,
                    "generated_at": report.updated_at,
                    "includes_ai_summary": report.includes_ai_summary,
                }
                for report in reports
            ]
