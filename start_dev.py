#!/usr/bin/env python3
"""Single-command cross-platform launcher for OmniQuery AI development servers."""
import os
import sys
import subprocess
import time
import signal

def main():
    root_dir = os.path.dirname(os.path.abspath(__file__))
    backend_dir = os.path.join(root_dir, "backend")
    frontend_dir = os.path.join(root_dir, "frontend")

    print("=" * 60)
    print("OmniQuery AI: Autonomous BI & Data Analyst Platform")
    print("Zero-Cost Embedded DuckDB OLAP & Google Gemini Intelligence")
    print("=" * 60)

    # 1. Start Backend
    print("[1/2] Launching Backend on http://localhost:8000...")
    backend_proc = subprocess.Popen(
        [sys.executable, "-m", "app.main"],
        cwd=backend_dir
    )

    # 2. Start Frontend
    print("[2/2] Launching Frontend on http://localhost:5173...")
    npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    frontend_proc = subprocess.Popen(
        [npm_cmd, "run", "dev"],
        cwd=frontend_dir
    )

    print("\n✓ Both services active!")
    print("  • Frontend Canvas:  http://localhost:5173")
    print("  • Backend API Docs: http://localhost:8000/docs")
    print("\nPress Ctrl+C to terminate both servers.\n")

    def handle_exit(sig, frame):
        print("\nShutting down OmniQuery AI services...")
        backend_proc.terminate()
        frontend_proc.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_exit)
    signal.signal(signal.SIGTERM, handle_exit)

    try:
        while True:
            time.sleep(1)
            if backend_proc.poll() is not None:
                print("Backend terminated unexpectedly.")
                break
            if frontend_proc.poll() is not None:
                print("Frontend terminated unexpectedly.")
                break
    except KeyboardInterrupt:
        handle_exit(None, None)

if __name__ == "__main__":
    main()
