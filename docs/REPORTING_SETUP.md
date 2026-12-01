# Monthly report export

Monthly reports can be exported as JSON or CSV with the base project dependencies. PDF generation uses optional ReportLab support and creates the document in memory; MistyCare does not write report files to the project automatically.

Install the optional PDF dependency into the project environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-reporting.txt
```

Restart the backend after installation. The dashboard enables **Export PDF** only when it detects the optional package. If the package is unavailable, JSON and CSV exports remain available. PDF reports include the generated summary, aggregate metrics, comparisons, limitations and privacy note; they do not include conversation text or safety event descriptions.

PDF generation has not been runtime-validated in this workspace because ReportLab is not installed. Review a generated PDF's layout before relying on it for sharing or archival.
