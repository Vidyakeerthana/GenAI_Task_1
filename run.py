"""Single-command launcher for IntraSocial (FastAPI REST API + Streamlit UI on LAN)."""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time

from intrasocial import config


def get_lan_ip() -> str:
    """Detect the primary LAN IPv4 address of this machine."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main() -> None:
    lan_ip = get_lan_ip()
    env = os.environ.copy()
    env.setdefault("INTRASOCIAL_API_URL", f"http://127.0.0.1:{config.API_PORT}")

    api_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "intrasocial.api.server:app",
        "--host",
        config.API_HOST,
        "--port",
        str(config.API_PORT),
    ]
    ui_cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "intrasocial/ui/app.py",
        "--server.address",
        config.UI_HOST,
        "--server.port",
        str(config.UI_PORT),
        "--server.headless",
        "true",
    ]

    print("Starting IntraSocial...")
    print(f"  Local UI:   http://localhost:{config.UI_PORT}")
    print(f"  LAN UI:     http://{lan_ip}:{config.UI_PORT}")
    print(f"  REST API:   http://{lan_ip}:{config.API_PORT}/docs")
    print("Press Ctrl+C to stop both services.\n")

    api_proc = subprocess.Popen(api_cmd, env=env)
    time.sleep(1.5)
    ui_proc = subprocess.Popen(ui_cmd, env=env)

    def shutdown(*_: object) -> None:
        for proc in (ui_proc, api_proc):
            if proc.poll() is None:
                proc.terminate()
        for proc in (ui_proc, api_proc):
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    try:
        while True:
            if api_proc.poll() is not None or ui_proc.poll() is not None:
                shutdown()
            time.sleep(1)
    except KeyboardInterrupt:
        shutdown()


if __name__ == "__main__":
    main()
