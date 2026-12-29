"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

"Update and Restart" of the main window.

What is installed, and how, is in ``src/backend/services/update_installer.py``.
This part shows the progress, asks about an unsaved project, waits for the
permission to install, and closes the app. Until the permission is given,
everything can still be called off and the app stays as it is.

The next start reads ``updates/pending_version`` from the settings and says
whether the update was installed.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QStandardPaths, Qt, QThread, QTimer, Slot
from PySide6.QtWidgets import QApplication, QMessageBox

from src.backend.services.update_checker import is_newer_version
from src.backend.services.update_installer import (
    STATE_READY,
    STATE_WAITING,
    clear_updates,
    discard_prepared,
    install_plan,
    read_log,
    safe_file_name,
    start_install,
)
from src.ui.app.gui_workers import UpdatePrepareWorker
from src.ui.common.backend_texts import backend_text
from src.ui.common.i18n import tr
from src.version import APP_VERSION

PENDING_KEY = "updates/pending_version"
POLL_MS = 200
#: How often closing is tried again while background work winds down: one minute.
CLOSE_RETRY_MS = 500
CLOSE_ATTEMPTS = 120


def updates_folder() -> Path:
    """Where updates are downloaded to. ``ECALLISTO_UPDATES_DIR`` overrides it (tests)."""
    override = os.environ.get("ECALLISTO_UPDATES_DIR", "").strip()
    if override:
        return Path(override)
    cache = str(QStandardPaths.writableLocation(QStandardPaths.CacheLocation) or "").strip()
    return Path(cache or os.path.join(tempfile.gettempdir(), "e-callisto-fits-analyzer")) / "updates"


