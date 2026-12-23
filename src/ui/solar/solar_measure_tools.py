"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Interactive measurement tools for the Solar Image Analysis window.

The window exposes checkable tool buttons (ruler, intensity profile, region
stats, CME height–time picking); this module owns the click state machine and
the result dialogs so the already-large window class does not keep growing.
All science math lives in the pure backends (``image_measure``, ``coronagraph``)
— this file only translates canvas clicks into calls and renders the results.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Mapping, NamedTuple, Sequence

import numpy as np
import pyqtgraph as pg
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PySide6.QtCore import QObject, QT_TRANSLATE_NOOP, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.backend.solar.coronagraph import (
    HeightTimeFit,
    MAX_HEIGHT_TIME_ORDER,
    RSUN_KM,
    fit_height_time,
    pixel_radius_to_rsun,
    solar_center_from_meta,
)
from src.backend.gcs.gcs_model import (
    PARAMETER_NAMES,
    GCSParameters,
    angular_widths_deg,
    apex_cross_section_radius_rsun,
    leg_height_rsun,
    shell_centre_distance_rsun,
)
from src.backend.solar.image_measure import (
    CircleFit,
    fit_circle,
    line_profile,
    region_stats,
    ruler_measurement,
    spherical_bubble_height_rsun,
)
from src.backend.solar.solar_data_analysis import frame_observation_time
from src.ui.common.i18n import english, joined, recalled, tr
from src.ui.solar.solar_surface_tools import SurfaceTool
from src.ui.common.gui_shared import fit_window_to_screen
from src.ui.widgets.responsive import scroll_page


# Height-time polynomial degrees offered in the tracking panel.
_FIT_ORDER_LABELS = {
    degree: label
    for degree, label in (
        (1, QT_TRANSLATE_NOOP("", "Linear (1st order)")),
        (2, QT_TRANSLATE_NOOP("", "Quadratic (2nd order)")),
        (3, QT_TRANSLATE_NOOP("", "Cubic (3rd order)")),
    )
    if degree <= MAX_HEIGHT_TIME_ORDER
}
_FIT_ORDER_NAMES = {
    1: QT_TRANSLATE_NOOP("", "linear"),
    2: QT_TRANSLATE_NOOP("", "quadratic"),
    3: QT_TRANSLATE_NOOP("", "cubic"),
}
#: What a fit is made from: clicks on the front, circle fits, or recorded models.
_FIT_NOUNS = {
    "picks": QT_TRANSLATE_NOOP("", "picks"),
    "frames": QT_TRANSLATE_NOOP("", "frames"),
    "commits": QT_TRANSLATE_NOOP("", "commits"),
}


