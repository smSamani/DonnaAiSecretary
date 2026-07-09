#!/usr/bin/env python3
import subprocess
import sys
import os
from pathlib import Path

def run_command(cmd, desc):
    print(f"--- Running: {desc} ---")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"FAILED: {desc}")
        print(result.stdout)
        print(result.stderr)
        sys.exit(1)
    else:
        print(f"SUCCESS: {desc}")
        print(result.stdout)

def main():
    root_dir = Path(__file__).parent.parent
    os.chdir(root_dir)
    
    # 1. Compile modules
    run_command(
        [sys.executable, "-m", "compileall", "app", "tests", "scripts"],
        "Compile Python files"
    )
    
    # 2. Run unit tests (smoke tests & config tests)
    run_command(
        [sys.executable, "-m", "unittest", "discover", "tests"],
        "Run unit tests"
    )
    
    # 3. Run debug scripts
    run_command(
        [sys.executable, "scripts/debug_db_models.py"],
        "DB Models Output"
    )
    run_command(
        [sys.executable, "scripts/debug_db_connection.py"],
        "DB Connection"
    )
    run_command(
        [sys.executable, "scripts/debug_repository_smoke.py"],
        "Repository Smoke Tests"
    )
    run_command(
        [sys.executable, "scripts/debug_graph_checkpoint.py"],
        "Graph Checkpoint Tests"
    )
    run_command(
        [sys.executable, "scripts/debug_agent_route.py"],
        "Agent Route Smoke Check"
    )
    run_command(
        [sys.executable, "scripts/debug_telegram_delivery.py"],
        "Telegram Delivery Debug"
    )
    run_command(
        [sys.executable, "scripts/debug_presentation_cards.py"],
        "Presentation Cards Debug"
    )
    run_command(
        [sys.executable, "scripts/debug_context_switch.py"],
        "Context Switch Debug"
    )
    run_command(
        [sys.executable, "scripts/debug_e2e_save_note.py"],
        "E2E Save Note Debug"
    )
    run_command(
        [sys.executable, "scripts/debug_e2e_read_memory.py"],
        "E2E Read Memory Debug"
    )
    run_command(
        [sys.executable, "scripts/debug_e2e_reminder_create.py"],
        "E2E Reminder Create Debug"
    )
    run_command(
        [sys.executable, "scripts/debug_e2e_mark_done.py"],
        "E2E Mark Done Debug"
    )
    run_command(
        [sys.executable, "scripts/debug_e2e_reply_context.py"],
        "E2E Reply Context Debug"
    )
    run_command(
        [sys.executable, "scripts/debug_idempotency.py"],
        "Idempotency Debug"
    )
    run_command(
        [sys.executable, "scripts/debug_sprint18_smoke.py"],
        "Sprint 18 Smoke (extractor, resolver, worker, approval, agent)"
    )
    run_command(
        [sys.executable, "scripts/secret_scan.py"],
        "Secret Scan"
    )
    run_command(
        [sys.executable, "scripts/debug_dependency_versions.py"],
        "Dependency Version Check"
    )
    
    print("All debug checks passed successfully.")

if __name__ == "__main__":
    main()
