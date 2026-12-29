"""Run every AIstyCARE manual test against a throw-away database (roadmap 13.1).

Usage (from the project folder, inside .venv):
    python -m tests.run_all_tests            # all offline tests
    python -m tests.run_all_tests --live     # also the tests that call DeepSeek/Gemini

Each test runs in its own process with DATABASE_PATH pointing at a fresh
temporary SQLite file, so data/mistycare.db is never touched. Up to four tests
run at the same time; the timing test runs alone so its numbers stay reliable.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

LIVE_TESTS = {
    "test_deepseek_client_manual",
    "test_gemini_client_manual",
    "test_conversation_integration_manual",
}


# Measures response times, so it runs on its own after the others.
RUN_ALONE = {"test_system_scenarios_manual"}
WORKERS = max(2, min(4, (os.cpu_count() or 2) // 2))


def prepare_database(project, folder):
    """An empty database with every table; each test starts from its own copy."""
    template = Path(folder) / "template.db"
    subprocess.run([sys.executable, "-c", "from database import DatabaseManager as D; assert D.initialize(); D.shutdown()"],
                   cwd=project, check=True, capture_output=True,
                   env=dict(os.environ, DATABASE_PATH=str(template), MISTYCARE_LOG_FILE=str(Path(folder) / "t.log")))
    return template


def run_one(name, project, template):
    """Run one test in its own process with its own scratch database and log."""
    with tempfile.TemporaryDirectory(prefix="aistycare-test-", ignore_cleanup_errors=True) as folder:
        shutil.copy(template, Path(folder) / "test.db")
        env = dict(os.environ, DATABASE_PATH=str(Path(folder) / "test.db"), PYTHONIOENCODING="utf-8",
                   MISTYCARE_LOG_FILE=str(Path(folder) / "test.log"))  # keep the real log clean
        started = time.perf_counter()
        result = subprocess.run([sys.executable, "-m", f"tests.{name}"], cwd=project, env=env,
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
        return name, result, time.perf_counter() - started


def main():
    live = "--live" in sys.argv[1:]
    project = Path(__file__).resolve().parent.parent
    names = sorted(p.stem for p in (project / "tests").glob("test_*_manual.py"))
    skipped = [n for n in names if n in LIVE_TESTS and not live]
    # Live tests share one API key: run them one by one, like the timing test.
    alone = [n for n in names if n not in skipped and (n in RUN_ALONE or n in LIVE_TESTS)]
    together = [n for n in names if n not in skipped and n not in alone]
    failed, passed = [], []

    def report(outcome):
        name, result, seconds = outcome
        (failed if result.returncode else passed).append(name)
        print(f"{'FAIL' if result.returncode else 'PASS'}  {name}  ({seconds:.1f}s)", flush=True)
        if result.returncode:
            tail = [line for line in (result.stdout + result.stderr).splitlines() if "| INFO" not in line][-12:]
            print("      " + "\n      ".join(tail))

    with tempfile.TemporaryDirectory(prefix="aistycare-tests-", ignore_cleanup_errors=True) as folder:
        template = prepare_database(project, folder)
        with ThreadPoolExecutor(WORKERS) as pool:
            for future in as_completed([pool.submit(run_one, name, project, template) for name in together]):
                report(future.result())
        for name in alone:
            report(run_one(name, project, template))
    print(f"\n{len(passed)} passed, {len(failed)} failed, {len(skipped)} skipped (live API tests; use --live).")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
