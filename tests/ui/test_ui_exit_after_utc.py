"""
The process ends cleanly after the time axis was switched to UT.

Python's last garbage collection runs after Qt's application is gone. A main
window that is still waiting for it, because something it owns holds it back,
is disconnected from every timer that is still pending. PySide releases the
connected function there without holding Python's lock. When nothing else holds
that function (a test replaced the method and put the original back), the
process ends with a segmentation fault.

Each scenario runs in its own process, because the crash comes after the last
line of the program.
"""

from __future__ import annotations

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("astropy")
pytest.importorskip("matplotlib")

ROOT = Path(__file__).resolve().parents[2]
REPEATS = 3

PROGRAM = r'''
import atexit, os, sys, weakref

folder, scenario = sys.argv[1:]
window_ref = None

def report():
    print("window left over:", window_ref is not None and window_ref() is not None, flush=True)

# Registered before PySide is imported, so it runs after PySide has ended Qt.
atexit.register(report)

from PySide6 import QtCore

class IsolatedSettings(QtCore.QSettings):
    """Never the real settings of the person who runs the tests."""
    def __init__(self, *args):
        if len(args) >= 2 and isinstance(args[0], str) and isinstance(args[1], str):
            args = (os.path.join(folder, "settings.ini"), QtCore.QSettings.IniFormat)
        super().__init__(*args)

QtCore.QSettings = IsolatedSettings

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import src.ui.app.main_window as main_window
from tests.helpers.learmonth import write_test_callisto_fit

assert main_window.QSettings is IsolatedSettings
MainWindow = main_window.MainWindow

def close_a_window():
    global window_ref
    original = MainWindow._prompt_recovery_if_needed
    MainWindow._prompt_recovery_if_needed = lambda self: None
    window = MainWindow(theme=None)
    window_ref = weakref.ref(window)
    if scenario == "utc":
        window.load_fits_into_main(str(write_test_callisto_fit(
            os.path.join(folder, "BIR_20240510_063000_01.fit"),
            data=(np.arange(2400) % 200).reshape(40, 60).astype(np.uint8),
            freqs=np.linspace(80.0, 20.0, 40), time=np.linspace(0.0, 1800.0, 60),
            date_obs="2024/05/10", time_obs="06:30:00",
        )))
        window.set_axis_to_utc()
        for _ in range(20):  # the plot is drawn from the event loop
            app.processEvents()
        assert window.canvas.ax.xaxis.get_major_formatter()(60.0, 0) == "06:31"
        QTimer.singleShot(600000, window._prompt_recovery_if_needed)
    else:
        # Any cycle keeps the window. Its own recovery timer has not fired,
        # because the event loop does not run in this scenario.
        window.itself = window
    MainWindow._prompt_recovery_if_needed = original
    window._project_dirty = False
    assert window.close()

app = QApplication([])
close_a_window()
print("closed", flush=True)
'''


def _run(folder: Path, scenario: str) -> tuple[int, str]:
    folder.mkdir()
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    env["PYTHONPATH"] = os.pathsep.join(part for part in (str(ROOT), env.get("PYTHONPATH", "")) if part)
    done = subprocess.run(
        [sys.executable, "-c", PROGRAM, str(folder), scenario],
        cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        timeout=100, text=True, encoding="utf-8", errors="replace",
    )
    return done.returncode, done.stdout


def _run_repeatedly(tmp_path: Path, scenario: str) -> list[tuple[int, str]]:
    with ThreadPoolExecutor(REPEATS) as pool:
        return list(pool.map(lambda n: _run(tmp_path / f"{scenario}{n}", scenario), range(REPEATS)))


def test_the_process_ends_cleanly_after_switching_to_utc(tmp_path):
    for code, output in _run_repeatedly(tmp_path, "utc"):
        assert "closed" in output, output
        assert "window left over: False" in output, output
        assert code == 0, output


def test_the_recovery_timer_does_not_outlive_the_window(tmp_path):
    for code, output in _run_repeatedly(tmp_path, "recovery timer"):
        assert "closed" in output, output
        assert code == 0, output
