"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

"Update and Restart" in the main window. Nothing is downloaded or installed.
"""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("matplotlib")
pytest.importorskip("astropy")
pytest.importorskip("openpyxl")
pytest.importorskip("requests")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

import src.ui.app.gui_workers as gui_workers
import src.ui.app.main_window as main_window
import src.ui.app.update_install as update_install
from src.backend.services.update_checker import UpdateCheckResult
from src.backend.services.update_installer import CHECKSUM_MESSAGE, InstallPlan, UpdateInstallError
from src.ui.gui_main import MainWindow

RESULT = UpdateCheckResult(
    status="update_available", current_version="3.4.0", latest_version="99.0.0",
    release_url="https://example.invalid/release", download_url="https://example.invalid/setup.exe",
    asset_name="setup.exe", asset_sha256="0" * 64,
)


class Install:
    """The started installer: these states, one for each time it is asked."""

    def __init__(self, *states, log=""):
        self.states, self.log = list(states), log

    def state(self):
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]

    def log_text(self):
        return self.log


@pytest.fixture
def flow(monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow(theme=None)

    class Flow:
        steps, boxes, started = [], [], []
        install = Install("waiting", "waiting", "ready")
        left = False
        prepared = ""
        download = staticmethod(lambda *_a, **_k: True)

    flow = Flow()
    flow.steps, flow.boxes, flow.started, flow.window = [], [], [], window
    installer = window._update_installer

    def show_box(box):
        flow.boxes.append((box.windowTitle(), box.text(), box.detailedText()))
        return QMessageBox.Ok

    def start_install(plan, path, sha256, staged):
        flow.started.append((plan.method, path, sha256, staged))
        if isinstance(flow.install, Exception):
            raise flow.install
        return flow.install

    monkeypatch.setattr(update_install, "install_plan", lambda: InstallPlan("appimage", "/app", "/app"))
    monkeypatch.setattr(update_install, "start_install", start_install)
    monkeypatch.setattr(update_install, "_leave", lambda: setattr(flow, "left", True))
    monkeypatch.setattr(update_install, "POLL_MS", 5)
    monkeypatch.setattr(update_install, "CLOSE_RETRY_MS", 5)
    monkeypatch.setattr(update_install, "discard_prepared", lambda staged: flow.steps.append(f"discard {staged}"))
    monkeypatch.setattr(gui_workers, "download_update", lambda *a, **k: flow.download(*a, **k))
    monkeypatch.setattr(gui_workers, "prepare_update", lambda *_a: flow.prepared)
    monkeypatch.setattr(QMessageBox, "exec", show_box)
    for name in ("information", "critical"):
        monkeypatch.setattr(
            QMessageBox, name, staticmethod(lambda _parent, title, text, *_a: flow.boxes.append((title, text, "")))
        )
    show_step = installer._show_step

    def record_step(text):
        flow.steps.append(text)
        show_step(text)

    monkeypatch.setattr(installer, "_show_step", record_step)

    def run(until, timeout=10_000):
        loop, timer, limit = QEventLoop(), QTimer(), QTimer()
        timer.timeout.connect(lambda: loop.quit() if until() else None)
        limit.setSingleShot(True)
        limit.timeout.connect(loop.quit)
        timer.start(5)
        limit.start(timeout)
        loop.exec()
        timer.stop()
        assert until(), (flow.steps, flow.boxes)

    flow.run = run
    yield flow
    window._closing_for_update = True
    window.close()
    app.processEvents()


def pending(window):
    return window._ui_settings.value(update_install.PENDING_KEY, "")


def test_update_and_restart_closes_the_app_once_permission_is_given(flow):
    flow.prepared = "/new"
    flow.window.show()
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.left)
    assert flow.steps == [
        "Preparing the update...",
        "Waiting for permission to install the update...",
        "Closing the app to install the update...",
    ]
    path = str(update_install.updates_folder() / "setup.exe")
    assert flow.started == [("appimage", path, "0" * 64, "/new")]
    assert pending(flow.window) == "99.0.0"
    assert not flow.window.isVisible()
    assert flow.boxes == []


def test_without_permission_the_app_stays_open(flow):
    flow.install = Install("waiting", "failed", log="Request dismissed")
    flow.window.show()
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.boxes)
    title, text, details = flow.boxes[0]
    assert title == "Update Not Installed" and "permission was not given" in text and details == "Request dismissed"
    assert flow.window.isVisible() and not flow.left
    assert not pending(flow.window)
    assert flow.window._update_download_progress_dialog is None
    # It can be tried again.
    flow.install = Install("ready")
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.left)


def test_a_cancelled_save_question_stops_the_update(flow, monkeypatch):
    flow.prepared = "/new"
    monkeypatch.setattr(flow.window, "_maybe_prompt_save_dirty", lambda: False)
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: "discard /new" in flow.steps)
    assert flow.started == [] and flow.boxes == [] and not flow.left
    assert flow.window._closing_for_update is False


def test_the_save_question_is_asked_only_once(flow, monkeypatch):
    asked = []
    monkeypatch.setattr(flow.window, "_maybe_prompt_save_dirty", lambda: asked.append(1) or True)
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.left)
    assert asked == [1]


def test_a_damaged_download_is_reported(flow):
    def damaged(*_args, **_kwargs):
        raise UpdateInstallError(CHECKSUM_MESSAGE)

    flow.download = damaged
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.boxes and flow.window._update_download_thread is None)
    assert flow.boxes == [("Update Download Failed", f"Could not download the update.\n\n{CHECKSUM_MESSAGE}", "")]
    assert flow.started == []


def test_cancel_stops_the_download(flow):
    def slow(*_args, cancelled, progress, **_kwargs):
        import time

        while not cancelled():
            progress(1, 100)
            time.sleep(0.005)
        return False

    flow.download = slow
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.window._update_download_progress_dialog.maximum() == 100)
    flow.window._update_download_progress_dialog.canceled.emit()
    flow.run(lambda: flow.window._update_download_thread is None)
    assert flow.started == [] and flow.boxes == [] and flow.window._update_download_progress_dialog is None


def test_an_installer_that_cannot_start_is_reported(flow):
    flow.install = OSError("blocked by the antivirus")
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.boxes)
    assert flow.boxes[0][0] == "Update Not Installed" and "blocked by the antivirus" in flow.boxes[0][1]
    assert not pending(flow.window)


def test_a_working_window_puts_the_update_off(flow, monkeypatch):
    monkeypatch.setattr(flow.window._update_installer, "_busy_window", lambda: True)
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.boxes)
    assert flow.boxes[0][0] == "Update Ready" and flow.started == []


def test_closing_is_tried_again_while_background_work_ends(flow, monkeypatch):
    close, tries = flow.window.close, []
    monkeypatch.setattr(flow.window, "close", lambda: tries.append(1) or (len(tries) > 2 and close()))
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.left)
    assert len(tries) == 3


def test_an_app_that_cannot_close_says_so(flow, monkeypatch):
    monkeypatch.setattr(update_install, "CLOSE_ATTEMPTS", 2)
    monkeypatch.setattr(flow.window, "close", lambda: False)
    flow.window._update_installer.start(RESULT)
    flow.run(lambda: flow.boxes)
    assert "still busy" in flow.boxes[0][1]
    assert not flow.left and flow.window._closing_for_update is False
    monkeypatch.undo()


@pytest.mark.parametrize("changes, offered", [
    ({}, True), ({"asset_sha256": None}, False), ({"asset_name": None}, False),
    ({"download_url": "http://example.invalid/setup.exe"}, False),
])
def test_the_button_needs_a_checksum_and_a_copy_that_can_be_replaced(flow, monkeypatch, changes, offered):
    from dataclasses import replace

    buttons = []

    def show(box):
        buttons.append([button.text() for button in box.buttons()])
        return QMessageBox.Close

    monkeypatch.setattr(QMessageBox, "exec", show)
    flow.window._show_update_available_dialog(replace(RESULT, **changes))
    assert ("Update and Restart" in buttons[0]) is offered
    assert "Download" in buttons[0]
    monkeypatch.setattr(update_install, "install_plan", lambda: None)
    flow.window._show_update_available_dialog(RESULT)
    assert "Update and Restart" not in buttons[1] and "Download" in buttons[1]


def test_the_button_starts_the_update(flow, monkeypatch):
    started = []
    monkeypatch.setattr(flow.window._update_installer, "start", started.append)
    monkeypatch.setattr(flow.window, "_start_update_download", lambda _result: pytest.fail("the plain download"))
    monkeypatch.setattr(QMessageBox, "exec", lambda _box: 0)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: box.defaultButton())
    flow.window._show_update_available_dialog(RESULT)
    assert started == [RESULT]


def test_the_next_start_says_what_happened(flow, monkeypatch):
    window = flow.window
    monkeypatch.setattr(window, "check_for_app_updates", lambda **_k: None)
    window.check_for_startup_updates()
    assert flow.boxes == []

    window._ui_settings.setValue(update_install.PENDING_KEY, "99.0.0")
    folder = update_install.updates_folder()
    folder.mkdir(parents=True)
    (folder / "install.log").write_text("E: broken packages", encoding="utf-8")
    window.check_for_startup_updates()
    title, text, details = flow.boxes[0]
    assert title == "Update Not Installed" and "v99.0.0 was not installed" in text and "broken packages" in details
    assert not pending(window)

    window._ui_settings.setValue(update_install.PENDING_KEY, "1.0.0")
    (folder / "setup.exe").write_text("", encoding="utf-8")
    window.check_for_startup_updates()
    assert len(flow.boxes) == 1
    window._update_check_interactive = False
    window._on_update_check_finished(
        UpdateCheckResult(status="up_to_date", current_version=main_window.APP_VERSION, latest_version="1.0.0")
    )
    assert window.statusBar().currentMessage() == "Updated to v1.0.0."
    assert list(folder.iterdir()) == []


def test_a_download_that_was_put_off_is_kept(flow, monkeypatch):
    monkeypatch.setattr(flow.window, "_show_update_available_dialog", lambda _result: None)
    folder = update_install.updates_folder()
    folder.mkdir(parents=True)
    for name in ("setup.exe", "older.exe"):
        (folder / name).write_text("", encoding="utf-8")
    flow.window._on_update_check_finished(RESULT)
    assert [path.name for path in folder.iterdir()] == ["setup.exe"]
