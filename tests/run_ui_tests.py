"""
Runs the window tests, each file in its own process.

    python tests/run_ui_tests.py                  every file in tests/ui
    python tests/run_ui_tests.py type_ii report   only files whose name contains one of these
    python tests/run_ui_tests.py --jobs 8

One process per file, because a window left open or a Qt crash in one file must
not take the others with it. The files are independent, so several run at once.
Windows are drawn off screen. The exit code is 1 when any file fails.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
#: pytest's exit code when a file has no tests to run (all skipped at import).
NO_TESTS = 5


def run_file(path: Path, temp_root: Path, test_timeout: int, file_timeout: int) -> tuple[Path, int, float, str]:
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    command = [
        sys.executable, "-m", "pytest", "-q", f"--timeout={test_timeout}",
        f"--basetemp={temp_root / path.stem}", str(path),
    ]
    started = time.monotonic()
    try:
        done = subprocess.run(
            command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=file_timeout, text=True, encoding="utf-8", errors="replace",
        )
        code, output = done.returncode, done.stdout
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or b""
        output = partial if isinstance(partial, str) else partial.decode("utf-8", "replace")
        code, output = 1, f"{output}\nStopped after {file_timeout} s."
    return path, code, time.monotonic() - started, output


def last_line(output: str) -> str:
    lines = [line for line in output.splitlines() if line.strip()]
    return lines[-1].strip("= ") if lines else "no output"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", help="run only files whose name contains one of these")
    parser.add_argument("--jobs", type=int, default=max(1, min(8, (os.cpu_count() or 2) // 2)))
    parser.add_argument("--timeout", type=int, default=120, help="seconds allowed for one test")
    parser.add_argument("--file-timeout", type=int, default=900, help="seconds allowed for one file")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files = sorted((ROOT / "tests" / "ui").glob("test_*.py"))
    if args.names:
        files = [path for path in files if any(name in path.stem for name in args.names)]
    if not files:
        print("No test files match.")
        return 1

    failed = []
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ecallisto_ui_", ignore_cleanup_errors=True) as temp:
        with ThreadPoolExecutor(max(1, args.jobs)) as pool:
            jobs = [pool.submit(run_file, path, Path(temp), args.timeout, args.file_timeout) for path in files]
            for job in as_completed(jobs):
                path, code, seconds, output = job.result()
                good = code in (0, NO_TESTS)
                print(f"{'ok  ' if good else 'FAIL'} {path.stem} ({seconds:.0f} s): {last_line(output)}", flush=True)
                if not good:
                    failed.append((path, output))
    for path, output in failed:
        print(f"\n===== {path.stem} =====\n{output}")
    print(f"\n{len(files) - len(failed)} of {len(files)} files passed in {time.monotonic() - started:.0f} s.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
