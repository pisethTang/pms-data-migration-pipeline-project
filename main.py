"""
End-to-end runner for the PMS data migration pipeline.

This script runs every step in order, from mock legacy export generation
through to the final splose-ready import file and review report. All CSV
inputs and outputs live in the `output/` folder.
"""

import subprocess
import sys
from pathlib import Path


OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

STEPS = [
    "generate_initial_mock_data.py",
    "explore_data.py",
    "clean_id_name_dob.py",
    "clean_phone.py",
    "clean_medicare.py",
    "clean_categoricals.py",
    "clean_email.py",
    "finalize_and_report.py",
]


def run_step(script_name: str) -> None:
    print(f"\n{'=' * 70}", flush=True)
    print(f"Running {script_name}", flush=True)
    print("=" * 70, flush=True)
    result = subprocess.run([sys.executable, script_name], check=False)
    if result.returncode != 0:
        raise RuntimeError(f"{script_name} failed with exit code {result.returncode}")


def main() -> None:
    for step in STEPS:
        run_step(step)

    print("\n" + "=" * 70, flush=True)
    print("Pipeline complete.", flush=True)
    print("=" * 70, flush=True)
    print(f"Deliverables written to {OUTPUT_DIR.absolute()}:", flush=True)
    print("  - clean_import_ready.csv", flush=True)
    print("  - migration_review_report.csv", flush=True)
    print("Intermediate step files are also in output/ for inspection.", flush=True)


if __name__ == "__main__":
    main()
