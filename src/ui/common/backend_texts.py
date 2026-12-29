"""
e-CALLISTO FITS Analyzer
Version 3.4.0-beta
Astronomical and Space Science Unit, University of Colombo, Sri Lanka.

Text that ``src/backend`` owns and the windows show.

The backend does not use Qt, and its English text is also written into files,
reports and logs, so it is marked for translation here.

* ``BACKEND_TEXTS`` are fixed labels. A window calls ``tr()`` on the label when
  it shows it.
* ``BACKEND_MESSAGES`` are messages with values in them. A window passes the
  finished message to :func:`backend_text`, which finds the sentence it was made
  from. A message that is not listed is shown in English.

``tests/ui/test_ui_translations.py`` compares both with the backend.
"""

from __future__ import annotations

import re
from functools import lru_cache

from PySide6.QtCore import QT_TRANSLATE_NOOP

from src.ui.common.i18n import DEFAULT_LANGUAGE, active_language, remade, tr

BACKEND_TEXTS = (
    # Background subtraction methods
    QT_TRANSLATE_NOOP("", "Mean"),
    QT_TRANSLATE_NOOP("", "Median"),
    QT_TRANSLATE_NOOP("", "Robust"),
    QT_TRANSLATE_NOOP("", "Plotutil Median (dB)"),
    # GOES X-ray channels
    QT_TRANSLATE_NOOP("", "Short(XRS-A)"),
    QT_TRANSLATE_NOOP("", "Long(XRS-B)"),
    # Sources of the event context strip
    QT_TRANSLATE_NOOP("", "Flares (GOES/SWPC)"),
    QT_TRANSLATE_NOOP("", "CMEs (CDAW)"),
    QT_TRANSLATE_NOOP("", "Bursts (e-CALLISTO)"),
    # Panels of the event figure
    QT_TRANSLATE_NOOP("", "CALLISTO dynamic spectrum"),
    QT_TRANSLATE_NOOP("", "GOES X-ray flux"),
    QT_TRANSLATE_NOOP("", "GOES proton flux (SEP)"),
    QT_TRANSLATE_NOOP("", "Event catalogs"),
    QT_TRANSLATE_NOOP("", "8.8 cm (one column)"),
    QT_TRANSLATE_NOOP("", "12 cm"),
    QT_TRANSLATE_NOOP("", "18 cm (two columns)"),
    # Shock models
    QT_TRANSLATE_NOOP("", "Spheroid"),
    QT_TRANSLATE_NOOP("", "Ellipsoid"),
    # Solar image products
    QT_TRANSLATE_NOOP("", "FITS · full resolution"),
    QT_TRANSLATE_NOOP("", "FITS · reduced size"),
    QT_TRANSLATE_NOOP("", "JP2 · quicklook (Helioviewer)"),
    QT_TRANSLATE_NOOP("", "Native size"),
    QT_TRANSLATE_NOOP("", "Up to 2048 px"),
    QT_TRANSLATE_NOOP("", "Up to 1024 px"),
    QT_TRANSLATE_NOOP("", "JP2 quicklook: 8-bit display values, not calibrated data"),
    # Derotation
    QT_TRANSLATE_NOOP("", "Track region (no resampling)"),
    QT_TRANSLATE_NOOP("", "Reproject to reference time"),
    # Processing levels
    QT_TRANSLATE_NOOP("", "Level 1 (as downloaded)"),
    QT_TRANSLATE_NOOP("", "Level 1.5 (registered here)"),
    QT_TRANSLATE_NOOP("", "Level 1b (as downloaded)"),
    QT_TRANSLATE_NOOP("", "Level 2 (archive composite)"),
    QT_TRANSLATE_NOOP("", "The archive product, straight from JSOC/VSO (aia.lev1_euv_12s).\n"
                          "Bad pixels and spikes removed, but not rotated, not scaled to a\n"
                          "common plate scale and not centred on the Sun."),
    QT_TRANSLATE_NOOP("", "Computed on this machine with aiapy, the Python equivalent of\n"
                          "SolarSoft aia_prep. JSOC publishes no level-1.5 series, so this is\n"
                          "the standard way every AIA user obtains it.\n"
                          "Applies the 3-hourly master pointing, rotates CROTA2 to zero,\n"
                          "scales to 0.6 arcsec/pixel and centres the Sun on the image."),
    QT_TRANSLATE_NOOP("", "Single-exposure calibrated image, as served by NOAA."),
    QT_TRANSLATE_NOOP("", "NOAA's own high-dynamic-range composite. It is a different set of\n"
                          "files, so selecting it re-queries the archive and downloads them."),
    # PFSS magnetograms and field-line seeds
    QT_TRANSLATE_NOOP("", "GONG synoptic"),
    QT_TRANSLATE_NOOP("", "HMI synoptic (JSOC)"),
    QT_TRANSLATE_NOOP("", "Local FITS file..."),
    QT_TRANSLATE_NOOP("", "Ground-based GONG synoptic map, updated daily and available for any\n"
                          "date from 2006 on. No registration needed; the usual default."),
    QT_TRANSLATE_NOOP("", "SDO's own synoptic map, so it matches AIA instrumentally.\n"
                          "Browsing is free; downloading stages a JSOC export and needs a\n"
                          "registered e-mail. Published about one Carrington rotation behind,\n"
                          "so the most recent few weeks are not covered."),
    QT_TRANSLATE_NOOP("", "GONG ADAPT flux-transport model: estimates the unobserved far side\n"
                          "instead of leaving it weeks stale, which usually improves open-field\n"
                          "predictions. One file holds 12 realizations; pick one below."),
    QT_TRANSLATE_NOOP("", "A synoptic FITS file you already have. Must be a full-Sun Carrington\n"
                          "map; plate-carree maps are reprojected to equal-area automatically."),
    QT_TRANSLATE_NOOP("", "Uniform grid"),
    QT_TRANSLATE_NOOP("", "Open-field regions"),
    QT_TRANSLATE_NOOP("", "Current crop"),
    QT_TRANSLATE_NOOP("", "Clicked points"),
    # Shock and CME heights
    QT_TRANSLATE_NOOP("", "GCS apex"),
    QT_TRANSLATE_NOOP("", "CME front (plane of sky)"),
    QT_TRANSLATE_NOOP("", "CME circle fit (plane of sky)"),
    QT_TRANSLATE_NOOP("", "GCS shock"),
    # What was measured on a solar image
    QT_TRANSLATE_NOOP("", "Length"),
    QT_TRANSLATE_NOOP("", "Area"),
    QT_TRANSLATE_NOOP("", "Sunspot"),
    # Words that appear inside the messages below
    QT_TRANSLATE_NOOP("", "linear"),
    QT_TRANSLATE_NOOP("", "quadratic"),
    QT_TRANSLATE_NOOP("", "cubic"),
    QT_TRANSLATE_NOOP("", "the CME front (GCS apex)"),
    QT_TRANSLATE_NOOP("", "the CME front"),
    QT_TRANSLATE_NOOP("", "the CME front (circle fit)"),
    QT_TRANSLATE_NOOP("", "the shock seen in the images"),
    QT_TRANSLATE_NOOP("", "the region has rotated outside this frame"),
    QT_TRANSLATE_NOOP("", "total-brightness"),
)

