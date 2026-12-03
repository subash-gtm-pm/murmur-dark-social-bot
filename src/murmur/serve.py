"""Run the offline demo, then the API and the dashboard in one process group."""

from __future__ import annotations

import subprocess
import sys

from murmur.config import repo_root
from murmur.demo import main as demo_main


def main() -> None:
    demo_main()
    root = repo_root()
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "murmur.api:app",
            "--host",
            "0.0.0.0",
            "--port",
            "4317",
        ],
        cwd=root,
    )
    try:
        subprocess.check_call(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(root / "streamlit_app" / "app.py"),
                "--server.port",
                "4318",
                "--server.address",
                "0.0.0.0",
                "--server.headless",
                "true",
            ],
            cwd=root,
        )
    finally:
        api.terminate()


if __name__ == "__main__":
    main()
