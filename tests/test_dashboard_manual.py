# ==========================================
# AISTYCARE - MONITORING DASHBOARD TEST
# Roadmap 10.1 - 10.7
# ==========================================
#
# 1. Every API path the dashboard calls exists in the API.
# 2. The dashboard's JavaScript parses (when Node.js is installed).
# 3. Robot (10.2) and AI (10.3) dashboard routes work on a real runtime
#    (scratch database, fake AI client).
# The control centre was also exercised by hand in a browser on 2026-12-01.

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import create_app
from config import BASE_DIR, Config
from main import MistyCareApplication

DASHBOARD = Path(__file__).resolve().parent.parent / "backend" / "static" / "dashboard.html"
TOKEN = "D" * 40


class FakeAI:
    initialized = True

    def generate_response(self, messages):
        return {"success": True, "model": "fake", "response": "Hi!", "finish_reason": "stop",
                "usage": {"total_tokens": 7}}

    def get_status(self):
        return {"module": "FakeAI", "initialized": True, "model": "fake"}

    def shutdown(self):
        return True


def route_pattern(path):
    return re.compile("^" + re.sub(r"\{[^/]+\}", "[^/]+", path) + "$")


def run_tests():

    print("\n==========================================")
    print("TEST: MONITORING DASHBOARD (10.1 - 10.7)")
    print("==========================================\n")

    html = DASHBOARD.read_text(encoding="utf-8")
    files = {n: (DASHBOARD.parent / n).read_text(encoding="utf-8") for n in ("aisty3d.js", "live.js", "care.js")}

    # ------------------------------------------
    # 1. Dashboard calls only existing API routes
    # ------------------------------------------
    print("[1] Dashboard API references...")
    app = create_app(runtime=None, api_token=TOKEN)
    routes = [route_pattern(path) for path in app.openapi()["paths"] if path.startswith("/api/")]
    calls = set()
    for raw in re.findall(r"""(?:api|post)\(\s*[`"'](/api/v1/[^`"'?]*)""", html + "".join(files.values())):
        calls.add(re.sub(r"\$\{[^}]+\}", "X", raw))
    print(f"{len(calls)} distinct API paths referenced")
    missing = sorted(path for path in calls if not any(p.match(path) for p in routes))
    assert not missing, f"Dashboard calls unknown API paths: {missing}"
    for needed in ("/api/v1/faces", "/api/v1/help", "/api/v1/robot/say", "/api/v1/assistant/request", "/api/v1/timeline", "/api/v1/notifications", "/api/v1/assistant", "/api/v1/robot", "/api/v1/ai/diagnostics", "/api/v1/system/modules", "/api/v1/settings",
                   "/api/v1/system/api-audit", "/api/v1/safety/detections/status", "/api/v1/reminders/adherence"):
        assert needed in calls, needed
    print("API references passed.")

    # ------------------------------------------
    # 2. JavaScript syntax and safety
    # ------------------------------------------
    print("\n[2] JavaScript...")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert len(scripts) == 4  # page, control centre, app shell, manual/faces/help
    node = shutil.which("node")
    if node:
        for index, script in enumerate(scripts + list(files.values())):
            path = Path(tempfile.gettempdir()) / f"mistycare_dashboard_{index}.js"
            path.write_text(script, encoding="utf-8")
            result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
            os.remove(path)
            assert result.returncode == 0, result.stderr
        print("Node syntax check passed.")
    else:
        print("Node.js not installed; syntax check skipped.")
    for added in scripts[1:] + list(files.values()):
        assert "innerHTML" not in added  # dynamic values only via textContent
    assert "localStorage" not in html and "sessionStorage.setItem(\"token" not in html  # token never stored
    assert all("bearerToken" not in added for added in scripts[1:] + list(files.values()))  # control centre never sees the token
    # Everything is served from this computer, and every element a script asks for exists.
    assert not re.search(r"""(?:src|href)=["']https?://""", html) and "@import" not in (DASHBOARD.parent / "dashboard.css").read_text(encoding="utf-8")
    ids = set(re.findall(r'\bid="([^"$]+)"', html)) | {"mc-safe-stop", "shell-mode", "page-system"}
    wanted = set(re.findall(r"""(?:\$|getElementById)\("([\w-]+)"\)""", "".join(scripts) + "".join(files.values())))
    assert not wanted - ids, wanted - ids
    # Navigation: every panel in the page belongs to exactly one section, and every heading in the map exists.
    stems = scripts[2][scripts[2].index("const STEMS"):scripts[2].index("const main =")]
    headings = [h for h in re.findall(r"<h2>([^<]+)</h2>", html)]
    for heading in headings:
        assert stems.count(f'"{heading}"') >= 1 or heading == "Control centre", f"Not in the navigation: {heading}"
    print("JavaScript passed.")

    # ------------------------------------------
    # 3. Robot (10.2) and AI (10.3) routes on a real runtime
    # ------------------------------------------
    print("\n[3] Robot and AI dashboard routes...")
    if Config.DATABASE_PATH.resolve() == (BASE_DIR / "data" / "mistycare.db").resolve():
        raise SystemExit("Refusing to run: set DATABASE_PATH to a scratch database first.")
    runtime = MistyCareApplication()
    assert runtime.initialize()
    runtime.conversation_engine.ai_client = FakeAI()
    runtime.deepseek_client = FakeAI()
    if not runtime.conversation_engine.initialized:
        runtime.conversation_engine.initialize()
    client = TestClient(create_app(runtime=runtime, api_token=TOKEN))
    headers = {"Authorization": "Bearer " + TOKEN}
    try:
        robot = client.get("/api/v1/robot", headers=headers).json()
        assert robot["state"]["mode"] == "SIMULATION" and robot["state"]["connected"] is True
        assert client.post("/api/v1/robot/expression", headers=headers, json={"expression": "HAPPY"}).json()["state"]["expression"] == "HAPPY"
        assert client.post("/api/v1/robot/expression", headers=headers, json={"expression": "ANGRY"}).status_code == 422
        led = client.post("/api/v1/robot/led", headers=headers, json={"red": 10, "green": 20, "blue": 30}).json()
        assert led["state"]["led_color"] == {"red": 10, "green": 20, "blue": 30}
        assert client.post("/api/v1/robot/led", headers=headers, json={"red": 300, "green": 0, "blue": 0}).status_code == 422
        client.post("/api/v1/companion/movements", headers=headers, json={"routine": "GENTLE_SWAY"})
        stopped = client.post("/api/v1/robot/stop", headers=headers).json()
        print(stopped["results"])
        assert stopped["success"] and stopped["state"]["moving"] is False
        assert stopped["state"]["led_color"] == {"red": 0, "green": 0, "blue": 0}
        assert stopped["state"]["expression"] == "NEUTRAL"

        client.post("/api/v1/chat", headers=headers, json={"message": "Hello"})
        diagnostics = client.get("/api/v1/ai/diagnostics", headers=headers).json()
        assert diagnostics["engine"]["turn_diagnostics"]["turns"] >= 1
        assert diagnostics["recent_turns"][0]["outcome"] == "SUCCESS"
        assert diagnostics["response_processing"]["statistics"]["processed"] >= 1
        assert "Hello" not in str(diagnostics)  # metadata only
        print("Robot and AI routes passed.")
    finally:
        runtime.shutdown()

    print("\nALL DASHBOARD TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
