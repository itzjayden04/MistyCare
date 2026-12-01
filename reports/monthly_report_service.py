"""Privacy-conscious monthly reports from aggregate MistyCare records."""

import csv
import io
import json
import calendar
from datetime import datetime, timezone
from importlib.util import find_spec
from xml.sax.saxutils import escape

from database.report_repository import ReportRepository
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger


class MonthlyReportService:
    """Generate stored monthly count summaries without conversation contents."""

    def __init__(self, repository=None, ai_client=None):
        self.logger = setup_logger("MistyCare.MonthlyReportService")
        self.repository = repository or ReportRepository()
        self.ai_client = ai_client

    def generate_monthly_report(self, year, month, include_ai_summary=False, now=None):
        try:
            self._validate_period(year, month)
            if not isinstance(include_ai_summary, bool):
                raise ValueError("include_ai_summary must be a boolean.")
            now = self._as_utc(now) if now is not None else datetime.now(timezone.utc)
            period_start = datetime(year, month, 1, tzinfo=timezone.utc)
            period_end = self._next_month(year, month)
            if period_start > now:
                raise ValueError("Cannot generate a report for a future month.")
            effective_end = min(period_end, now)
            complete = now >= period_end

            metrics = self.repository.collect_month_metrics(period_start, effective_end)
            comparison = self._comparison(year, month, metrics) if complete else {
                "available": False,
                "reason": "Month is still in progress; a full-month comparison is not shown.",
            }
            payload = {
                "report_type": "MISTYCARE_MONTHLY_SUMMARY",
                "period": {
                    "year": year,
                    "month": month,
                    "label": f"{calendar.month_name[month]} {year}",
                    "timezone": "UTC",
                    "complete": complete,
                    "starts_at": period_start.isoformat(),
                    "ends_before": effective_end.isoformat(),
                },
                "generated_at": now.isoformat(),
                "metrics": metrics,
                "comparison_to_previous_month": comparison,
                "interpretation": {
                    "summary": self._local_summary(metrics, complete, period_start),
                    "ai_summary": None,
                    "ai_summary_requested": include_ai_summary,
                    "ai_summary_generated": False,
                    "privacy": "Report contains aggregate counts and timestamps, not conversation text, reminder messages, safety details, reviewer names or source identifiers.",
                    "limitations": [
                        "Recorded interactions are activity counts and do not measure wellness or diagnose a condition.",
                        "Safety observations are not confirmed emergencies unless explicitly reviewed; report totals do not establish that a threat occurred.",
                        "Hourly activity bins and the weekday heatmap count recorded events and do not establish occupancy or physical presence.",
                        "Medication figures are user-reported acknowledgements; MistyCare does not verify intake.",
                        "Uptime includes only recorded running intervals; interrupted intervals have unknown end times.",
                        "Maintenance history includes database backup attempts only; other maintenance actions are not tracked.",
                    ],
                },
            }

            if include_ai_summary and self.ai_client is not None:
                ai_summary = self._generate_aggregate_summary(payload)
                if ai_summary:
                    validation = self.validate_ai_summary(ai_summary, payload)
                    payload["interpretation"]["ai_summary_validation"] = validation
                    if validation["valid"]:
                        payload["interpretation"]["ai_summary"] = ai_summary
                        payload["interpretation"]["ai_summary_generated"] = True

            encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            stored = self.repository.save(year, month, encoded, payload["interpretation"]["ai_summary_generated"])
            self.logger.info("Monthly report generated. Period: %04d-%02d.", year, month)
            return {"success": True, "report_id": stored["id"], "report": payload}
        except Exception as exc:
            handle_error("MonthlyReportService", exc)
            return {"success": False, "error": str(exc)}

    def get_report(self, year, month):
        try:
            self._validate_period(year, month)
            stored = self.repository.get(year, month)
            if stored is None:
                return {"success": False, "error": "Monthly report was not found."}
            payload = json.loads(stored["report_json"])
            return {
                "success": True,
                "report_id": stored["id"],
                "generated_at": stored["generated_at"],
                "report": payload,
            }
        except Exception as exc:
            handle_error("MonthlyReportService", exc)
            return {"success": False, "error": str(exc)}

    def list_reports(self, limit=36):
        try:
            if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 120:
                raise ValueError("limit must be an integer from 1 to 120.")
            return {"success": True, "reports": self.repository.list_reports(limit)}
        except Exception as exc:
            handle_error("MonthlyReportService", exc)
            return {"success": False, "reports": [], "error": str(exc)}

    def export_report(self, year, month, output_format="json"):
        result = self.get_report(year, month)
        if not result.get("success"):
            return result
        if not isinstance(output_format, str):
            return {"success": False, "error": "output_format must be json or csv."}
        output_format = output_format.strip().lower()
        if output_format == "json":
            content = json.dumps(result["report"], ensure_ascii=False, indent=2)
            media_type = "application/json"
            filename = f"mistycare-report-{year:04d}-{month:02d}.json"
        elif output_format == "csv":
            content = self._to_csv(result["report"])
            media_type = "text/csv; charset=utf-8"
            filename = f"mistycare-report-{year:04d}-{month:02d}.csv"
        elif output_format == "pdf":
            if find_spec("reportlab") is None:
                return {"success": False, "error": "PDF export is unavailable; install optional reporting dependencies."}
            try:
                content = self._to_pdf(result["report"])
            except Exception as exc:
                handle_error("MonthlyReportService.PDFExport", exc)
                return {"success": False, "error": "PDF export failed."}
            media_type = "application/pdf"
            filename = f"mistycare-report-{year:04d}-{month:02d}.pdf"
        else:
            return {"success": False, "error": "output_format must be json, csv or pdf."}
        return {
            "success": True,
            "content": content,
            "media_type": media_type,
            "filename": filename,
        }

    def _generate_aggregate_summary(self, payload):
        """Send only aggregate metrics to DeepSeek when explicitly requested."""
        try:
            safe_input = {
                "period": payload["period"],
                "metrics": payload["metrics"],
                "comparison": payload["comparison_to_previous_month"],
            }
            prompt = (
                "Write a concise monthly system activity summary using only these aggregate values. "
                "Do not infer health, emotions, occupancy, incidents, or medication ingestion. "
                "State that safety observations are unverified counts and historical uptime is unavailable. "
                "Do not add facts. Aggregate data follows:\n"
                + json.dumps(safe_input, ensure_ascii=False, separators=(",", ":"))
            )
            result = self.ai_client.generate_response(prompt)
            if not isinstance(result, dict) or result.get("success") is not True:
                return None
            summary = result.get("response")
            if not isinstance(summary, str) or not summary.strip() or len(summary) > 2000:
                return None
            return summary.strip()
        except Exception:
            handle_error(
                "MonthlyReportService.AISummary",
                RuntimeError("Aggregate AI summary generation failed.")
            )
            return None

    # Words that would turn activity counts into unsupported conclusions (6.1, 6.6).
    FORBIDDEN_TERMS = (
        "diagnos", "depress", "dementia", "anxiety disorder", "lonely", "loneliness", "declin",
        "deteriorat", "unwell", "wellbeing improved", "well-being improved",
        "emergency occurred", "confirmed emergency", "intruder", "took their medication",
        "took his medication", "took her medication", "medication was taken", "occupan",
    )

    @classmethod
    def validate_ai_summary(cls, summary, payload):
        """Check an AI narrative against the report before accepting it (6.6).

        Every number must come from the report, and wording that implies a
        diagnosis, emotional state, confirmed emergency or verified medication
        intake is rejected.
        """
        import re
        lowered = summary.lower()
        problems = [f"unsupported wording: {term}" for term in cls.FORBIDDEN_TERMS if term in lowered]
        allowed = set()

        def collect(value):
            if isinstance(value, bool):
                return
            if isinstance(value, (int, float)):
                allowed.add(round(float(value), 1))
                allowed.add(float(int(value)))
            elif isinstance(value, dict):
                for item in value.values():
                    collect(item)
            elif isinstance(value, list):
                for item in value:
                    collect(item)

        collect(payload["metrics"])
        collect(payload.get("comparison_to_previous_month"))
        period = payload["period"]
        allowed.update({float(period["year"]), float(period["month"]), 0.0, 1.0, 24.0, 100.0})
        busiest = (payload["metrics"].get("engagement") or {}).get("busiest_local_hour")
        if busiest:
            allowed.add(float(int(busiest[:2])))
        for token in re.findall(r"(?<![\w.])-?\d+(?:[.,]\d+)?", summary):
            number = float(token.replace(",", ""))
            if round(number, 1) not in allowed and float(int(number)) not in allowed:
                problems.append(f"number not in report: {token}")
        return {"valid": not problems, "problems": problems[:10]}

    def _comparison(self, year, month, current_metrics):
        previous_year, previous_month = (year - 1, 12) if month == 1 else (year, month - 1)
        previous_start = datetime(previous_year, previous_month, 1, tzinfo=timezone.utc)
        previous_end = self._next_month(previous_year, previous_month)
        previous = self.repository.collect_month_metrics(previous_start, previous_end)
        fields = {
            "conversation_count": "conversation_count",
            "message_count": "message_count",
            "safety_observations": "safety_observations.total",
            "reminder_lifecycle_events": "reminders.lifecycle_events",
            "active_days": "engagement.active_days",
            "medication_missed": "reminders.medication_missed",
        }
        values = {}
        for output, source in fields.items():
            before = self._metric_value(previous, source)
            after = self._metric_value(current_metrics, source)
            values[output] = {
                "previous_month": before,
                "current_month": after,
                "change": after - before,
                "percent_change": round((after - before) * 100 / before, 1) if before else None,
            }
        return {"available": True, "previous_period": f"{previous_year:04d}-{previous_month:02d}", "metrics": values}

    @staticmethod
    def _metric_value(metrics, path):
        value = metrics
        for part in path.split("."):
            value = value[part]
        return int(value)

    @staticmethod
    def _local_summary(metrics, complete, period_start):
        count_word = "recorded" if complete else "recorded so far"
        return (
            f"{period_start.strftime('%B %Y')}: {metrics['conversation_count']} conversations and "
            f"{metrics['message_count']} messages {count_word}. "
            f"{metrics['safety_observations']['total']} safety observations were recorded for review; "
            "these counts do not confirm emergencies or describe a person's well-being. "
            f"{metrics['reminders']['created']} reminders were created"
            f" and {metrics['reminders']['medication_missed']} medication reminders passed without a reported response. "
            f"Conversation happened on {metrics['engagement']['active_days']} different days. "
            f"{metrics['runtime_uptime']['known_uptime_seconds']} seconds of runtime were observed in recorded intervals; "
            "interrupted runtime intervals have unknown end times."
        )

    @staticmethod
    def _to_csv(payload):
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["metric", "value"])

        def write_values(prefix, value):
            if isinstance(value, dict):
                for key, child in value.items():
                    write_values(f"{prefix}.{key}" if prefix else key, child)
            elif isinstance(value, list):
                for index, child in enumerate(value):
                    write_values(f"{prefix}[{index}]", child)
            else:
                writer.writerow([prefix, value])

        write_values("", payload)
        return output.getvalue()

    @staticmethod
    def _to_pdf(payload):
        """Render a privacy-conscious aggregate report in memory."""
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import letter
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.units import inch
            from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        except ImportError as exc:
            raise RuntimeError("PDF export dependency is unavailable.") from exc

        buffer = io.BytesIO()
        document = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=0.65 * inch,
            leftMargin=0.65 * inch,
            topMargin=0.65 * inch,
            bottomMargin=0.65 * inch,
            title="MistyCare Monthly Report",
            author="MistyCare",
        )
        styles = getSampleStyleSheet()
        story = [Paragraph("MistyCare Monthly Report", styles["Title"]), Spacer(1, 8)]

        def safe(value):
            # Built-in PDF fonts are limited to Latin-1; replace other glyphs.
            return escape(str(value).encode("latin-1", "replace").decode("latin-1"))

        period = payload.get("period", {})
        story.append(Paragraph(safe(period.get("label", "Monthly report")), styles["Heading2"]))
        story.append(Paragraph(
            safe(f"Generated: {payload.get('generated_at', 'Unknown')} · Timezone: {period.get('timezone', 'UTC')}"),
            styles["Normal"],
        ))
        story.append(Spacer(1, 10))
        interpretation = payload.get("interpretation", {})
        story.append(Paragraph("Summary", styles["Heading2"]))
        story.append(Paragraph(safe(interpretation.get("summary", "No summary available.")), styles["BodyText"]))

        ai_summary = interpretation.get("ai_summary")
        if isinstance(ai_summary, str) and ai_summary.strip():
            story.extend([Spacer(1, 8), Paragraph("Optional AI narrative", styles["Heading2"]),
                          Paragraph(safe(ai_summary.strip()), styles["BodyText"])])

        metric_rows = [[Paragraph("Metric", styles["BodyText"]), Paragraph("Value", styles["BodyText"])]]

        def add_rows(prefix, value):
            if isinstance(value, dict):
                for key, child in value.items():
                    add_rows(f"{prefix}.{key}" if prefix else str(key), child)
            elif isinstance(value, list):
                for index, child in enumerate(value):
                    add_rows(f"{prefix}[{index}]", child)
            else:
                metric_rows.append([Paragraph(safe(prefix), styles["BodyText"]),
                                    Paragraph(safe(value), styles["BodyText"])])

        add_rows("", payload.get("metrics", {}))
        comparison = payload.get("comparison_to_previous_month")
        if isinstance(comparison, dict):
            add_rows("comparison", comparison)
        table = Table(metric_rows, colWidths=[4.6 * inch, 2.0 * inch], repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#12384b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d5e1e6")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f7f8")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.extend([Spacer(1, 12), Paragraph("Aggregate metrics", styles["Heading2"]), table])

        limitations = interpretation.get("limitations", [])
        if isinstance(limitations, list) and limitations:
            story.extend([Spacer(1, 10), Paragraph("Limitations", styles["Heading2"])])
            for limitation in limitations:
                story.append(Paragraph("• " + safe(limitation), styles["BodyText"]))

        privacy = interpretation.get("privacy")
        if isinstance(privacy, str) and privacy.strip():
            story.extend([Spacer(1, 8), Paragraph(safe(privacy), styles["Italic"])])
        document.build(story)
        return buffer.getvalue()

    @staticmethod
    def _validate_period(year, month):
        if not isinstance(year, int) or isinstance(year, bool) or not 2000 <= year <= 2200:
            raise ValueError("year must be an integer from 2000 to 2200.")
        if not isinstance(month, int) or isinstance(month, bool) or not 1 <= month <= 12:
            raise ValueError("month must be an integer from 1 to 12.")

    @staticmethod
    def _as_utc(value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("now must be a timezone-aware datetime.")
        return value.astimezone(timezone.utc)

    @staticmethod
    def _next_month(year, month):
        if month == 12:
            return datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        return datetime(year, month + 1, 1, tzinfo=timezone.utc)

    def get_status(self):
        formats = ["json", "csv"]
        if find_spec("reportlab") is not None:
            formats.append("pdf")
        return {
            "module": "MonthlyReportService",
            "repository_available": self.repository is not None,
            "ai_summary_available": self.ai_client is not None,
            "ai_summary_opt_in_required": True,
            "formats": formats,
        }