class LineProfileDialog(QDialog):
    """Intensity along a user-drawn segment (distance in arcsec)."""

    def __init__(self, distances_arcsec, intensities, *, title: str, unit: str = "DN", parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Intensity Profile"))
        fit_window_to_screen(self, 720, 420)
        layout = QVBoxLayout(self)
        self._figure = Figure(figsize=(6.4, 3.6))
        self.canvas = FigureCanvas(self._figure)
        layout.addWidget(self.canvas)

        ax = self._figure.add_subplot(111)
        ax.plot(np.asarray(distances_arcsec, dtype=float), np.asarray(intensities, dtype=float),
                linewidth=1.4, color="#e8a33d")
        ax.set_xlabel("Distance along cut (arcsec)")
        ax.set_ylabel(unit)
        ax.set_title(title, fontsize=10)
        ax.grid(alpha=0.25)
        self._figure.tight_layout()
        self.canvas.draw_idle()


class JMapDialog(QDialog):
    """Time–elongation (J-map) image for the Heliospheric Imagers."""

    def __init__(self, jmap_image, radii_arcsec, *, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("HI J-map (time–elongation)"))
        fit_window_to_screen(self, 720, 460)
        layout = QVBoxLayout(self)
        self._figure = Figure(figsize=(6.4, 3.8))
        self.canvas = FigureCanvas(self._figure)
        layout.addWidget(self.canvas)

        image = np.asarray(jmap_image, dtype=float)
        radii = np.asarray(radii_arcsec, dtype=float)
        ax = self._figure.add_subplot(111)
        extent = (0.0, float(radii[-1] / 3600.0) if radii.size else 1.0, image.shape[0] - 0.5, -0.5)
        finite = image[np.isfinite(image)]
        vmin, vmax = (np.percentile(finite, (2, 98)) if finite.size else (None, None))
        ax.imshow(image, aspect="auto", cmap="gray", extent=extent, vmin=vmin, vmax=vmax)
        ax.set_xlabel("Elongation (degrees)")
        ax.set_ylabel("Frame index (time →)")
        ax.set_title(title, fontsize=10)
        self._figure.tight_layout()
        self.canvas.draw_idle()


class TrackingPanel(QWidget):
    """CME tracking side panel: results table + live height–time plot.

    Sits right of the map canvas while continuous tracking is active. Every
    leading-edge click adds a row (Time UT, seconds since the first pick,
    height in R☉, position angle) and updates the height–time scatter/fit in
    real time, so the kinematics emerge while you are still clicking.

    The panel serves both tracking tools. :meth:`set_source` points the table,
    the plot and the export at one of them; the two result stores live in the
    controller and are never touched by the switch, so stepping between Track
    CME and Circle Fit never costs you the other tool's work.
    """

    # Column layout per tracking source.
    _HEADERS = {
        "height_time": [QT_TRANSLATE_NOOP("", "Time (UT)"), "t (s)", QT_TRANSLATE_NOOP("", "Height (R☉)"),
                        QT_TRANSLATE_NOOP("", "PA (°)")],
        # Height is the spherical-bubble 1 R☉ + 2r that is fitted; the radius it
        # comes from sits beside it, and the geometric lead rides in the tooltip.
        "circle_fit": [QT_TRANSLATE_NOOP("", "Time (UT)"), "t (s)", QT_TRANSLATE_NOOP("", "Height (R☉)"),
                       QT_TRANSLATE_NOOP("", "Radius (R☉)"), QT_TRANSLATE_NOOP("", "PA (°)"), "N"],
        # Six visible columns is this panel's practical limit, so tilt, kappa,
        # the viewpoint count and every error bar ride in the row tooltip —
        # the same split refresh_circles already uses for rms and centre.
        "gcs": [QT_TRANSLATE_NOOP("", "Time (UT)"), "t (s)", QT_TRANSLATE_NOOP("", "Apex (R☉)"),
                QT_TRANSLATE_NOOP("", "Lon (°)"), QT_TRANSLATE_NOOP("", "Lat (°)"), "α (°)"],
        # The shock's shape parameters (ε, α, tilt), its semi-axes and error bars
        # ride in the row tooltip for the same reason.
        "shock": [QT_TRANSLATE_NOOP("", "Time (UT)"), "t (s)", QT_TRANSLATE_NOOP("", "Apex (R☉)"),
                  QT_TRANSLATE_NOOP("", "Lon (°)"), QT_TRANSLATE_NOOP("", "Lat (°)"), "κ"],
    }

    def __init__(self, parent: Any = None, *, scrolling: bool = False):
        super().__init__(parent)
        self._source = "height_time"
        # The series last plotted, so changing the fit order can re-render it.
        # Set before any widget exists: the order combo's signal reaches back here.
        self._series: tuple[list[float], list[float], str, str] | None = None
        content = self
        if scrolling:
            # On a short window the panel scrolls instead of squeezing the
            # table to nothing or raising the window's least height.
            content = QWidget()
            content.setObjectName("SolarSurfaceContent")
            content.setMinimumHeight(360)
            area = scroll_page(content)
            area.setObjectName("SolarSurfaceScroll")
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            area.setMinimumWidth(330)
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.addWidget(area)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 0, 0, 0)
        layout.setSpacing(6)

        # No section title here: the panel already reads as the CME tracking area
        # from the graph's own labels, and the map header carries the frame title.
        self.auto_advance_check = QCheckBox(tr("Auto-advance frame after each pick"))
        self.auto_advance_check.setChecked(True)
        self.auto_advance_check.setToolTip(
            tr("After you click the CME front, jump straight to the next frame so a\n"
               "whole sequence can be tracked with one click per frame.")
        )
        layout.addWidget(self.auto_advance_check)

        # Circle-fit-only controls. They sit here rather than in the measure
        # toolbar because they pair with auto-advance and the bar is already full.
        self.lock_center_check = QCheckBox(tr("Lock centre"))
        self.lock_center_check.setToolTip(
            tr("Freeze the circle centre at its current fitted value; later frames then\n"
               "fit the radius only. Steadier once the dome centre has settled.")
        )
        self.commit_btn = QPushButton(tr("Commit Circle"))
        self.commit_btn.setToolTip(
            tr("Record this frame's fitted circle in the table (Ctrl+Return).")
        )
        # Ctrl+Return, never plain Return: a bare Return shortcut on this window
        # would swallow Enter from the sidebar's date and number editors.
        self.commit_btn.setShortcut(QKeySequence("Ctrl+Return"))
        circle_row = QHBoxLayout()
        circle_row.addWidget(self.lock_center_check)
        circle_row.addWidget(self.commit_btn)
        circle_row.addStretch(1)
        layout.addLayout(circle_row)
        for widget in (self.lock_center_check, self.commit_btn):
            widget.setVisible(False)  # circle-fit source only

        headers = [tr(header) for header in self._HEADERS[self._source]]
        self.table = QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setMinimumWidth(300)
        layout.addWidget(self.table, 1)

        # Fit order, right under the table it applies to. A straight line is the
        # catalogue default; the curved fits are what an accelerating eruption
        # actually needs, and they report the speed at both ends of the track.
        order_row = QHBoxLayout()
        order_row.addWidget(QLabel(tr("Fit:")))
        self.fit_order_combo = QComboBox()
        for degree, label in _FIT_ORDER_LABELS.items():
            self.fit_order_combo.addItem(tr(label), degree)
        self.fit_order_combo.setToolTip(
            tr("Degree of the height–time polynomial:\n"
               "  Linear — constant speed; the acceleration comes from a companion\n"
               "    quadratic fit, as in the CDAW CME catalogue.\n"
               "  Quadratic — constant acceleration; speed reported at both ends.\n"
               "  Cubic — constant jerk; speed and acceleration at both ends.\n"
               "Every value carries a 1σ error from the fit covariance. A degree-n\n"
               "fit needs n+1 points, and n+2 before an error bar can be estimated.")
        )
        self.fit_order_combo.currentIndexChanged.connect(self._on_fit_order_changed)
        order_row.addWidget(self.fit_order_combo, 1)
        layout.addLayout(order_row)

        # A GL viewport created while this panel is hidden in a splitter renders
        # solid black on many Windows drivers (the app enables OpenGL globally
        # for the big image canvas). NOTE: PlotWidget(useOpenGL=...) does NOT
        # work — PlotWidget forwards extra kwargs to its PlotItem, not the view,
        # and the view falls back to the global config. The view's useOpenGL()
        # METHOD is the only reliable opt-out: it swaps the viewport for a
        # software-rendered widget. This small scatter plot needs no GL anyway.
        self.plot = pg.PlotWidget()
        try:
            self.plot.useOpenGL(False)
        except Exception:
            pass
        self.plot.setLabel("bottom", "t (s since first pick)")
        self.plot.setLabel("left", "Height (R☉)")
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setMenuEnabled(False)
        self.plot.hideButtons()
        # Kept small so the details drawer under the canvas can be dragged tall;
        # the panel min height is what bounds how far that divider moves.
        self.plot.setMinimumHeight(110)
        self._scatter = pg.ScatterPlotItem(
            symbol="o", size=8, pen=pg.mkPen("#e8a33d"), brush=pg.mkBrush("#e8a33d")
        )
        self._fit_line = pg.PlotCurveItem(pen=pg.mkPen("#5a8fd6", width=1.6, style=Qt.DashLine))
        self.plot.addItem(self._scatter)
        self.plot.addItem(self._fit_line)
        layout.addWidget(self.plot, 1)
        self.apply_theme(dark=self._detect_dark())

        self.speed_label = QLabel()
        self._say(lambda tr: tr("Click the CME front on each frame."))
        self.speed_label.setWordWrap(True)
        layout.addWidget(self.speed_label)

        buttons = QHBoxLayout()
        self.fit_btn = QPushButton(tr("Fit Height–Time"))
        self.fit_btn.setEnabled(False)
        self.fit_btn.setToolTip(
            tr("Fit the picks: the fitted line is drawn in the graph above and the\n"
               "plane-of-sky speed and acceleration appear below it.")
        )
        self.clear_btn = QPushButton(tr("Clear Picks"))
        self.clear_btn.setEnabled(False)
        # One button, two exports: a fourth button in this row would widen the
        # panel and take the width from the image beside it.
        self.export_btn = QPushButton(tr("Export"))
        self.export_btn.setEnabled(False)
        self.export_btn.setToolTip(
            tr("Save the tracking table as CSV, or the height–time graph with its fit as\n"
               "PNG, PDF, EPS, SVG, TIFF or JPG (light mode, OriginPro style).")
        )
        export_menu = QMenu(self.export_btn)
        self.export_csv_action = export_menu.addAction(tr("Table as CSV…"))
        self.export_csv_action.triggered.connect(self.export_csv)
        self.export_graph_action = export_menu.addAction(tr("Graph (PNG, PDF, EPS, SVG, TIFF, JPG)…"))
        self.export_graph_action.triggered.connect(self.export_graph)
        self.export_btn.setMenu(export_menu)
        buttons.addWidget(self.fit_btn)
        buttons.addWidget(self.clear_btn)
        buttons.addWidget(self.export_btn)
        layout.addLayout(buttons)
        if scrolling:
            # They take the height there is, and ask for no more than their least.
            for widget in (self.table, self.plot):
                widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)

        self._entries: list[tuple] = []

    @staticmethod
    def _detect_dark() -> bool:
        """Match the app theme from the palette (same heuristic as the canvases)."""
        try:
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance()
            if app is None:
                return False
            return app.palette().window().color().lightness() < 128
        except Exception:
            return False

    def apply_theme(self, *, dark: bool) -> None:
        """Light/dark styling so the graph never renders as a black hole."""
        background = (12, 12, 12) if dark else (250, 252, 255)
        foreground = (220, 224, 228) if dark else (40, 44, 52)
        self.plot.setBackground(background)
        for axis_name in ("left", "bottom"):
            axis = self.plot.getAxis(axis_name)
            axis.setPen(pg.mkPen(foreground))
            axis.setTextPen(pg.mkPen(foreground))

    def _say(self, words: Callable[[Callable[..., str]], str]) -> None:
        """Show the line under the graph. ``words`` writes it with the ``tr`` it is given.

        The PDF report quotes this line and stays in English, so the English
        text is kept beside it.
        """
        self.report_text = words(english)
        self.speed_label.setText(words(tr))

    def refresh(self, picks: dict[int, tuple]) -> None:
        """Rebuild the table and the live plot from the controller's picks."""
        entries = sorted(picks.values(), key=lambda item: item[0])
        self._entries = entries
        self.table.setRowCount(len(entries))
        self.export_btn.setEnabled(bool(entries))
        if not entries:
            self._render_empty("Click the CME front on each frame.")
            return

        t0 = entries[0][0]
        seconds = [(entry[0] - t0).total_seconds() for entry in entries]
        heights = [float(entry[1]) for entry in entries]
        for row, (entry, t_s) in enumerate(zip(entries, seconds)):
            when, height_rsun = entry[0], float(entry[1])
            pa_deg = float(entry[4]) if len(entry) > 4 else float("nan")
            cells = (
                f"{when:%H:%M:%S}",
                f"{t_s:.0f}",
                f"{height_rsun:.3f}",
                f"{pa_deg:.1f}" if np.isfinite(pa_deg) else "—",
            )
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, item)

        self._render_series(
            seconds,
            heights,
            noun="picks",
            single_text=QT_TRANSLATE_NOOP("", "1 pick — step to the next frame and click the front again."),
        )

    def set_source(self, source: str) -> None:
        """Point the table, plot and export at one tracking tool's results.

        Only the *view* is reset here — the controller owns one result store per
        tool and pushes the active one back in, so switching tools never discards
        the other tool's rows.
        """
        if source not in self._HEADERS:
            raise ValueError(f"Unknown tracking source: {source}")
        self._source = source
        headers = [tr(header) for header in self._HEADERS[source]]
        self.table.setRowCount(0)
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        # The resize mode has to be re-applied after the column count changes.
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        circle = source == "circle_fit"
        gcs = source == "gcs"
        shock = source == "shock"
        self.lock_center_check.setVisible(circle)
        self.commit_btn.setVisible(circle)
        if gcs or shock:
            # A model apex height is de-projected, so say 3-D: reporting it as a
            # plane-of-sky height would throw away the whole point of the model.
            self.plot.setLabel("left", "Shock apex height (R☉, 3-D)" if shock else "Apex height (R☉, 3-D)")
            self.fit_btn.setText(tr("Fit Height–Time (3-D)"))
            self.clear_btn.setText(tr("Clear Shock Fits") if shock else tr("Clear GCS Fits"))
        else:
            self.plot.setLabel("left", "Height (R☉)")
            self.fit_btn.setText(tr("Fit Height–Time"))
            self.clear_btn.setText(tr("Clear Circles") if circle else tr("Clear Picks"))
        self._entries = []
        self.export_btn.setEnabled(False)
        if gcs:
            message = QT_TRANSLATE_NOOP("", "Match the wireframe to the front, then Commit GCS.")
        elif shock:
            message = SHOCK_EMPTY_MESSAGE
        elif circle:
            message = QT_TRANSLATE_NOOP("", "Click ≥3 points along the CME front, then Commit.")
        else:
            message = QT_TRANSLATE_NOOP("", "Click the CME front on each frame.")
        self._render_empty(message)

    def refresh_circles(self, circles: Mapping[int, Any]) -> None:
        """Rebuild the table and the live plot from the controller's circle fits."""
        entries = sorted(
            (entry for entry in circles.values() if entry[0] is not None),
            key=lambda item: item[0],
        )
        self._entries = entries
        self.table.setRowCount(len(entries))
        self.export_btn.setEnabled(bool(entries))
        if not entries:
            self._render_empty("Click ≥3 points along the CME front, then Commit.")
            return

        t0 = entries[0][0]
        seconds = [(entry[0] - t0).total_seconds() for entry in entries]
        heights = [float(entry.height_rsun) for entry in entries]
        for row, (entry, t_s) in enumerate(zip(entries, seconds)):
            cells = (
                f"{entry.when:%H:%M:%S}",
                f"{t_s:.0f}",
                f"{float(entry.height_rsun):.3f}",
                f"{float(entry.radius_rsun):.3f}",
                f"{float(entry.center_pa_deg):.1f}",
                f"{int(entry.n_points)}",
            )
            # Fit quality, the centre and the geometric lead stay in the tooltip:
            # the panel is narrow and six visible columns is already its limit.
            tip = tr(
                "h = 1 R☉ + 2R  ·  rms {rms:.2f}″  ·  centre ({x:+.1f}″, {y:+.1f}″)  ·  "
                "R {radius:,.1f}″  ·  lead {lead:.3f} R☉ from disk centre"
            ).format(
                rms=float(entry.rms_arcsec), x=float(entry.center_x_arc), y=float(entry.center_y_arc),
                radius=float(entry.radius_arcsec), lead=float(entry.leading_edge_rsun),
            )
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                item.setToolTip(tip)
                self.table.setItem(row, col, item)

        self._render_series(
            seconds,
            heights,
            noun="frames",
            single_text=QT_TRANSLATE_NOOP("", "1 frame — step to the next frame and fit the front again."),
        )

    def refresh_gcs(self, fits: Mapping[int, Any]) -> None:
        """Rebuild the table and the live plot from the controller's GCS fits.

        Field 1 of :class:`GCSFitEntry` is the apex height in R_sun, so this hands
        ``_render_series`` exactly what it already expects and the height-time fit,
        its error bars and the order selector all work unchanged — the difference
        being that this height is de-projected, so the speed is 3-D.
        """
        entries = sorted(
            (entry for entry in fits.values() if entry[0] is not None),
            key=lambda item: item[0],
        )
        self._entries = entries
        self.table.setRowCount(len(entries))
        self.export_btn.setEnabled(bool(entries))
        if not entries:
            self._render_empty("Match the wireframe to the front, then Commit GCS.")
            return

        t0 = entries[0][0]
        seconds = [(entry[0] - t0).total_seconds() for entry in entries]
        heights = [float(entry[1]) for entry in entries]
        for row, (entry, t_s) in enumerate(zip(entries, seconds)):
            cells = (
                f"{entry[0]:%H:%M:%S}",
                f"{t_s:.0f}",
                f"{float(entry[1]):.3f}",
                f"{float(entry[2]):+.1f}",
                f"{float(entry[3]):+.1f}",
                f"{float(entry[5]):.1f}",
            )
            rms = float(entry[7])
            tip_parts = [
                tr("tilt {angle:+.1f}°").format(angle=float(entry[4])),
                f"κ {float(entry[6]):.3f}",
                tr("{count} viewpoint(s), {angle:.0f}° apart").format(count=int(entry[9]), angle=float(entry[10])),
                tr("{count} clicked point(s)").format(count=int(entry[8])),
                (tr("refined") if bool(entry[14]) else tr("manual")),
            ]
            if np.isfinite(rms):
                tip_parts.insert(0, f"rms {rms:.1f}″")
            errors = [
                self._with_error(float(entry[2]), float(entry[11]), "+.1f") + " " + tr("lon"),
                self._with_error(float(entry[3]), float(entry[12]), "+.1f") + " " + tr("lat"),
                self._with_error(float(entry[1]), float(entry[13]), ".2f") + " R☉ " + tr("apex"),
            ]
            tip_parts.append(joined("  ·  ", errors))
            tip_parts.append(tr("errors are formal only — α and κ carry model bias"))
            tip = joined("  ·  ", tip_parts)
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                item.setToolTip(tip)
                self.table.setItem(row, col, item)

        self._render_series(
            seconds,
            heights,
            noun="frames",
            single_text=QT_TRANSLATE_NOOP("", "1 frame — step on and fit the front again for a 3-D speed."),
        )

    def refresh_shock(self, fits: Mapping[int, Any]) -> None:
        """Rebuild the table and the live plot from recorded shock fits.

        Field 1 of :class:`ShockFitEntry` is the shock apex height, de-projected
        like the GCS apex, so the plot, the height-time fit and the order selector
        work unchanged and the speed is the shock's 3-D apex speed.
        """
        from src.backend.gcs.shock_model import SHOCK_MODEL_LABELS

        entries = sorted(
            (entry for entry in fits.values() if entry[0] is not None),
            key=lambda item: item[0],
        )
        self._entries = entries
        self.table.setRowCount(len(entries))
        self.export_btn.setEnabled(bool(entries))
        if not entries:
            self._render_empty(SHOCK_EMPTY_MESSAGE)
            return

        t0 = entries[0][0]
        seconds = [(entry[0] - t0).total_seconds() for entry in entries]
        heights = [float(entry[1]) for entry in entries]
        for row, (entry, t_s) in enumerate(zip(entries, seconds)):
            cells = (
                f"{entry.when:%H:%M:%S}",
                f"{t_s:.0f}",
                f"{float(entry.apex_height_rsun):.3f}",
                f"{float(entry.lon_deg):+.1f}",
                f"{float(entry.lat_deg):+.1f}",
                f"{float(entry.kappa):.3f}",
            )
            axes = shock_entry_axes(entry)
            tip_parts = [
                tr(SHOCK_MODEL_LABELS.get(entry.model, str(entry.model))),
                f"ε {float(entry.epsilon):+.3f}",
            ]
            if entry.model == "ellipsoid":
                tip_parts += [f"α {float(entry.alpha):.3f}", tr("tilt {angle:+.1f}°").format(angle=float(entry.tilt_deg))]
            tip_parts.append(
                tr("centre {centre:.2f} R☉").format(centre=axes.rcenter_rsun)
                + f", a {axes.radaxis_rsun:.2f}, b {axes.orthoaxis1_rsun:.2f}"
                + (f", c {axes.orthoaxis2_rsun:.2f}" if entry.model == "ellipsoid" else "")
            )
            if np.isfinite(float(entry.rms_arcsec)):
                tip_parts.insert(0, f"rms {float(entry.rms_arcsec):.1f}″")
            tip_parts += [
                tr("{count} viewpoint(s), {angle:.0f}° apart").format(
                    count=int(entry.n_viewpoints), angle=float(entry.separation_deg)),
                tr("{count} clicked point(s)").format(count=int(entry.n_points)),
                tr("refined") if bool(entry.refined) else tr("manual"),
                joined("  ·  ", [
                    self._with_error(float(entry.lon_deg), float(entry.lon_err_deg), "+.1f") + " " + tr("lon"),
                    self._with_error(float(entry.lat_deg), float(entry.lat_err_deg), "+.1f") + " " + tr("lat"),
                    self._with_error(float(entry.apex_height_rsun), float(entry.height_err_rsun), ".2f") + " R☉ " + tr("apex"),
                ]),
                tr("errors are formal only — ε and tilt are weakly constrained"),
            ]
            tip = joined("  ·  ", tip_parts)
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                item.setToolTip(tip)
                self.table.setItem(row, col, item)

        self._render_series(
            seconds,
            heights,
            noun="frames",
            single_text=QT_TRANSLATE_NOOP("", "1 frame — step on and fit the shock again for a 3-D speed."),
        )

    def _render_empty(self, text: str) -> None:
        self._series = None
        self._scatter.setData(x=[], y=[])
        self._fit_line.setData(x=[], y=[])
        self._say(lambda tr: tr(text))

    def _render_series(self, seconds, values, *, noun: str, single_text: str) -> None:
        """Scatter + live fit at the selected order, shared by both sources.

        The live fit is the same call the Fit button makes, so the numbers on
        screen while clicking are the ones the fit will report — and switching
        the order dropdown re-runs this from the stored series.
        """
        self._series = (list(seconds), list(values), noun, single_text)
        self._scatter.setData(x=seconds, y=values)
        order = self.fit_order()
        if len(seconds) < 2:
            self._fit_line.setData(x=[], y=[])
            self._say(lambda tr: tr(single_text))
            self.plot.autoRange()
            return
        if max(seconds) <= min(seconds):
            # Frames that share one timestamp have no time baseline to fit, and
            # this runs straight off a click — so say so instead of raising.
            self._fit_line.setData(x=[], y=[])
            self._say(lambda tr: tr("{count} {noun} share one observation time — no speed to fit.").format(
                count=len(seconds), noun=tr(noun)))
            self.plot.autoRange()
            return
        if len(seconds) < order + 1:
            self._fit_line.setData(x=[], y=[])
            self._say(lambda tr: tr("{count} {noun}  ·  a {fit} fit needs {needed} — add more or drop the order.").format(
                count=len(seconds), noun=tr(noun), fit=tr(_FIT_ORDER_NAMES.get(order, "")), needed=order + 1))
            self.plot.autoRange()
            return

        fit = fit_height_time(seconds, [float(v) * RSUN_KM for v in values], order=order)
        self._draw_fit_curve(fit)
        self._say(lambda tr: tr("{count} {noun}  ·  live {fit} fit:  {summary}").format(
            count=len(seconds), noun=tr(noun), fit=self.fit_order_name(fit, tr=tr),
            summary=self.fit_summary(fit, noun=noun, tr=tr)))
        self.plot.autoRange()

    def fit_order(self) -> int:
        """The polynomial degree currently selected in the dropdown."""
        value = self.fit_order_combo.currentData()
        try:
            return max(1, min(int(value), MAX_HEIGHT_TIME_ORDER))
        except (TypeError, ValueError):
            return 1

    def set_fit_order(self, order: int) -> None:
        """Select a degree without re-triggering a render (session restore)."""
        index = self.fit_order_combo.findData(int(order))
        if index < 0 or index == self.fit_order_combo.currentIndex():
            return
        was = self.fit_order_combo.blockSignals(True)
        self.fit_order_combo.setCurrentIndex(index)
        self.fit_order_combo.blockSignals(was)

    def _on_fit_order_changed(self, _index: int) -> None:
        """Re-fit the points already on the plot at the newly chosen degree."""
        if self._series is None:
            return
        seconds, values, noun, single_text = self._series
        self._render_series(seconds, values, noun=noun, single_text=single_text)

    def show_fit(self, fit: HeightTimeFit) -> None:
        """Render a full height–time fit into the embedded graph (no dialogs)."""
        self._draw_fit_curve(fit)
        noun = "frames" if self._source == "circle_fit" else "picks"
        self._say(lambda tr: tr("Fit ({count} {noun}, {fit}):  {summary}").format(
            count=fit.times_s.size, noun=tr(noun), fit=self.fit_order_name(fit, tr=tr),
            summary=self.fit_summary(fit, noun=noun, tr=tr)))

    def _draw_fit_curve(self, fit: HeightTimeFit) -> None:
        """Draw the fitted polynomial itself, so a curved fit reads as a curve."""
        if fit.coeffs_km is None or fit.times_s.size < 2:
            self._fit_line.setData(x=[], y=[])
            return
        t_line = np.linspace(float(fit.times_s.min()), float(fit.times_s.max()), 96)
        self._fit_line.setData(x=t_line, y=np.polyval(fit.coeffs_km, t_line) / RSUN_KM)

    @staticmethod
    def _with_error(value: float, error: float, spec: str) -> str:
        """``value ± error``, dropping the error when the fit could not size it."""
        text = format(value, spec)
        if np.isfinite(error):
            # A magnitude never carries the value's explicit sign flag.
            text += f" ± {format(abs(error), spec.replace('+', ''))}"
        return text

    @staticmethod
    def fit_order_name(fit: HeightTimeFit, *, tr: Callable[..., str] = tr) -> str:
        return tr(_FIT_ORDER_NAMES.get(fit.order, f"order-{fit.order}"))

    def fit_summary(self, fit: HeightTimeFit, *, noun: str = "picks", tr: Callable[..., str] = tr) -> str:
        """One-line kinematics for ``fit``: speeds and accelerations with 1σ errors.

        A straight line has one speed; the curved fits change speed along the
        track, so those report it at the first and last sample rather than
        implying a single number covers the whole eruption.
        """
        parts: list[str] = []
        if fit.order == 1:
            parts.append("v = " + self._with_error(fit.speed_km_s, fit.speed_err_km_s, ",.0f") + " km/s")
        else:
            parts.append(
                "v₀ = " + self._with_error(fit.speed_km_s, fit.speed_err_km_s, ",.0f") + " km/s"
            )
            parts.append(
                "v_end = "
                + self._with_error(fit.speed_final_km_s, fit.speed_final_err_km_s, ",.0f")
                + " km/s"
            )
        if np.isfinite(fit.acceleration_km_s2):
            label = "a₀" if fit.order >= 3 else "a"
            parts.append(
                f"{label} = "
                + self._with_error(
                    fit.acceleration_km_s2 * 1000.0, fit.acceleration_err_km_s2 * 1000.0, "+,.1f"
                )
                + " m/s²"
            )
            if fit.order >= 3 and np.isfinite(fit.acceleration_final_km_s2):
                parts.append(
                    "a_end = "
                    + self._with_error(
                        fit.acceleration_final_km_s2 * 1000.0,
                        fit.acceleration_final_err_km_s2 * 1000.0,
                        "+,.1f",
                    )
                    + " m/s²"
                )
        else:
            parts.append(tr("a: needs ≥3 {noun}").format(noun=tr(_FIT_NOUNS.get(noun, noun))))
        if fit.order >= 3 and np.isfinite(fit.jerk_km_s3):
            parts.append(
                tr("jerk") + " = "
                + self._with_error(fit.jerk_km_s3 * 1000.0, fit.jerk_err_km_s3 * 1000.0, "+,.3f")
                + " m/s³"
            )
        return joined("  ·  ", parts)

    #: Series label, y-axis title and graph title of the exported graph, per tracking source.
    _GRAPH_LABELS = {
        "height_time": ("Leading edge (plane of sky)", "Height (R☉)", "CME leading-edge height–time"),
        "circle_fit": ("Circle-fit height (1 R☉ + 2r)", "Height (R☉)", "CME circle-fit height–time"),
        "gcs": ("GCS apex (3-D)", "Apex height (R☉)", "GCS flux-rope apex height–time"),
        "shock": ("Shock apex (3-D)", "Shock apex height (R☉)", "Shock apex height–time"),
    }

    def graph_series(self) -> Any | None:
        """The table as the exported graph plots it, fitted at the selected order."""
        from src.backend.gcs.gcs_figures import HeightTimeSeries

        entries = [entry for entry in self._entries if entry[0] is not None]
        if not entries:
            return None
        label = self._GRAPH_LABELS[self._source][0]
        errors = None
        if self._source in ("gcs", "shock"):
            errors = [float(entry.height_err_rsun) for entry in entries]
        return HeightTimeSeries.build(
            label,
            [entry[0] for entry in entries],
            [float(entry[1]) for entry in entries],
            errors,
            order=self.fit_order(),
        )

    def graph_figure(self) -> Any | None:
        """The height–time graph with its fit and title, light mode, in the OriginPro style."""
        from src.backend.gcs.gcs_figures import height_time_figure, height_time_title

        series = self.graph_series()
        if series is None:
            return None
        _label, y_label, title = self._GRAPH_LABELS[self._source]
        return height_time_figure([series], title=height_time_title(title, series), y_label=y_label)

    def write_graph(self, path: str) -> str:
        """Save the graph to ``path`` in the format its suffix names."""
        from src.backend.common.figure_export import save_figure

        figure = self.graph_figure()
        if figure is None:
            raise ValueError("There is nothing recorded to plot yet.")
        return str(save_figure(figure, path))

    def export_graph(self) -> None:
        """Ask where, then save the graph in any of the application's figure formats."""
        if self.graph_series() is None:
            return
        from src.backend.common.figure_export import FIGURE_EXPORT_FILTERS
        from src.ui.common.gui_shared import pick_export_path

        names = {
            "gcs": "cme_gcs_height_time.png",
            "shock": "cme_shock_height_time.png",
            "circle_fit": "cme_circle_height_time.png",
        }
        path, _ext = pick_export_path(
            self,
            tr("Export Height–Time Graph"),
            names.get(self._source, "cme_height_time.png"),
            FIGURE_EXPORT_FILTERS,
        )
        if not path:
            return
        try:
            self.write_graph(path)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("Export failed"), str(exc))

    def export_csv(self) -> None:
        """Save the active tracking table to CSV."""
        if not self._entries:
            return
        from PySide6.QtWidgets import QFileDialog

        titles = {
            "gcs": (tr("Export CME GCS Fit CSV"), "cme_gcs_fit.csv"),
            "shock": (tr("Export CME Shock Fit CSV"), "cme_shock_fit.csv"),
            "circle_fit": (tr("Export CME Circle Fit CSV"), "cme_circle_fit.csv"),
        }
        title, suggested = titles.get(
            self._source, (tr("Export CME Tracking CSV"), "cme_tracking.csv")
        )
        path, _ = QFileDialog.getSaveFileName(self, title, suggested, "CSV (*.csv)")
        if not path:
            return
        import csv

        t0 = self._entries[0][0]
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(self.csv_header())
            for entry in self._entries:
                writer.writerow(self.csv_row(entry, t0))

    def csv_header(self) -> list[str]:
        """Column names for the active source (split out so tests can read them)."""
        if self._source == "circle_fit":
            return [
                "time_utc",
                "t_seconds",
                "height_rsun",
                "radius_rsun",
                "radius_arcsec",
                "center_x_arcsec",
                "center_y_arcsec",
                "leading_edge_rsun",
                "center_pa_deg",
                "rms_arcsec",
                "n_points",
            ]
        if self._source == "gcs":
            # Every field at full precision, error bars included: the CSV is the
            # publication artefact, so it must not lose what the table hid in a
            # tooltip for want of column width.
            return [
                "time_utc",
                "t_seconds",
                "apex_height_rsun",
                "apex_height_err_rsun",
                "lon_deg",
                "lon_err_deg",
                "lat_deg",
                "lat_err_deg",
                "tilt_deg",
                "alpha_deg",
                "kappa",
                "rms_arcsec",
                "n_points",
                "n_viewpoints",
                "separation_deg",
                "refined",
            ]
        if self._source == "shock":
            # PyThea's names for the centre and semi-axes, so the two can be compared.
            return [
                "time_utc",
                "t_seconds",
                "model",
                "apex_height_rsun",
                "apex_height_err_rsun",
                "lon_deg",
                "lon_err_deg",
                "lat_deg",
                "lat_err_deg",
                "tilt_deg",
                "kappa",
                "epsilon",
                "alpha",
                "rcenter_rsun",
                "radaxis_rsun",
                "orthoaxis1_rsun",
                "orthoaxis2_rsun",
                "rms_arcsec",
                "n_points",
                "n_viewpoints",
                "separation_deg",
                "refined",
            ]
        return ["time_utc", "t_seconds", "height_rsun", "position_angle_deg"]

    def csv_row(self, entry: Sequence[Any], t0: datetime) -> list[Any]:
        """One CSV row for ``entry``, relative to the first row's time ``t0``."""
        when = entry[0]
        seconds = f"{(when - t0).total_seconds():.1f}"
        if self._source == "circle_fit":
            return [
                when.isoformat(),
                seconds,
                f"{float(entry.height_rsun):.4f}",
                f"{float(entry.radius_rsun):.4f}",
                f"{float(entry.radius_arcsec):.2f}",
                f"{float(entry.center_x_arc):.2f}",
                f"{float(entry.center_y_arc):.2f}",
                f"{float(entry.leading_edge_rsun):.4f}",
                f"{float(entry.center_pa_deg):.2f}",
                f"{float(entry.rms_arcsec):.3f}",
                int(entry.n_points),
            ]
        if self._source == "gcs":
            return [
                when.isoformat(),
                seconds,
                f"{float(entry[1]):.4f}",
                f"{float(entry[13]):.4f}",
                f"{float(entry[2]):.3f}",
                f"{float(entry[11]):.3f}",
                f"{float(entry[3]):.3f}",
                f"{float(entry[12]):.3f}",
                f"{float(entry[4]):.3f}",
                f"{float(entry[5]):.3f}",
                f"{float(entry[6]):.4f}",
                f"{float(entry[7]):.3f}",
                int(entry[8]),
                int(entry[9]),
                f"{float(entry[10]):.2f}",
                int(bool(entry[14])),
            ]
        if self._source == "shock":
            axes = shock_entry_axes(entry)
            return [
                when.isoformat(),
                seconds,
                entry.model,
                f"{float(entry.apex_height_rsun):.4f}",
                f"{float(entry.height_err_rsun):.4f}",
                f"{float(entry.lon_deg):.3f}",
                f"{float(entry.lon_err_deg):.3f}",
                f"{float(entry.lat_deg):.3f}",
                f"{float(entry.lat_err_deg):.3f}",
                f"{float(entry.tilt_deg):.3f}",
                f"{float(entry.kappa):.4f}",
                f"{float(entry.epsilon):.4f}",
                f"{float(entry.alpha):.4f}",
                f"{axes.rcenter_rsun:.4f}",
                f"{axes.radaxis_rsun:.4f}",
                f"{axes.orthoaxis1_rsun:.4f}",
                f"{axes.orthoaxis2_rsun:.4f}",
                f"{float(entry.rms_arcsec):.3f}",
                int(entry.n_points),
                int(entry.n_viewpoints),
                f"{float(entry.separation_deg):.2f}",
                int(bool(entry.refined)),
            ]
        pa = float(entry[4]) if len(entry) > 4 else float("nan")
        return [when.isoformat(), seconds, f"{float(entry[1]):.4f}", f"{pa:.2f}"]