#: A message is made from the first sentence here that it fits, so a sentence
#: that could swallow another one comes after it.
BACKEND_MESSAGES = (
    # Pixel check of a solar image
    QT_TRANSLATE_NOOP("", "4096² full resolution"),
    QT_TRANSLATE_NOOP("", "2048² (binned ½)"),
    QT_TRANSLATE_NOOP("", "1024² (binned ¼ or synoptic)"),
    QT_TRANSLATE_NOOP("", "{size} (cutout or crop)"),
    QT_TRANSLATE_NOOP("", "limb {expected} px (pixels {measured})"),
    QT_TRANSLATE_NOOP("", "limb {expected} px"),
    QT_TRANSLATE_NOOP("", "header corrected for {factor}× binning"),
    QT_TRANSLATE_NOOP("", "no plate scale (CDELT) in the header"),
    QT_TRANSLATE_NOOP("", "{days} d from frame"),
    QT_TRANSLATE_NOOP("", "{hours} h from frame"),
    QT_TRANSLATE_NOOP("", "{count} gap px ({percent}%) zero-filled"),
    QT_TRANSLATE_NOOP("", "the disc centre in the pixels ({x}, {y}) is {offset} px from where the header puts it "
                          "({header_x}, {header_y}; FITS 1-based)"),
    QT_TRANSLATE_NOOP("", "the header's plate scale puts the limb at {expected} px but the image shows it at "
                          "{measured} px ({percent}%)"),
    QT_TRANSLATE_NOOP("", "plate scale {scale}″/px does not fit a {size}² {instrument} full-disc frame "
                          "(expected about {nominal}″/px)"),
    # Radio notes
    QT_TRANSLATE_NOOP("", "Published catalog is unavailable: {url}"),
    QT_TRANSLATE_NOOP("", "No published burst catalog for {year} month(s): {months}."),
    QT_TRANSLATE_NOOP("", "No published burst catalog for year(s): {years}."),
    QT_TRANSLATE_NOOP("", "The source reports no regular burst lists for 2012–2019; November 2014 has a separate unclassified CELESTINA detection list."),
    QT_TRANSLATE_NOOP("", "{name}: skipped {count} invalid record(s), at line(s) {lines}."),
    QT_TRANSLATE_NOOP("", "{name}: {count} record(s) have dates outside the file's stated period; source dates were preserved."),
    QT_TRANSLATE_NOOP("", "{name}: unclassified CELESTINA detections with at least {count} coincident stations; overlapping higher-threshold lists are omitted."),
    QT_TRANSLATE_NOOP("", "Missing TIME-OBS; UT alignment unavailable for this file."),
    QT_TRANSLATE_NOOP("", "Frequency-combined view contains {count} gap row(s)."),
    QT_TRANSLATE_NOOP("", "The ridge could only be followed for a few columns; try a larger search window or a lower threshold."),
    QT_TRANSLATE_NOOP("", "Upper band: {reason}"),
    QT_TRANSLATE_NOOP("", "Lower band: {reason}"),
    QT_TRANSLATE_NOOP("", "Power-law fitting requires at least two points with time > 0 s and frequency > 0 MHz."),
    QT_TRANSLATE_NOOP("", "Power-law fitting requires at least two points with time after t0 = {t0} s and frequency > 0 MHz."),
    QT_TRANSLATE_NOOP("", "Power-law fitting requires points at two different times."),
    QT_TRANSLATE_NOOP("", "The upper band must lie above the lower band. Check which band the points are on."),
    QT_TRANSLATE_NOOP("", "The compression ratio X = {ratio} is not below 4, so these two lanes are not a split band."),
    QT_TRANSLATE_NOOP("", "Choose a session with an Analyzer fit to get V_A and B."),
    QT_TRANSLATE_NOOP("", "The two bands do not overlap in time, so the lower-band fit was extrapolated."),
    QT_TRANSLATE_NOOP("", "B versus R leaves out samples: part of the interval has no height in this density model."),
    QT_TRANSLATE_NOOP("", "B versus R leaves out samples: part of the interval has no valid compression ratio."),
    QT_TRANSLATE_NOOP("", "B versus R has no valid shock heights with this density model and fold."),
    QT_TRANSLATE_NOOP("", "B versus R could not be fitted."),
    QT_TRANSLATE_NOOP("", "B versus R leaves out samples: part of the interval has no height in this density model "
                          "and part of the interval has no valid compression ratio."),
    # Downloads
    QT_TRANSLATE_NOOP("", "Using cached GOES-{goes} SEP file: {name}"),
    QT_TRANSLATE_NOOP("", "Using cached file {name}"),
    QT_TRANSLATE_NOOP("", "Using cached {name}"),
    QT_TRANSLATE_NOOP("", "Using local files for {name}"),
    QT_TRANSLATE_NOOP("", "Downloading GOES-{goes} SEP file: {name}"),
    QT_TRANSLATE_NOOP("", "Downloading GOES-{goes} SEP data..."),
    QT_TRANSLATE_NOOP("", "Downloading DSCOVR {product} for {day}…"),
    QT_TRANSLATE_NOOP("", "Downloading {count} of {total} {source} frame(s)…"),
    QT_TRANSLATE_NOOP("", "Downloading high-resolution batch {index}/{count} "
                          "({done}/{total} complete, up to {connections} connections)..."),
    QT_TRANSLATE_NOOP("", "Downloading batch {index}/{count} "
                          "({done}/{total} complete, up to {connections} connections)..."),
    QT_TRANSLATE_NOOP("", "Downloading {name}: {done} / {total}"),
    QT_TRANSLATE_NOOP("", "Downloading {name}: {done}"),
    QT_TRANSLATE_NOOP("", "Downloading {name}"),
    QT_TRANSLATE_NOOP("", "Downloaded {done}/{total} direct AIA file(s)."),
    QT_TRANSLATE_NOOP("", "Downloaded {done}/{total} frame(s) via JSOC (fast path)"),
    QT_TRANSLATE_NOOP("", "Downloaded {done}/{total} high-resolution frame(s)"),
    QT_TRANSLATE_NOOP("", "Downloaded {done}/{total} selection(s)"),
    QT_TRANSLATE_NOOP("", "Downloaded {done}/{total} JP2 frame(s) from {provider}"),
    QT_TRANSLATE_NOOP("", "Downloaded {done}/{total} synoptic frame(s) from {provider}"),
    QT_TRANSLATE_NOOP("", "Downloaded {name}"),
    QT_TRANSLATE_NOOP("", "Finished {name}"),
    QT_TRANSLATE_NOOP("", "Trying mirror {index}/{count} for {name}"),
    QT_TRANSLATE_NOOP("", "Mirror {index}/{count} failed for {name}; retrying..."),
    QT_TRANSLATE_NOOP("", "Waiting for the archive to start sending {name}..."),
    QT_TRANSLATE_NOOP("", "Resolving direct VSO download URLs..."),
    QT_TRANSLATE_NOOP("", "Resolving direct download URLs {index}/{count}..."),
    QT_TRANSLATE_NOOP("", "Direct download finished for {done}/{total} record(s)."),
    QT_TRANSLATE_NOOP("", "Direct download cancelled."),
    QT_TRANSLATE_NOOP("", "Direct download failed for row {row}; continuing..."),
    # Solar image archives
    QT_TRANSLATE_NOOP("", "Listing Helioviewer {source} frames: day {index} of {count}…"),
    QT_TRANSLATE_NOOP("", "Listing Helioviewer {source} frames…"),
    QT_TRANSLATE_NOOP("", "Listing AIA synoptic {wavelength} Å files: hour {index} of {count}…"),
    QT_TRANSLATE_NOOP("", "Listing {source} frames…"),
    QT_TRANSLATE_NOOP("", "Aligning {count} {source} frame(s)…"),
    QT_TRANSLATE_NOOP("", "{source}: {done}/{total} frame(s) ready…"),
    QT_TRANSLATE_NOOP("", "Searching {source} {start} → {end}…"),
    QT_TRANSLATE_NOOP("", "The end of the range must be after its start."),
    QT_TRANSLATE_NOOP("", "The range is longer than {days} days — narrow it to the event."),
    QT_TRANSLATE_NOOP("", "No {source} data was available for the selected date ({day}). "
                          "Showing the nearest available data instead (newest available: {time} UTC)."),
    QT_TRANSLATE_NOOP("", "No {source} data was available for the selected date ({day}). "
                          "Showing the nearest available data instead."),
    QT_TRANSLATE_NOOP("", "excluded {count} frame(s) with a different observing configuration [{details}] "
                          "so differences and movies stay physically consistent (kept the {kept} science sequence)."),
    QT_TRANSLATE_NOOP("", "Looking for the newest frames in the last {count} hours…"),
    QT_TRANSLATE_NOOP("", "Looking for the newest frames in the last {count} days…"),
    QT_TRANSLATE_NOOP("", "Scanning archive around {time} for the latest data (search {count})..."),
    QT_TRANSLATE_NOOP("", "Latest data found at {time} UTC; loading the newest frames..."),
    QT_TRANSLATE_NOOP("", "Asking JSOC to build the reduced frames…"),
    QT_TRANSLATE_NOOP("", "Asking JSOC for the file list…"),
    QT_TRANSLATE_NOOP("", "JSOC is preparing the export on its servers… {time} elapsed"),
    # Solar image processing
    QT_TRANSLATE_NOOP("", "{count} step(s) fell back to the input frame: {details}"),
    QT_TRANSLATE_NOOP("", "Frames were registered without the 3-hourly master pointing update."),
    QT_TRANSLATE_NOOP("", "aiapy.calibrate.update_pointing is unavailable; frames were "
                          "registered without the master pointing update."),
    QT_TRANSLATE_NOOP("", "{count} of {total} frame(s) were dropped: {reason}."),
    # Why a saved analysis does not fit the loaded data
    QT_TRANSLATE_NOOP("", "No analysis session payload."),
    QT_TRANSLATE_NOOP("", "Analysis session has incomplete max-intensity vectors."),
    QT_TRANSLATE_NOOP("", "Analysis vectors have mismatched lengths."),
    QT_TRANSLATE_NOOP("", "Analysis time-axis values do not match max-intensity vector length."),
    QT_TRANSLATE_NOOP("", "Analysis time channels are outside the time axis of the current dataset."),
    QT_TRANSLATE_NOOP("", "Saved analysis source shape does not match current dataset shape."),
    # Space weather
    QT_TRANSLATE_NOOP("", "Preparing Kyoto Dst requests..."),
    QT_TRANSLATE_NOOP("", "Fetching Kyoto Dst for {month}..."),
    QT_TRANSLATE_NOOP("", "Preparing Dst plot..."),
    QT_TRANSLATE_NOOP("", "Requesting GFZ Kp data..."),
    QT_TRANSLATE_NOOP("", "Parsing GFZ Kp data..."),
    QT_TRANSLATE_NOOP("", "No Kp data in selected range."),
    QT_TRANSLATE_NOOP("", "Preparing Kp plot..."),
    QT_TRANSLATE_NOOP("", "Loading {spacecraft} SEP proton data ({index}/{count})..."),
    QT_TRANSLATE_NOOP("", "Loaded {count} SEP proton samples from {spacecraft}."),
    QT_TRANSLATE_NOOP("", "Searching {scope} XRS archives..."),
    QT_TRANSLATE_NOOP("", "Searching GOES-{goes} XRS archive..."),
    QT_TRANSLATE_NOOP("", "Loading GOES-{goes} XRS time series..."),
    QT_TRANSLATE_NOOP("", "Loaded {count} GOES/XRS samples from {spacecraft}."),
    QT_TRANSLATE_NOOP("", "OMNI not yet published for the end of the range; reading L1 data…"),
    QT_TRANSLATE_NOOP("", "OMNI {month}…"),
    QT_TRANSLATE_NOOP("", "Solar wind ready."),
    QT_TRANSLATE_NOOP("", "Solar wind and indices…"),
    QT_TRANSLATE_NOOP("", "Solar wind…"),
    QT_TRANSLATE_NOOP("", "Kyoto Dst…"),
    QT_TRANSLATE_NOOP("", "GFZ Kp…"),
    QT_TRANSLATE_NOOP("", "DONKI shock arrivals and storms…"),
    QT_TRANSLATE_NOOP("", "Geomagnetic response ready."),
    QT_TRANSLATE_NOOP("", "The whole window is in the future; nothing has been observed yet."),
    QT_TRANSLATE_NOOP("", "Data end at the present ({now} UTC); the window runs to {end}."),
    QT_TRANSLATE_NOOP("", "Solar wind after OMNI's last record is L1, not time-shifted to the bow shock."),
    QT_TRANSLATE_NOOP("", "{label} not yet published for this range."),
    QT_TRANSLATE_NOOP("", "{label} not yet published after {time} UTC."),
    QT_TRANSLATE_NOOP("", "{source} unavailable: {message}"),
    # CME catalog
    QT_TRANSLATE_NOOP("", "Network error while loading CME catalog: {error}"),
    QT_TRANSLATE_NOOP("", "CME catalog for {month} is not published yet."),
    QT_TRANSLATE_NOOP("", "CME catalog request failed with HTTP {status}."),
    QT_TRANSLATE_NOOP("", "No CME data available for {period}."),
    QT_TRANSLATE_NOOP("", "Unable to load CME catalog ({error})."),
    # Radio data
    QT_TRANSLATE_NOOP("", "Inspecting FITS frequency grids..."),
    QT_TRANSLATE_NOOP("", "Building day-wide median for frequency configuration {index}/{count}..."),
    QT_TRANSLATE_NOOP("", "Fetching SWAVES {day} ({index}/{count})"),
    QT_TRANSLATE_NOOP("", "Resampling SWAVES frequency axis"),
    QT_TRANSLATE_NOOP("", "Reading published burst catalog years…"),
    QT_TRANSLATE_NOOP("", "Reading {year} burst catalog index…"),
    QT_TRANSLATE_NOOP("", "Loading {name}…"),
    QT_TRANSLATE_NOOP("", "Loaded {name}"),
    # Projects and reports
    QT_TRANSLATE_NOOP("", "Writing project…"),
    QT_TRANSLATE_NOOP("", "Embedded {name}"),
    QT_TRANSLATE_NOOP("", "Project saved."),
    QT_TRANSLATE_NOOP("", "Preparing report layout..."),
    QT_TRANSLATE_NOOP("", "Telling the event story..."),
    QT_TRANSLATE_NOOP("", "Adding data and processing sections..."),
    QT_TRANSLATE_NOOP("", "Adding analysis sections..."),
    QT_TRANSLATE_NOOP("", "Adding figure: {title}"),
    QT_TRANSLATE_NOOP("", "Adding appendix..."),
    QT_TRANSLATE_NOOP("", "Adding {title}..."),
    QT_TRANSLATE_NOOP("", "Writing PDF..."),
    QT_TRANSLATE_NOOP("", "Project report complete."),
    QT_TRANSLATE_NOOP("", "Laying out the report…"),
    QT_TRANSLATE_NOOP("", "Writing the PDF…"),
    QT_TRANSLATE_NOOP("", "Report written."),
    # Notes of the GCS and shock fits, also written into their exports
    QT_TRANSLATE_NOOP("", "recorded fit {time} held (before first fit)"),
    QT_TRANSLATE_NOOP("", "recorded fit {time} held (after last fit)"),
    QT_TRANSLATE_NOOP("", "recorded fit {time}"),
    QT_TRANSLATE_NOOP("", "interpolated between recorded fits {first} and {second}"),
    QT_TRANSLATE_NOOP("", "did not converge"),
    QT_TRANSLATE_NOOP("", "rms {rms}\" over {count} point(s)"),
    QT_TRANSLATE_NOOP("", "one effective viewpoint — direction held fixed"),
    QT_TRANSLATE_NOOP("", "one effective viewpoint — direction was released explicitly and may be degenerate"),
    QT_TRANSLATE_NOOP("", "height and width are degenerate with it"),
    QT_TRANSLATE_NOOP("", "size and shape are degenerate with it"),
    QT_TRANSLATE_NOOP("", "poorly constrained — add clicks on the opposite flank"),
    QT_TRANSLATE_NOOP("", "poorly constrained — add points on the opposite flank and in another view"),
    QT_TRANSLATE_NOOP("", "formal uncertainties unavailable for this solution"),
    QT_TRANSLATE_NOOP("", "errors are local formal estimates"),
    QT_TRANSLATE_NOOP("", "exclude model and feature-identification uncertainty"),
    QT_TRANSLATE_NOOP("", "parameter bound reached — review the manual model"),
    QT_TRANSLATE_NOOP("", "ellipsoid shape is coupled in fewer than three views — prefer a spheroid or add a view"),
    QT_TRANSLATE_NOOP("", "{names} weakly constrained"),
    # Shock and CME heights, also written into the report
    QT_TRANSLATE_NOOP("", "The shock is above {front}."),
    QT_TRANSLATE_NOOP("", "The shock is level with {front}, within the uncertainties."),
    QT_TRANSLATE_NOOP("", "The shock is below {front}."),
    QT_TRANSLATE_NOOP("", "The shock can't be placed against {front}."),
    QT_TRANSLATE_NOOP("", "This fits a shock ahead of the CME's nose."),
    QT_TRANSLATE_NOOP("", "This fits a shock close to the CME's nose."),
    QT_TRANSLATE_NOOP("", "This fits a shock on the CME's flank."),
    QT_TRANSLATE_NOOP("", "The fit's uncertainty needs {count} or more recorded times."),
    QT_TRANSLATE_NOOP("", "The {fit} fit needs {count} or more recorded times."),
    QT_TRANSLATE_NOOP("", "Extended back to the burst, the fit falls below the Sun's surface. "
                          "The CME must have sped up after the burst, so its height then is unknown."),
    QT_TRANSLATE_NOOP("", "The CME's fit is too uncertain at the time of the burst."),
    QT_TRANSLATE_NOOP("", "The CME's fit is extended to {span} before the first recorded time, "
                          "longer than the {tracked} it was tracked for, so treat it as rough."),
    QT_TRANSLATE_NOOP("", "The CME's fit is extended to {span} after the last recorded time, "
                          "longer than the {tracked} it was tracked for, so treat it as rough."),
    QT_TRANSLATE_NOOP("", "The CME's fit is extended to {span} before the first recorded time."),
    QT_TRANSLATE_NOOP("", "The CME's fit is extended to {span} after the last recorded time."),
    QT_TRANSLATE_NOOP("", "The CME's heights are measured on the sky; the true heights can be greater."),
    QT_TRANSLATE_NOOP("", "A {fit} fit gives {height} R☉ then, which would put the shock above the front: "
                          "the answer depends on the fit."),
    QT_TRANSLATE_NOOP("", "A {fit} fit gives {height} R☉ then, which would put the shock level with the front: "
                          "the answer depends on the fit."),
    QT_TRANSLATE_NOOP("", "A {fit} fit gives {height} R☉ then, which would put the shock below the front: "
                          "the answer depends on the fit."),
    QT_TRANSLATE_NOOP("", "A {fit} fit gives {height} R☉ then, outside this range, but the answer stays the same."),
    QT_TRANSLATE_NOOP("", "No shock height yet: fit a Type II lane in the Analyzer first."),
    QT_TRANSLATE_NOOP("", "{front} is left out: it was recorded {span} from the burst."),
    QT_TRANSLATE_NOOP("", "No CME heights yet: record the CME's front in Solar Image Analysis "
                          "or a fit in GCS CME Fitting."),
    QT_TRANSLATE_NOOP("", "Metric Type II bursts usually start below a coronagraph's view, "
                          "so this suggests where the shock was but does not prove it."),
    # Notes of the measurements on solar images, also written into their exports
    QT_TRANSLATE_NOOP("", "RSUN_REF missing: nominal solar radius 695,700 km used"),
    QT_TRANSLATE_NOOP("", "DSUN_OBS missing: observer distance taken from the apparent radius"),
    QT_TRANSLATE_NOOP("", "pixel geometry corrected at load: {details}"),
    QT_TRANSLATE_NOOP("", "pixel geometry: {details}"),
    QT_TRANSLATE_NOOP("", "HMI QUALITY flag {flag} is set: check the data quality"),
    QT_TRANSLATE_NOOP("", "invalid metadata: DSUN_OBS is not larger than the solar radius"),
    QT_TRANSLATE_NOOP("", "inconsistent metadata: RSUN_OBS {header}\" but asin(R/D) gives {computed}\" "
                          "({percent}% apart)"),
    QT_TRANSLATE_NOOP("", "mask ±1 px"),
    QT_TRANSLATE_NOOP("", "penumbra level ±{step}"),
    QT_TRANSLATE_NOOP("", "threshold ±{step}"),
    QT_TRANSLATE_NOOP("", "the quiet-Sun background is not radially symmetric on this image (it varies by {percent}% "
                          "across the disk after limb-darkening correction; HMI continuum: ~2%), so threshold areas "
                          "here are unreliable -- use an HMI continuum image"),
    QT_TRANSLATE_NOOP("", "umbra (MSH, as seen)"),
    QT_TRANSLATE_NOOP("", "umbra (MSH)"),
    QT_TRANSLATE_NOOP("", "Area < {level}"),
    QT_TRANSLATE_NOOP("", "Area ≥ {level}"),
    QT_TRANSLATE_NOOP("", "{area} Mm² off-limb"),
    QT_TRANSLATE_NOOP("", "GOES-{number}: {progress}"),
    # Import from Image
    QT_TRANSLATE_NOOP("", "The image is too large ({width} x {height} pixels)."),
    QT_TRANSLATE_NOOP("", "The image could not be read: {error}"),
    QT_TRANSLATE_NOOP("", "The image is too small to hold a spectrum."),
    QT_TRANSLATE_NOOP("", "An axis needs two points at different places."),
    QT_TRANSLATE_NOOP("", "A logarithmic axis needs values above zero."),
    QT_TRANSLATE_NOOP("", "The points of an axis need different values."),
    QT_TRANSLATE_NOOP("", "The values must rise or fall steadily along the axis."),
    QT_TRANSLATE_NOOP("", "Give the time as HH:MM or HH:MM:SS."),
    QT_TRANSLATE_NOOP("", "The colour bar is too small."),
    QT_TRANSLATE_NOOP("", "This image has no palette. Choose another colour scale."),
    QT_TRANSLATE_NOOP("", "The colour scale needs at least two colours."),
    QT_TRANSLATE_NOOP("", "Mark the plot area first."),
    QT_TRANSLATE_NOOP(
        "", "Nothing is left of the data. Check the plot area, the excluded areas and the colours."
    ),
    QT_TRANSLATE_NOOP("", "unknown image format"),
    QT_TRANSLATE_NOOP("", "Time must increase from left to right."),
    QT_TRANSLATE_NOOP("", "The plot area is too small."),
    QT_TRANSLATE_NOOP("", "The frequency axis reaches zero or below. Check its values and the plot area."),
    QT_TRANSLATE_NOOP("", "Files made from an image cannot be combined with files from a receiver."),
    QT_TRANSLATE_NOOP("", "These images have different intensity scales, so their files cannot be combined."),
    QT_TRANSLATE_NOOP(
        "", "This file was read from an image. The conversion to dB belongs to a receiver and cannot be used for it."
    ),
    # Update and Restart
    QT_TRANSLATE_NOOP(
        "", "The downloaded file is damaged: it does not match the checksum of the release. It was deleted."
    ),
    QT_TRANSLATE_NOOP("", "The disk image does not contain the app."),
    QT_TRANSLATE_NOOP("", "The signature of the new app is not valid."),
)

