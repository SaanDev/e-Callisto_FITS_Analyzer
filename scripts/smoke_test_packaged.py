"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KNOWN_MOVIE_URL = "https://cdaw.gsfc.nasa.gov/CME_list/nrl_mpg/2025_11/251103_c2.mpg"


def _default_executable(repo_root: Path) -> Path:
    if sys.platform.startswith("win"):
        return repo_root / "dist" / "e-Callisto FITS Analyzer" / "e-Callisto FITS Analyzer.exe"
    if sys.platform == "darwin":
        return repo_root / "dist" / "e-Callisto FITS Analyzer.app" / "Contents" / "MacOS" / "e-Callisto FITS Analyzer"
    return repo_root / "dist" / "e-callisto-fits-analyzer" / "e-callisto-fits-analyzer"


def _output_tail(log, max_lines: int = 40) -> str:
    """The last lines the app printed, to show why a check failed."""
    try:
        log.flush()
        log.seek(0)
        lines = log.read().decode("utf-8", errors="replace").splitlines()
    except Exception:
        return ""
    tail = [line for line in lines if line.strip()][-max_lines:]
    if not tail:
        return "\n  (the app printed nothing)"
    return "\n  Last output from the app:\n" + "\n".join(f"    {line}" for line in tail)


def _start_and_check(command: list[str], timeout_s: float, startup_grace_s: float = 2.0) -> tuple[bool, str]:
    with tempfile.TemporaryFile() as log:
        return _start_and_check_logged(command, timeout_s, startup_grace_s, log)


def _start_and_check_logged(command: list[str], timeout_s: float, startup_grace_s: float, log) -> tuple[bool, str]:
    env = os.environ.copy()
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env.setdefault("QT_OPENGL", "software")

    # The app's output goes to a temporary file: a pipe could fill and block
    # it, and the output is only needed when a check fails.
    kwargs = {
        "stdout": log,
        "stderr": subprocess.STDOUT,
        "env": env,
    }
    if platform.system() == "Windows":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    else:
        kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen(command, **kwargs)
    except Exception as exc:
        return False, f"Failed to spawn process: {exc}"

    deadline = time.monotonic() + float(timeout_s)
    started = False
    while time.monotonic() < deadline:
        exit_code = proc.poll()
        if exit_code is None:
            if time.monotonic() + startup_grace_s > deadline:
                started = True
                break
            time.sleep(0.1)
            continue

        return False, f"Process exited early with code {exit_code}" + _output_tail(log)

    if not started and proc.poll() is None:
        started = True

    if proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    return started, ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Run packaged app smoke tests.")
    parser.add_argument("--exe", default="", help="Path to packaged executable.")
    parser.add_argument("--timeout", type=float, default=8.0, help="Timeout per smoke check in seconds.")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    exe_path = Path(args.exe).expanduser().resolve() if args.exe else _default_executable(repo_root)

    if not exe_path.exists():
        print(f"Executable not found: {exe_path}", file=sys.stderr)
        return 2

    helper_cmd = [
        str(exe_path),
        "--mode=cme-helper",
        "--movie-url",
        KNOWN_MOVIE_URL,
        "--movie-title",
        "CME Helper Smoke Test",
    ]
    ok, error = _start_and_check(helper_cmd, timeout_s=args.timeout)
    if not ok:
        print(f"Helper smoke check failed: {error}", file=sys.stderr)
        return 3

    app_cmd = [str(exe_path)]
    ok, error = _start_and_check(app_cmd, timeout_s=args.timeout)
    if not ok:
        print(f"Main app smoke check failed: {error}", file=sys.stderr)
        return 4

    print("Packaged smoke checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