class CircleFitEntry(NamedTuple):
    """One committed circle fit, keyed by frame index in ``controller.circles``.

    Fields 0 and 1 deliberately mirror the height-time pick tuple (time first,
    then the quantity that is plotted and fitted) so the tracking panel's shared
    sort/plot code works on either store. Field 1 is therefore the spherical-
    bubble height ``1 R☉ + 2r``, not the fitted radius, which is kept last so
    the other fields keep their positions. It is a ``NamedTuple`` rather than a
    dataclass so ``solar_session`` can serialise it positionally, exactly like a
    pick, without importing anything from the UI layer.
    """

    when: datetime | None
    height_rsun: float  # 1 R☉ + circle diameter — drives the kinematic fit
    center_x_arc: float
    center_y_arc: float
    radius_arcsec: float
    leading_edge_rsun: float  # hypot(cx, cy) + R — reported, never fitted
    rms_arcsec: float
    n_points: int
    center_pa_deg: float
    radius_rsun: float  # the fitted circle's radius — reported, never fitted


class GCSParameterSlider(QWidget):
    """One GCS parameter: label, slider and precise numeric input.

    Like ``PercentSlider`` in the window module, but over an arbitrary physical
    range and with the unit in the readout. 1000 steps across the range, which is
    finer than a pixel of travel on any realistic panel width. The stored float
    is independent of slider ticks so echoing a fit never quantizes it.
    """

    valueChanged = Signal(float)

    _STEPS = 1000

    def __init__(
        self,
        label: str,
        value: float,
        *,
        minimum: float,
        maximum: float,
        unit: str = "",
        decimals: int = 1,
        parent=None,
    ):
        super().__init__(parent)
        self._minimum = float(minimum)
        self._maximum = float(maximum)
        self._unit = str(unit)
        self._decimals = int(decimals)
        self._value = float(value)

        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.name_label = QLabel(label)
        self.name_label.setMinimumWidth(54)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self._STEPS)
        self.readout = QDoubleSpinBox()
        self.readout.setRange(self._minimum, self._maximum)
        self.readout.setDecimals(max(self._decimals, 3))
        self.readout.setSingleStep(10.0 ** -self._decimals)
        self.readout.setSuffix(self._unit)
        self.readout.setKeyboardTracking(False)
        self.readout.setMinimumWidth(94)
        self.readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(self.name_label)
        row.addWidget(self.slider, 1)
        row.addWidget(self.readout)

        self.setValue(value)
        # No debounce: a GCS update is ~0.3 ms, so coalescing would only add
        # latency. See src/backend/gcs/gcs_model.py for the measurements.
        self.slider.valueChanged.connect(self._on_slider_moved)
        self.readout.valueChanged.connect(self._on_number_changed)

    def _to_value(self, position: int) -> float:
        span = self._maximum - self._minimum
        return self._minimum + span * (float(position) / float(self._STEPS))

    def _to_position(self, value: float) -> int:
        span = self._maximum - self._minimum
        if span <= 0.0:
            return 0
        fraction = (float(value) - self._minimum) / span
        return int(round(max(0.0, min(1.0, fraction)) * self._STEPS))

    def value(self) -> float:
        return self._value

    def setValue(self, value: float) -> None:  # noqa: N802 (Qt naming)
        """Set without emitting, so echoing a drag back cannot feed back."""
        value = float(value)
        if not np.isfinite(value):
            return
        # Imported fits and periodic angles can lie beyond the default slider
        # range. Show the actual model value instead of clipping the label.
        self._minimum = min(self._minimum, value)
        self._maximum = max(self._maximum, value)
        self._value = value
        self.slider.blockSignals(True)
        self.readout.blockSignals(True)
        try:
            self.slider.setValue(self._to_position(value))
            self.readout.setRange(self._minimum, self._maximum)
            self.readout.setValue(value)
        finally:
            self.slider.blockSignals(False)
            self.readout.blockSignals(False)

    def _on_slider_moved(self, _position: int) -> None:
        self.setValue(self._to_value(self.slider.value()))
        self.valueChanged.emit(self.value())

    def _on_number_changed(self, value: float) -> None:
        self.setValue(value)
        self.valueChanged.emit(self.value())


