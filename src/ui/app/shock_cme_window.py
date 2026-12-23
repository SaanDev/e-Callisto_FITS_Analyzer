"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.
"""

from __future__ import annotations

# Analysis > Shock and CME Heights: the radio shock of an Analyzer session and
# the CME recorded in Solar Image Analysis or GCS CME Fitting, on one graph. The
# window only reads what those windows hold; the calculation and the drawing are
# in src/backend/session/shock_cme_heights.py.

import csv
import html
import math
import weakref
from datetime import datetime, timezone
from typing import Any

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PySide6.QtCore import QEvent, QT_TRANSLATE_NOOP, Qt, QTimer, Slot
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from src.backend.common.figure_export import FIGURE_EXPORT_FILTERS, figure_png_bytes, save_figure
from src.backend.session import shock_cme_heights as heights
from src.backend.session.analysis_workspace import session_summaries
from src.backend.session.project_report import ProjectReportFigure
from src.ui.common.gui_shared import fit_window_to_screen, pick_export_path
from src.ui.common.backend_texts import backend_text
from src.ui.common.i18n import tr
from src.ui.common.live_language import keep_text
from src.ui.space_weather.geomagnetic_response_window import screen_palette
from src.ui.widgets.collapsible_sections import card_panel_qss, make_groups_collapsible
from src.ui.widgets.responsive import flow_row, scroll_page

TITLE = QT_TRANSLATE_NOOP("", "Shock and CME Heights")
#: Below this width the panel goes under the graph.
STACK_WIDTH = 860


# --- What the other windows hold ------------------------------------------------


def _base_utc(main: Any) -> datetime | None:
    """The UT of the spectrum's time 0 s, which the Analyzer's times count from."""
    try:
        context = main._goes_overlay_request_context()
    except Exception:
        return None
    if not context:
        return None
    return context["base_utc"].astimezone(timezone.utc).replace(tzinfo=None)


def _fit_order(window: Any) -> int:
    panel = getattr(window, "tracking_panel", None)
    return int(panel.fit_order()) if panel is not None else 1


def recorded_fronts(main: Any) -> list[heights.FrontTrack | None]:
    """The CME heights recorded in the project, each with the fit degree its window shows."""
    fronts: list[heights.FrontTrack | None] = []
    solar = getattr(main, "_solar_data_analysis_window", None)
    try:
        measure = getattr(solar, "_measure", None)
        if measure is not None:
            order = _fit_order(solar)
            for key, store in ((heights.PICKS, measure.picks), (heights.CIRCLES, measure.circles)):
                fronts.append(heights.front_track(key, [(entry[0], entry[1]) for entry in store.values()], order=order))
    except RuntimeError:
        pass  # the window was deleted by Qt
    gcs = getattr(main, "_gcs_window", None)
    try:
        if gcs is not None:
            order = _fit_order(gcs)
            for key, track in ((heights.GCS, "gcs"), (heights.GCS_SHOCK, "shock")):
                entries = gcs._tracks[track].fits.values()
                rows = [(entry.when, entry.apex_height_rsun, entry.height_err_rsun) for entry in entries]
                fronts.append(heights.front_track(key, rows, order=order))
    except RuntimeError:
        pass
    return fronts


def collect_heights(main: Any, *, session_id: str = "", main_key: str = "") -> tuple[heights.ShockCMEHeights, list[dict], str]:
    """The comparison, the sessions it can be made for and the id of the one used.

    Without ``session_id`` (or when it is gone) the main window's active session is used.
    """
    workspace = main._workspace()
    sessions = session_summaries(workspace)
    chosen = None
    for wanted in (session_id, str(workspace.get("active_session_id") or "")):
        chosen = chosen or next((session for session in sessions if session["id"] == wanted), None)
    chosen = chosen or (sessions[0] if sessions else None)
    radio = heights.radio_shock(chosen, _base_utc(main))
    result = heights.shock_cme_heights(radio, recorded_fronts(main), main_key=main_key or None)
    return result, sessions, str(chosen["id"]) if chosen else ""


def shock_cme_report_figures(main: Any, *, dpi: int = 220) -> list[ProjectReportFigure]:
    """The graph for the PDF report; nothing unless both the shock and a CME are in the project."""
    result, sessions, chosen = collect_heights(main)
    if result.main is None:
        return []
    caption = heights.report_caption(result)
    if len(sessions) > 1:
        caption = f"Radio session {result.radio.name}. {caption}"
    figure = heights.heights_figure(result)
    return [ProjectReportFigure(TITLE, png_bytes=figure_png_bytes(figure, dpi=dpi), caption=caption)]


# --- The window -----------------------------------------------------------------


class ShockCMEWindow(QMainWindow):
    """The radio shock and the CME on one height-time graph, with what it says."""

    def __init__(self, main: Any, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr(TITLE))
        # Weak: the main window keeps this window; a strong reference back
        # would leave a cycle for the garbage collector.
        self._main_ref = weakref.ref(main)
        self.result = heights.ShockCMEHeights()
        self._syncing = False
        self._build_ui()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self.refresh)
        # Bound slots, which Qt drops when Reset All deletes this window.
        coordinator = getattr(main, "_project_coordinator", None)
        if coordinator is not None:
            coordinator.projectModified.connect(self._queue_refresh)
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        theme = app.property("theme_manager") if app else None
        if theme is not None and hasattr(theme, "themeChanged"):
            theme.themeChanged.connect(self._on_theme_changed)
        self._apply_panel_style()
        self.refresh()
        fit_window_to_screen(self, 1120, 700, grow_fraction=0.6)

    @property
    def main(self) -> Any:
        return self._main_ref()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        content = QWidget()
        content.setObjectName("ShockCMEContent")
        panel = QVBoxLayout(content)
        panel.setContentsMargins(8, 8, 8, 8)
        panel.setSpacing(8)

        compare = QGroupBox(tr("Compare"))
        form = QFormLayout(compare)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.session_combo = QComboBox()
        keep_text(self.session_combo)
        self.session_combo.setToolTip(tr("The Analyzer session whose fitted lane gives the shock's height."))
        self.front_combo = QComboBox()
        self.front_combo.setToolTip(tr("The recorded CME heights the result is told for. All of them are drawn."))
        for combo in (self.session_combo, self.front_combo):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
            combo.currentIndexChanged.connect(self._on_choice)
        self.burst_check = QCheckBox(tr("Zoom to the burst"))
        self.burst_check.setToolTip(tr("Show only the minutes around the radio burst, on screen and in the saved graph."))
        self.burst_check.toggled.connect(self._draw)
        form.addRow(tr("Radio session"), self.session_combo)
        form.addRow(tr("CME heights"), self.front_combo)
        form.addRow(self.burst_check)
        panel.addWidget(compare)

        answer = QGroupBox(tr("Result"))
        answer_layout = QVBoxLayout(answer)
        self.result_label = QLabel("")
        self.numbers_label = QLabel("")
        self.notes_label = QLabel("")
        for label in (self.result_label, self.numbers_label, self.notes_label):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            answer_layout.addWidget(label)
        self.solar_button = QPushButton(tr("Solar Image Analysis"))
        self.solar_button.setToolTip(tr("Record the CME's front there with Track CME."))
        self.gcs_button = QPushButton(tr("GCS CME Fitting"))
        self.gcs_button.setToolTip(tr("Record GCS fits of the CME there."))
        self.solar_button.clicked.connect(self._open_solar)
        self.gcs_button.clicked.connect(self._open_gcs)
        self.open_row = flow_row(self.solar_button, self.gcs_button)
        answer_layout.addWidget(self.open_row)
        panel.addWidget(answer)
        panel.addStretch(1)
        make_groups_collapsible(content, on_expand=self._sync_controls)

        self.side_panel = scroll_page(content)
        self.side_panel.setObjectName("ShockCMEPanel")
        self.side_panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.side_panel.setMinimumWidth(300)

        graph = QWidget()
        graph_layout = QVBoxLayout(graph)
        graph_layout.setContentsMargins(0, 0, 0, 0)
        graph_layout.setSpacing(6)
        self.figure = Figure(figsize=(7, 5), layout="constrained")
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.canvas.setMinimumSize(280, 220)
        graph_layout.addWidget(self.canvas, 1)
        self.save_graph_button = QPushButton(tr("Save Graph"))
        self.save_graph_button.setToolTip(tr("Save the graph as PNG, PDF, EPS, SVG, TIFF or JPG (light mode, OriginPro style)."))
        self.save_data_button = QPushButton(tr("Save Data"))
        self.save_data_button.setToolTip(tr("Save every drawn height as a CSV table."))
        self.save_graph_button.clicked.connect(self.save_graph)
        self.save_data_button.clicked.connect(self.save_data)
        graph_layout.addWidget(flow_row(self.save_graph_button, self.save_data_button))

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.side_panel)
        self.splitter.addWidget(graph)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setSizes([350, 770])
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)
        root.addWidget(self.splitter)
        self.setCentralWidget(central)

    def _apply_panel_style(self) -> None:
        dark = self.palette().window().color().lightness() < 128
        self.side_panel.setStyleSheet(card_panel_qss(dark, "ShockCMEPanel", "ShockCMEContent"))

    # ------------------------------------------------------------- refreshing
    @Slot()
    def _queue_refresh(self) -> None:
        if self.isVisible():
            self._timer.start()

    @Slot()
    def refresh(self) -> None:
        """Read the other windows again and show what they hold now."""
        main = self.main
        if main is None:
            return
        session_id = str(self.session_combo.currentData() or "")
        # Only a front the user chose is kept; otherwise the best one recorded is used.
        front = str(self.front_combo.currentData() or "") if self.front_combo.property("chosen") else ""
        self.result, sessions, used = collect_heights(main, session_id=session_id, main_key=front)
        self._syncing = True
        try:
            self._fill(self.session_combo, [(str(s["name"] or tr("Session")), str(s["id"])) for s in sessions], used)
            self._fill(self.front_combo, [(tr(track.label), track.key) for track in self.result.fronts], self.result.main_key)
        finally:
            self._syncing = False
        self._show_result()
        self._draw()

    @staticmethod
    def _fill(combo: QComboBox, items: list[tuple[str, str]], current: str) -> None:
        if [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())] != items:
            combo.clear()
            for text, data in items:
                combo.addItem(text, data)
        combo.setCurrentIndex(combo.findData(current))

    @Slot()
    def _on_choice(self) -> None:
        if self._syncing:
            return
        if self.sender() is self.front_combo:
            self.front_combo.setProperty("chosen", True)
        self.refresh()

    def _show_result(self) -> None:
        row = self.result.main
        escape = html.escape
        numbers, notes = "", [escape(backend_text(note)) for note in self.result.notes]
        if row is not None:
            headline, more = backend_text(heights.result_text(row)), backend_text(heights.suggestion_text(row))
            self.result_label.setText(f"<b>{escape(headline)}</b>" + (f"<br>{escape(more)}" if more else ""))
            lines = [
                (tr("At"), f"{row.when:%H:%M:%S} UT"),
                (tr("Shock"), f"{row.shock_rsun:.2f} R☉"),
                (tr("Five density models"), f"{heights.range_text(row.shock_low_rsun, row.shock_high_rsun)} R☉"),
            ]
            if row.front_rsun >= 1.0:
                spread = " " + tr("(95% range)") if math.isfinite(row.margin_rsun) else ""
                lines += [("CME" if row.key != heights.GCS_SHOCK else tr("Shock in the images"),
                           f"{heights.height_text(row)} R☉{spread}"),
                          (tr("Shock / CME"), heights.ratio_text(row))]
            numbers = "<table cellspacing='0' cellpadding='2'>" + "".join(
                f"<tr><td>{escape(name)}&nbsp;&nbsp;</td><td><b>{escape(value)}</b></td></tr>" for name, value in lines
            ) + "</table>"
            notes += [escape(backend_text(note)) for note in (*row.notes, heights.CAVEAT)]
        else:
            self.result_label.setText(tr("<b>Nothing to compare yet.</b>"))
        self.numbers_label.setText(numbers)
        self.notes_label.setText("<br><br>".join(notes))
        self._sync_controls()

    def language_changed(self) -> None:
        if self.result is not None:
            self._show_result()

    def _sync_controls(self, *_args: Any) -> None:
        """Show what applies; opening a section shows every control in it."""
        row = self.result.main
        self.numbers_label.setVisible(row is not None)
        self.notes_label.setVisible(bool(self.notes_label.text()))
        self.open_row.setVisible(not self.result.fronts)
        self.session_combo.setEnabled(self.session_combo.count() > 1)
        self.front_combo.setEnabled(self.front_combo.count() > 1)
        self.burst_check.setEnabled(self.result.radio is not None)
        drawn = self.result.radio is not None or bool(self.result.fronts)
        self.save_graph_button.setEnabled(drawn)
        self.save_data_button.setEnabled(drawn)

    @Slot()
    def _draw(self, *_args: Any) -> None:
        colours = screen_palette()
        dark = self.palette().window().color().lightness() < 128
        if dark:
            palette = heights.dark_heights_palette(colours.face, colours.foreground)
        else:
            palette = heights.HeightsPalette(background=colours.face, text=colours.foreground)
        self.figure.clear()
        self.figure.set_facecolor(colours.figure)
        # Matplotlib's canvas is white where a scaled screen leaves the figure a pixel short.
        self.canvas.setPalette(QPalette(QColor(colours.figure)))
        ax = self.figure.add_subplot(111)
        ax.set_facecolor(palette.background)
        heights.draw_heights(ax, self.result, palette, burst_only=self.burst_check.isChecked())
        for spine in ax.spines.values():
            spine.set_color(palette.text)
        ax.tick_params(colors=palette.text)
        ax.xaxis.label.set_color(palette.text)
        ax.yaxis.label.set_color(palette.text)
        handles, labels = heights.legend_entries(ax)
        if handles:
            ax.legend(handles, labels, loc="best", fontsize=8, facecolor=palette.background, edgecolor=palette.text,
                      labelcolor=palette.text, framealpha=0.9)
        self.canvas.draw_idle()

    @Slot()
    def _on_theme_changed(self, *_args: Any) -> None:
        self._apply_panel_style()
        self._draw()

    # ------------------------------------------------------------------ Qt
    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 (Qt naming)
        # The Analyzer, Solar and GCS windows may have changed while they were in front.
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and hasattr(self, "_timer"):
            self._queue_refresh()
        super().changeEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        stacked = event.size().width() < STACK_WIDTH and event.size().height() > event.size().width() * 0.9
        wanted = Qt.Orientation.Vertical if stacked else Qt.Orientation.Horizontal
        if self.splitter.orientation() != wanted:
            self.splitter.setOrientation(wanted)
            # The splitter itself takes its new size only after this event.
            total = event.size().height() if stacked else event.size().width()
            self.splitter.setSizes([total * 2 // 5, total * 3 // 5] if stacked else [350, total - 350])

    # -------------------------------------------------------------- actions
    @Slot()
    def _open_solar(self) -> None:
        if self.main is not None:
            self.main.open_solar_data_analysis_window()

    @Slot()
    def _open_gcs(self) -> None:
        if self.main is not None:
            self.main.open_gcs_fitting_window()

    def _default_stem(self) -> str:
        radio, fronts = self.result.radio, self.result.fronts
        when = radio.times[0] if radio is not None else fronts[0].start
        return f"shock_cme_heights_{when:%Y%m%d_%H%M%S}"

    @Slot()
    def save_graph(self) -> None:
        path, _ext = pick_export_path(self, tr("Save Graph"), self._default_stem(), FIGURE_EXPORT_FILTERS)
        if not path:
            return
        try:
            figure = heights.heights_figure(self.result, burst_only=self.burst_check.isChecked(),
                                            title=heights.heights_title(self.result))
            save_figure(figure, path)
        except Exception as exc:
            QMessageBox.critical(self, tr("Save Graph"), tr("Could not save the graph:\n{error}").format(error=exc))
            return
        self.statusBar().showMessage(tr("Saved {path}").format(path=path), 5000)

    @Slot()
    def save_data(self) -> None:
        path, _ext = pick_export_path(self, tr("Save Data"), self._default_stem(), "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(heights.DATA_HEADERS)
                writer.writerows(heights.data_rows(self.result))
        except OSError as exc:
            QMessageBox.critical(self, tr("Save Data"), tr("Could not save the table:\n{error}").format(error=exc))
            return
        self.statusBar().showMessage(tr("Saved {path}").format(path=path), 5000)