#: Fit results: a heading, then notes joined with semicolons.
NOTE_HEADINGS = (
    QT_TRANSLATE_NOOP("", "GCS refine: "),
    QT_TRANSLATE_NOOP("", "Shock refine: "),
)


def _pattern(template: str) -> re.Pattern[str]:
    # Splitting on the {names} leaves the fixed text at the even places.
    parts = re.split(r"\{(\w+)\}", template)
    return re.compile(
        "".join(f"(?P<{part}>.+?)" if index % 2 else re.escape(part) for index, part in enumerate(parts)),
        re.DOTALL,
    )


@lru_cache(maxsize=1)
def _patterns() -> tuple[tuple[re.Pattern[str], str], ...]:
    return tuple((_pattern(template), template) for template in BACKEND_MESSAGES)


def match_message(text: str) -> tuple[str, dict[str, str]] | None:
    """The sentence ``text`` was made from and the values in it."""
    for pattern, template in _patterns():
        found = pattern.fullmatch(text)
        if found is not None:
            return template, found.groupdict()
    return None


def _remember(function, text: str, shown: str, *arguments) -> str:
    """Let the text follow the language. Messages that differ only in their numbers are of one kind."""
    return remade(shown, lambda: function(text, *arguments), re.sub(r"[\d.]+", "#", text))