class GCSParameterPanel(QWidget):
    """The six GCS sliders, a derived-geometry readout, and Refine/Commit.

    Emits ``parametersChanged`` on every slider move. There is no debounce on
    purpose: one full update costs ~0.3 ms, so coalescing would add latency
    without saving anything (see ``src.backend.gcs.gcs_model``).
    """

    parametersChanged = Signal(object)
    refineRequested = Signal()
    commitRequested = Signal()

    #: ``name -> (label, minimum, maximum, unit, decimals)``.
    _SPECS: tuple[tuple[str, str, float, float, str, int], ...] = (
        ("lon_deg", QT_TRANSLATE_NOOP("", "Lon"), -180.0, 180.0, "°", 1),
        ("lat_deg", QT_TRANSLATE_NOOP("", "Lat"), -89.0, 89.0, "°", 1),
        ("tilt_deg", QT_TRANSLATE_NOOP("", "Tilt"), -90.0, 90.0, "°", 1),
        ("height_rsun", QT_TRANSLATE_NOOP("", "Height"), 1.05, 30.0, " R☉", 2),
        ("alpha_deg", "α", 1.0, 80.0, "°", 1),
        ("kappa", "κ", 0.05, 0.95, "", 3),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._params: GCSParameters | None = None
        self._syncing = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.sliders: dict[str, GCSParameterSlider] = {}
        for name, label, low, high, unit, decimals in self._SPECS:
            slider = GCSParameterSlider(
                tr(label), low, minimum=low, maximum=high, unit=unit, decimals=decimals
            )
            slider.valueChanged.connect(
                lambda value, key=name: self._on_slider_changed(key, value)
            )
            self.sliders[name] = slider
            layout.addWidget(slider)

        self.derived_label = QLabel("—")
        self.derived_label.setToolTip(
            tr("Height is the leading edge's distance from Sun centre.\n"
               "Intrinsic face-on width = 2[α + asin(κ)]; edge-on width = 2 asin(κ).\n"
               "These model widths differ from the apparent width in a coronagraph image.")
        )
        layout.addWidget(self.derived_label)

        self.refine_btn = QPushButton(tr("Refine fit"))
        self.refine_btn.setToolTip(
            tr("Least-squares polish of the current fit against the points you clicked\n"
               "along the front. It fits as many parameters as the points support: 2 points\n"
               "fit the height, 4 in two separated views add the direction, then tilt, α\n"
               "and κ — 7 points for all six. It refines — it cannot find a fit from\n"
               "scratch, because longitude, α and κ are ill-conditioned in GCS — so get\n"
               "the wireframe roughly onto the CME first. Reported errors are formal only.")
        )
        self.commit_gcs_btn = QPushButton(tr("Commit GCS"))
        self.commit_gcs_btn.setToolTip(tr("Record this frame's GCS fit in the table."))
        buttons = QHBoxLayout()
        buttons.addWidget(self.refine_btn)
        buttons.addWidget(self.commit_gcs_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        # Keep the six rows packed at the top instead of spread over whatever
        # height the card is given.
        layout.addStretch(1)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

        self.refine_btn.clicked.connect(self.refineRequested.emit)
        self.commit_gcs_btn.clicked.connect(self.commitRequested.emit)

    def parameters(self) -> GCSParameters:
        if self._params is None:
            self._params = GCSParameters.from_array(
                [self.sliders[name].value() for name in PARAMETER_NAMES]
            )
        return self._params

    def show_parameters(self, params: GCSParameters) -> None:
        """Echo parameters into the sliders without re-emitting.

        Handle drags, a refine and a session restore all come through here, so the
        sliders can never disagree with the wireframe.
        """
        self._params = params
        self._syncing = True
        try:
            for name, slider in self.sliders.items():
                slider.setValue(float(getattr(params, name)))
        finally:
            self._syncing = False
        self._refresh_derived(params)

    def _on_slider_changed(self, name: str, value: float) -> None:
        if self._syncing:
            return
        self._params = self.parameters().replace_values(**{name: float(value)})
        self._refresh_derived(self._params)
        self.parametersChanged.emit(self._params)

    def _refresh_derived(self, params: GCSParameters) -> None:
        """Show the quantities derived from the six, as PyThea does."""
        try:
            leg = leg_height_rsun(params)
            rapex = apex_cross_section_radius_rsun(params)
            centre = shell_centre_distance_rsun(params)
            face_on, edge_on = angular_widths_deg(params)
        except Exception:
            self.derived_label.setText("—")
            return
        # Short fixed lines rather than word wrap: a wrapping label makes every
        # layout above it height-for-width, and a scroll area then sizes the whole
        # control row for the narrowest wrap it can imagine.
        self.derived_label.setText(
            tr("apex {height_rsun:.2f} R☉  ·  leg h {leg:.2f}  ·  r_apex {rapex:.2f}\ncentre {centre:.2f} R☉\n"
               "widths: face-on {face_on:.1f}° / edge-on {edge_on:.1f}°").format(height_rsun=params.height_rsun, leg=leg, rapex=rapex, centre=centre, face_on=face_on, edge_on=edge_on)
        )


class GCSFitEntry(NamedTuple):
    """One committed GCS fit, keyed by frame index in ``controller.gcs_fits``.

    Fields 0 and 1 mirror the pick and circle tuples (time first, then the
    quantity the tracking panel plots and fits), so the panel's shared sort, plot
    and CSV code works on this store unchanged. Field 1 is the apex height, which
    for GCS *is* ``height_rsun`` — and unlike a circle fit it is a true
    de-projected height, so the speed it yields is 3-D rather than
    plane-of-sky. A ``NamedTuple`` for the same reason as
    :class:`CircleFitEntry`: ``solar_session`` serialises it positionally without
    importing UI types.
    """

    when: datetime | None
    apex_height_rsun: float  # the height that drives the kinematic fit
    lon_deg: float
    lat_deg: float
    tilt_deg: float
    alpha_deg: float
    kappa: float
    rms_arcsec: float
    n_points: int
    n_viewpoints: int
    separation_deg: float
    lon_err_deg: float
    lat_err_deg: float
    height_err_rsun: float
    refined: bool


class ShockFitEntry(NamedTuple):
    """One recorded spheroid or ellipsoid shock fit in the GCS fitting window.

    Fields 0 and 1 mirror the other tracking stores (time, then the plotted and
    fitted quantity) so :class:`TrackingPanel` sorts, plots and fits it with the
    same code. The parameters are PyThea's (see ``src.backend.gcs.shock_model``); the
    centre and semi-axes are derived from them on demand, never stored twice.
    """

    when: datetime | None
    apex_height_rsun: float  # the height that drives the kinematic fit
    lon_deg: float
    lat_deg: float
    tilt_deg: float
    kappa: float
    epsilon: float
    alpha: float
    model: str
    rms_arcsec: float
    n_points: int
    n_viewpoints: int
    separation_deg: float
    lon_err_deg: float
    lat_err_deg: float
    height_err_rsun: float
    refined: bool


def shock_entry_parameters(entry: ShockFitEntry) -> Any:
    """The :class:`~src.backend.gcs.shock_model.ShockParameters` a recorded fit holds."""
    from src.backend.gcs.shock_model import ShockParameters

    return ShockParameters(
        lon_deg=float(entry.lon_deg),
        lat_deg=float(entry.lat_deg),
        height_rsun=float(entry.apex_height_rsun),
        kappa=float(entry.kappa),
        epsilon=float(entry.epsilon),
        tilt_deg=float(entry.tilt_deg),
        alpha=float(entry.alpha),
        model=str(entry.model),
    )


def shock_entry_axes(entry: ShockFitEntry) -> Any:
    """Centre distance and semi-axes of a recorded shock fit."""
    from src.backend.gcs.shock_model import shock_semi_axes

    return shock_semi_axes(shock_entry_parameters(entry))


#: What the shock kinematics table says while nothing is recorded.
SHOCK_EMPTY_MESSAGE = QT_TRANSLATE_NOOP("", "Match the shock model to the front, then Commit Shock.")


class MeasurementController(QObject):
    """Click state machine behind the canvas measurement tools.

    One controller per window; the active mode decides what each left click
    does. Right click (or Esc) cancels the in-progress pick without leaving the
    mode. Height–time picks and circle fits are both keyed per frame index, so
    re-measuring a frame replaces its entry.
    """

    MODES = ("ruler", "profile", "height_time", "circle_fit", "length", "area")
    SURFACE_MODES = ("length", "area")

    def __init__(self, window: Any):
        super().__init__(window)
        self.window = window
        self.mode: str | None = None
        self._pending: tuple[float, float] | None = None  # first pick (arcsec)
        # Height-time picks: frame_index -> (time, height_rsun, x_arc, y_arc, pa_deg)
        self.picks: dict[int, tuple[datetime, float, float, float, float]] = {}
        # Circle fits: frame_index -> CircleFitEntry (committed), plus the
        # in-progress clicks per frame so stepping back restores what you drew.
        self.circles: dict[int, CircleFitEntry] = {}
        self._circle_points: dict[int, list[tuple[float, float]]] = {}
        self._locked_center: tuple[float, float] | None = None
        self._gcs_mesh: Any | None = None
        self._gcs_mesh_key: tuple[float, float, float] | None = None
        # Which store the shared tracking panel is currently showing.
        self._panel_source = "height_time"
        # Length / area drawing (filaments, sunspots, arcades).
        self.surface = SurfaceTool(self)
        self._escape = QShortcut(QKeySequence(Qt.Key_Escape), window)
        self._escape.setContext(Qt.WidgetWithChildrenShortcut)
        self._escape.activated.connect(self.cancel)

    # ------------------------------------------------------------------ mode
    def set_mode(self, mode: str | None) -> None:
        if mode is not None and mode not in self.MODES:
            raise ValueError(f"Unknown measurement mode: {mode}")
        previous = self.mode
        if mode != self.mode:
            self._pending = None
        self.mode = mode
        if mode != previous and (mode in self.SURFACE_MODES or previous in self.SURFACE_MODES):
            self.surface.activate(mode)
            if mode not in self.SURFACE_MODES:
                self._refresh_overlay()
        # The tracking panel follows the last tracking tool picked up; reaching
        # for the ruler leaves the table showing whatever it showed before.
        if mode in ("height_time", "circle_fit"):
            self._panel_source = mode
            panel = getattr(self.window, "tracking_panel", None)
            if panel is not None:
                panel.set_source(mode)
            self._refresh_tracking_panel()
            self._sync_ht_buttons()
        if mode is None:
            self._refresh_overlay()


    def cancel(self) -> None:
        """Drop the in-progress pick (Esc / right click)."""
        self._pending = None
        if self.mode in self.SURFACE_MODES:
            self.surface.cancel()
            self._status(tr("Shape cancelled."))
            return
        if self.mode == "circle_fit":
            # Only the arc being drawn goes; a committed circle survives, just
            # as Esc never removes a recorded height-time pick.
            self._circle_points.pop(self._frame_index(), None)
        self._refresh_overlay()
        self._status(tr("Measurement pick cancelled."))

    # ---------------------------------------------------------------- clicks
    def on_canvas_click(self, x_arc: float, y_arc: float, button: str) -> None:
        if self.mode is None:
            return
        if button == "right":
            self.cancel()
            return
        if button != "left":
            return
        if getattr(self.window, "_current_map_data", None) is None:
            return
        # A TargetItem consumes the drag but not the press-release that ends it,
        # so without this a handle drag would also land a front point here.
        canvas = getattr(self.window, "pyqt_canvas", None)
        if canvas is not None and getattr(canvas, "gcs_drag_active", None) is not None:
            if canvas.gcs_drag_active():
                return
        if self.mode == "ruler":
            self._click_ruler(x_arc, y_arc)
        elif self.mode == "profile":
            self._click_profile(x_arc, y_arc)
        elif self.mode == "height_time":
            self._click_height_time(x_arc, y_arc)
        elif self.mode == "circle_fit":
            self._click_circle(x_arc, y_arc)
        elif self.mode in self.SURFACE_MODES:
            self.surface.on_click(x_arc, y_arc)

    def on_frame_changed(self) -> None:
        """Redraw pick markers for the newly shown frame."""
        if self.mode in self.SURFACE_MODES:
            self.surface.on_frame_changed()
            return
        self._refresh_overlay()

    # ----------------------------------------------------------------- ruler
    def _click_ruler(self, x_arc: float, y_arc: float) -> None:
        if self._pending is None:
            self._pending = (x_arc, y_arc)
            self._overlay_points([(x_arc, y_arc)])
            self._status(tr("Ruler: click the second point."))
            return
        p0, self._pending = self._pending, None
        frame = self._current_frame()
        rsun = self.window._solar_radius_arcsec(frame) if frame is not None else None
        result = ruler_measurement(p0, (x_arc, y_arc), rsun_arcsec=rsun)
        self._overlay_points([p0, (x_arc, y_arc)], connect=True)

        parts = [tr("Distance: {value:,.1f}″").format(value=result.distance_arcsec)]
        if result.distance_rsun is not None:
            parts.append(f"{result.distance_rsun:.3f} R☉")
        if result.distance_km is not None:
            parts.append(f"{result.distance_km / 1e3:,.0f} Mm")
        parts.append(tr("PA {angle:.1f}° (N→E)").format(angle=result.position_angle_deg))
        text = joined("  ·  ", [tr("Ruler"), *parts])
        self._status(text)
        self._append_analysis(text)

    # --------------------------------------------------------------- profile
    def _click_profile(self, x_arc: float, y_arc: float) -> None:
        if self._pending is None:
            self._pending = (x_arc, y_arc)
            self._overlay_points([(x_arc, y_arc)])
            self._status(tr("Profile: click the end of the cut."))
            return
        p0, self._pending = self._pending, None
        self._overlay_points([p0, (x_arc, y_arc)], connect=True)

        win = self.window
        image = win._current_map_data
        p0_pix = (win._axis_x_to_pixel(p0[0]), win._axis_y_to_pixel(p0[1]))
        p1_pix = (win._axis_x_to_pixel(x_arc), win._axis_y_to_pixel(y_arc))
        distances_px, intensity = line_profile(image, p0_pix, p1_pix)
        # Convert the distance axis to arcsec with the display plate scale.
        scale = abs(float(win._current_axis_transform.get("x_scale_arcsec_per_pix", 1.0))) or 1.0
        distances_arcsec = distances_px * scale

        title = f"{win._frames_word()}  ·  cut PA {ruler_measurement(p0, (x_arc, y_arc)).position_angle_deg:.0f}°"
        unit = "DN/s" if getattr(win, "_exposure_varies", False) else "DN"
        dialog = LineProfileDialog(distances_arcsec, intensity, title=title, unit=unit, parent=win)
        win._profile_dialog = dialog  # keep a reference so it is not GC'd
        dialog.show()
        self._status(tr("Intensity profile plotted."))

    # ----------------------------------------------------------- height-time
    def _click_height_time(self, x_arc: float, y_arc: float) -> None:
        win = self.window
        frame = self._current_frame()
        if frame is None:
            return
        when = frame_observation_time(frame)
        if when is None:
            self._status(tr("This frame has no observation time — cannot use it for height–time."))
            return
        try:
            center = solar_center_from_meta(getattr(frame, "meta", None), data_shape=win._current_map_data.shape)
        except Exception:
            ny, nx = win._current_map_data.shape[:2]
            center = ((nx - 1) / 2.0, (ny - 1) / 2.0)
        x_pix = win._axis_x_to_pixel(x_arc)
        y_pix = win._axis_y_to_pixel(y_arc)
        radius_px = float(np.hypot(x_pix - center[0], y_pix - center[1]))
        scale = abs(float(win._current_axis_transform.get("x_scale_arcsec_per_pix", 1.0))) or 1.0
        rsun_arcsec = win._solar_radius_arcsec(frame)
        height_rsun = pixel_radius_to_rsun(radius_px, scale, rsun_arcsec)

        # Position angle of the pick, seen from disk centre (N→E convention).
        pa_deg = ruler_measurement((0.0, 0.0), (x_arc, y_arc)).position_angle_deg

        idx = int(getattr(win, "_current_frame_index", 0))
        self.picks[idx] = (when, height_rsun, x_arc, y_arc, pa_deg)
        self._refresh_overlay()
        self._sync_ht_buttons()
        self._refresh_tracking_panel()
        self._status(
            tr("Height–time: frame {idx} at {when:%H:%M:%S} → {height_rsun:.2f} R☉, PA {pa_deg:.0f}° ({count} "
               "pick(s)).").format(idx=idx + 1, when=when, height_rsun=height_rsun, pa_deg=pa_deg, count=len(self.picks))
        )

        # Continuous tracking: one click per frame, the timeline advances itself.
        panel = getattr(win, "tracking_panel", None)
        if (
            panel is not None
            and panel.auto_advance_check.isChecked()
            and idx < len(getattr(win, "_map_frames", [])) - 1
        ):
            win.frame_slider.setValue(idx + 1)

    def finish_height_time(self) -> None:
        """Fit the collected picks; the result renders inside the tracking panel."""
        if len(self.picks) < 2:
            self._status(tr("Height–time needs picks on at least two frames."))
            return
        entries = sorted(self.picks.values(), key=lambda item: item[0])
        times = [entry[0] for entry in entries]
        if not self._has_time_baseline(times):
            self._status(tr("Every pick shares one observation time — there is no speed to fit."))
            return
        heights_km = [entry[1] * RSUN_KM for entry in entries]
        fit = self._fit_kinematics(times, heights_km, noun="picks")
        if fit is None:
            return
        text = (
            tr("CME height–time ({count} picks, {fit} fit): plane-of-sky speed {summary}").format(
                count=len(entries), fit=self._fit_order_name(fit), summary=self._fit_text(fit, noun="picks"))
        )
        self._status(text)
        self._append_analysis(text)

    def clear_height_time(self) -> None:
        self.picks.clear()
        self._refresh_overlay()
        self._sync_ht_buttons()
        self._refresh_tracking_panel()
        self._status(tr("Height–time picks cleared."))

    # ------------------------------------------------------------ circle fit
    def _min_points(self) -> int:
        """A free circle needs three points; a locked centre needs only one."""
        return 1 if self._locked_center is not None else 3

    def _try_fit(self, idx: int, *, report: bool = False) -> CircleFit | None:
        """Fit the arc drawn on frame ``idx``; ``None`` when it is not fittable.

        Every fit goes through here, so a degenerate click set is reported in the
        status bar instead of raising out of a Qt click handler.
        """
        points = self._circle_points.get(idx) or []
        if len(points) < self._min_points():
            return None
        try:
            return fit_circle(points, center=self._locked_center)
        except ValueError as exc:
            if report:
                self._status(tr("Circle fit: {error}").format(error=exc))
            return None

    def _click_circle(self, x_arc: float, y_arc: float) -> None:
        """Add a point to this frame's arc and re-fit live."""
        idx = self._frame_index()
        self._circle_points.setdefault(idx, []).append((float(x_arc), float(y_arc)))
        self._refresh_overlay()

        n_points = len(self._circle_points[idx])
        fit = self._try_fit(idx)
        if fit is None:
            self._status(
                tr("Circle fit: {n_points} point(s) — click at least {min_points} along the front.").format(n_points=n_points, min_points=self._min_points())
            )
            return
        frame = self._current_frame()
        rsun_arcsec = self.window._solar_radius_arcsec(frame) if frame is not None else 960.0
        radius_rsun = fit.radius / rsun_arcsec
        # A short arc constrains the radius very weakly; say so rather than let
        # the number look as confident as a well-sampled front.
        warn = (
            "  ·  " + tr("arc only {angle:.0f}° — click wider").format(angle=fit.arc_span_deg)
            if fit.arc_span_deg < 30.0
            else ""
        )
        self._status(
            tr("Circle fit: {n_points} points  ·  R = {radius_rsun:.3f} R☉  ·  h = 1 + 2R = "
               "{spherical_bubble_height_rsun:.3f} R☉  ·  rms {rms_residual:.1f}″{warn}  —  Commit Circle "
               "records this frame.").format(n_points=n_points, radius_rsun=radius_rsun, spherical_bubble_height_rsun=spherical_bubble_height_rsun(radius_rsun), rms_residual=fit.rms_residual, warn=warn)
        )

    def commit_circle(self) -> None:
        """Record this frame's fitted circle, then step to the next frame."""
        win = self.window
        idx = self._frame_index()
        fit = self._try_fit(idx, report=True)
        if fit is None:
            if len(self._circle_points.get(idx) or []) < self._min_points():
                self._status(
                    tr("Circle fit needs at least {min_points} point(s) on this frame.").format(min_points=self._min_points())
                )
            return
        frame = self._current_frame()
        when = frame_observation_time(frame) if frame is not None else None
        if when is None:
            self._status(tr("This frame has no observation time — cannot use it for height–time."))
            return

        rsun_arcsec = win._solar_radius_arcsec(frame)
        # Disk centre is (0, 0) in helioprojective arcsec — the same assumption
        # the height-time tool already makes for its position angles. Frames with
        # a large CRVAL offset would need solar_center_from_meta mapped to arcsec.
        offset_arcsec = float(np.hypot(fit.center_x, fit.center_y))
        pa_deg = ruler_measurement((0.0, 0.0), (fit.center_x, fit.center_y)).position_angle_deg
        radius_rsun = fit.radius / rsun_arcsec
        self.circles[idx] = CircleFitEntry(
            when=when,
            height_rsun=spherical_bubble_height_rsun(radius_rsun),
            center_x_arc=fit.center_x,
            center_y_arc=fit.center_y,
            radius_arcsec=fit.radius,
            leading_edge_rsun=(offset_arcsec + fit.radius) / rsun_arcsec,
            rms_arcsec=fit.rms_residual,
            n_points=fit.n_points,
            center_pa_deg=pa_deg,
            radius_rsun=radius_rsun,
        )
        if self._lock_center_requested() and self._locked_center is None:
            self._locked_center = (fit.center_x, fit.center_y)
        self._refresh_overlay()
        self._sync_ht_buttons()
        self._refresh_tracking_panel()
        entry = self.circles[idx]
        self._status(
            tr("Circle fit: frame {idx} at {when:%H:%M:%S} → h = {height_rsun:.3f} R☉ (R = {radius_rsun:.3f} "
               "R☉, {count} frame(s)).").format(idx=idx + 1, when=when, height_rsun=entry.height_rsun, radius_rsun=entry.radius_rsun, count=len(self.circles))
        )

        # Continuous tracking: commit, and the timeline moves itself on.
        panel = getattr(win, "tracking_panel", None)
        if (
            panel is not None
            and panel.auto_advance_check.isChecked()
            and idx < len(getattr(win, "_map_frames", [])) - 1
        ):
            win.frame_slider.setValue(idx + 1)

    def set_lock_center(self, on: bool) -> None:
        """Freeze the circle centre at the value on screen, or free it again."""
        if not on:
            self._locked_center = None
            self._status(tr("Circle centre unlocked — full three-parameter fit per frame."))
            self._refresh_overlay()
            return
        idx = self._frame_index()
        fit = self._try_fit(idx)  # still a free fit: nothing is locked yet
        committed = self.circles.get(idx)
        if fit is not None:
            self._locked_center = (fit.center_x, fit.center_y)
        elif committed is not None:
            self._locked_center = (committed.center_x_arc, committed.center_y_arc)
        else:
            self._locked_center = None
        if self._locked_center is None:
            self._status(tr("Circle centre will lock to the next fit you commit."))
        else:
            cx_arc, cy_arc = self._locked_center
            self._status(
                tr("Circle centre locked at ({cx_arc:+.1f}″, {cy_arc:+.1f}″) — later frames fit the radius only.").format(cx_arc=cx_arc, cy_arc=cy_arc)
            )
        self._refresh_overlay()

    def finish_circle_fit(self) -> None:
        """Fit height(t) = 1 R☉ + 2r(t) over the committed circles, in the tracking panel."""
        entries = sorted(
            (entry for entry in self.circles.values() if entry[0] is not None),
            key=lambda item: item[0],
        )
        if len(entries) < 2:
            self._status(tr("Height–time needs committed circles on at least two frames."))
            return
        times = [entry[0] for entry in entries]
        if not self._has_time_baseline(times):
            self._status(tr("Every circle shares one observation time — there is no speed to fit."))
            return
        heights_km = [float(entry[1]) * RSUN_KM for entry in entries]
        fit = self._fit_kinematics(times, heights_km, noun="frames")
        if fit is None:
            return
        text = (
            tr("CME circle fit ({count} frames, {fit} fit): leading-edge speed, h = 1 R☉ + 2r, {summary}").format(
                count=len(entries), fit=self._fit_order_name(fit), summary=self._fit_text(fit, noun="frames"))
        )
        self._status(text)
        self._append_analysis(text)

    def clear_circle_fits(self) -> None:
        self.circles.clear()
        self._circle_points.clear()
        self._locked_center = None
        self._refresh_overlay()
        self._sync_ht_buttons()
        self._refresh_tracking_panel()
        self._status(tr("Circle fits cleared."))

    def restore_circle_fits(
        self,
        circles: Mapping[int, Any],
        points: Mapping[int, Any] | None = None,
        locked_center: Sequence[float] | None = None,
    ) -> None:
        """Replace the circle fits with a saved set (session open)."""
        self.circles = {
            int(idx): CircleFitEntry(*tuple(entry))
            for idx, entry in dict(circles or {}).items()
        }
        self._circle_points = {
            int(idx): [(float(p[0]), float(p[1])) for p in list(pts or [])]
            for idx, pts in dict(points or {}).items()
        }
        self._locked_center = (
            (float(locked_center[0]), float(locked_center[1]))
            if locked_center is not None and len(locked_center) >= 2
            else None
        )
        self._refresh_tracking_panel()
        self._sync_ht_buttons()
        self._refresh_overlay()

    # --------------------------------------------------- active-source actions
    def finish_active_fit(self) -> None:
        """Fit whichever tracking store the panel is currently showing."""
        if self._panel_source == "circle_fit":
            self.finish_circle_fit()
        else:
            self.finish_height_time()

    def clear_active(self) -> None:
        """Clear whichever tracking store the panel is currently showing."""
        if self._panel_source == "circle_fit":
            self.clear_circle_fits()
        else:
            self.clear_height_time()

    def fit_order(self) -> int:
        """The polynomial degree chosen in the tracking panel (1 when there is none)."""
        panel = getattr(self.window, "tracking_panel", None)
        return panel.fit_order() if panel is not None else 1

    def _fit_kinematics(self, times, heights_km, *, noun: str) -> HeightTimeFit | None:
        """Fit at the selected order and render it; None (with a reason) on failure."""
        try:
            fit = fit_height_time(times, heights_km, order=self.fit_order())
        except ValueError as exc:
            self._status(tr("Fit: {error}").format(error=exc))
            return None
        panel = getattr(self.window, "tracking_panel", None)
        if panel is not None:
            panel.show_fit(fit)
        return fit

    def _fit_text(self, fit: HeightTimeFit, *, noun: str) -> str:
        panel = getattr(self.window, "tracking_panel", None)
        if panel is not None:
            return panel.fit_summary(fit, noun=noun)
        return f"v = {fit.speed_km_s:,.0f} km/s"

    @staticmethod
    def _fit_order_name(fit: HeightTimeFit) -> str:
        return TrackingPanel.fit_order_name(fit)

    def _lock_center_requested(self) -> bool:
        panel = getattr(self.window, "tracking_panel", None)
        return bool(panel is not None and panel.lock_center_check.isChecked())

    def clear_all(self) -> None:
        """Reset every measurement: pending picks, tracking table and overlays."""
        self._pending = None
        self.picks.clear()
        self.circles.clear()
        self._circle_points.clear()
        self._locked_center = None
        self.surface.clear()
        self._sync_ht_buttons()
        self._refresh_tracking_panel()
        canvas = getattr(self.window, "pyqt_canvas", None)
        if canvas is not None:
            canvas.clear_measurement_overlay()
        self._status(tr("All measurements cleared."))

    def restore_picks(self, picks: Mapping[int, Any]) -> None:
        """Replace the current height-time picks with a saved set (session open).

        Picks are stored exactly as clicked — ``{frame_index: (when, height_rsun,
        x_arc, y_arc, pa_deg)}`` — so the tracking table, overlay and fit all pick
        up where the saved analysis left off.
        """
        self.picks = {int(idx): tuple(entry) for idx, entry in dict(picks or {}).items()}
        self._refresh_tracking_panel()
        self._sync_ht_buttons()
        self._refresh_overlay()

    def _refresh_tracking_panel(self) -> None:
        panel = getattr(self.window, "tracking_panel", None)
        if panel is None:
            return
        if self._panel_source == "circle_fit":
            panel.refresh_circles(self.circles)
        else:
            panel.refresh(self.picks)

    # ------------------------------------------------------------ region stats
    def report_region_stats(self) -> None:
        """Summarise the current crop-ROI rectangle of the shown frame."""
        win = self.window
        image = getattr(win, "_current_map_data", None)
        if image is None:
            self._status(tr("Load and plot frames first."))
            return
        try:
            bounds = win._crop_bounds_from_axis_fields(image.shape)
        except Exception:
            self._status(tr("Set the crop rectangle (enable Rectangle crop) to choose the region."))
            return
        stats = region_stats(image, bounds)
        cx_arc, cy_arc = win.pyqt_canvas.map_arcsec_from_pixel(stats.centroid_x_pix, stats.centroid_y_pix)
        unit = "DN/s" if getattr(win, "_exposure_varies", False) else "DN"
        text = tr(
            "Region stats ({pixels} px)  ·  mean {mean:,.2f} {unit}  ·  median {median:,.2f}  ·  "
            "min {low:,.2f}  ·  max {high:,.2f}  ·  σ {std:,.2f}  ·  centroid X={x:+.1f}″ Y={y:+.1f}″"
        ).format(
            pixels=stats.n_pixels, mean=stats.mean, unit=unit, median=stats.median,
            low=stats.min, high=stats.max, std=stats.std, x=cx_arc, y=cy_arc,
        )
        self._status(tr("Region statistics written to the analysis panel."))
        self._append_analysis(text)

    # ------------------------------------------------------------------ utils
    def _frame_index(self) -> int:
        return int(getattr(self.window, "_current_frame_index", 0))

    @staticmethod
    def _has_time_baseline(times: Sequence[datetime]) -> bool:
        """False when every entry shares one timestamp, which no line can fit."""
        return len(times) >= 2 and max(times) > min(times)

    def _current_frame(self) -> Any | None:
        frames = getattr(self.window, "_map_frames", None)
        if not frames:
            return None
        idx = max(0, min(self._frame_index(), len(frames) - 1))
        return frames[idx]

    @staticmethod
    def _circle_curve(cx_arc: float, cy_arc: float, radius_arcsec: float):
        """Sample a closed circle in arcsec for the canvas overlay."""
        theta = np.linspace(0.0, 2.0 * np.pi, 181)
        return cx_arc + radius_arcsec * np.cos(theta), cy_arc + radius_arcsec * np.sin(theta)

    def _overlay_points(self, points: list[tuple[float, float]], *, connect: bool = False) -> None:
        canvas = getattr(self.window, "pyqt_canvas", None)
        if canvas is None:
            return
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        canvas.set_measurement_overlay(xs, ys, connect=connect)

    def _refresh_overlay(self) -> None:
        canvas = getattr(self.window, "pyqt_canvas", None)
        if canvas is None:
            return
        if self.mode in self.SURFACE_MODES:
            self.surface.refresh_overlay()
            return
        canvas.clear_surface_mask_overlay()
        if self.mode == "circle_fit":
            idx = self._frame_index()
            points = self._circle_points.get(idx) or []
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            fit = self._try_fit(idx)
            if fit is not None:
                curve_x, curve_y = self._circle_curve(fit.center_x, fit.center_y, fit.radius)
                canvas.set_measurement_overlay(xs, ys, curve_x=curve_x, curve_y=curve_y)
                return
            if points:
                canvas.set_measurement_overlay(xs, ys, connect=False)
                return
            committed = self.circles.get(idx)
            if committed is not None:
                curve_x, curve_y = self._circle_curve(
                    committed.center_x_arc, committed.center_y_arc, committed.radius_arcsec
                )
                canvas.set_measurement_overlay([], [], curve_x=curve_x, curve_y=curve_y)
                return
            canvas.clear_measurement_overlay()
            return
        if self.mode == "height_time" and self.picks:
            idx = self._frame_index()
            pick = self.picks.get(idx)
            if pick is not None:
                canvas.set_measurement_overlay([pick[2]], [pick[3]], connect=False)
                return
        if self._pending is not None:
            canvas.set_measurement_overlay([self._pending[0]], [self._pending[1]], connect=False)
            return
        canvas.clear_measurement_overlay()

    def _sync_ht_buttons(self) -> None:
        """Gate Fit/Clear on the store the panel is showing, not on both."""
        win = self.window
        count = len(self.circles) if self._panel_source == "circle_fit" else len(self.picks)
        if hasattr(win, "ht_fit_btn"):
            win.ht_fit_btn.setEnabled(count >= 2)
        if hasattr(win, "ht_clear_btn"):
            win.ht_clear_btn.setEnabled(bool(count))

    def _status(self, text: str) -> None:
        try:
            self.window.statusBar().showMessage(text, 8000)
        except Exception:
            pass

    def _notify_modified(self) -> None:
        """Tell the project the analysis changed (recorded measurements)."""
        notify = getattr(self.window, "_notify_project_modified", None)
        if notify is not None:
            try:
                notify()
            except Exception:
                pass

    def _append_analysis(self, text: str) -> None:
        panel = getattr(self.window, "analysis_text", None)
        if panel is None:
            return
        existing = recalled(panel.toPlainText()).strip()
        panel.setPlainText(joined("\n", [existing, text]).strip() if existing else text)
        # Newest result must be the visible one, not buried below the fold.
        scrollbar = panel.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
