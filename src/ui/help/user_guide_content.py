"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Sahan S Liyanage (sahanslst@gmail.com)
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

In-app user guide content.

This module holds the user guide as a self-contained HTML string that is
rendered by ``QTextBrowser`` (see ``src/ui/help/user_guide_dialog.py``).
Keeping the guide as a normal Python module means it is packaged automatically
by PyInstaller with the rest of the code, so no ``datas`` spec entry and no
runtime path resolution are needed.

The HTML uses only the rich-text subset that ``QTextBrowser`` supports
(headings, paragraphs, lists, tables, bold/italic, ``<a name>`` anchors, and
``<a href="#anchor">`` internal links). Colors are supplied separately through
``build_default_stylesheet`` so the document matches the app light/dark theme.
"""

from __future__ import annotations

from src.version import APP_NAME, APP_VERSION


# ---------------------------------------------------------------------------
# Theme-aware document stylesheet
# ---------------------------------------------------------------------------

# Palette values mirror src/ui/common/theme_manager.py so the guide reads like the
# rest of the application in both modes.
_DARK_COLORS = {
    "text": "#e8eef8",
    "muted": "#9db0c9",
    "heading": "#ffffff",
    "accent": "#4ea3ff",
    "border": "#314055",
    "surface": "#171f2b",
    "code": "#c9e2ff",
}

_LIGHT_COLORS = {
    "text": "#202a36",
    "muted": "#61758f",
    "heading": "#0f2338",
    "accent": "#146fda",
    "border": "#d3dcea",
    "surface": "#eef3fb",
    "code": "#0b4da2",
}


def _monospace_family() -> str:
    """A monospace family installed here (naming a missing one, such as
    Consolas on macOS, makes Qt log a qt.qpa.fonts warning and stall)."""
    try:
        from PySide6.QtWidgets import QApplication

        if QApplication.instance() is not None:
            from src.ui.common.font_utils import preferred_monospace_font_family

            family = preferred_monospace_font_family()
            if family:
                return family
    except Exception:
        pass
    return "Courier New"


def build_default_stylesheet(dark: bool) -> str:
    """Return document CSS for the guide, matching the active theme.

    Applied via ``QTextBrowser.document().setDefaultStyleSheet(...)`` before the
    HTML is set. ``QTextBrowser`` supports a limited CSS subset, so this keeps to
    color, spacing, and simple table styling.
    """

    c = _DARK_COLORS if dark else _LIGHT_COLORS
    mono = _monospace_family()
    return f"""
    body {{ color: {c['text']}; font-size: 10.5pt; line-height: 140%; }}
    h1 {{ color: {c['heading']}; font-size: 20pt; }}
    h2 {{ color: {c['heading']}; font-size: 15pt; border-bottom: 1px solid {c['border']}; padding-bottom: 3px; }}
    h3 {{ color: {c['heading']}; font-size: 12.5pt; }}
    h4 {{ color: {c['accent']}; font-size: 11pt; }}
    p, li {{ color: {c['text']}; }}
    a {{ color: {c['accent']}; text-decoration: none; }}
    .muted {{ color: {c['muted']}; }}
    .lead {{ color: {c['muted']}; font-size: 11pt; }}
    code, .kbd {{ color: {c['code']}; font-family: '{mono}', monospace; }}
    .toc a {{ color: {c['accent']}; }}
    table {{ border-collapse: collapse; }}
    th {{ color: {c['heading']}; text-align: left; border-bottom: 1px solid {c['border']}; padding: 4px 12px 4px 0; }}
    td {{ color: {c['text']}; border-bottom: 1px solid {c['border']}; padding: 4px 12px 4px 0; }}
    .note {{ color: {c['muted']}; }}
    hr {{ color: {c['border']}; }}
    """


# ---------------------------------------------------------------------------
# Guide body
# ---------------------------------------------------------------------------

def _kbd(text: str) -> str:
    return f'<code>{text}</code>'


_TOC = """
<div class="toc">
<p><b>Contents</b></p>
<p><b>Getting started</b><br>
&#8226; <a href="#quick-start">1. Quick Start</a><br>
&#8226; <a href="#interface">2. The Main Window</a></p>
<p><b>Menu reference</b><br>
&#8226; <a href="#menu-file">3. File menu</a><br>
&#8226; <a href="#menu-edit">4. Edit menu</a><br>
&#8226; <a href="#menu-download">5. Download menu</a><br>
&#8226; <a href="#menu-solar-events">6. Solar Events menu</a><br>
&#8226; <a href="#menu-view">7. View menu</a><br>
&#8226; <a href="#menu-analysis">8. Analysis menu</a><br>
&#8226; <a href="#menu-processing">9. Processing menu</a><br>
&#8226; <a href="#menu-about">10. About menu</a></p>
<p><b>Tools and controls</b><br>
&#8226; <a href="#toolbar">11. Toolbar</a><br>
&#8226; <a href="#sidebar">12. Left sidebar panels</a><br>
&#8226; <a href="#navigation">13. Navigation and picking</a></p>
<p><b>Companion windows</b><br>
&#8226; <a href="#solar-image-analysis">14. Solar Image Analysis</a><br>
&#8226; <a href="#pfss">&nbsp;&nbsp;&nbsp;&nbsp;14.1 Potential field extrapolation (PFSS)</a><br>
&#8226; <a href="#gcs-fitting">15. GCS CME Fitting</a><br>
&#8226; <a href="#fits-downloader">16. FITS Downloader</a><br>
&#8226; <a href="#image-import">16b. Spectrum from an image</a><br>
&#8226; <a href="#context-viewers">17. Solar event context viewers</a><br>
&#8226; <a href="#geomagnetic-response">17a. Geomagnetic response</a><br>
&#8226; <a href="#event-context-strip">17b. Event context strip</a><br>
&#8226; <a href="#event-figure">17c. Event figure composer</a><br>
&#8226; <a href="#sunpy-explorer">18. SunPy Multi-Mission Explorer</a></p>
<p><b>Appendix</b><br>
&#8226; <a href="#shortcuts">A. Keyboard shortcuts</a><br>
&#8226; <a href="#file-types">B. File types</a><br>
&#8226; <a href="#tips">C. Tips and troubleshooting</a></p>
</div>
"""


_BODY = f"""
<a name="quick-start"></a>
<h2>1. Quick Start</h2>
<p class="lead">The fastest path from a raw file to an analysis figure.</p>
<ol>
<li><b>Open a file.</b> Choose <code>File &#8594; Open</code> (or press {_kbd('Ctrl+O')}, or click the
Open icon on the toolbar) and select an e-CALLISTO FITS file. The dynamic spectrum appears at once.</li>
<li><b>Remove the background.</b> In the left sidebar's <b>Background Subtraction</b> section, pick a
method (Mean, Median, or Median (dB)) and click <b>Subtract Background</b>. It is always computed from the raw
data, so clicking again with another method replaces the result rather than stacking on it.</li>
<li><b>Adjust the contrast.</b> Drag the <b>Lower Threshold</b> and <b>Upper Threshold</b> sliders. They only
set the color-scale limits and update live, so you can watch the burst emerge; the data are never modified.</li>
<li><b>Pick units and colors.</b> In <b>Units</b> choose Digits or dB, and Seconds or UT. In
<b>Graph Properties</b> pick a colormap.</li>
<li><b>Focus on the burst.</b> Click <b>Isolate Burst</b> on the toolbar and draw a loop around the emission.
Only the enclosed region is kept for analysis.</li>
<li><b>Extract the ridge.</b> Open <code>Analysis &#8594; Maximum Intensities</code> to trace the peak
frequency over time, then lasso-select and remove any stray outliers.</li>
<li><b>Fit and measure.</b> Run the Burst Analyzer for a power-law fit, drift rate, and shock speed/height,
or use <code>Analysis &#8594; Type II Band-splitting</code> for a magnetic-field estimate.</li>
<li><b>Export.</b> Save the figure with <code>File &#8594; Export As &#8594; Export Figure</code>
(or {_kbd('Ctrl+E')}), and save your whole session with <code>File &#8594; Save Project</code>
({_kbd('Ctrl+S')}).</li>
</ol>
<p class="note">Tip: many buttons stay greyed out until a file is loaded. Open a file first and the
analysis controls become active.</p>

<a name="interface"></a>
<h2>2. The Main Window</h2>
<p>The window has four regions:</p>
<ul>
<li><b>Menu bar</b> (top): File, Edit, Download, Solar Events, View, Analysis, Processing, About, and Help.</li>
<li><b>Toolbar</b> (below the menu): icon buttons for the most common actions, plus a
<b>Cite this Software</b> button on the right.</li>
<li><b>Left sidebar</b>: grouped controls for the timeline, background subtraction, thresholds, units, graph appearance, the analysis summary,
and ruler readouts. A vertical arrow button on its edge hides or shows the sidebar to give the plot more room.</li>
<li><b>Viewer</b> (center): the dynamic spectrum. A status bar at the bottom shows messages on the left and,
on the right, the live cursor readout (time, frequency, intensity) and the update-check status.</li>
</ul>

