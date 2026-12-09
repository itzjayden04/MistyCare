"""Run every MistyCare manual test against a throw-away database (roadmap 13.1).

Usage (from the project folder, inside .venv):
    python -m tests.run_all_tests            # all offline tests
    python -m tests.run_all_tests --live     # also the tests that call DeepSeek/Gemini

Each test runs in its own process with DATABASE_PATH pointing at a fresh
temporary SQLite file, so data/mistycare.db is never touched.
"""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LIVE_TESTS = {
    "test_deepseek_client_manual",
    "test_gemini_client_manual",
    "test_conversation_integration_manual",
}


def main():
    live = "--live" in sys.argv[1:]
    project = Path(__file__).resolve().parent.parent
    tests = sorted(p.stem for p in (project / "tests").glob("test_*_manual.py"))
    with tempfile.TemporaryDirectory(prefix="mistycare-tests-") as folder:
        env = dict(os.environ, DATABASE_PATH=str(Path(folder) / "test.db"), PYTHONIOENCODING="utf-8",
                   MISTYCARE_LOG_FILE=str(Path(folder) / "test.log"))  # keep the real log clean
        passed, failed, skipped = [], [], []
        for name in tests:
            if name in LIVE_TESTS and not live:
                skipped.append(name)
                continue
            started = time.perf_counter()
            result = subprocess.run([sys.executable, "-m", f"tests.{name}"], cwd=project, env=env,
                                    capture_output=True, text=True, encoding="utf-8", errors="replace")
            seconds = time.perf_counter() - started
            if result.returncode == 0:
                passed.append(name)
                print(f"PASS  {name}  ({seconds:.1f}s)")
            else:
                failed.append(name)
                print(f"FAIL  {name}  ({seconds:.1f}s)")
                tail = [line for line in (result.stdout + result.stderr).splitlines() if "| INFO" not in line][-12:]
                print("      " + "\n      ".join(tail))
    print(f"\n{len(passed)} passed, {len(failed)} failed, {len(skipped)} skipped (live API tests; use --live).")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