class UpdateInstaller(QObject):
    """Belongs to the main window, its parent. It uses the window's download dialog and thread."""

    def __init__(self, window):
        super().__init__(window)
        self._result = None
        self._plan = None
        self._path = ""
        #: The prepared copy ("" when none is needed); None until the worker is done.
        self._staged = None
        self._install = None
        self._close_attempts = 0
        self._updated_to = ""
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)

    # -------------------------------------------------------------- offering

    def plan_for(self, result):
        """How ``result`` can be installed from here; None when it can only be downloaded."""
        url = str(getattr(result, "download_url", "") or "")
        name = safe_file_name(getattr(result, "asset_name", ""))
        if not name or not getattr(result, "asset_sha256", None) or not url.startswith("https://"):
            return None
        return install_plan()

    # ----------------------------------------------------------- downloading

    def start(self, result) -> None:
        window = self.parent()
        if window._update_download_thread is not None or self._install is not None:
            QMessageBox.information(window, tr("Update Download"), tr("An update download is already in progress."))
            return
        plan = self.plan_for(result)
        if plan is None:
            return
        self._result, self._plan, self._staged = result, plan, None
        self._path = str(updates_folder() / safe_file_name(result.asset_name))

        window._show_update_download_progress_dialog()
        thread = QThread(window)
        worker = UpdatePrepareWorker(result.download_url, self._path, result.asset_sha256, plan)
        worker.moveToThread(thread)
        window._update_download_thread, window._update_download_worker = thread, worker
        thread.started.connect(worker.run)
        worker.progress.connect(window._on_update_download_progress)
        worker.preparing.connect(self._on_preparing)
        worker.finished.connect(self._on_prepared)
        worker.failed.connect(self._on_failed)
        worker.cancelled.connect(window._on_update_download_cancelled)
        for ended in (worker.finished, worker.failed, worker.cancelled):
            ended.connect(thread.quit)
        thread.finished.connect(self._on_thread_finished)
        thread.start()

    @Slot()
    def _on_preparing(self):
        self._show_step(tr("Preparing the update..."))

    @Slot(str)
    def _on_prepared(self, staged: str):
        self._staged = str(staged or "")

    @Slot(str)
    def _on_failed(self, message: str):
        self.parent()._on_update_download_failed(backend_text(message))

    @Slot()
    def _on_thread_finished(self):
        window = self.parent()
        thread = window._update_download_thread
        # Join before the worker goes, or both threads free it at once.
        if thread is not None:
            thread.wait()
        window._update_download_worker = None
        window._update_download_thread = None
        if thread is not None:
            thread.deleteLater()
        if self._staged is not None:
            QTimer.singleShot(0, self._install_now)

    # ------------------------------------------------------------ installing

    def _show_step(self, text: str) -> None:
        """The progress dialog without a percentage or a way back."""
        window = self.parent()
        if window._update_download_progress_dialog is None:
            window._show_update_download_progress_dialog()
        dialog = window._update_download_progress_dialog
        # The system's password prompt must not be behind it.
        dialog.setWindowFlag(Qt.WindowStaysOnTopHint, False)
        dialog.show()
        dialog.setCancelButton(None)
        dialog.setRange(0, 0)
        dialog.setLabelText(text)

    def _call_off(self) -> None:
        self._timer.stop()
        self.parent()._close_update_download_progress_dialog()
        try:
            discard_prepared(self._staged or "")
        except OSError:
            pass
        self._install = self._staged = None

    def _busy_window(self) -> bool:
        for widget in QApplication.topLevelWidgets():
            running = getattr(widget, "is_operation_running", None)
            try:
                if callable(running) and widget.isVisible() and running():
                    return True
            except Exception:
                continue
        return False

    @Slot()
    def _install_now(self):
        window = self.parent()
        window._close_update_download_progress_dialog()
        if self._busy_window():
            self._call_off()
            QMessageBox.information(
                window,
                tr("Update Ready"),
                tr("The update is downloaded, but another window is still working.\n\n"
                   "Update again when it has finished. The file does not download twice."),
            )
            return
        if not window._maybe_prompt_save_dirty():
            self._call_off()
            window.statusBar().showMessage(tr("The update was not installed."), 5000)
            return
        try:
            self._install = start_install(self._plan, self._path, self._result.asset_sha256, self._staged)
        except Exception as error:
            self._call_off()
            self._show_not_installed(
                tr("The update was not installed. You are still using v{version}.\n\n{error}").format(
                    version=APP_VERSION, error=backend_text(str(error)) or tr("Unknown error.")
                )
            )
            return
        self._show_step(tr("Waiting for permission to install the update..."))
        self._timer.start(POLL_MS)

    @Slot()
    def _poll(self):
        if self._install is None:
            self._timer.stop()
            return
        state = self._install.state()
        if state == STATE_WAITING:
            # Closed with its X: without it, the project could be changed after the question.
            if not self.parent()._update_download_progress_dialog.isVisible():
                self.parent()._update_download_progress_dialog.show()
            return
        self._timer.stop()
        if state == STATE_READY:
            self.parent()._ui_settings.setValue(PENDING_KEY, self._result.latest_version or "")
            self.parent()._ui_settings.sync()
            self._show_step(tr("Closing the app to install the update..."))
            self._close_attempts = 0
            self._close_app()
            return
        details = self._install.log_text()
        self._call_off()
        self._show_not_installed(
            tr("The update was not installed: permission was not given, or the installer could not start.\n\n"
               "You are still using v{version}.").format(version=APP_VERSION),
            details,
        )

    @Slot()
    def _close_app(self):
        """Close every window as the user would. What is still busy is asked again."""
        window = self.parent()
        self._close_attempts += 1
        # The project was dealt with before the permission was asked for.
        window._closing_for_update = True
        dialog = window._update_download_progress_dialog
        others = [w for w in QApplication.topLevelWidgets() if w.isVisible() and w is not window and w is not dialog]
        closed = all([other.close() for other in others]) and window.close()
        if closed:
            QTimer.singleShot(0, _leave)
            return
        if self._close_attempts < CLOSE_ATTEMPTS:
            QTimer.singleShot(CLOSE_RETRY_MS, self._close_app)
            return
        window._closing_for_update = False
        window._close_update_download_progress_dialog()
        self._install = None
        QMessageBox.information(
            window,
            tr("Update Ready"),
            tr("The app is still busy and could not close. Close it in the next few minutes to install the update."),
        )

    def _show_not_installed(self, text: str, details: str = "") -> None:
        window = self.parent()
        window.statusBar().showMessage(tr("The update was not installed."), 5000)
        box = QMessageBox(QMessageBox.Warning, tr("Update Not Installed"), text, QMessageBox.Ok, window)
        if details:
            box.setDetailedText(details)
        box.exec()

    # ------------------------------------------------------- the next start

    def report_last_update(self) -> None:
        """After a restart for an update: say whether it was installed."""
        settings = self.parent()._ui_settings
        pending = str(settings.value(PENDING_KEY, "") or "").strip()
        if not pending:
            return
        settings.remove(PENDING_KEY)
        if not is_newer_version(APP_VERSION, pending):
            self._updated_to = pending
            return
        self._show_not_installed(
            tr("The update to v{latest_version} was not installed. You are still using v{version}.").format(
                latest_version=pending, version=APP_VERSION
            ),
            read_log(updates_folder() / "install.log"),
        )

    def take_updated_to(self) -> str:
        """The version this start was updated to, once."""
        version, self._updated_to = self._updated_to, ""
        return version

    def clear_downloads(self, keep: str = "") -> None:
        """Delete downloaded updates that are installed or no longer offered."""
        if self.parent()._update_download_thread is None and self._install is None:
            clear_updates(updates_folder(), safe_file_name(keep))


def _leave() -> None:
    """End the program. ``quit()`` would ask the windows once more."""
    QCoreApplication.exit(0)