<a name="menu-file"></a>
<h2>3. File menu</h2>
<table>
<tr><th>Item</th><th>What it does</th></tr>
<tr><td><b>Open</b> ({_kbd('Ctrl+O')})</td><td>Load one FITS file, or automatically combine a compatible multi-file time, frequency, or time + frequency selection.</td></tr>
<tr><td><b>Combine FITS Files...</b></td><td>Select, validate, preview, and import time-only, frequency-only, or complete timestamp × focus-code grid combinations. When a recording stops before the next file begins, the missing time stays blank, so later times are right.</td></tr>
<tr><td><b>Import from Image...</b></td><td>Rebuild a spectrum from a picture of it (PNG, JPG, GIF, TIFF or BMP) and open it like any other file (see <a href="#image-import">section 16b</a>). A picture dropped on the window opens there too.</td></tr>
<tr><td><b>Open Project</b> ({_kbd('Ctrl+Shift+O')})</td><td>Reopen a saved <code>.efaproj</code> project. Every window the project needs (Solar Image Analysis, GCS fitting) opens and is restored. An old <code>.ecsolar</code> session can be opened here too: it is imported as a new, unsaved project.</td></tr>
<tr><td><b>Save Project</b> ({_kbd('Ctrl+S')})</td><td>Save everything in one file: the radio spectrum with its view, thresholds, units, colormap, styling and analysis, the Solar Image Analysis frames and measurements, and the GCS fits. A project may hold any of these on its own. {_kbd('Ctrl+S')} in the Solar Image Analysis or GCS window saves the same project.</td></tr>
<tr><td><b>Save Project As</b> ({_kbd('Ctrl+Shift+S')})</td><td>Save the project to a new file. When it holds solar or GCS images you choose <b>Link data (small)</b>, which refers to the image files on this computer, or <b>Embed data (portable)</b>, which stores them in the project (the dialog shows the size) so it opens anywhere, even offline. The choice is remembered for {_kbd('Ctrl+S')}.</td></tr>
<tr><td><b>Recover Last Session</b></td><td>Restore the most recent autosave snapshot after a crash.</td></tr>
<tr><td><b>Generate Project Report</b></td><td>Build a consolidated PDF with the spectra, fits, the shock and CME heights when the project has both, and available solar-context plots. Every graph in the report is drawn in the OriginPro style, in light mode. A project without a radio spectrum has a report too: the radio sections are then left out. When the Solar Image Analysis window holds frames, a <b>Solar Image Analysis</b> section shows the current frame as on screen, the instrument, product, frames and processing, the overlay layers and the CME measurements with their kinematics; when the GCS window holds work, a <b>GCS CME Fitting</b> section shows the viewpoints and a table of the recorded fits (the GCS window's own report draws every fit on its images). The report opens with an <b>Event Story</b>: a headline and a one-line chain (flare → radio burst → CME → shock at Earth → storm), the event chain graphic (Sun, corona, heliosphere and Earth lanes on a compressed time axis), key numbers, four short chapters, a timeline of every milestone, the event overview and geomagnetic response figures, and the sources and caveats. The pieces are matched by timing and by DONKI's links, and the story says when they do not fit (a storm that peaked before this event's shock arrived was driven by earlier eruptions). Without radio data the story starts from the Solar Image Analysis frames or the GCS event. Catalogs and the geomagnetic response that are not loaded yet are fetched first, even when <b>Fetch Event Context Automatically</b> is off, and are then kept: the sidebar card and the event strip show them, and the project saves them.</td></tr>
<tr><td><b>Export &#8594; Export Figure</b> ({_kbd('Ctrl+E')})</td><td>Save the current plot, with its zoom and overlays, as PNG, PDF, EPS, SVG, TIFF, or JPG. The file is an OriginPro-style graph in light mode (Arial, closed black frame, inward ticks on all four sides, framed color scale) with your Graph Properties titles and font sizes; the plot on screen keeps its own look.</td></tr>
<tr><td><b>Export &#8594; Export to FIT</b> ({_kbd('Ctrl+F')})</td><td>Write processed data (raw, background-subtracted, or combined) as a new FITS file. <b>Auto</b> keeps decimals and blank samples as 32-bit floating point, and uses whole numbers only for data without decimals. Choose 8, 16 or 32 if another program needs whole numbers; values are then rounded.</td></tr>
<tr><td><b>Export &#8594; Export Provenance Report</b></td><td>Write Markdown and JSON summaries of the source, processing, RFI, annotations, and operation log.</td></tr>
<tr><td><b>Export &#8594; Export Analysis Log</b></td><td>Write CSV and text summaries of fit parameters and derived shock metrics.</td></tr>
<tr><td><b>Export &#8594; Event Figure…</b></td><td>Compose one publication figure of the whole event: image thumbnails, the spectrum, SWAVES, GOES X-rays and protons, the event catalogs and the geomagnetic response (see <a href="#event-figure">section 17c</a>).</td></tr>
</table>

<a name="menu-edit"></a>
<h2>4. Edit menu</h2>
<ul>
<li><b>Undo</b> ({_kbd('Ctrl+Z')}) and <b>Redo</b> ({_kbd('Ctrl+Shift+Z')}): step through processing changes.</li>
<li><b>Reset to Raw</b>: revert all applied processing and return to the original loaded data.</li>
<li><b>Reset All</b>: return the app to how it starts: the loaded data, processing, graph settings, sidebar
readouts and undo history are cleared, and the analysis, Geomagnetic Response, Event Figure, Solar Image Analysis
and GCS windows are closed. With unsaved changes you are asked to <b>Save</b>, <b>Discard</b> or
<b>Cancel</b>, as when opening or closing; with everything saved but work in the Solar Image Analysis or GCS
window, you are asked to confirm. Your preferences (including the View menu's event-strip choices) and the
download cache are kept.</li>
</ul>

<a name="menu-download"></a>
<h2>5. Download menu</h2>
<p><b>Launch FITS Downloader</b> opens the e-CALLISTO downloader window (also reachable from
<code>Solar Events &#8594; Radio Bursts</code>). See <a href="#fits-downloader">section 16</a>.</p>

<a name="menu-solar-events"></a>
<h2>6. Solar Events menu</h2>
<p>Opens external solar and geophysical data tools, grouped in submenus:</p>
<ul>
<li><b>CMEs &#8594; SOHO/LASCO CME Catalog</b>: daily CME lists, parameter table, and LASCO movies.</li>
<li><b>Flares &#8594; GOES X-Ray Flux</b>: the standalone X-ray viewer.</li>
<li><b>Energetic Particles &#8594; GOES SEP Proton Flux</b>: NOAA SGPS proton flux across a date range.</li>
<li><b>Geomagnetic</b>: Kyoto Dst Index and GFZ Kp Index viewers, and <b>Geomagnetic Response…</b>, the
Dst, Kp, IMF, solar-wind and SYM-H/AE response to the selected event (see <a href="#geomagnetic-response">section 17a</a>).</li>
<li><b>Archives &#8594; SunPy Multi-Mission Explorer</b>: search and plot external imagery and time series
(see <a href="#sunpy-explorer">section 18</a>).</li>
<li><b>Radio Bursts</b>: the e-CALLISTO, Learmonth, and STEREO/SWAVES loaders.</li>
<li><b>Sync Current Time Window</b>: push the analyzer time window to supported context viewers.</li>
<li><b>GOES Overlay</b>: draw the GOES long channel (XRS-B) and/or short channel (XRS-A) directly on the
spectrum, with a flare-class guide (A/B/C/M/X). The overlay does not alter the data.</li>
<li><b>SWAVES Panel</b>: show or hide the loaded STEREO/SWAVES spectrum without discarding it
(see <a href="#swaves">section 16a</a>).</li>
<li><b>Fetch Event Context Automatically</b> (on by default, remembered): loading data or selecting an event
fetches the geomagnetic response and, while the strip is shown, the event catalogs. Turn it off to download
nothing on your own behalf; the card then says to press <b>Refresh</b>, and <b>Refresh</b>,
<b>Refresh Event Context</b> and Generate Project Report still fetch when you ask.</li>
</ul>

<a name="menu-view"></a>
<h2>7. View menu</h2>
<ul>
<li><b>View FITS Header</b>: inspect the header of the loaded file.</li>
<li><b>Set Display Range</b>: type exact start/stop times and frequency bounds for aligned comparisons.</li>
<li><b>Save / Apply / Delete Display Range Preset</b>: reuse the same visible window on later files.</li>
<li><b>Export / Import View Config</b>: share the display range, units, thresholds, colormap, and styling as an
<code>.efaview.json</code> file.</li>
<li><b>Multi-Station Comparison</b>: stack several station spectra in synchronized panels aligned by UT clock or
seconds from file start, with shared, per-station, or manual color scaling, then export the view.</li>
<li><b>Event Context Strip</b>: GOES flares, CDAW CMEs, NASA DONKI events and e-CALLISTO bursts as lanes above
the spectrum; <b>Event Context Sources</b> chooses the lanes (see <a href="#event-context-strip">section 17b</a>).</li>
<li><b>Theme</b>: System, Light, or Dark.</li>
<li><b>Language</b>: English, Espa&#241;ol (beta), or Deutsch (beta). Every open window changes at
once and keeps its data and unsaved work; the choice is also used at the next start of the app. Plots,
exported files, reports, and this guide stay in English. No fluent speaker has checked the Spanish and German
wording yet; <b>Report Wrong Wording&#8230;</b> in the same menu opens a report.</li>
<li><b>Mode</b>: Classic (Matplotlib rendering) or Modern (hardware-accelerated rendering).</li>
</ul>

<a name="menu-analysis"></a>
<h2>8. Analysis menu</h2>
<ul>
<li><b>Solar Image Analysis</b>: open the multi-mission imaging workspace
(see <a href="#solar-image-analysis">section 14</a>).</li>
<li><b>GCS CME Fitting...</b>: reconstruct a CME in 3-D from three coronagraph viewpoints, starting from the
visible time range of the spectrum (see <a href="#gcs-fitting">section 15</a>).</li>
<li><b>Shock and CME Heights</b>: the radio shock of an Analyzer session and the CME recorded in Solar Image
Analysis or GCS CME Fitting on one height graph. The band around the shock covers all five density models. The
CME's height-time fit, of the degree chosen in its own window, is extended back to the burst with its 95% range,
and the window says whether the shock was above, level with or below the CME front. It says so only when every
density model agrees, and tells you when the CME's track is too short or too uncertain. <b>Radio session</b> and
<b>CME heights</b> choose what is compared, <b>Zoom to the burst</b> shows the minutes around it, and
<b>Save Graph</b> and <b>Save Data</b> save what is shown. The result suggests a shock at the CME's nose or flank
but does not prove it, because metric Type II bursts usually start below a coronagraph's view.</li>
<li><b>Maximum Intensities &#8594; Open Maximum Intensities</b>: trace the peak frequency for each time channel
after noise reduction or burst isolation. Inside that window you can lasso-select outliers and remove them.
When the selected session already has maximum intensities (from another lane), you are asked whether to start
a new named session or replace them. Press the <b>Reset Selection</b> toolbar button before lassoing the next lane.
In the Analyzer, the <b>Best Fit</b> graph is drawn in the OriginPro style (black squares, red fitted curve, boxed
legend). The session name is in the Analyzer's titles, its suggested file names and a <code>session_name</code>
column of its data export, which <b>Save Data</b> writes as Excel, CSV, TXT or JSON (<b>Add to Existing
File</b> adds a row to a file saved earlier). <b>Save Graph</b> in the Analyzer and <b>File &#8594; Export As</b> in the Maximum Intensities window save
the plot on show as an OriginPro-style graph, while the windows keep their own look.</li>
<li><b>Type II Band-splitting &#8594; Open Type II Band-splitting</b>: pick points along the upper and lower
bands to get the compression ratio X, Alfven Mach number, Alfven speed and magnetic field.
Zoom in with the wheel or <b>Zoom Box</b> (drag a rectangle), move with <b>Pan</b>, and go back with
<b>Reset</b>; the zoom stays put while you add points. Press <b>Points</b> and click along a band; drag a point
to move it, right-click it to delete it, and use <b>Undo</b> (Ctrl+Z) to take back a change. <b>Stop Picking</b>,
a second press of <b>Points</b>, or Esc ends picking. <b>Fitting</b> is <b>Automatic</b> (the fits and results
follow the points) or <b>Manual</b> (they wait until you press <b>Fit</b> and <b>Calculate</b>). <b>Snap to peak</b>
moves each click to the intensity maximum near it. The window always shows the whole spectrum, even after a lasso.
Several band-splitting <b>events</b> can be analysed on one spectrum: the <b>Event</b> box adds, renames and
deletes them, and each keeps its own points, fits and results; the other events are drawn faded in their colours.
The graph names the lanes by event and band, for example "A1-Upper Band".
In the <b>Sessions</b> box choose the named session of the <b>upper</b> and <b>lower band</b>; it is chosen for
you when exactly one session follows the picked points. X and the Mach number need no session; the Alfven speed
and the magnetic field use the density model, harmonic setting and t&#8320; of its Analyzer fit, and are given for
both its initial and its average shock speed.
<b>Options</b> sets the band whose density gives B (the lower band, ahead of the shock, by default), the time axis
(UT or seconds), this window's own colormap, and the shock speed behind the B-versus-R graph.
<b>Compare Models</b> lists the shock speed, V<sub>A</sub> and B with all five density models; X and
M<sub>A</sub> do not depend on the model. <b>Repeat Picks</b> measures how much the results depend on where you
click: pick both lanes again at least three times, pressing <b>Save Attempt</b> after each, and read the spread
beside the fit error. Earlier points are hidden meanwhile, and the event keeps its own points and results. The &#177; errors come from
the picked points and the shock speed, not from the density model. Results of earlier versions are shown as
saved until you press <b>Calculate</b>. <b>Settings &#8594; Labels</b> sets your own title and axis labels, and
<b>Settings &#8594; Annotations</b> chooses what is drawn over the spectrum: lane names, points and fit lines, a
results box (X, M<sub>A</sub>, V<sub>A</sub>, B) and the averaging intervals; switch them all off for a clean
spectrum. <b>Save Plot</b> asks whether to save the active event or all events on one graph, and writes an
OriginPro-style graph with the zoom, labels, colours and annotations on screen. <b>Export</b> writes
Excel, CSV (the points and B-versus-R tables go to files beside it), tab-separated text or JSON, with one
summary row per event (X, M<sub>A</sub>, V<sub>A</sub>, B and their errors, the sessions used and both fits), with the picked
points and B-versus-R profiles, and the model comparison and repeated picks when there are any; it can export
the active event only.
Validate results against known events.</li>
<li><b>Plot Light Curves</b>: overlay intensity-versus-time curves. Enter a frequency, or switch on
<b>Click on a frequency</b> and click the spectrum. Use <b>Settings</b> for color, width, opacity, scale, line
style, and labels; <b>Clear light curve(s)</b> removes them without resetting the data.</li>
<li><b>Ruler Measurement</b>: click two points on the spectrum to read duration, frequency change, and drift
slope; <b>Clear Ruler Measurement</b> removes it.</li>
</ul>

<a name="menu-processing"></a>
<h2>9. Processing menu</h2>
<ul>
<li><b>Hardware Acceleration &#8594; Enable</b>: toggle the accelerated renderer.</li>
<li><b>RFI Cleaning</b>: <b>Open RFI Panel</b>, <b>Apply RFI</b>, and <b>Reset RFI</b>. The panel runs a
deterministic pipeline (median smoothing, hot-channel masking, masked-channel repair, and per-channel upper
percentile clipping). Sensible defaults are kernel 3 by 3, Channel Z threshold 6.0, and percentile clip 99.5.
Use <b>Preview</b> to inspect, then <b>Apply</b>. If channel streaks remain, lower the Channel Z threshold
gradually; if detail looks over-smoothed, reduce the kernels.</li>
<li><b>Annotations</b>: add Polygon, Line, or Text; edit or move a text label; toggle visibility; delete the last;
or clear all. Annotations are saved with the project.</li>
<li><b>Presets</b>: apply the Raw FITS Percentile (5 to 98%) preset for a quick starting range, save the current
settings as a preset, apply or delete a preset, and set or clear a default preset applied to future loads.</li>
<li><b>Maximum Intensity &#8594; Auto-Clean Isolated Burst Outliers</b>: automatically drop outliers while still
allowing manual cleanup.</li>
<li><b>Analysis Session &#8594; Open Restored Analysis</b>: reopen a saved analysis session.</li>
<li><b>Batch Processing &#8594; Open Batch Processor</b>: export many files from a folder with consistent
background subtraction (per-channel mean, median, or median_dB) and, optionally, a locked display range or saved
view config.</li>
</ul>

<a name="menu-about"></a>
<h2>10. About menu</h2>
<ul>
<li><b>Check for Updates</b>: query GitHub for a newer release. <b>Update and Restart</b> installs it and opens the
app again; <b>Download</b> only saves the installer. The same window opens by itself after the app has started when
there is a newer release.</li>
<li><b>Report a Bug</b>: capture session and environment details, build a diagnostics ZIP, and open a prefilled
GitHub issue draft.</li>
<li><b>About</b>: version and author information.</li>
</ul>
<p class="note">The <b>Help &#8594; User Guide</b> menu (shortcut {_kbd('F1')}) opens this document, and
<b>Help &#8594; Solar Observer (Live Spectra)</b> opens solarobserver.org, which shows live e-CALLISTO spectra.</p>

<a name="toolbar"></a>
<h2>11. Toolbar</h2>
<p>Icon buttons, left to right, cover the common actions: Open ({_kbd('Ctrl+O')}), Download, Export
({_kbd('Ctrl+E')}), Export as FITS ({_kbd('Ctrl+F')}), Save Project, Undo, Redo, Estimate Drift Rate,
Isolate Burst, Plot Maximum Intensities, Rectangular Zooming, Lock/Unlock navigation, Reset Selection,
Reset to Raw, and Reset All. On the right is the <b>Cite this Software</b> button. Actions that need processed
data or a loaded file stay disabled until they are usable.</p>

<a name="sidebar"></a>
<h2>12. Left sidebar panels</h2>
<ul>
<li><b>Background Subtraction</b>: choose <b>Mean</b> or <b>Median</b> to subtract each channel's mean or
median (the result stays in Digits), or <b>Median (dB)</b> to subtract each channel's median and convert to dB above
that background, as the Plotutil recipe and the batch processor do. Click <b>Subtract Background</b> to apply.
The subtraction always starts from the raw data, so re-applying replaces the previous result, and RFI cleaning or
an isolated burst made from the old result is cleared. While a Median (dB) result is shown, the Digits/dB switch is
locked to dB because the data are already in dB. <code>Edit &#8594; Reset to Raw</code> removes the subtraction.</li>
<li><b>Noise Clipping Thresholds</b>: the <b>Lower</b> and <b>Upper</b> sliders set the color-scale limits
(Vmin/Vmax) live, for contrast only &#8212; the data are never clipped or changed. With both at zero the color
scale fits the whole data range. Limits chosen on raw data reset when you subtract the background, since they
would saturate the new scale. The <b>Logarithmic Threshold Scale</b> checkbox gives finer control near zero.</li>
<li><b>Units</b>: Intensity as Digits or dB, and Time as Seconds or UT. Switching time units does not lose data.</li>
<li><b>Graph Properties</b> (active after a file loads): colormap (Custom, viridis, plasma, inferno, magma,
cividis, turbo, RdYlBu, jet, cubehelix, bone_r), font family, graph title and a Remove Titles checkbox, font
sizes for tick labels/axis labels/title, and Bold/Italic style toggles.</li>
<li><b>Analysis Sessions</b>: the named analysis sessions on this spectrum, one per Type II lane (A1f, A1h,
B1, B2 ...), each with its own maximum intensities and Analyzer fit. Lasso a lane and press <b>New</b> to start a
session from it, giving it any name you like (A1f, B2, Lane 3 ...); nothing is named for you, and
<b>Max Intensities</b> on a spectrum without sessions asks for the name too. <b>Rename</b>, <b>Copy</b> and
<b>Delete</b> manage the selected one. The selected session is
the one the Maximum Intensities and Analyzer windows show (their <b>Analysis session</b> box switches too);
double-click opens it. A summary of the selected session is shown below the list.</li>
<li><b>Geomagnetic Response</b>: the event the response is for, the Dst minimum (with how many hours after the event
it came), the Kp maximum and its NOAA G level, the lowest Bz, the fastest solar wind and the storm class, with
<b>Refresh</b> and <b>Open window</b>. After a burst-list or downloader selection, <b>Use loaded data</b> goes back
to the loaded file's event (see <a href="#geomagnetic-response">section 17a</a>).</li>
<li><b>Ruler Measurement</b>: the latest ruler readout, with a Clear control.</li>
</ul>

<a name="navigation"></a>
<h2>13. Navigation and picking</h2>
<table>
<tr><th>Interaction</th><th>How</th></tr>
<tr><td>Zoom</td><td>Scroll the mouse wheel over the plot (centered on the cursor).</td></tr>
<tr><td>Pan</td><td>Hold the left mouse button and drag inside the plot.</td></tr>
<tr><td>Rectangle zoom</td><td>Click <b>Lock</b> on the toolbar first, then drag a rectangle.</td></tr>
<tr><td>Cursor readout</td><td>Move the cursor over the plot to read time, frequency, and intensity in the status bar.</td></tr>
<tr><td>Estimate drift rate</td><td>Click points along the burst; right-click or double-click to finish.</td></tr>
<tr><td>Isolate burst</td><td>Press, drag a loop around the burst, and release.</td></tr>
<tr><td>Ruler</td><td>Click two points to measure duration, frequency change, and slope.</td></tr>
<tr><td>Light-curve click</td><td>With click mode on, click a frequency to plot its light curve.</td></tr>
<tr><td>Annotations</td><td>Line: click start then end. Text: click the placement point. Polygon: click points, right-click to close.</td></tr>
</table>

<a name="solar-image-analysis"></a>
<h2>14. Solar Image Analysis</h2>
<p>Open from <code>Analysis &#8594; Solar Image Analysis</code>. A multi-mission imaging workspace for SDO/AIA,
SOHO/EIT, STEREO/EUVI, GOES/SUVI, SOHO/LASCO, STEREO/COR and HI, and SDO/HMI data.</p>
<p><b>SOHO/EIT products.</b> The archive lists two files per EIT observation - the calibrated Level 1 FITS and
the raw level-zero file - and ignores a processing-level filter, so the window chooses one per observation:
Level 1 where it exists, the raw file otherwise. Level 1 processing runs about a year behind the raw archive,
so recent searches return raw frames and older ones calibrated frames; either way you get one frame per
observation. Because the two products differ in calibration and data type, a window that straddles the
boundary loads as two configuration groups. <b>Live Preview</b> opens Helioviewer quicklook imagery for both
SOHO instruments, which is the only way to see the most recent EIT frames.</p>
<p><b>Download products.</b> The <b>Product</b> box under Download options chooses what <b>Fetch Records</b>
lists and <b>Load Selected</b> downloads; it remembers your last choice. <i>FITS · full resolution</i> is the
archive's own calibrated files (largest and slowest). <i>FITS · reduced size</i> is for SDO only: the AIA
<i>Synoptic 1024²</i> frame size reads JSOC's level-1.5 synoptic archive with no e-mail (2-minute cadence, about
a week behind real time, with a near-real-time set covering the latest days; 1700 Å is not in it), and the
Binned ½, Binned ¼ and Cutout sizes are made by JSOC and need the JSOC notify e-mail. <i>JP2 · quicklook</i>
downloads Helioviewer JPEG2000 images for AIA, HMI (magnetogram, continuum), EIT, LASCO and STEREO EUVI/COR1/COR2 —
a few hundred kilobytes each and listed in seconds, so it is the fast way to inspect an event; its Frame size
decodes AIA/HMI's 4096² images at up to 2048 or 1024 px to save memory, with coordinates kept exact. JP2 pixels
are 8-bit display values, not calibrated data: viewing, differences, movies, geometry measurements and
derotation work, while processing levels, light curves, Region Stats and active-region detection are disabled,
and a <i>JP2 quicklook · not calibrated</i> badge and the figure titles say so. Products an observable does not
have (SUVI and HI have no JP2; only SDO has reduced FITS) are greyed out with the reason in their tooltip.</p>
<p><b>Download progress.</b> The bar under the image follows the real transfer on every source: bytes done of
the expected total, speed and time remaining, with <b>Show file details</b> listing each file. While nothing can
be measured — an archive search, or JSOC building binned or cutout frames, which can take minutes — the bar is a
busy indicator and the line under it says what is being waited for. After the transfer it counts the frames as
they are read, and reaches 100% only once they are on screen. <b>Stop</b> cancels a search, the wait for JSOC
or the transfer; files already downloaded stay in the cache.</p>
<ul>
<li><b>Controls column</b> (left): numbered panels for <b>1 Data Source</b>, <b>2 Archive Results</b>, and
<b>3 Analysis</b>, plus Movie Export, Display and Crop, Coronagraph Tools, Heliospheric Imager (J-map),
Magnetic Vector Field (HMI), and Active Regions.</li>
<li><b>Canvas</b> (center): the image with a header readout (solar radius, position angle, pixel), a Measure
toolbar (Ruler, Profile, Region Stats, Track CME, Circle Fit, Clear), and a playback bar below it.</li>
<li><b>CME tracking panel</b> (right of the canvas): the per-frame table, a live height–time graph and a
<b>Fit</b> dropdown for a linear, quadratic or cubic fit. Linear gives one speed (with the acceleration from a
companion quadratic fit); the curved fits report the speed at both ends of the track, and cubic adds the jerk.
Every value comes with a 1σ error from the fit covariance — a degree-n fit needs n+1 points, and n+2 before an
error bar can be estimated. <b>Export</b> saves the table as CSV, or the graph with its fit as PNG, PDF, EPS, SVG,
TIFF or JPG in light mode and the OriginPro style.</li>
<li><b>Playback bar</b>: Rewind, Previous, Play, Pause, Next, a frame scrubber, a frame counter, and a speed (FPS) box.</li>
<li><b>Common actions</b>: fetch or find archive records, load local FITS, plot frames, running/base difference,
crop by ROI, detect bright active regions, fetch NOAA/HEK labels, build RGB composites, and export plots,
cropped FITS, CSV, GIF, or MP4.</li>
<li><b>AIA 193 Sun in the occulter</b> (Coronagraph Tools, SOHO/LASCO C2 and C3 frames): one tick fills each
frame's occulted centre with the SDO/AIA 193 Å image nearest its time, so an eruption on the disk and the CME in the
corona are seen together. The whole AIA image is kept, off-limb corona included, at true scale (it is small in C3)
and never covers LASCO's own field. The AIA frames come from Helioviewer's JP2 archive, so a day's series builds in
seconds. The layers are blended each time a frame is drawn, so the colormap, contrast sliders, scale, NRGF filter
and running or base difference keep working on the composite (in a difference view the AIA image is differenced too),
and it plays, measures and exports like the plain frames. <b>AIA colormap</b>, just below the tick box, recolours
the AIA image at once (AIA passband maps, grey, hot, inferno and others) while the LASCO colormap stays under Display
&amp; Crop. The layer is also listed in <b>Overlay Layers</b>, where its colormap, opacity and midtones change
instantly. Untick to return to the plain LASCO frames.</li>
<li><b>Movies</b> (Movie Export card, or <b>Export MP4</b> above the image) play north up, as on screen, with
the playback speed and the current colormap, scale, clip and crop. With <b>Frame labels</b> ticked (the default)
each frame carries its instrument and UTC observation date and time on a thin stripe along the bottom, plus
which difference it shows in a running- or base-difference movie; untick it for a clean movie.</li>
<li><b>Project</b>: the frames, view, crop and measurements are part of the main window's project
(<code>Project &#8594; Save Project</code>, <code>Ctrl+S</code> / <code>Ctrl+Shift+S</code>). A linked project whose
frames have been moved or cleared from the cache fetches them again from the archive; measurements are matched
to the reloaded frames by observation time. An overlay composite that was built when the project was saved (the
AIA Sun in the occulter, for one) is built again once the frames are in, as if <b>Build Composite</b> were
clicked; its layer frames usually come from the download cache. A composite built after a crop is cut to the same
crop. Press {_kbd('Esc')} to cancel an in-progress measurement pick.</li>
<li><b>GCS CME Fitting</b>: <code>Analysis &#8594; GCS CME Fitting...</code> opens the three-viewpoint fitting window
at the time of the displayed frame (see <a href="#gcs-fitting">section 15</a>).</li>
<li><b>Potential Field (PFSS)</b>: extrapolate the coronal magnetic field from a synoptic magnetogram and draw
the field lines over the disk (see <a href="#pfss">Potential field extrapolation</a> below).</li>
</ul>
<p class="note">Cropping is done locally after files load; metadata overlays need network access, but region
detection works on local files.</p>

<a name="pfss"></a>
<h3>14.1 Potential field extrapolation (PFSS)</h3>
<p class="lead">An EUV image shows where the plasma is, not where the field is. The <b>Potential Field (PFSS)</b>
card extrapolates the coronal magnetic field from a photospheric magnetogram and draws the result over the disk,
so modelled loop topology and coronal holes can be compared against what the image actually shows.</p>
<p>The model solves for the current-free field between the photosphere and a spherical <i>source surface</i> a
few solar radii out, where the field is forced radial to stand in for the solar wind dragging it open. Field
lines that reach that surface are <b>open</b> (they feed the solar wind); the rest are <b>closed</b> loops.</p>
<p class="note"><b>Read this before trusting an overlay.</b> AIA images carry no magnetic field information, so
the boundary condition comes from a <i>synoptic</i> magnetogram — a full-Sun chart assembled from the central
meridian over an entire solar rotation. It therefore describes the <i>global</i> field around your observation,
never the instantaneous field, and the far side is always at least two weeks out of date. The card shows how far
the map's date sits from the displayed frame; that offset is the number to judge the result by.</p>
<ul>
<li><b>Magnetogram</b>: <i>GONG synoptic</i> is ground-based, updated daily and needs no registration — the usual
choice. <i>HMI synoptic</i> is SDO's own, so it matches AIA instrumentally; searching JSOC is free, but downloading
stages an export there and needs the registered e-mail set in Data Source, and the series is published about one
Carrington rotation behind, so the most recent few weeks are not covered. <i>GONG ADAPT</i> runs a flux-transport model
that estimates the unobserved far side instead of leaving it stale, usually improving open-field predictions; one
file holds 12 realizations, chosen with the <b>Realization</b> box. <i>Local FITS file</i> takes a synoptic map you
already have. Downloads are cached, so re-solving does not fetch again.</li>
<li><b>Source surface</b> (default 2.5 R☉) is the height at which the field is forced radial. Lowering it opens
more field. <b>Radial cells</b> is the radial grid resolution; 35 is the usual choice.</li>
<li><b>Seeds</b> decides where field lines start. <i>Uniform grid</i> samples the visible hemisphere evenly.
<i>Open-field regions</i> traces a coarse survey first and then re-seeds only where the field is open — the clean
way to show coronal-hole connectivity without closed loops dominating the picture. <i>Current crop</i>
concentrates lines inside the crop rectangle. <i>Clicked points</i> traces one line per click, and needs the
PyQtGraph renderer, which is the only one that reports clicks.</li>
<li><b>Density</b> sets how many lines are traced, and is therefore both the speed control and the legibility
control: tracing costs roughly 1.6 ms per line, so a solve takes a few seconds at most, but past about 150 lines
the field lines start painting over the image you are trying to compare them against. The default of 12 traces
roughly 150 lines; raise it to study one region, and prefer <i>Open-field regions</i> seeding over a high density
if what you want is coronal-hole connectivity.</li>
<li><b>Show</b> toggles each layer without recomputing. Open field lines are coloured by the sign of the radial
field at their footpoint (red outward, blue inward), closed loops are grey, and <b>Open-field boundaries</b>
outlines the model's coronal holes to compare against the dark areas in 193/211 Å.</li>
<li><b>Near side only</b> is on by default and worth understanding. A field line rooted on the far side is not
hidden once it rises above the limb — nothing blocks the line of sight to it — so without this it would be drawn
as an arc outside the disk with no visible footpoint. Clear it for the geometrically complete picture.</li>
<li><b>Diagnostics…</b> opens a four-panel window: the input magnetogram with its provenance, the radial field at
the source surface with its neutral line (where the heliospheric current sheet leaves the model, the most directly
checkable prediction it makes), the open/closed footpoint map in Carrington projection, and the solution
statistics including open flux and open-area fraction. The figure can be saved as PNG, PDF or SVG.</li>
</ul>
<p>Stepping through a sequence re-projects the same solution onto each frame rather than re-solving, which is
correct: the magnetogram is valid across the rotation while the observer's view changes frame to frame. Saving a
project stores the PFSS settings, not the solution — reopening restores the controls and one click reproduces
the overlay.</p>
<p class="note">PFSS needs the optional <code>sunkit-magex</code> package. Without it the card stays visible but
disabled and shows the install command. Unmeasured pixels in a magnetogram — GONG leaves gaps over the poles —
are filled with zero so the solve can run, and the count is reported in the card and the diagnostics window.</p>

<a name="gcs-fitting"></a>
<h2>15. GCS CME Fitting</h2>
<p class="lead">Reconstruct a CME in three dimensions by fitting one Graduated Cylindrical Shell (GCS) to three
coronagraph views at once, and optionally a spheroid or ellipsoid to the shock it drives.</p>
<p>Open from <code>Analysis &#8594; GCS CME Fitting...</code> in the main window or in Solar Image Analysis. The
window downloads its own images, so nothing needs to be loaded first. From the analyzer, the visible time range of
the spectrum becomes the event range; from Solar Image Analysis, the event is centered on the displayed frame, one
hour either side. Choosing the menu item again reuses the open window and passes it the new time.</p>
<p>A single view cannot separate a CME's direction from its size: a wide CME aimed at the observer and a narrow one
crossing the sky look alike. Two well-separated views break that ambiguity and a third over-constrains it, which is
why one set of model controls drives all three panels.</p>

<h3>Load the viewpoints</h3>
<ul>
<li><b>Channels</b>: panels A, B and C default to STEREO-B COR2, SOHO LASCO C2 and STEREO-A COR2, left to right.
Any panel can be switched to STEREO-A or STEREO-B COR1/COR2 or LASCO C2/C3; channels with no data for the event
date are greyed out. The STEREO-B archive ends on 2014-09-27, so for later events panel A reports that it has no
data. Only SOHO and STEREO-A remain as vantage points then: another channel in panel A (LASCO C3 or COR1-A) adds an
image but not a new viewing direction.</li>
<li><b>Event range</b>: set the UTC start and end in the <b>Event &amp; channels</b> card, up to three days.
Changing it sets every channel's range, and each channel's range can then be adjusted on its own. A 15-minute
e-CALLISTO file spans only one or two coronagraph images (about one every 15 minutes for COR2 and every 12 for
LASCO C2), so widen the range to follow the CME. The frame cap (60 per channel by default) thins a longer sequence
evenly across the event rather than cutting it short.</li>
<li><b>Load</b>: click <b>Load all</b> ({_kbd('Ctrl+L')}) or a channel's own <b>Load</b> button. The images are
Helioviewer JPEG2000 files, so this needs network access; downloaded frames are cached and reused.
<code>Event &#8594; Cancel downloads</code> stops a slow load. Changing a channel's source or range discards its
loaded images.</li>
</ul>

<h3>Read the images</h3>
<ul>
<li><b>Shared time</b>: the time slider runs over the image times of all channels, and each panel shows its own
image nearest the selected time. The banner across each image gives the instrument, the actual observation time,
its offset from the shared time and the difference reference. <b>Max time offset</b> (5 minutes by default)
decides which panels take part in the fit; the models are still drawn on the others for comparison. Use a smaller
offset for a fast-evolving CME.</li>
<li><b>View</b>: <b>Raw</b>, <b>Running diff</b> (selected whenever frames load) or <b>Base diff</b> on the
toolbar. The first image of each channel is differenced against the archive frame just before the range, and is
shown raw only when no earlier frame exists.</li>
<li><b>Layout</b>: <b>Equal</b> shows three equal images with the controls beneath; <b>A</b>, <b>B</b> or
<b>C</b> enlarges that panel, stacks the other two beside it and moves the controls to the right. The toolbar also
toggles the solar limb, arcsecond axes and the image banners.</li>
<li><b>Display</b> card: wireframe color, width, opacity and mesh density, and each image's colormap and contrast
(choose the image with A, B or C).</li>
</ul>

<h3>Fit the flux rope</h3>
<ol>
<li><b>Align the shell by eye.</b> With <b>Edit: GCS flux rope</b> selected, set the six sliders, which also accept
typed values: <b>Lon</b> and <b>Lat</b> (Stonyhurst direction of travel), <b>Tilt</b> (rotation of the shell about
that direction), <b>Height</b> (the leading edge's distance from Sun center in R&#9737;, not the altitude above the
surface), <b>&#945;</b> (half angle between the legs) and <b>&#954;</b> (aspect ratio). Set the direction, tilt,
&#945; and &#954; before fine-tuning the height. You can also drag the apex handle in any panel: moving it around
the Sun turns the direction, and moving it outward or inward changes the height. The readout under the sliders
gives the derived leg height, apex radius, center distance, and face-on and edge-on widths.</li>
<li><b>Click the front.</b> Left-click points along the same ejecta front in two or more views. Right-click removes
that panel's last point, <b>Undo point</b> ({_kbd('Ctrl+Z')}) removes the last point clicked in any panel, and
<b>Clear points</b> removes them all. Points belong to the image they were clicked on and return when it is shown
again. Untick <b>Pick front points</b> to stop adding points.</li>
<li><b>Refine.</b> <b>Refine fit</b> ({_kbd('Ctrl+R')}) makes a local least-squares adjustment through the
points, so start close to the CME. It is available as soon as images are loaded and fits as many parameters as the
points support: 2 points fit the height, 4 in two separated views add the direction, then the tilt, &#945; and
&#954; follow one point at a time (7 points for all six). The status bar names what was fitted and how many more
points would free the next parameter. Formal errors are withheld when the local solution is unreliable.</li>
<li><b>Commit.</b> <b>Commit GCS</b> ({_kbd('Ctrl+Return')}) records the fit, and the images it was made from, at
the shared time. Step to later times and repeat to build a height&#8211;time series.</li>
</ol>
<p class="note">The status bar reports the views taking part, their separations and the number of points. With a
single view, or no pair of views between 20&#176; and 160&#176; apart, the direction cannot be constrained and is
held fixed.</p>

<h3>Recorded fits and kinematics</h3>
<ul>
<li>The <b>Kinematics</b> card lists the recorded fits beside a height&#8211;time plot. Choose a Linear, Quadratic
or Cubic fit and click <b>Fit height&#8211;time</b>; a fit of degree n needs n+1 recorded times, and n+2 before
errors can be estimated. Heights are de-projected under the model, so the speeds are model-dependent radial speeds
rather than plane-of-sky ones.</li>
<li>Double-click a row to go back to its time and restore its model. The <b>Fit</b> menu also restores or deletes
the fit recorded at the current time and resets the model.</li>
<li>One combination of images cannot be recorded at two different times, so repeated images never count as
independent height measurements.</li>
<li>Stepping, dragging the time slider and playback draw the recorded shells: each fit on its own images,
interpolated between recorded times (a display, not a fit) and held before the first and after the last. A model
with nothing recorded keeps its slider values, so commit before stepping away.</li>
<li>Moving the event range to a different event sets its recorded fits aside. They return when you come back to
that event, and the JSON export includes them.</li>
</ul>

<h3>Fit the shock</h3>
<p>Choose <b>Edit: Shock</b> to fit the shock the CME drives, its faint outer envelope, with a <b>Spheroid</b> or
an <b>Ellipsoid</b>. It is drawn in every view alongside the GCS shell in its own color (sky blue by default; the
shell is orange). The parameters follow PyThea: <b>Height</b> is the apex distance from Sun center,
<b>&#954;</b> = b/(height &#8722; 1 R&#9737;) sets the lateral size, <b>&#949;</b> stretches the shock radially
when positive and flattens it when negative, and an ellipsoid adds <b>&#945; (b/c)</b> and a <b>Tilt</b> about the
radial axis. Click the shock front, then use <b>Refine fit</b> and <b>Commit Shock</b> as for the flux rope. The
shock keeps its own front points, recorded fits, kinematics and CSV. With fewer than three views, &#949; and the
tilt are weakly constrained and an ellipsoid's shape parameters trade off against each other, so prefer a
spheroid.</p>

<h3>Export</h3>
<p>Images and graphs are drawn again from the data rather than copied from the screen, always on a white page
(light mode) whatever the application theme. Graphs follow the OriginPro style. Figures can be saved as PNG, PDF,
EPS, SVG, TIFF or JPG.</p>
<ul>
<li><code>File &#8594; Save Project</code> ({_kbd('Ctrl+S')}): the fitting is part of the main window's project,
with the channels, display settings, front points and recorded fits; with <b>Embed data</b> the JPEG2000 images go in
too, so the fit reopens offline.</li>
<li><code>File &#8594; Export analysis JSON</code>: the current, recorded and set-aside
parameters of both models, with the clicked points, image times, offsets and observer geometry. It is an analyzer
export, not a PyThea session file.</li>
<li><code>File &#8594; Export recorded fits CSV</code>, or <b>Export &#8594; Table as CSV</b> in the Kinematics
card: the recorded series of the model being edited.</li>
<li><code>File &#8594; Export height&#8211;time graph</code>, or <b>Export &#8594; Graph</b> in the Kinematics card:
the recorded apex heights with their error bars and the fit chosen in the <b>Fit</b> dropdown, under a title naming
the model and the fit, with the speed and acceleration in the legend.</li>
<li><code>File &#8594; Save viewpoint snapshot</code>: the three views as shown, with arcsec axes, the wireframes,
the solar limb and the front points, and a note of where each drawn shell comes from. Hiding the image banners
leaves only each panel's name above it.</li>
<li><code>File &#8594; Export movie (GIF/MP4)</code>: every time step as playback shows it, recorded shells
included, at the playback speed set in the toolbar. MP4 needs the bundled FFmpeg; a GIF is offered otherwise.</li>
<li><code>File &#8594; Export fitting report (PDF)</code>: the viewpoints and their separations, the model at the
current time, every recorded fit drawn on the images it was made from with its parameters and observation details,
each model's linear, quadratic and cubic height&#8211;time fits (a titled graph and every parameter of each, then the
three compared), and the method, its limits and references. Every page carries the application's name in the header
and the author's in the footer.</li>
</ul>
<p class="note">Stepping through time for a movie or a report leaves the window as it was: the time shown, the
working models, their formal errors and the front points all come back.</p>

<h3>Keys and limits</h3>
<p>While an image has focus, {_kbd('Space')} plays or pauses, the arrow keys step, {_kbd('Home')} returns to the
first frame, {_kbd('B')} toggles the image banners, {_kbd('0')} restores the equal layout and {_kbd('1')} to
{_kbd('3')} enlarge panels A to C. {_kbd('Ctrl+G')} jumps to a typed UTC time.
<code>Help &#8594; Fitting workflow and scientific limits</code> ({_kbd('F1')} in this window) summarizes the
procedure.</p>
<p class="note">GCS models the flux rope, not the shock. Formal fit errors leave out the uncertainty from choosing
the front, non-simultaneous images, image preparation and the assumed geometry, and a small residual does not make a
fit unique or accurate. Helioviewer JPEG2000 images are display products: suitable for fitting shapes, not for
calibrated intensity measurements.</p>

"""

# In two parts: Qt's lupdate crashes on a string of more than 64 KB.
_BODY += f"""<a name="fits-downloader"></a>
<h2>16. FITS Downloader</h2>
<p>Open from <code>Download &#8594; Launch FITS Downloader</code> or
<code>Solar Events &#8594; Radio Bursts</code>. Station lists are read from the archive whenever a date changes, so
they offer only the stations with data on the chosen UTC days.</p>
<p><b>Server</b>: the selector above the tabs chooses where every tab finds and downloads FITS files,
<b>e-CALLISTO</b> (the default) or <b>Astrodoncel</b>, and is remembered for the next session. Changing it keeps your
dates and time windows, clears the results of the previous server and reloads the station lists. Nothing is searched
until you ask, a station you chose stays selected if the new server has it, and the selector is locked while a search,
download, preview or overview is running. The Burst List catalog keeps its own source; only its FITS search follows
the selector.</p>
<p>When the selected server fails, the error names it and a <b>Retry</b> button appears beside the selector. The app
never switches servers by itself, so you can retry or choose the other server yourself. An open preview names the
server its files came from. A file of the same name on both servers is cached separately, and files downloaded from
Astrodoncel are kept under <code>sources/astrodoncel</code> in the cache folder. Extending the timeline of an imported
observation continues on the server it came from; a file saved to your own folder has no server information, so its
timeline uses e-CALLISTO. Every new download is checked to be a complete, readable FITS file before it is cached.</p>
<p>It has these tabs:</p>
<ul>
<li><b>Single Station</b>: pick a date and one of its stations, show available files, then preview, download,
compare, or import them into the analyzer.</li>
<li><b>Multi-Station Event</b>: set a UTC event window, select from the stations with data in it, search matching
files, then download,
import compatible selections with automatic time/frequency combination, or open the comparison workspace with
the explicit <b>Compare</b> button.</li>
<li><b>Spectral Overview</b>: generate a station's full UTC-day spectrum as six four-hour panels with a day-wide
median_dB baseline, with per-focus-code preview tabs, and export it.</li>
</ul>
<p>The separate <b>Learmonth</b> downloader loads or downloads the Learmonth daily archive, converts selected
chunks to FIT, and imports them for the same workflow used with e-CALLISTO data. The two bands, 25&#8211;75 and
75&#8211;180 MHz, have different channel steps. Files converted by earlier versions gave both bands one step, which put
frequencies up to 27.5 MHz too high; they are corrected when you open them, and the status bar says so.</p>

<a name="swaves"></a>
<h2>16a. STEREO/SWAVES dynamic spectrum</h2>
<p>Open from <code>Solar Events &#8594; Radio Bursts &#8594; SWAVES</code>. SWAVES covers 2.6 kHz to 16 MHz from
space, directly below the CALLISTO band, so a burst that drifts out of the ground-based range can be followed
into the interplanetary medium on the same figure.</p>
<ul>
<li><b>Window</b>: choose a UTC start date and time plus a duration. Data are one-minute averages served as one
file per UTC day; a window that crosses midnight fetches and stitches both days automatically. The archive
starts on 2006-10-27.</li>
<li><b>Spacecraft</b>: STEREO-A (Ahead) or STEREO-B (Behind). Behind is disabled for dates after 2014-10-01,
when contact with that spacecraft was lost.</li>
<li><b>Use CALLISTO Window</b>: copy the loaded spectrum's time range, widened on both sides by the
<b>Sync padding</b> value (30 minutes by default). The padding matters because a type II or III burst takes
tens of minutes to hours to drift from the corona down into the SWAVES band, so an exact match would cut off
the part you want to see. <code>Solar Events &#8594; Sync Current Time Window</code> updates an open SWAVES
dialog the same way.</li>
</ul>
<p>Once loaded, the plotting area splits: CALLISTO above, SWAVES below, on a shared time axis, so panning or
zooming either panel moves both. The CALLISTO interval is outlined on the SWAVES panel. The SWAVES frequency
axis is logarithmic and its intensity is decibels above the instrument background, so it keeps its own colorbar
and color scaling while following the colormap chosen in the sidebar. Loading SWAVES with no CALLISTO file open
plots it across the full area instead; it folds into the split view as soon as a FITS file is loaded.</p>
<p>The split view is included in <b>Save Plot</b> exports, saved in and restored from project files without
re-downloading, and added to generated PDF reports. The drawing, lasso, drift, and measurement tools still act
on the CALLISTO panel only. Data-reduction controls do not yet apply to the SWAVES panel.</p>

<a name="image-import"></a>
<h2>16b. Spectrum from an image</h2>
<p>Older observations often survive only as a picture. <code>File &#8594; Import from Image...</code> turns such a
picture into a FITS file with real time and frequency axes, which then works in every radio tool: background
subtraction, burst isolation, the Analyzer, Type II band-splitting, projects and reports.</p>
<p>Open an image, drop one on the window, or press <b>Paste</b> for a screenshot. Then work down the panel; the
rebuilt spectrum is drawn below the image and changes with every entry.</p>
<ol>
<li><b>Plot Area.</b> The app looks for the plot and draws a box round the data. Drag its edges to correct it, or
press <b>Draw Area</b>. <b>Add Band</b> joins frequency bands that are drawn above each other in one picture.
<b>Exclude Area</b> leaves out a label or an inset.</li>
<li><b>Axes.</b> The app finds the tick marks but does not read the numbers: type the values of two of them for each
axis, as printed in the image. Where it finds no ticks, for example in a picture cut to the bare spectrum, it asks
for the values at the edges of the box instead. Times are UT, frequencies kHz, MHz or GHz. With three or more points the window shows
how well they agree. Choose <b>Logarithmic</b> for a logarithmic frequency axis.</li>
<li><b>Intensity.</b> Read it from the colour bar, the palette of a GIF, a known colormap or the brightness. With two
values typed at the colour bar, the data have its unit. Without them the intensity is <b>Relative</b>, from 0 to
255.</li>
<li><b>Observation.</b> The station and the date. e-CALLISTO file names fill them in. Without a date, the GOES, CME
and other event tools stay off.</li>
</ol>
<p><b>Convert and Open</b> writes the FITS file beside the image and opens it. It needs the plot area and two values
for each axis. While something is missing, the line to the left of the button says what, and pressing the button puts
the cursor there. <b>Save Layout...</b> keeps the areas,
frequency labels and colours, so the next image of the same kind needs only its times and date.</p>
<p>The file opens with the colours and the range of the image, so the plot looks as the image does. These colours are
the colormap <b>From Image</b>, which <b>Graph Properties</b> lists while such a file is open; choose another one at any
time. A default preset is not applied to these files. If the image was saved after background subtraction, as its title
often says, do not press <b>Subtract Background</b> again: it changes both the values and the look.</p>
<p>The title, the header, the provenance report and the project report all say that the data were read from an image.
For these files the dB switch and <b>Median (dB)</b> are off, because that conversion belongs to a receiver, stepping
through the archive is off, and they cannot be combined with files from a receiver.</p>
<p><b>What to expect of the results</b></p>
<ul>
<li>Positions are better than intensities. In checks on 18 public e-CALLISTO pictures against their own FITS files,
Type II shock speeds agreed to 0.3 to 3% where the lane was not clipped, which is less than the scatter of repeated
picks.</li>
<li><b>Clipped colours.</b> Where a strong lane reaches the end of the colour scale, its true peak is lost. One such
event gave shock speeds about 12% too high. The import window shows how much of the image is clipped, the analysis
windows warn when picked points lie there, and <b>Snap to peak</b> does not move those points.</li>
<li><b>Type III bursts.</b> A 15 minute quicklook has about 0.7 s per pixel, so fast drift rates are approximate:
5 to 16% off in most checks, and 33% in one. The windows say so when the points cover only a few columns.</li>
<li>The printed times of an e-CALLISTO quicklook leave out the seconds, so the times can be about 1 s early, and in
one checked file 3.6 s.</li>
<li>Tilted or curved scans are not corrected. Save or copy a page of a PDF as an image first.</li>
</ul>

<a name="context-viewers"></a>
<h2>17. Solar event context viewers</h2>
<ul>
<li><b>SOHO/LASCO CME Catalog</b>: daily CME lists, a parameter table, and associated LASCO movies.</li>
<li><b>GOES X-Ray Flux</b>: inspect X-ray time windows and flares, choose the spacecraft, and export the plot and
data. Legacy and modern GOES satellites are selected automatically for overlays.</li>
<li><b>GOES SEP Proton Flux</b>: plot proton flux near 10 MeV and 100 MeV across multi-day ranges, with a manual
spacecraft override and PNG/CSV export.</li>
<li><b>Kyoto Dst</b> and <b>GFZ Kp</b>: fetch geomagnetic indices over a UTC range with storm-level guides and
PNG/CSV export.</li>
</ul>

<a name="geomagnetic-response"></a>
<h2>17a. Geomagnetic response</h2>
<p>What Earth's environment did around a radio event, from one day before its start to seven days after (the span
is editable). The event is the loaded data's observation start, or the row selected in the burst list, or the day or
file selected in the e-CALLISTO downloader. The sidebar card summarises it; the window
(<code>Solar Events &#8594; Geomagnetic &#8594; Geomagnetic Response…</code>) shows every panel on one UTC axis. Nothing
ever pops up on its own. The response is fetched when the event changes, unless
<code>Solar Events &#8594; Fetch Event Context Automatically</code> is off; then press <b>Refresh</b>. When the event
moves to another hour, the previous event's numbers are cleared rather than shown under the new event.</p>
<ul>
<li><b>Dst / SYM-H</b>: Kyoto Dst (final, provisional or real-time, month by month) with the 1-minute SYM-H index.
The scale follows the data; the storm levels it reaches (moderate −50, intense −100, severe −250 nT) are dotted
lines, and the minimum is marked with its value.</li>
<li><b>Kp</b>: GFZ Kp bars coloured by NOAA G level, with the G1 (Kp 5) and G3 (Kp 7) levels dotted.</li>
<li><b>IMF</b>: Bt, Bz and By (GSM).</li>
<li><b>Plasma</b>: speed and density, temperature and dynamic pressure. Each half has two scales, coloured like
their lines.</li>
<li><b>Ey, β, Mach</b> and <b>AE / AL / AU</b>.</li>
</ul>
<p>The marked times are named above the top panel; when they crowd, the names shorten (<i>CME 1330</i>,
<i>Shock</i>, <i>Kp 9.0</i>) and the least important are left unnamed, though their lines stay. Marks outside the
plotted span are not shown. The window follows the app's light or dark theme; exports are always black on white.</p>
<p>The solar wind comes from OMNI 5-minute data, time-shifted to the bow shock. Where OMNI is not yet published —
usually the last few weeks — the L1 measurements of DSCOVR or SWPC's real-time feed are used instead and labelled
<i>L1, not time-shifted to the bow shock</i>; their Ey, β and Mach number are computed with OMNI's formulas. SYM-H and
AE have no such stand-in and are reported as not yet published. The event start is a dashed red line, the radio data's
interval is shaded, and DONKI shock arrivals at Earth, storms and their linked CMEs are marked. Choose the panels with
the checkboxes (remembered between sessions); export the figure (OriginPro style: PNG, PDF, SVG, EPS, TIFF, JPG) or a CSV
whose provenance column names the archive or spacecraft of every value. The response is saved in the project, so it
reopens without fetching anything, and the project report includes it.</p>

<a name="event-context-strip"></a>
<h2>17b. Event context strip</h2>
<p><code>View &#8594; Event Context Strip</code> adds lanes above the spectrum, on its own time axis, in both the
Classic and the hardware-accelerated view:</p>
<ul>
<li><b>Flares</b>: the NOAA SWPC flare list (through the HEK), as bars coloured by GOES class.</li>
<li><b>CMEs</b>: the CDAW LASCO catalog, at the first C2 appearance, with speed and width.</li>
<li><b>DONKI</b>: NASA's CMEs, flares, interplanetary shocks, geomagnetic storms and SEP events.</li>
<li><b>Bursts</b>: the e-CALLISTO (Monstein) burst lists, as bars with their type.</li>
</ul>
<p>Hover a marker for its details. Events up to six hours outside the spectrum are counted at the lane's edge
("2 more nearby"). Choose the lanes in <code>View &#8594; Event Context Sources</code>. The catalogs are cached per day
on disk; recent days are refreshed after a day. A day a catalog cannot answer for yet (a CDAW month not published,
a DONKI service that failed) is not cached: it is asked for again next time, and its lane is marked (!) with the
reason in the status bar. The strip is included in <b>Export Figure</b> and the project report while it is shown,
and saved in the project. A project keeps its own strip and source choices without changing your View menu
preference. With <code>Solar Events &#8594; Fetch Event Context Automatically</code> off, a new file does not
fetch the catalogs; <b>Refresh Event Context</b> does.</p>

<a name="event-figure"></a>
<h2>17c. Event figure composer</h2>
<p><code>File &#8594; Export As &#8594; Event Figure…</code> builds one figure of the whole event. Tick the event panels
(CALLISTO spectrum, STEREO/SWAVES, GOES X-ray flux, GOES protons, event catalogs), move them up or down and set each
one's height. Add thumbnails by time and source (AIA, EIT, LASCO, STEREO COR1/COR2): a frame already loaded in the
Solar Image Analysis or GCS window near that time is used as it is processed there; otherwise a Helioviewer image is
fetched. Each thumbnail's time is drawn as a dashed line down through the panels. The optional geomagnetic block has its
own, days-long time axis, with the radio interval shaded and DONKI markers. Pick the page width — 8.8 cm (one column),
12 cm, 18 cm (two columns) or custom — and a font scale; the preview follows every change. <b>Fetch missing data</b>
downloads what the chosen panels need and is not loaded (GOES protons and X-rays, thumbnails). Export as PNG, PDF, EPS,
SVG, TIFF or JPG. The composer's settings are saved in the project; the fetched GOES and proton series are used only
for the event and range they were fetched for, so after loading another file press <b>Fetch missing data</b>
again.</p>

<a name="sunpy-explorer"></a>
<h2>18. SunPy Multi-Mission Explorer</h2>
<p>Open from <code>Solar Events &#8594; Archives</code>. Search external archives (SDO/AIA, SOHO/EIT, SOHO/LASCO C2/C3,
STEREO-A/EUVI map products, and GOES/XRS time series), download into an app-managed cache, plot with frame
stepping and running difference, compute ROI statistics, and export plots and summaries. Archive search and
download need network access; cached files reopen offline.</p>

<a name="shortcuts"></a>
<h2>A. Keyboard shortcuts</h2>
<table>
<tr><th>Shortcut</th><th>Action</th></tr>
<tr><td>{_kbd('F1')}</td><td>Open this User Guide</td></tr>
<tr><td>{_kbd('Ctrl+O')}</td><td>Open a FITS file</td></tr>
<tr><td>{_kbd('Ctrl+E')}</td><td>Export figure</td></tr>
<tr><td>{_kbd('Ctrl+F')}</td><td>Export as FITS</td></tr>
<tr><td>{_kbd('Ctrl+S')}</td><td>Save Project (in the main, Solar Image Analysis and GCS windows)</td></tr>
<tr><td>{_kbd('Ctrl+Shift+S')}</td><td>Save Project As</td></tr>
<tr><td>{_kbd('Ctrl+Shift+O')}</td><td>Open Project</td></tr>
<tr><td>{_kbd('Ctrl+Z')}</td><td>Undo</td></tr>
<tr><td>{_kbd('Ctrl+Shift+Z')}</td><td>Redo</td></tr>
<tr><td>{_kbd('Esc')}</td><td>Cancel a pick (Solar Image Analysis)</td></tr>
</table>
<p class="note">The GCS CME Fitting window has its own keys; see <a href="#gcs-fitting">section 15</a>.</p>

<a name="file-types"></a>
<h2>B. File types</h2>
<table>
<tr><th>Extension</th><th>Meaning</th></tr>
<tr><td><code>.fit .fits .fit.gz .fits.gz</code></td><td>Radio spectra loaded by the analyzer, and solar images in the imaging workspace. Upper-case suffixes (<code>.FITS</code>) open the same way.</td></tr>
<tr><td><code>.png .jpg .gif .tif .bmp</code></td><td>Pictures of a spectrum, for <code>File &#8594; Import from Image...</code>. The result is a FITS file whose name ends in <code>_img.fit</code>, or <code>_img01.fit</code> with the focus code 01.</td></tr>
<tr><td><code>.efaproj</code></td><td>The one project file: radio analysis, Solar Image Analysis and GCS fitting, with the solar and GCS images linked or embedded. Projects saved by v3.2 cannot be opened by v3.1.</td></tr>
<tr><td><code>.efaview.json</code></td><td>Portable view configuration (range, units, thresholds, colormap, styling).</td></tr>
<tr><td><code>.ecsolar</code></td><td>Solar Image Analysis session from v3.1 and earlier. Opening one imports it as a new project; it is never written any more.</td></tr>
</table>

<a name="tips"></a>
<h2>C. Tips and troubleshooting</h2>
<ul>
<li><b>Greyed-out buttons?</b> Load a file first. Analysis controls and the Graph Properties panel activate once
data is present.</li>
<li><b>Rectangle zoom does nothing?</b> Click <b>Lock</b> on the toolbar first, then drag the rectangle.</li>
<li><b>Drift picking will not stop?</b> Right-click or double-click to finish the point series.</li>
<li><b>Restricted save folder on Windows?</b> If the default location (for example inside Program Files) is not
writable, the app prompts you to choose another folder.</li>
<li><b>Recovering after a crash?</b> Use <code>File &#8594; Recover Last Session</code> to restore the latest autosave.</li>
<li><b>Type II magnetic-field results</b> should be confirmed against independently validated events
before drawing scientific conclusions.</li>
<li><b>GCS panel says it has no data?</b> The STEREO-B archive ends in September 2014; switch that panel to
another channel (see <a href="#gcs-fitting">section 15</a>).</li>
</ul>

<hr>
<p class="muted">{APP_NAME} version {APP_VERSION}. Developed by Sahan S Liyanage, Astronomical and Space
Science Unit, University of Colombo, Sri Lanka. Use <b>About &#8594; Cite this Software</b> for the recommended
citation.</p>
"""


USER_GUIDE_HTML = f"""
<a name="top"></a>
<h1>{APP_NAME}</h1>
<p class="lead">User Guide &#8226; version {APP_VERSION}</p>
<p>This guide explains how to load and view e-CALLISTO solar radio spectra, reduce noise, isolate and analyze
bursts, and use the built-in downloaders and solar-event tools. Start with the Quick Start, then use the
reference sections for details. Click any entry below to jump to it.</p>
{_TOC}
<hr>
{_BODY}
"""


def user_guide_html() -> str:
    """Return the full guide HTML (convenience accessor)."""

    return USER_GUIDE_HTML
