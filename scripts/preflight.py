"""Non-destructive infrastructure preflight.

Reports host capacity and dependency readiness. Never deletes or mutates anything.
"""

import json
import os
import platform
import shutil
import socket
import subprocess

MIN_DISK_GB = 15
PREFERRED_DISK_GB = "30-50"
REQUIRED_PORTS = (80, 443, 5432, 6379, 9000, 9001)


def disk_free_gb(path: str | None = None) -> float:
    target = path or os.path.abspath(os.sep)
    return shutil.disk_usage(target).free / (1024**3)


def docker_available() -> bool:
    try:
        return (
            subprocess.run(
                ["docker", "info"], capture_output=True, timeout=15
            ).returncode
            == 0
        )
    except Exception:
        return False


def ram_gb() -> float | None:
    try:
        import psutil  # type: ignore

        return round(psutil.virtual_memory().total / (1024**3), 1)
    except Exception:
        return None


def cpu_count() -> int | None:
    return os.cpu_count()


def port_open(port: int) -> bool:
    sock = socket.socket()
    sock.settimeout(0.2)
    try:
        return sock.connect_ex(("127.0.0.1", port)) == 0
    finally:
        sock.close()


def dependencies() -> dict:
    return {
        "python": platform.python_version(),
        "node": shutil.which("node") is not None,
        "docker": shutil.which("docker") is not None,
        "npx": shutil.which("npx") is not None,
    }


def is_blocked(report: dict) -> bool:
    return report["disk_free_gb"] < MIN_DISK_GB or not report["docker_available"]


def run_preflight() -> dict:
    report = {
        "disk_free_gb": round(disk_free_gb(), 1),
        "disk_min_gb": MIN_DISK_GB,
        "disk_preferred_gb": PREFERRED_DISK_GB,
        "docker_available": docker_available(),
        "ram_gb": ram_gb(),
        "cpu_count": cpu_count(),
        "ports": {str(port): port_open(port) for port in REQUIRED_PORTS},
        "dependencies": dependencies(),
    }
    report["blocked"] = is_blocked(report)
    return report


def main() -> None:
    report = run_preflight()
    print(json.dumps(report, indent=2))
    raise SystemExit(1 if report["blocked"] else 0)


if __name__ == "__main__":
    main()
