# ==========================================
# MISTYCARE - MONTHLY REPORT ENGINE TEST
# Roadmap 6.1 - 6.7
# ==========================================
#
# Seeds a past month (March 2025) in a SCRATCH database with known activity,
# generates the report, and checks every section. A fake AI client is used
# for the narrative; no live API call is made.

import csv
import io
import json
from datetime import datetime, timedelta, timezone

from config import BASE_DIR, Config
from database import DatabaseManager
from database.schema import (
    Conversation,
    ConversationMessage,
    DiagnosticEvent,
    MonthlyReport,
    Reminder,
    ReminderEvent,
    SafetyEvent,
)
from database.session_manager import transactional_session
from reports.monthly_report_service import MonthlyReportService

MYT = timezone(timedelta(hours=8))
UTC = timezone.utc


def at(day, hour, minute=0, month=3):
    """A UTC timestamp for a local (UTC+8) wall-clock time in 2025."""
    return datetime(2025, month, day, hour, minute, tzinfo=MYT).astimezone(UTC)


def seed():
    ids = {"conversations": [], "reminders": [], "safety": [], "diagnostics": []}
    with transactional_session() as s:
        for month in (2, 3):
            for day, hour in (((3, 9), (3, 10), (5, 20)) if month == 3 else ((10, 9),)):
                conv = Conversation(title="seed", status="ACTIVE", created_at=at(day, hour, month=month))
                s.add(conv)
                s.flush()
                ids["conversations"].append(conv.id)
                s.add(ConversationMessage(conversation_id=conv.id, role="USER", content="Private words",
                                          created_at=at(day, hour, 0, month)))
                s.add(ConversationMessage(conversation_id=conv.id, role="ASSISTANT", content="Private reply",
                                          created_at=at(day, hour, 1, month)))
        # One unanswered user turn on a third day.
        s.add(ConversationMessage(conversation_id=ids["conversations"][-1], role="USER",
                                  content="Hello?", created_at=at(7, 21)))

        med = Reminder(title="Metformin", message="Secret reminder text", kind="MEDICATION",
                       scheduled_at=at(1, 8), created_at=at(1, 7))
        s.add(med)
        s.flush()
        ids["reminders"].append(med.id)
        for day, event_type, details in ((3, "ACKNOWLEDGED", "TAKEN"), (4, "ACKNOWLEDGED", "SKIPPED"),
                                         (5, "MISSED", "UNACKNOWLEDGED"), (5, "ESCALATED", "LEVEL_1")):
            s.add(ReminderEvent(reminder_id=med.id, event_type=event_type, details=details, created_at=at(day, 8)))

        for day, kind, severity in ((6, "SMOKE_ALARM", "CRITICAL"), (6, "CRASH", "LOW")):
            event = SafetyEvent(event_type=kind, severity=severity, confidence=0.8, source="TEST",
                                details="Secret safety details", observed_at=at(day, 14), status="NEEDS_REVIEW")
            s.add(event)
            s.flush()
            ids["safety"].append(event.id)

        for index, (kind, module, status, err) in enumerate((("MODULE_ERROR", "DeepSeekClient", "ERROR", "Timeout"),
                                                            ("MODULE_ERROR", "DeepSeekClient", "ERROR", "Timeout"),
                                                            ("MODULE_STATUS", "SpeechToText", "WARNING", None))):
            row = DiagnosticEvent(source_id=f"report-test-{datetime.now().timestamp()}-{index}",
                                  occurred_at=at(8, 12).isoformat(), kind=kind, module=module,
                                  status=status, error_type=err)
            s.add(row)
            s.flush()
            ids["diagnostics"].append(row.id)
    return ids


def cleanup(ids):
    with transactional_session() as s:
        s.query(ConversationMessage).filter(ConversationMessage.conversation_id.in_(ids["conversations"])).delete(
            synchronize_session=False)
    with transactional_session() as s:
        for model, key in ((Conversation, "conversations"), (Reminder, "reminders"),
                           (SafetyEvent, "safety"), (DiagnosticEvent, "diagnostics")):
            for row_id in ids[key]:
                row = s.get(model, row_id)
                if row is not None:
                    s.delete(row)
        s.query(MonthlyReport).filter(MonthlyReport.year == 2025).delete(synchronize_session=False)


class FakeNarrator:
    def __init__(self, text):
        self.text = text
        self.prompts = []

    def generate_response(self, prompt):
        self.prompts.append(prompt)
        return {"success": True, "response": self.text}


