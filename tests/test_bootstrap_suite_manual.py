
"""
AIstyCARE - Bootstrap Verification Suite

Runs the application bootstrap tests
in separate Python processes.
"""

import subprocess
import sys

from monitoring.logger import setup_logger


logger = setup_logger("AIstyCARE.BootstrapSuite")


# ==========================================
# TEST SUITE
# ==========================================

TEST_MODULES = [

    "tests.test_application_manual",

    "tests.test_application_lifecycle_manual",

    "tests.test_application_status_manual",

    "tests.test_application_failure_manual"
]


# ==========================================
# RUN TESTS
# ==========================================

print("\n========== AISTYCARE BOOTSTRAP TEST SUITE ==========")

failed_tests = []

for test_module in TEST_MODULES:

    print("\n------------------------------------------")
    print("Running:", test_module)
    print("------------------------------------------")

    result = subprocess.run(
        [sys.executable, "-m", test_module],
        capture_output=False
    )

    if result.returncode == 0:

        print(f"PASSED: {test_module}")

    else:

        print(f"FAILED: {test_module}")

        failed_tests.append(test_module)


# ==========================================
# RESULTS
# ==========================================

print("\n========== FINAL TEST RESULTS ==========")

if failed_tests:

    print("\nFailed tests:")

    for test in failed_tests:

        print("-", test)

    logger.error(
        "Bootstrap verification failed."
    )

    raise SystemExit(1)

else:

    print("\nAll bootstrap tests passed.")

    logger.info(
        "Bootstrap verification completed successfully."
    )

    print("\nMISTYCARE BOOTSTRAP VERIFIED SUCCESSFULLY.")