def backend_text(text: str) -> str:
    """A backend message in the language of the windows; unknown text comes back unchanged."""
    text = str(text or "")
    return _remember(backend_text, text, _translate(text)) if text else text


def _translate(text: str) -> str:
    if active_language() == DEFAULT_LANGUAGE:
        return text
    for heading in NOTE_HEADINGS:
        if text.startswith(heading):
            return tr(heading) + "; ".join(_translate(note) for note in text[len(heading):].split("; "))
    found = match_message(text)
    if found is None:
        return tr(text)
    template, values = found
    return tr(template).format(**{name: _translate(value) for name, value in values.items()})


def backend_parts(text: str, separator: str = " · ") -> str:
    """A backend summary of parts joined with ``separator``, each in the language of the windows."""
    text = str(text or "")
    shown = separator.join(
        "✗ " + _translate(part[2:]) if part.startswith("✗ ") else _translate(part) for part in text.split(separator)
    )
    return _remember(backend_parts, text, shown, separator)


def backend_sentences(text: str) -> str:
    """Several backend sentences joined with spaces, each in the language of the windows."""
    text = str(text or "")
    shown = " ".join(_translate(sentence) for sentence in re.split(r"(?<=\.)\s+(?=[A-Z])", text))
    return _remember(backend_sentences, text, shown)