def run_tests():

    print("\n==========================================")
    print("TEST: MONTHLY REPORT ENGINE (6.1 - 6.7)")
    print("==========================================\n")

    if Config.DATABASE_PATH.resolve() == (BASE_DIR / "data" / "mistycare.db").resolve():
        raise SystemExit("Refusing to run: set DATABASE_PATH to a scratch database first.")
    assert DatabaseManager.initialize()
    ids = seed()
    try:
        service = MonthlyReportService()
        now = datetime(2025, 4, 2, tzinfo=UTC)
        result = service.generate_monthly_report(2025, 3, now=now)
        assert result["success"], result
        report = result["report"]
        metrics = report["metrics"]

        # ------------------------------------------
        # 6.1 Wellness trend report (activity, reminders, comparison)
        # ------------------------------------------
        print("[6.1] Trends...")
        assert metrics["conversation_count"] == 3 and metrics["message_count"] == 7
        assert metrics["reminders"]["medication_user_reported_acknowledgements"] == {"TAKEN": 1, "SKIPPED": 1}
        assert metrics["reminders"]["medication_missed"] == 1 and metrics["reminders"]["escalated_notices"] == 1
        comparison = report["comparison_to_previous_month"]
        assert comparison["available"] and comparison["previous_period"] == "2025-02"
        assert comparison["metrics"]["conversation_count"] == {"previous_month": 1, "current_month": 3,
                                                               "change": 2, "percent_change": 200.0}
        assert "do not confirm emergencies" in report["interpretation"]["summary"]
        assert any("does not verify intake" in item for item in report["interpretation"]["limitations"])
        print("Trends passed.")

        # ------------------------------------------
        # 6.2 Safety audit report
        # ------------------------------------------
        print("\n[6.2] Safety audit...")
        safety = metrics["safety_observations"]
        assert safety["total"] == 2 and safety["by_severity"] == {"CRITICAL": 1, "LOW": 1}
        assert safety["by_current_status"] == {"NEEDS_REVIEW": 2}
        print("Safety audit passed.")

        # ------------------------------------------
        # 6.3 Interaction quality
        # ------------------------------------------
        print("\n[6.3] Interaction quality...")
        engagement = metrics["engagement"]
        print(engagement)
        assert engagement["active_days"] == 3  # 3, 5 and 7 March (local time)
        assert engagement["average_messages_per_conversation"] == round(7 / 3, 1)
        assert engagement["user_turns_without_reply"] == 1
        assert engagement["busiest_local_hour"] in {"08:00", "09:00", "10:00", "14:00", "20:00", "21:00"}
        assert metrics["session_duration_seconds"]["sample_count"] == 3
        print("Interaction quality passed.")

        # ------------------------------------------
        # 6.4 Maintenance & uptime
        # ------------------------------------------
        print("\n[6.4] Maintenance and module health...")
        health = metrics["module_health"]
        assert health["errors_by_module"] == {"DeepSeekClient": 2}
        assert health["degraded_status_reports_by_module"] == {"SpeechToText": 1}
        assert "known_uptime_seconds" in metrics["runtime_uptime"]
        print("Maintenance passed.")

        # ------------------------------------------
        # 6.5 Activity heatmap (local time)
        # ------------------------------------------
        print("\n[6.5] Heatmap...")
        heatmap = report["metrics"]["activity_heatmap_local"]
        grid = heatmap["weekday_by_hour"]
        assert set(grid) == {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}
        # 3 March 2025 was a Monday: two conversations at 09:00 and 10:00 local (2 messages each).
        assert grid["Mon"][9] == 2 and grid["Mon"][10] == 2
        assert sum(sum(row) for row in grid.values()) == 7 + 4 + 2  # messages + reminder events + safety
        assert "Not occupancy" in heatmap["note"]
        print("Heatmap passed.")

        # ------------------------------------------
        # 6.6 Natural language summary + validation
        # ------------------------------------------
        print("\n[6.6] AI narrative validation...")
        good = FakeNarrator("In March 2025 there were 3 conversations and 7 messages. 2 safety observations "
                            "were recorded for review and 1 medication reminder passed without a reported response.")
        service_ai = MonthlyReportService(ai_client=good)
        narrated = service_ai.generate_monthly_report(2025, 3, include_ai_summary=True, now=now)["report"]
        assert narrated["interpretation"]["ai_summary_generated"] is True
        assert narrated["interpretation"]["ai_summary_validation"]["valid"] is True
        prompt = good.prompts[0]
        for secret in ("Private words", "Secret reminder text", "Secret safety details", "Metformin"):
            assert secret not in prompt, secret  # aggregates only

        invented = MonthlyReportService(ai_client=FakeNarrator("There were 42 conversations this month."))
        rejected = invented.generate_monthly_report(2025, 3, include_ai_summary=True, now=now)["report"]
        assert rejected["interpretation"]["ai_summary_generated"] is False
        assert "number not in report: 42" in rejected["interpretation"]["ai_summary_validation"]["problems"]

        diagnosing = MonthlyReportService(ai_client=FakeNarrator("The user seems depressed and lonely in March."))
        rejected = diagnosing.generate_monthly_report(2025, 3, include_ai_summary=True, now=now)["report"]
        assert rejected["interpretation"]["ai_summary_generated"] is False
        print("AI narrative validation passed.")

        # ------------------------------------------
        # 6.7 Storage, history, retrieval and export
        # ------------------------------------------
        print("\n[6.7] Storage and export...")
        stored = service.get_report(2025, 3)
        assert stored["success"] and stored["report"]["period"]["label"] == "March 2025"
        assert any(r["year"] == 2025 and r["month"] == 3 for r in service.list_reports()["reports"])
        exported = service.export_report(2025, 3, "json")
        assert json.loads(exported["content"])["metrics"]["message_count"] == 7
        rows = list(csv.reader(io.StringIO(service.export_report(2025, 3, "csv")["content"])))
        assert ["metrics.message_count", "7"] in rows
        everything = exported["content"] + str(rows)
        for secret in ("Private words", "Private reply", "Secret reminder text", "Secret safety details"):
            assert secret not in everything, secret
        pdf = service.export_report(2025, 3, "pdf")
        if pdf["success"]:
            assert pdf["content"][:4] == b"%PDF"
            print("PDF export rendered.")
        else:
            assert "install optional reporting dependencies" in pdf["error"]
            print("PDF export skipped: reportlab is not installed.")
        assert service.export_report(2025, 3, "xml")["success"] is False
        assert service.generate_monthly_report(2025, 13)["success"] is False
        assert service.generate_monthly_report(2099, 1)["success"] is False  # future month
        in_progress = service.generate_monthly_report(2025, 3, now=datetime(2025, 3, 15, tzinfo=UTC))["report"]
        assert in_progress["period"]["complete"] is False and in_progress["comparison_to_previous_month"]["available"] is False
        print("Storage and export passed.")

        print("\nALL MONTHLY REPORT TESTS PASSED.")
    finally:
        cleanup(ids)


if __name__ == "__main__":
    run_tests()
