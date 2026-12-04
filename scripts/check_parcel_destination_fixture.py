"""Verify the checked-in parcel repair and test in a temporary, trusted fixture."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/parcel_destination_bug"
REFERENCE = ROOT / "evaluation/fixtures/parcel-destination"


def main():
    with tempfile.TemporaryDirectory(prefix="devpilot-parcel-fixture-") as directory:
        repo = Path(directory) / "repo"
        shutil.copytree(FIXTURE, repo)

        def run_tests(pattern):
            return subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-v", "-s", "tests", "-p", pattern],
                cwd=repo,
                capture_output=True,
                text=True,
                timeout=15,
            )

        def require(result, status, output):
            if result.returncode != status or output not in result.stderr:
                raise SystemExit(result.stdout + result.stderr)

        require(run_tests("test_quote.py"), 0, "Ran 3 tests")
        shutil.copy2(REFERENCE / "test_regression.py", repo / "tests")
        require(run_tests("test_regression.py"), 1, "AssertionError: ValueError not raised")
        subprocess.run(
            ["git", "apply", str(REFERENCE / "fix.patch")], cwd=repo, check=True, timeout=15
        )
        require(run_tests("test_*.py"), 0, "Ran 4 tests")
    print("Baseline: 3 passed. Regression: failed before the patch. Patched: all 4 passed.")


if __name__ == "__main__":
    main()
