# e-CALLISTO FITS Analyzer (v3.4.0-beta)
A desktop application for visualizing, processing, and analyzing e-CALLISTO solar radio FITS data and other solar physics related data.

**Website: [ecallistoanalyzer.org](https://ecallistoanalyzer.org)**: downloads for Windows, macOS and Linux, the illustrated [user guide](https://ecallistoanalyzer.org/guide/), [tutorials](https://ecallistoanalyzer.org/tutorials/) and [how to cite the software](https://ecallistoanalyzer.org/citation/).

## Download

Every release is one tag on the [Releases page](https://github.com/SaanDev/e-Callisto_FITS_Analyzer/releases) with the installers of both the full app and Lite (`lite` in the name). For v3.4.0-beta, a pre-release (the latest stable release is v3.3.1):

| Platform | Full application | Lite |
|---|---|---|
| Windows 10 / 11 (x64) | `e-CALLISTO_FITS_Analyzer_v3.4.0-beta_Setup.exe` | `e-CALLISTO_FITS_Analyzer_v3.4.0-beta_Setup_lite.exe` |
| Windows 11 on ARM (ARM64) | `e-CALLISTO_FITS_Analyzer_v3.4.0-beta_Setup_arm64.exe` | `e-CALLISTO_FITS_Analyzer_v3.4.0-beta_Setup_lite_arm64.exe` |
| macOS 13 Ventura or later (Apple silicon) | `e-callisto-fits-analyzer_3.4.0-beta_macOS_arm64.dmg` | `e-callisto-fits-analyzer_3.4.0-beta_macOS_lite_arm64.dmg` |
| Debian, Ubuntu and derivatives (x64) | `e-callisto-fits-analyzer_3.4.0-beta_amd64.deb` | `e-callisto-fits-analyzer_3.4.0-beta_lite_amd64.deb` |
| Debian, Ubuntu 24.04 or later (arm64) | `e-callisto-fits-analyzer_3.4.0-beta_arm64.deb` | `e-callisto-fits-analyzer_3.4.0-beta_lite_arm64.deb` |
| Fedora, RHEL family, openSUSE (x64) | `e-callisto-fits-analyzer_3.4.0-beta_amd64.rpm` | `e-callisto-fits-analyzer_3.4.0-beta_lite_amd64.rpm` |
| Fedora, RHEL family (arm64) | `e-callisto-fits-analyzer_3.4.0-beta_arm64.rpm` | `e-callisto-fits-analyzer_3.4.0-beta_lite_arm64.rpm` |
| Any Linux (x64), AppImage | `e-callisto-fits-analyzer_3.4.0-beta_amd64.AppImage` | `e-callisto-fits-analyzer_3.4.0-beta_lite_amd64.AppImage` |
| Any Linux (arm64), AppImage | `e-callisto-fits-analyzer_3.4.0-beta_arm64.AppImage` | `e-callisto-fits-analyzer_3.4.0-beta_lite_arm64.AppImage` |

On Linux, the `.deb` is for Debian-based systems, the `.rpm` for Fedora, RHEL, Rocky Linux, AlmaLinux and openSUSE, and the AppImage runs on any distribution (`chmod +x`, then run it). The x64 packages need glibc 2.35 or newer and the arm64 ones glibc 2.39 or newer.

The full release notes are in [docs/release_notes/RELEASE_NOTES_v3.4.0-beta.md](docs/release_notes/RELEASE_NOTES_v3.4.0-beta.md).

## What's New in v3.4.0-beta

v3.4.0-beta is a test release of v3.4.0, released with **e-CALLISTO FITS Analyzer Lite v3.4.0-beta-lite** under the same tag. The update check in installed copies does not offer pre-releases, so download it from the Releases page to try it; once v3.4.0 is out, the beta's update check offers it. It opens every v3.3.1, v3.3.0 and v3.2.0 project.

### Several Type II events on one spectrum
- **Named analysis sessions.** The main window's **Analysis Sessions** panel holds one session per lane, each with its own maximum intensities and Analyzer fit, under any name you type (A1f, B2, Lane 3 harmonic ...).
- **Several band-splitting events** in one window, each choosing the named sessions of its upper and lower band, with the other events drawn faded while you pick.
- **Annotations** you choose (lane names, points and fits, a results box, the averaging intervals), its own **colormap**, and Save Plot of the active event or all events, as OriginPro-style graphs.
- **Data exports in Excel, CSV, TXT or JSON** from the band-splitting window and the Analyzer, one row per event.
- The **project report** has an analysis overview and a part for each session and event.
- The band-splitting window zooms while you pick points, shows UT times, and takes your own titles and axis labels. Section 13 below describes it all.

### Changed since the beta
The next version has a simpler band-splitting window with automatic or manual fitting, results for both the initial and the average shock speed, and errors, and a more accurate magnetic field: **B can differ from earlier versions**, and saved results stay as they are until you press **Calculate**. It can compare the results of all five density models, measure how much they depend on the picked points, and draw the radio shock and the CME on one height graph (**Analysis → Shock and CME Heights**). It can also rebuild a spectrum from a picture of it (**File → Import from Image…**). Its windows, and those of Lite, are also available in **Spanish and German** (**View → Language**), both as a beta. See the [draft v3.4.0 notes](docs/release_notes/RELEASE_NOTES_v3.4.0.md).

### Linux packages for more distributions
- Every Linux release now has a `.deb`, an `.rpm` and an **AppImage**, for x64 and arm64, of both the full app and Lite. The `.rpm` installs on Fedora, RHEL, Rocky Linux, AlmaLinux and openSUSE; the AppImage runs on any distribution without installing.
- The update check offers each copy the package type it was installed from.

## What's New in v3.3.1

v3.3.1 is a small update to v3.3.0, released with **e-CALLISTO FITS Analyzer Lite v3.3.1-lite** under the same tag. It opens every v3.3.0 and v3.2.0 project.

### Support the project
- A **♥ Donate** button sits beside **Cite this Software** on the main toolbar, and **About → Donate...** does the same. Both open the developer's [GitHub Sponsors page](https://github.com/sponsors/SaanDev/) in your web browser. If the browser cannot be opened, the app shows the link so you can copy it. Lite has the same button and menu item.

### Fixes
- **Polygon** and **Freehand lasso** areas measured with **Subpixel 4×4** boundaries in Solar Image Analysis failed with an error. They now work, and a boundary pixel counts by how much of it the shape covers, as it already did for ellipses and rectangles.
- Closing the app while an update is downloading now asks first. Stopping deletes the partial file; answering **No** keeps the download going.
- Installer names put `lite` and the processor after the version (for example `e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite_arm64.exe`). GitHub lists a release's files by name, so the full app's x64 installer now comes first and the update check in older copies downloads the right one. The update check's suggested file name follows the same names.

## What's New in v3.3.0

v3.3.0 ships with **e-CALLISTO FITS Analyzer Lite v3.3.0-lite**, the Rust build of the radio part of the app, under the same release tag. Solar Image Analysis is now **v1.8**. Windows on ARM and Linux arm64 get native installers for both editions.

### Solar Image Analysis v1.8: lengths and areas on the solar surface
- **Length and Area tools** (toolbar, beside Pan / Zoom, with a new **Surface** tab next to CME Tracking): measure filament lengths, sunspot areas and post-flare arcade areas on any on-disk image with a WCS (SDO/AIA and HMI, SOHO/EIT, STEREO/EUVI, GOES/SUVI).
  - **Length**: click along the feature and double-click (or press **Finish**) at the end. The polyline is deprojected onto the sphere as great-circle arcs; any part beyond the limb is measured in the plane of the sky and reported separately.
  - **Area**: draw a **Polygon** (click corners), **Freehand lasso**, **Ellipse** or **Rectangle**. On-disk pixels are corrected for foreshortening and reported in millionths of the solar hemisphere (MSH) and km²; off-limb pixels are given as an uncorrected plane-of-sky area.
  - **Undo Point**, **Finish** and **Clear Shape** edit the shape being drawn; `Esc` or a right click cancels it.
- **Threshold inside the shape**: measure the whole region, **Sunspot only: umbra / penumbra** (defaults below 0.6 and 0.9 of the quiet Sun), **Darker than** or **Brighter than** a level. Intensities are divided by a limb-darkening profile of the quiet Sun fitted over the whole disk, and the threshold always works on the frame's own data, even when a difference image is shown. Sunspot mode is the standard intensity-threshold method: a patch counts only if it is a real depression (its darkest pixel at least 0.10 below the penumbra level), so granulation is not counted, and dark thresholds ignore the sky and the outermost limb. **Min patch** drops isolated noise pixels, and **Tint pixels** shows what was selected.
- **Area method**: **Finite-distance** geometry (the default, following each pixel's line of sight from the spacecraft) or **Orthographic** for comparison with older catalogues; a **Limb cutoff** (μ ≥ 0.30 by default) whose excluded pixels are tinted red; and **Pixel centres** or **Subpixel 4×4** boundaries. The result card reports the status (valid, partial, invalid or a valid zero), the pixels left out and why, and a sensitivity range (mask ±1 px, threshold ±0.02).
- **Corrected or as seen**: the **Values** selector shows results, the table and the graph either corrected for curvature (the true size on the Sun) or as seen on the image. The CSV always holds both.
- **Table, tracking and export**: **Record** adds the measurement to a table (rows that share a name are one feature over time); **Track Frames** carries the shape across the sequence, optionally rotated with the Sun (**Rotate shapes with the Sun when tracking**, Howard synoptic differential rotation), and a graph plots the feature's length or area over time with a linear rate. The **Table** menu exports a CSV or a JSON file with full provenance. Shapes, records and settings are saved in the `.efaproj` project. Areas read about 1.4× NOAA/USAF region areas, which are known to underestimate (Meadows 2020, MNRAS 497, 1110); no scaling factor is applied.
- **Checked geometry**: the solar radius comes from the header's RSUN_REF and DSUN_OBS and is cross-checked with RSUN_OBS; a measurement is refused when they disagree. Every loaded frame's pixel size is checked against its image size (1024², 2048², 4096²): for sharp-limb images (HMI continuum, AIA 1700/4500) the limb is fitted from the pixels and compared with the header, and a stale header left from 2× or 4× binning is corrected. The verdict appears in the result card and the export.
- **North Up** (on by default; display options and the toolbar): frames stored rotated, such as raw HMI at about 180°, are turned north up on load, so the image, NOAA/HEK labels, the coordinate grid and the hover latitude/longitude all agree. Older projects reopen unrotated.

### Solar Image Analysis fixes
- Ruler, CME heights, lengths and areas on cropped frames and on headers without RSUN_OBS (common for STEREO and GONG crops) now use the radius derived from the observer's distance instead of a fixed 960″, which made lengths 4–8% and areas 9–26% too large.
- Measurements on rotated frames now account for the image rotation (CROTA / PC matrix), so centroids and latitude/longitude no longer land in the mirrored hemisphere.
- PFSS open-field boundaries no longer vanish on AIA frames, whose solar sphere (RSUN_REF) is slightly larger than 1 R☉.
- The details drawer under the image can be dragged taller, and maximising and restoring the window no longer leaves it unable to shrink.
- **Export Plot** saves the frame on screen again. With hardware acceleration on (the default) the exported file held only the empty background, because the export copied the screen of an OpenGL canvas. It now draws the plot into the file: the displayed frame with its colormap, contrast, scale, difference mode, zoom or crop, colorbar, grid, labels and overlays, as PNG, TIFF or JPG at screen resolution or as PDF and SVG with vector axes. SVG export works again, and the project report's current frame and the SunPy Multi-Mission Explorer's Export Plot are fixed the same way.

### Choice of FITS server in the downloader
- A **Server** selector above the e-CALLISTO downloader's tabs chooses where every tab finds and downloads FITS files: **e-CALLISTO** (the default) or **Astrodoncel**. The choice is remembered, and changing it keeps your dates and time windows, clears the previous server's results and reloads the station lists.
- When the selected server fails, the error names it and a **Retry** button appears; the app never switches servers by itself. An open preview names the server its files came from.
- Files of the same name from the two servers are cached separately (Astrodoncel's under `sources/astrodoncel`), every new download is checked to be a complete, readable FITS file before it is cached, and extending an imported observation's timeline continues on the server it came from.
- Lite has the same selector, and takes over the full app's choice when it imports the full app's settings.

### Native ARM64 builds for Windows and Linux
- Windows 11 PCs with an ARM processor get installers of their own for the full app and Lite (`_arm64` in the name), which run natively instead of under x64 emulation. The ARM64 installer installs over an x64 copy of the same edition.
- In the full app on Windows on ARM, CME movies from the SOHO/LASCO CME catalog open in the web browser instead of the app's movie window, because PySide6 for Windows on ARM does not include Qt WebEngine. Everything else is the same as on x64.
- Linux arm64 machines get `.deb` packages for both editions. The full app's arm64 package needs Ubuntu 24.04 or later, because PySide6 ships Linux ARM64 builds only for glibc 2.39 and newer.
- The update check knows which processor it runs on: on Windows and Linux an x64 copy is offered the x64 installer and an ARM64 copy the ARM64 one, in both editions. A Windows on ARM PC running the x64 build under emulation keeps being offered x64 installers; install the ARM64 one once by hand to switch.

### Other fixes
- Exported figures are saved in the format you chose. Default file names come from plot titles that often hold a FITS file name, and a name such as `…_02.fit-Background Subtracted` looked to the save dialog as if it already had an extension, so the export failed. The name in the dialog now ends in the chosen format, and any other ending gets that format's extension added. This covers Export Figure, the Event Figure, the Geomagnetic Response figure and Lite's figure exports.

## What's New in v3.2.0

### One project for every window
- **A single `.efaproj` file** now holds the radio analysis, the Solar Image Analysis frames and measurements, and the GCS CME fits; a project may hold any of them on its own. **Open Project** reopens every window the project needs, and `Ctrl+S` in the main, Solar Image Analysis or GCS window saves the same project.
- **Link or embed:** **Save Project As** asks whether to *link* the solar and GCS images (a small file that refers to them on this computer; missing frames are fetched from the archive again) or *embed* them (a portable file, sized in the dialog, that opens anywhere, even offline).
- **Robust reopening:** a part that cannot be read is skipped and named, and the rest opens. Solar measurements are matched to reloaded frames by observation time. Reopening the project that is already open works while its frames are on screen. A built overlay composite (such as the AIA Sun in the LASCO occulter) is rebuilt once the frames are in.
- **Old sessions:** a v3.1 `.ecsolar` Solar Image Analysis session opens as a new, unsaved project. **Projects saved by v3.2 cannot be opened by v3.1.**

### What the event did at Earth, and around it
- **Geomagnetic Response** (*Solar Events → Geomagnetic → Geomagnetic Response…* and a sidebar card): Kyoto Dst with SYM-H, GFZ Kp by NOAA G level, the IMF, solar-wind plasma, Ey, β, Mach and AE/AL/AU from one day before the event to seven days after (editable), on one UTC axis. OMNI data are time-shifted to the bow shock; where OMNI is not yet published, DSCOVR or SWPC real-time L1 data stand in and are labelled so. DONKI shock arrivals at Earth, storms and their linked CMEs are marked. The card summarises the Dst minimum (and how long after the event), the Kp maximum and G level, the lowest Bz, the fastest wind and the storm class. Export the figure (OriginPro style) or a CSV with the provenance of every value. The event is the loaded data's start, a burst-list row or a downloader day or file; **Use loaded data** goes back.
- **Event Context Strip** (*View → Event Context Strip*): GOES flares, CDAW CMEs, NASA DONKI events and e-CALLISTO bursts as lanes above the spectrum in both renderers, with hover details, "n more nearby" counts, a per-day disk cache and a (!) mark on a lane whose catalog is incomplete.
- **Event Figure composer** (*File → Export As → Event Figure…*): one publication figure of the whole event — image thumbnails (from the Solar Image Analysis or GCS window when loaded, else Helioviewer), the spectrum, SWAVES, GOES X-rays and protons, the catalog lanes and the geomagnetic block — at journal column widths, with a live preview.
- **Fetch Event Context Automatically** (*Solar Events* menu, on by default): turn it off and nothing is downloaded on your behalf until you press **Refresh**, **Refresh Event Context** or generate a report.

### Project reports that tell the story
- The PDF opens with an **Event Story**: a headline and chain (flare → radio burst → CME → shock at Earth → storm), the event-chain graphic, key numbers, four short chapters, a timeline of every milestone, the event overview and geomagnetic figures, and sources and caveats. Pieces are matched by timing and DONKI's links, and the story says when they do not fit.
- New **Solar Image Analysis** and **GCS CME Fitting** sections, and reports for projects without a radio spectrum.

### Solar Image Analysis
- **Product choice:** *FITS · full resolution*, *FITS · reduced size* (SDO; the AIA synoptic 1024² archive needs no e-mail) or *JP2 · quicklook* — Helioviewer JPEG2000 for AIA, HMI, EIT, LASCO and STEREO EUVI/COR1/COR2, listed in seconds and a few hundred kilobytes a frame. JP2 frames are labelled as not calibrated, and photometric tools are disabled for them.
- **Honest progress:** bytes, speed and time remaining for every source, a busy bar with a reason while nothing can be measured, and **Stop** that also cancels a JSOC staging wait.
- **AIA 193 Sun in the occulter:** one tick fills each LASCO C2/C3 frame's occulted centre with the nearest AIA 193 Å image, at true scale and with its corona. Composites are blended live on every draw, so colormap, contrast, scale, NRGF and running/base difference keep working, with a separate AIA colormap.
- **Movies** play north up and carry a frame label stripe (instrument, UTC time, difference mode).

### Also
- **Reset All** returns the app to its start-up state, asking to Save / Discard / Cancel when there are unsaved changes.
- Catalog days that an archive could not answer for yet (an unpublished CDAW month, a failed DONKI service) are asked for again instead of being cached as empty.

## What's New in v3.1.0

### Radio burst analysis

- **Automatic ridge tracking:** the Maximum Intensities window has a **Track Ridge** button that follows the burst's peak frequency column by column, instead of taking the brightest channel at every time. It starts from the brightest point of the burst, or from a point you click with **Pick Start**, and looks only a few channels around where the ridge was in the previous column. It bridges short dropouts, stops once the signal has stayed in the noise, and refines each peak to sub-channel frequency. A channel that is bright for most of the file is treated as RFI and is not chosen as the start. The tracked points replace the per-column maxima, so outlier removal and **Analyze Burst** work on them as before, and **Edit → Restore Per-Column Maxima** brings the originals back. The search window, threshold, allowed gap and a "drift to lower frequency only" option are under **Analyze → Ridge Tracking Settings…**.
- **Selectable power-law time origin (t₀):** the Analyzer fits f = a·(t − t₀)^−b, with t₀ chosen next to **Best Fit**: **File start** (the default, and the previous behaviour), **Burst onset** (one sample before the first point) or a **Custom time**, entered in UT when the file's start time is known. Without it, the fitted exponent, drift rate and shock parameters depend on where the file happened to start. Changing t₀ re-runs the fit, and the graph keeps its usual time axis.
- **Choice of coronal density model:** shock heights and speeds can use **Newkirk** (the default, with unchanged results), **Saito**, **Leblanc**, **Baumbach–Allen** or **Mann**, each with the 1–4 fold multiplier. A comparison table under the shock parameters lists the initial and average shock speed and height from all five models side by side, with the selected model in bold. The non-Newkirk models are evaluated between the photosphere and 1 AU, and a frequency a model cannot reach there is shown as "—" instead of an extrapolated height. The chosen model and t₀ are saved in projects, named in the project report, and added as the last two columns of the Excel export.

### Opening files

- **Drag and drop:** drop FITS files or an `.efaproj` project anywhere on the main window, including onto the plot. One FITS file opens on its own; several are combined exactly as with **File → Open**.
- **Recent Files and Recent Projects:** **File → Recent Files** reopens the last ten FITS selections, and **File → Recent Projects** the last ten projects. A combined set is remembered as one entry and combined again when reopened. Each list has its own Clear action, and an entry whose file has since been moved or deleted is removed with a message when chosen.

### GCS fitting

- **Multi-view GCS CME and shock fitting:** reconstruct the CME flux rope from synchronized SOHO/LASCO and STEREO images, and fit its outer shock separately with a spheroid or ellipsoid. Each model keeps its own front points, recorded fits, height–time series and CSV export. The fitting window includes playback, focus layouts, image-difference modes and recorded-shell overlays.
- **Staged fit refinement:** **Refine fit** (`Ctrl+R`) now starts with just two front points, refining the height first. More points and suitable viewpoint separation allow direction and shape parameters to be fitted. For GCS, four points in two separated views add longitude and latitude; tilt, half-angle and thickness follow, reaching all six parameters at seven points. The status bar names the fitted parameters and shows how many more points are needed for the next stage. Shock refinement follows its own sequence of height, direction and shape parameters.
- **Viewpoint snapshots and height–time graphs:** export PNG, PDF, EPS, SVG, TIFF or JPG figures with a white background. Viewpoint exports include the displayed images, model wireframes, front points and observation captions; height–time graphs include the selected fit and kinematic results. Images are rendered from the data, fixing blank exports from hardware-accelerated panels.
- **GCS movies:** export the event sequence as GIF or MP4 with the recorded shells shown during playback. Movie exports restore the current time, working models, refinement results and front points afterward.
- **Detailed fitting reports:** export a PDF containing the current viewpoints, viewing geometry, recorded fits with their source images and parameters, and linear, quadratic and cubic height–time fits where supported by the available measurements. Reports include kinematic comparisons, uncertainties, method limits and references, and restore the working state after export.

### Background subtraction

- **Separate background-subtraction controls:** choose **Mean**, **Median** or **Median (dB)** independently of the live display thresholds.
- **Repeatable processing:** reapplying subtraction starts from the raw data, so changing methods replaces the previous result without stacking corrections.
- **Live display thresholds:** adjust the color-scale limits independently after subtraction; threshold changes do not clip the data.

## Also included in v3.1.0

v3.1.0 also includes these archive, instrument, visualization and solar-image analysis capabilities:

### Working a burst across the archive, without leaving the plot
- **Timeline panel:** a loaded dataset now knows which station, focus codes and observation times it came from, and the sidebar's **Timeline** section lists them. **◀ Previous** / **Next ▶** fetch the adjacent 15-minute observation and time-combine it into the spectrum in place, one to eight steps at a time. Following a type II from its onset no longer means going back to the downloader and re-importing every file.
- **Kept work, kept processing:** annotations, the ruler measurement and drift picks survive an extension, and their time coordinates shift with the axis when an earlier observation is prepended, so they stay on the feature they were placed on. The background subtraction and RFI cleaning that were active are re-derived over the longer array rather than dropping the view back to Raw, and the threshold display limits carry over unchanged.
- **Trim and undo:** **Trim Start** / **Trim End** walk the dataset back, falling through to a plain single-file load at one segment, and both extension and trimming are a single **Ctrl+Z** away — arrays, source list and annotations together.
- **Local first, then the archive:** the adjacent observation is looked for among the loaded file's siblings on disk before any request is made, so a set already downloaded extends with no network at all. Day listings are cached per session, and adjacent files can be prefetched in the background.
- **Available-or-not, up front:** the panel says why a direction is unavailable — end of the archive day, or a timestamp that supplies only part of the focus set — instead of failing on the click.

### Linear and logarithmic frequency axis
- **New Axis section** in the sidebar switches the dynamic spectrum between **Linear** and **Log**. A logarithmic frequency axis spreads the decametric end of the band, where type II and type III bursts spend most of their drift, and makes a harmonic pair sit at a constant separation.
- Both renderers are supported. The matplotlib canvas warps the image under `set_yscale("log")`, so every coordinate stays in MHz; the hardware canvas re-samples the rows onto a uniform log grid, because its image is placed with a plain rectangle and cannot warp — but its public interface stays in MHz, so annotations, the ruler, light-curve picks and drift points behave identically in both scales.
- Ticks are anchored to the decades and labelled in MHz — 20, 30, 40, 50, 60, 70, 80 across a 20–80 MHz band; 50, 70, 100, 200, 300, 500, 700 across 45–870 — thinning as the span widens and falling back to round numbers over a band too narrow to hold one decade subdivision.
- The STEREO/SWAVES panel keeps its own native logarithmic axis in both modes, and the choice is remembered between sessions.

### Downloader organised around what is actually there
- **Grouped by focus code:** a day's files are listed per focus code rather than as one flat list, so which receivers covered an event is visible at a glance.
- **Previews that combine:** selecting several files previews them the way they would import — greedily combined where the set is combinable in time, in frequency, or both, and as separate panels where it is not.
- **A real cache:** previewed and downloaded files are kept in a persistent on-disk cache, so re-previewing, importing or extending never fetches the same file twice.

### Unified merging, and direct import from the multi-station view
- **Time × frequency in one step:** a complete grid of timestamps and focus codes now merges in a single operation — each timestamp frequency-combined, then the results stitched in time — with the gap-fill and overlap policy carried through, instead of requiring two passes.
- **Direct import from the multi-station event search:** a compatible selection found across stations can be imported straight into the main window, combining time-only, frequency-only or time + frequency automatically. The comparison workspace now opens only through the explicit **Compare** action, instead of appearing whenever a download finished.

### Solar Image Analysis (v1.6 beta)
- **PFSS coronal magnetic field modelling:** extrapolate the coronal field from a photospheric magnetogram and draw it straight onto the AIA disk, so modelled loop topology and coronal-hole boundaries can be compared against what the image actually shows. The **Potential Field (PFSS)** sidebar card solves the current-free field between the photosphere and a source surface (2.5 R☉ by default, adjustable), then traces field lines and classifies them: **open** lines reaching the source surface are coloured by the sign of the radial field at their footpoint — red outward, blue inward — while **closed** loops are drawn quieter beneath them, and the open-field regions can be outlined as the model's coronal holes.
  Four boundary conditions are supported. *GONG synoptic* is ground-based, updated daily and needs no registration — the usual choice. *HMI synoptic* is SDO's own, so it matches AIA instrumentally; searching JSOC is free, but downloading stages an export there and needs a registered e-mail, and the series is published about one Carrington rotation behind. *GONG ADAPT* runs a flux-transport model that estimates the unobserved far side instead of leaving it weeks stale, usually improving open-field predictions; one file holds 12 realizations. A *local FITS file* can also be supplied, and plate-carrée maps are reprojected to equal-area automatically. Downloads are cached, so changing a model parameter and re-solving does not fetch again.
  Seeds can be placed on a uniform grid, restricted to the current crop, clicked directly on the disk, or confined to open-field regions — a two-pass trace that shows coronal-hole connectivity without closed loops dominating the picture. Stepping through a sequence re-projects the same solution onto each frame rather than re-solving, which is correct: a synoptic magnetogram is valid across the rotation while the observer's view changes frame to frame. **Near side only** is on by default, because a field line rooted on the far side is not hidden once it rises above the limb and would otherwise be drawn as an arc outside the disk with no visible footpoint.
  **Diagnostics…** opens a four-panel audit: the input magnetogram with its provenance, the radial field at the source surface with its neutral line — where the heliospheric current sheet leaves the model, and its most directly checkable prediction — the open/closed footpoint map in Carrington projection, and the solution statistics including open flux and open-area fraction. A solve takes a few seconds and runs in the background.
  Because AIA carries no magnetic field information, the boundary condition is always a *synoptic* map assembled over a full solar rotation: the model therefore describes the global field *around* an observation rather than the instantaneous field, and the card shows how far the map's date sits from the displayed frame. PFSS needs the optional `sunkit-magex` package; without it the card stays visible but disabled and shows the install command.

- **Calibration level selection:** SDO/AIA series can be requested at level 1 or level 1.5, and GOES/SUVI at level 1b or level 2, with locally-prepared levels distinguished from archive-served ones.
- **Differential-rotation compensation:** a selected region can be pinned to the rotating solar surface across a multi-hour sequence in either of two modes — *track*, which moves the cut-out window and leaves the pixel values untouched for photometry and light curves, or *reproject*, which resamples every frame onto the reference-time grid so foreshortening is corrected and differencing is meaningful.
- **GCS CME Fitting — multi-view CME reconstruction:** open **Analysis → GCS CME Fitting…** from the main analyzer or Solar Image Analysis window. The selected UTC event/frame follows into new and reopened fitting windows. Three independently loaded Helioviewer JPEG2000 channels share one Graduated Cylindrical Shell, using the published geometry also implemented by [PyThea](https://www.pythea.org/en/docs/geometrical_models.html). The panels default, left to right, to STEREO-B COR2, LASCO C2 and STEREO-A COR2 for every event; after STEREO-B was lost in 2014 the left panel keeps STEREO-B COR2 and reports that it has no data, and any channel can still be switched by hand. Set the event range, adjust individual channel ranges if needed, and **Load all**. Every panel opens in running difference: the first image of each channel is differenced against the archive frame just before its range, and is shown explicitly as raw only when no earlier frame exists. A shared timestamp selects each channel's nearest image; captions show actual UTC times, offsets and difference-reference times. The shell is drawn in every view; **Max time offset** excludes images too far from the shared time from the fit (default 5 minutes; choose an appropriate limit for the CME's evolution). Changing a source or range invalidates old images and pending results. Clicked points follow their actual image and return when revisited.
  The **File, Event, View, Fit and Help** menus provide UTC navigation, playback, image modes, equal/focus layouts, zoom reset, overlay toggles, refinement, recording and exports. Six sliders with numeric entry control the shared model. Height is the leading edge's distance from Sun centre; intrinsic face-on and edge-on widths include the shell thickness. Trace the same ejecta front in independent views (GCS is a flux-rope model, not a shock model), align the shell manually, then use **Refine fit** for a local geometric adjustment. Empty, nearly coincident and nearly opposite viewpoints do not independently constrain direction. Formal errors are withheld when the local solution is unreliable, and become invalid after the model or observations change. [Reconstruction uncertainty](https://arxiv.org/abs/2302.00531) also includes front identification, timing and model assumptions; small residuals do not establish accuracy.
  **Commit GCS** records the fit and actual observation provenance. Repeated image combinations cannot masquerade as independent height–time samples. Double-click a recorded row to revisit its model; moving to a different event archives earlier fits in memory. Stepping forward or back, dragging the time slider and playback all draw the recorded shells: each fit on its own images, interpolated in time between recorded times (a display, not a fit) and held beyond the first and last; a model with nothing recorded keeps its sliders, so commit before stepping away. **Undo point** (Ctrl+Z) removes the front point clicked last in any panel, and the **Banner** toggle (B) hides the information banner across the top of each image. Kinematics are model-dependent radial estimates. Export **CSV** for the active numerical series, **JSON** for current/recorded/archived parameters, points and observation provenance, viewpoint snapshots and height–time graphs in **PNG/PDF/EPS/SVG/TIFF/JPG**, **GIF/MP4** movies, or a **PDF fitting report**. JSON is an analyzer analysis export, not a PyThea session file. **Help → Fitting workflow** explains the process and its limits.
  **Shock fitting:** choose **Edit: Shock** to fit the shock the CME drives — its faint outer envelope — with a spheroid or ellipsoid, drawn in every view alongside the GCS shell in its own colour. Parameters follow PyThea's convention exactly: apex height, κ = b/(height − 1 R☉), signed eccentricity ε (positive stretches the shock radially, negative flattens it) and, for an ellipsoid, α = b/c and a tilt about the radial axis; the centre distance and semi-axes are shown and exported under PyThea's names. Click the shock front and **Refine fit** pulls the model's exactly computed projected outline through the points in every view. With fewer than three views ε and tilt are weakly constrained, and an ellipsoid's shape parameters trade off — prefer a spheroid. Front points, recorded fits, kinematics, CSV (`cme_shock_fit.csv`), stepping and playback are kept separately for the shock, and the JSON export (schema 2) adds a `shock` section without changing the GCS keys.

- **Circle Fit — CME tracking for on-disk eruptions:** a new measurement tool for events near disk centre, where the front expands as a growing circle instead of marching outward from the limb, and a single leading-edge click has no well-defined origin to measure from. Click three or more points along the front and the least-squares circle is fitted and redrawn live from the third click on; **Commit Circle** (`Ctrl+Return`) records the frame and steps to the next, so a whole sequence is measured with one arc per frame. The CME is modelled as a uniformly expanding sphere resting on the solar surface, so its height from Sun centre is 1 R☉ plus the fitted circle's *diameter* (h = 1 R☉ + 2r); the sequence yields a height–time plot with speed and acceleration — with the fitted radius and the leading-edge distance from disk centre kept alongside it for comparison against a conventional height–time track.
- **A circle fit that survives a short arc:** the fit is Taubin's rather than the usual algebraic one, which is biased toward small radii on exactly the partial arcs a dome front gives, and it works in helioprojective arcsec so the front stays a circle even where the plate scale differs between the two axes. The panel warns when the clicked arc is too shallow to constrain the radius. **Lock centre** freezes the centre once the dome has settled and fits the radius alone. Circles, the clicked arcs and the lock state are all saved with the analysis (in v3.2, in the `.efaproj` project).
- **Higher-order kinematics with error bars:** a **Fit** dropdown under the tracking table fits the height–time track as a line, a parabola or a cubic, and re-fits the points already on the plot when it changes. Linear reports one speed, with the acceleration taken from a companion quadratic fit as the CDAW CME catalogue does; the curved fits report the speed at *both ends* of the track, because an accelerating eruption has no single speed, and cubic adds the jerk. Every value carries a 1σ uncertainty propagated from the fit covariance, so the correlations between polynomial terms sit in the error bar instead of being assumed away — and the error is reported as unavailable, rather than as zero, when the fit has no degree of freedom left to estimate the scatter from. The chosen order travels with the session, since reopening a cubic analysis as a straight line would quietly change every speed it reports.

### Interface
- **Collapsible sidebar sections** in both the main window and Solar Image Analysis. Each section is a card with a clickable header; expanded and collapsed state is remembered between sessions, and section contents were pared back so controls are readable rather than stacked.
- The **Solar Image Analysis** menu entry is now just that, instead of carrying its instrument list, and **Type II Band-splitting** is no longer marked experimental.

### Performance
- The compute backend integration was reworked and the deprecated compute kernels removed. Accelerated paths remain opt-in where they were measured to help; on this class of hardware the algorithmic wins — single-sort row quantiles, lookup-table colour mapping, and segment reductions — carry the improvement.

---

## ✨ Current Feature Highlights

### Dynamic spectrum workflow
- Load `.fit`, `.fits`, `.fit.gz`, and `.fits.gz` files, including datasets combined across time, frequency, or both dimensions. Drop files or a project onto the window, and reopen earlier work from **File → Recent Files** and **File → Recent Projects**.
- Load ARTEMIS-IV (Thermopylae, Greece) `ARTLOOK` files directly: the hours-based UT time axis is converted on load, intensities are labelled and scaled as ADC counts with the ASG's own 58.51 counts/dB conversion, and the observation opens background subtracted because the receiver's channel gains span more than an order of magnitude.
- Rebuild a spectrum from a picture of it, such as an archive quicklook or a figure in a paper, with **File → Import from Image…**, and analyse it like any other file (see section 2). Lite can do this too.
- Extend a loaded dataset in place from the sidebar's **Timeline** section: fetch the previous or next observation from disk or the archive, time-combine it into the spectrum without leaving the plot, trim from either end, and undo any of it. Annotations, the ruler measurement and drift picks keep their place, and the active background subtraction and RFI cleaning are re-derived over the longer array.
- Switch the frequency axis between **Linear** and **Log** from the sidebar's **Axis** section, with decade-anchored ticks labelled in MHz and identical behaviour in the software and hardware-accelerated renderers.
- Download and analyze e-CALLISTO and Learmonth Station radio data, including Learmonth chunk conversion to FIT format for the main Analyzer, with e-CALLISTO files fetched from the e-CALLISTO or Astrodoncel server.
- Use hardware-accelerated plotting with live cursor readouts, rectangular zoom, lock/unlock navigation, and **Edit → Reset to Raw** controls.
- Subtract the per-channel background from the sidebar's **Background Subtraction** section with **Mean**, **Median** or **Median (dB)**; it is always computed from the raw data, so re-applying replaces the result instead of stacking.
- Adjust the contrast live with high-resolution threshold sliders that set the color-scale limits only (the data are never clipped), value readouts, optional signed-log scaling, dB or Digits/ADU display modes, and graph-property controls.
- Apply the **Raw FITS Percentile (5-98%)** noise-clipping preset from **Processing → Presets** for a fast starting display range on raw FITS files.
- Inspect FITS headers from the **View** menu, customize titles and labels, and export publication-ready figures from the current analysis view.
- Generate project report PDFs that open with the event's story and summarize the loaded dataset, processing state, analysis outputs, solar-context plots, Solar Image Analysis and GCS work, and report-ready figures.

### Processing and analysis
- Apply deterministic RFI cleaning with preview/apply/reset controls for median smoothing, hot-channel masking, masked-channel repair, and percentile clipping.
- Isolate radio bursts with lasso masking aligned to the rendered spectrum path, extract maximum intensities or track the burst ridge automatically, remove outliers manually or automatically, run best-fit / shock-parameter analysis, and perform Type II band-splitting analysis for magnetic-field estimates from noise-reduced data.
- Fit the burst drift with a selectable power-law time origin (t₀), and derive shock speed and height from the Newkirk, Saito, Leblanc, Baumbach–Allen or Mann density model, with all five compared side by side.
- Plot one or more light curves on top of the dynamic spectrum by entering a frequency or clicking directly on the plot, with configurable color, width, opacity, labels, and line style.
- Combine frequency bands with improved gap-filling and overlap-handling options before importing the merged spectrum.
- Keep polygon, line, and text annotations inside the accelerated view, with editable text styling and project persistence.
- Save and reuse processing presets, optionally choose a default preset for future FITS loads, reopen restored analysis sessions, and run batch processing for folder-based FIT/FITS exports.

### Solar-event context tools
- Open standalone viewers for GOES X-ray flux, GOES SEP proton flux, SOHO/LASCO CME catalog data, Kyoto Dst, and GFZ Kp.
- See the event's geomagnetic response (Dst/SYM-H, Kp, IMF, solar wind, AE) from a day before to a week after, with DONKI shock arrivals and storms marked, in a sidebar card and a full window.
- Show GOES flares, CDAW CMEs, NASA DONKI events and e-CALLISTO bursts as lanes above the spectrum, and compose one publication figure of the whole event.
- Overlay GOES XRS curves directly on the main spectrum with automatic legacy/modern GOES fallback and flare-class guides.
- Analyze SDO/AIA images from **Analysis -> Solar Data Analysis** with crop, difference, active-region, composite, and movie export tools.
- Measure a CME frame by frame in the Solar Image Analysis window with a ruler, intensity profiles, region statistics, leading-edge height–time tracking, and circle fitting for on-disk domes — reporting linear, quadratic or cubic kinematics with a 1σ error on every speed and acceleration.
- Measure filament lengths and sunspot or arcade areas on the solar surface, corrected for curvature, with sunspot umbra/penumbra thresholds, a results table, tracking over time and CSV/JSON export; frames are shown north up.
- Reconstruct CME flux ropes and shocks in **Analysis → GCS CME Fitting…**, refine against clicked fronts, record each model over time, and export figures, movies and fitting reports.
- Extrapolate the coronal magnetic field with a PFSS model from GONG, HMI, ADAPT or a local synoptic magnetogram, and overlay open and closed field lines and coronal-hole boundaries on the AIA disk, with a four-panel diagnostics window for the source-surface field and solution statistics.
- Explore external archives with the SunPy Multi-Mission Explorer for SDO, SOHO, STEREO-A, and GOES products.
- Load STEREO/SWAVES space-based dynamic spectra (2.6 kHz - 16 MHz) below the CALLISTO spectrum on a shared time axis, and follow a burst out of the ground-based band into the interplanetary medium.
- Blend SDO, STEREO, and SOHO (EIT, LASCO) frames into one multi-instrument coronagraph composite that runs continuously from the disk out to the outer corona, or fill LASCO's occulter with the AIA 193 Å Sun in one click.
- Download solar images as full-resolution FITS, reduced-size FITS or fast JPEG2000 quicklooks.
- Sync the current analyzer time window across supported solar-event windows for faster cross-comparison.

### Reproducibility and support
- Save the whole analysis — radio, Solar Image Analysis and GCS fitting — as one `.efaproj` project with linked or embedded images, and recover recent autosave snapshots.
- Export processed FITS files, provenance reports (Markdown + JSON), and analysis logs (CSV + TXT).
- Generate diagnostics ZIP bundles for bug reports and open a prefilled GitHub issue draft from inside the app.
- Use the built-in citation dialog to copy the recommended citation or BibTeX entry, and check for newer GitHub releases from the app.
- Support development through the **♥ Donate** button (GitHub Sponsors).
- Install on Windows (x64 or ARM64), macOS 13 or later on Apple silicon, and Linux (x64 or arm64) as a `.deb` (Debian, Ubuntu), an `.rpm` (Fedora, RHEL family, openSUSE) or an AppImage (any distribution); the update check offers the installer for your processor and package type.

---

## 📘 User Guide

This guide explains how to use the main features of the **e-CALLISTO FITS Analyzer**, including dynamic spectrum visualization, live noise reduction, annotations, burst isolation, drift estimation, maximum intensity extraction, best-fit analysis, Type II band-splitting analysis, FITS export, the e-CALLISTO and Learmonth radio downloaders, and the built-in CME, GOES, SEP, Dst, Kp, and SunPy modules.

---

# 1. Main Interface

After launching the application, the main window opens with tools for loading FITS files, adjusting thresholds, selecting colormaps, isolating bursts, navigating the spectrum, and performing scientific analysis.

The main functions are available through a compact **icon toolbar** for quick access and a clean layout.

---

# 2. Loading a FITS File

You can load:

- **Compressed FITS:** `*.fit.gz`, `*.fits.gz`
- **Uncompressed FITS:** `*.fit`, `*.fits`

This supports observers who work directly with uncompressed raw data.

Choose **File → Open** or click the **Open** icon on the toolbar.  
The dynamic spectrum appears immediately.

Other ways to open data:

- **Drag and drop:** drop FITS files onto the main window, including onto the plot. One file opens on its own; several are combined the same way as a multi-file **File → Open**. Dropping an `.efaproj` project opens the project. Other file types are refused.
- **File → Recent Files:** reopens one of the last ten FITS selections. A combined set is one entry and is combined again when reopened; hover over an entry to see its files. An entry whose files are no longer available is removed from the list with a message. **Clear Recent Files** empties the list.

If the current work has unsaved project changes, you are asked whether to save them first, as with **File → Open**.

### Import a Spectrum from an Image

For observations that exist only as a picture, choose **File → Import from Image…**, drop one PNG, JPG, GIF, TIFF or BMP on the main window, or paste a screenshot.

1. **Plot Area:** check the box that the app draws round the data. **Add Band** joins bands drawn above each other; **Exclude Area** leaves out labels and insets.
2. **Axes:** type the values of two ticks for each axis, as printed in the picture. The app finds the ticks but does not read the numbers. The frequency axis can be linear or logarithmic.
3. **Intensity:** use the colour bar, the palette, a known colormap or the brightness. With two values from the colour bar the data have its unit; otherwise the intensity is relative, from 0 to 255.
4. **Observation:** give the station and the date. Without a date, the GOES, CME and other event tools stay off.

**Convert and Open** writes a FITS file beside the picture and opens it. It needs two values for each axis; the line beside the button says what is still missing. **Save Layout…** keeps the settings for the next picture of the same kind.

The file opens with the colours and the range of the picture, as the colormap **From Image** in **Graph Properties**. If the picture was saved after background subtraction, do not subtract the background again.

These files are marked as read from an image in the title, the header and the reports. dB, Median (dB) and archive stepping are off for them, and they cannot be combined with files from a receiver.

**Limits.** Where a strong lane reaches the end of the colour scale, its true peak is lost, and shock speeds can be 10% off or more; the app warns about it. Drift rates of fast Type III bursts are approximate, because a 15 minute quicklook has about 0.7 s per pixel. Tilted scans are not corrected, and a PDF page must be saved as an image first. The [v3.4.0 notes](docs/release_notes/RELEASE_NOTES_v3.4.0.md) give the comparison with real FITS files.

---

# 3. Noise Reduction (Background Subtraction and Live Threshold Scrollbars)

Noise reduction is two separate steps in the left sidebar:

1. **Background Subtraction** — pick **Mean**, **Median** or **Median (dB)** and click **Subtract Background**. The result is always computed from the raw data, so switching method and clicking again replaces it. Median (dB) converts to dB above the per-channel median (the Plotutil recipe, matching batch processing).
2. **Noise Clipping Thresholds** — the sliders set the color-scale limits (Vmin / Vmax) **live** without pressing Apply. They change the contrast only; the data are never clipped.

Features:

- High-resolution lower and upper threshold sliders for smoother Vmin / Vmax adjustment
- Live threshold readouts next to each slider for quick feedback while dragging
- Optional **Logarithmic Threshold Scale** checkbox for finer control near zero
- Per-channel mean, median, or median (dB) background subtraction for both single-band and frequency-combined plots
- **Processing → Presets → Raw FITS Percentile (5-98%)** sets the threshold limits from the distribution of the data currently shown
- Saved processing presets can be applied manually or selected as the default preset for future FITS loads
- Dynamic spectrum refreshes automatically
- No data are lost when switching x-axis units (seconds ↔ UT)

### RFI Cleaning Toolkit (Processing → RFI Cleaning)

RFI cleaning applies a deterministic pipeline to 2D dynamic spectrum data (**frequency × time**).  
Use **Preview** to inspect results first, then **Apply** to commit.

Processing steps:

1. 2D median smoothing with **Kernel (freq) × Kernel (time)**.
2. Hot-channel detection using a robust Z-score from each channel's level + variability.
3. Masked-channel repair by replacing flagged channels from neighboring channels.
4. Per-channel upper percentile clipping (high outliers only; low side preserved).

Parameter guide:

- **Kernel (time)**: median window along time. Higher values suppress short spikes more, but can blur fast burst structure.
- **Kernel (freq)**: median window across frequency channels. Higher values reduce narrow-band striping, but can widen spectral features.
- **Channel Z threshold**: robust outlier cutoff for hot-channel masking. Lower values mask more channels; higher values mask fewer.
- **Percentile clip**: upper cap per channel. Lower values clip peaks more aggressively; higher values preserve strong peaks.
- **Masked channels**: count/list of detected hot channel indices shown in the panel after Preview/Apply.

Suggested tuning workflow:

1. Start with defaults: `kernel(time)=3`, `kernel(freq)=3`, `Channel Z threshold=6.0`, `percentile clip=99.5`.
2. If channel streaks remain, lower **Channel Z threshold** gradually (for example `6.0 → 5.0 → 4.0`).
3. If burst detail looks over-smoothed, reduce kernel sizes and/or raise **Channel Z threshold**.
4. Use **Preview** repeatedly, then **Apply** when satisfied.
5. Use **Reset** in the RFI panel to restore default RFI settings. Use **Edit → Reset to Raw** to fully revert applied data.

---

# 4. Intensity Scale and Units

The color-bar (z-axis) provides clearer physical meaning.

Features:

- Explicit intensity labeling on the color-bar
- Unit selector for:
  - **Digits / ADU**
  - **Optional dB scaling**
- Unit changes update the display immediately

This improves interpretability across different observing stations.

---

# 5. Colormap Selection

The **Colormap** panel allows choosing from several scientifically useful palettes:

- Custom (blue–red–yellow)
- Viridis
- Plasma
- Inferno
- Magma
- Cividis
- Turbo
- RdYlBu
- Jet
- Cubehelix
- bone_r

The plot updates as soon as a colormap is selected.

---

# 6. Graph Properties Panel

A **Graph Properties** panel is included to adjust plot appearance from one place.

Typical use cases:

- Update titles and labels for exports
- Adjust plot styling for clearer presentation
- Keep visual settings consistent across plots

---

# 7. Navigation: Zoom and Pan

Interactive navigation is available in the dynamic spectrum.

Features:

- **Scroll wheel:** Zoom in and out
- **Click + drag:** Pan across time and frequency
- **View → Set Display Range...:** enter exact start/stop times and frequency bounds for aligned station comparisons
- **View → Save/Apply Display Range Preset...:** reuse the same visible window on later files
- **View → Export/Import View Config...:** share display range, units, thresholds, colormap, and graph styling as `.efaview.json`
- **View → Multi-Station Comparison...:** compare several station spectra in vertically stacked panels with shared time/frequency axes, UT or seconds alignment, shared/per-station/manual color scaling, automatic time-only, frequency-only, and time + frequency combined views, Modern-mode hardware rendering, Classic-mode Matplotlib rendering, and visible-view export as PNG/PDF/EPS/SVG/TIFF
- **View → Language:** show the windows in English, Español (beta) or Deutsch (beta), in the full app and in Lite. Every open window changes at once and keeps its data and unsaved work. Plots, exported files, reports and the User Guide stay in English. No fluent speaker has checked the Spanish and German wording yet; **Report Wrong Wording…** in the same menu opens a report
- Navigation works alongside noise reduction and colormap changes

This allows precise inspection of fine spectral structures.

---

# 8. Cursor Data Display

When moving the mouse cursor over the plot area, the status bar displays:

- Time
- Frequency
- Intensity value (in selected units)

This enables quick quantitative inspection without additional clicks.

---

### Light-Curve Overlays

Use **Analysis → Plot Light Curves** to overlay intensity-time curves on the dynamic spectrum.

Options:

- Enter a frequency manually
- Click directly on the spectrum to choose a frequency
- Use single-curve or multi-curve mode
- Customize curve color, thickness, opacity, vertical scale, line style, and frequency labels
- Clear all active light curves without resetting the loaded dataset

Light-curve overlays are preserved in project state and can be included in generated project reports.

---

# 9. Burst Isolation (Lasso Tool)

Click **Isolate Burst** and draw around the emission region.  
Only the selected region is retained for further analysis. In v2.6.0, the lasso mask is calculated against the rendered image pixel centers, so the isolated region follows the drawn path more accurately on the displayed spectrum.

---

# 10. Maximum Intensities Extraction

Use **Analysis → Maximum Intensities → Open Maximum Intensities** to compute the maximum frequency for each time channel after noise reduction or burst isolation.

### Automatic Ridge Tracking

The per-column maximum takes the brightest channel at every time, so RFI, a second burst or noise leave scattered points to remove by hand. **Track Ridge** follows the burst itself instead:

1. Click **Track Ridge**. Tracking starts from the brightest point of the burst and follows it forwards and backwards in time, searching only a few channels around where the ridge was in the previous column. A channel that is bright for most of the file is treated as RFI and is not chosen as the start.
2. To follow a different feature, click **Pick Start**, click a point on that burst in the plot (it is marked with a star), then click **Track Ridge**. Tracking reports an error if the chosen point is not above the background.
3. The tracked points replace the per-column maxima, refined to sub-channel frequency. Outlier removal, the Fundamental/Harmonic choice and **Analyze Burst** work on them as before.
4. **Edit → Restore Per-Column Maxima** brings back the points the tracking replaced.

Tracking bridges short dropouts in the burst. After a gap it only continues once two consecutive columns show signal, so a single noise spike cannot extend the ridge, and it stops once the signal has stayed below the threshold for the allowed gap.

**Analyze → Ridge Tracking Settings…** sets:

- **Search window (channels):** how far the ridge may move between two consecutive time columns (default 3)
- **Threshold (σ):** how far above the background a peak must stand, in robust standard deviations (default 3.0)
- **Allowed gap (columns):** columns below the threshold before tracking stops (default 8)
- **Only follow drift to lower frequency:** keeps the ridge moving towards lower frequency with time, as in type II and type III bursts

Tracking follows the dynamic spectrum currently shown in the main window: the background-subtracted, RFI-cleaned or isolated-burst data, whichever is on show.

---

# 11. Outlier Removal

Inside the Maximum Intensities window:

- Draw a lasso to select outliers
- Remove them instantly
- Keep manual cleanup controls available even when automatic outlier removal is enabled
- Prepare the cleaned curve for fitting
- **File → Export As** saves the points on show as an OriginPro-style graph (PNG, PDF, EPS, SVG, TIFF, JPG)

---

# 12. Burst Analyzer (Best Fit & Shock Parameters)

The Analyzer window performs:

- Power-law fitting of the Type II backbone
- Drift-rate evaluation
- Shock speed
- Shock height
- R² and RMSE

Calculation updates in v2.6.0:

- Harmonic Type II shock calculations convert observed harmonic frequency/drift values to their fundamental equivalents before computing shock parameters
- Saved analysis summaries retain both the converted calculation values and observed-frequency reference fields
- Drift summaries are computed from valid, time-ordered segments and ignore zero-duration point pairs

Power-law time origin (t₀):

The backbone is fitted as f = a·(t − t₀)^−b. Choose t₀ from the **t₀** list next to **Best Fit**:

- **File start** (default): time is measured from the start of the loaded data, as in earlier versions
- **Burst onset:** one time sample before the first fitted point, so every point stays on the curve
- **Custom time:** a time you enter, in UT when the file's start time is known, otherwise in seconds from the start of the file

A power law depends on where t = 0 lies, so the fitted exponent, drift rate and shock parameters change with t₀. Changing t₀ re-runs the fit automatically. The graph keeps the data's own time axis, and the equation shows (x − t₀) whenever t₀ is not the file start.

Density model and fold:

- **Density model:** Newkirk (default), Saito (Saito, Poland & Munro 1977), Leblanc (Leblanc, Dulk & Bougeret 1998), Baumbach–Allen (Baumbach 1937; Allen 1947) or Mann (Mann et al. 1999). Changing the model recalculates the shock parameters immediately.
- **Fold number:** **1, 2, 3, 4**, a multiplier on the model density for any model. Press **Calculate** after changing it.
- Newkirk results are the same as in earlier versions.
- The **Density model comparison** table under the shock parameters shows the initial shock speed (v₀), initial height (h₀), average speed (v̄) and average height (h̄) from every model at the current fold, with the selected model in bold.
- The non-Newkirk models are evaluated between the photosphere (1 R☉) and 1 AU. A frequency a model cannot reach in that range, such as Saito above about 116 MHz at 1-fold, is shown as "—" instead of an extrapolated height.

Optional additional plots:

- Shock speed vs height
- Shock speed vs frequency
- Height vs frequency

The **Best Fit** graph is drawn in the OriginPro style on screen: filled black squares for the maximum-intensity points, the fitted power law as a red curve, a boxed legend and a closed frame with inward ticks. The other Analyzer plots keep their usual look on screen.

Export options:

- **Save Graph** writes whichever plot is on show (maximum intensities, best fit or an additional plot) as an OriginPro-style graph on a white page (PNG, PDF, EPS, SVG, TIFF, JPG)
- Data summary as Excel, CSV, TXT or JSON (choose the file type when saving; **Add to Existing File** adds a row to a file saved earlier), with the session name after the station, and the density model and t₀ (in seconds from the start of the file) as the last two columns. Appending to a workbook made before named sessions puts the rows on a new **Sessions** sheet, so its columns stay as they were
- Multiple additional plots, drawn with the selected density model

---

# 13. Type II Band-Splitting Analyzer

Use **Analysis → Type II Band-splitting → Open Type II Band-splitting** to analyze split bands directly from the current noise-reduced dynamic spectrum. The window shows the whole spectrum, also after a lasso isolated one lane.

Named analysis sessions:

- One spectrum can hold several Type II lanes and events. Each lane gets a **named analysis session** (A1f, A1h, B1, B2 ...) with its own maximum intensities and Analyzer fit
- Lasso a lane and press **New** in the main window's **Analysis Sessions** panel, or **Max Intensities**. You type the session's name, any text (A1f, B2, Lane 3 harmonic ...); nothing is named for you. When the selected session already has maxima, Max Intensities asks whether to start a new session or replace them. A project from before named sessions opens with its analysis as **Session 1**, which you can rename. **Rename**, **Copy** and **Delete** manage the selected session; the Maximum Intensities and Analyzer windows show the selected one and can switch it from their **Analysis session** box
- The project keeps every session

Workflow:

- Zoom in on the split lanes: scroll the wheel, or use **Zoom Box** and drag a rectangle; **Pan** drags the view and **Reset** shows the whole spectrum. The zoom stays put while you pick points, so both bands can be picked at the same zoom
- Press **Points** and click along the upper band. Then choose **Lower band** in the side panel and click along that band. **Stop Picking**, a second press of **Points**, or Esc ends picking
- Drag a point to move it, or right-click it to delete it. **Undo** (Ctrl+Z) takes back any change to the points. **Snap to peak** moves each click to the intensity maximum near it; leave it off where the lanes are only a few channels apart
- **Fitting** is **Automatic** or **Manual**, and your choice is remembered. Automatic: each band is fitted with a power law from its second point, and the results follow every change. Manual: press **Fit** to fit the bands and **Calculate** for the results; changing a point clears the fit and results that no longer belong to it
- With both bands fitted, the **Results** box shows the compression ratio X and the Alfven Mach number M<sub>A</sub>. The Alfven speed V<sub>A</sub> and the magnetic field B also need a shock speed, from a session with an Analyzer fit, and are given for both its initial and its average shock speed. A line under the results says what is still missing
- Run the Analyzer on each lane's named session, and choose the session of the **upper** and **lower band** in the **Sessions** box. When exactly one session follows the points you picked, it is chosen for you and the window says so. When both bands have a session, **Shock speed from** says which one supplies the shock speed (the upper by default)
- **New**, **Rename** and **Delete** in the **Event** box add several band-splitting events (say B1/B2 and A1f/A1h). Each keeps its own points, fits, sessions and results; the other events are drawn faded in their colours while you pick
- The graph names each lane by its event and band, for example "A1-Upper Band" for the event A1
- **B vs R** plots the magnetic field against shock height
- **Compare Models** lists the shock speed, V<sub>A</sub> and B with all five density models and the range between them. X and M<sub>A</sub> do not depend on the model
- **Repeat Picks** measures how much the results depend on where you click: pick both lanes again at least three times, with **Save Attempt** after each, and read the mean and spread of X, M<sub>A</sub>, V<sub>A</sub> and B beside the fit error. Earlier points are hidden so they do not guide you, and the shock speed stays fixed. The event keeps its own points and results
- **Details** lists both fits, the averaging interval, the bandwidth and drift, and the Analyzer's values. **Options** sets the band whose density gives B, the time axis, the colormap, and the shock speed (initial or average) behind the B-versus-R graph
- The time axis reads in UT (switch **Options → Time axis** to Seconds if you prefer), and the averaging interval and t<sub>start</sub> show both
- **Options → Colormap** sets the band-splitting window's own colormap (the main window's by default); it is used on screen and in saved figures
- **Settings → Labels** sets your own title and axis labels for the spectrum and the B-versus-R plot; empty fields keep the defaults
- **Settings → Annotations** chooses what is drawn over the spectrum: lane names, points and fit lines, a results box (X, M<sub>A</sub>, V<sub>A</sub>, B per event) and the averaging intervals. Switch them all off for a clean spectrum
- **Save Plot** asks whether to save the active event or all events on one graph, and writes an OriginPro-style graph (PNG, PDF, EPS, SVG, TIFF, JPG), keeping the zoom on screen, the UT axis, your labels, the annotations, and the colours and fonts from the graph settings. All events are told apart by colour; the B-versus-R graph has one curve per event
- **Export** writes Excel (.xlsx), CSV, TXT or JSON. CSV puts the **Points** and **BvR** tables in `<name>_points.csv` and `<name>_bvr.csv` beside the Summary file; TXT has a tab-separated section per table; JSON has a list of rows per table. Each holds one **Summary** row per event (event name, the upper and lower sessions, UT interval, X, M<sub>A</sub>, V<sub>A</sub> and B with their errors for the initial and the average shock speed, bandwidth, drift, the session they came from, the density band, harmonic number and t₀, both fits, and `method`: 2 for the present calculation, 1 for results of earlier versions), the picked **Points** and the **BvR** profiles, each with the event name, and the **Models** and **Repeats** tables when the event has them. It can export the active event only, and append to a file of the same type made by this version
- The project report has an **Analysis Overview** (a table of the sessions and one of the events), a section for each session and event, a figure with all events, and each event's own figures

How the results are made:

- The shock speed, density model, fold number, harmonic setting and t₀ come from the Analyzer fit of the session under **Shock speed from**, for the results and for the magnetic-field-versus-height profile alike
- X and the averages use the time that both bands cover. If the bands do not overlap in time, the lower fit is extended and a note says so
- B uses the plasma density of the **lower band**, which is the plasma ahead of the shock in the usual interpretation of band splitting. **Options → Density for B from** changes it to the upper band, which gives a B higher by a factor of √X
- The ± errors come from the scatter of the picked points and the Analyzer's shock-speed error. They do not include the uncertainty of the density model, which is often larger: see **Compare Models**. With two points on a band there is no scatter and no error is given
- Results saved by v3.4.0-beta or earlier are shown as saved, marked "Made with an earlier method"; **Calculate** redoes them, and B can change. If their session has changed since, they are marked out of date and are not exported until you update them

Shock and CME heights:

- **Analysis → Shock and CME Heights** draws the radio shock of an Analyzer session and the CME recorded in **Solar Image Analysis** (front points and circles) or **GCS CME Fitting** (flux rope and shock) on one UT axis. The band around the radio shock covers all five density models
- The CME's height-time fit, of the degree chosen in its own window, is extended back to the burst with its 95% range. The window says whether the shock was above, level with or below the CME front, and gives the ratio of the heights
- **Radio session** and **CME heights** choose what is compared; **Zoom to the burst** shows the minutes around it. **Save Graph** and **Save Data** save what is shown, and the project report includes the graph
- The result suggests where the shock was but does not prove it: metric Type II bursts usually start below a coronagraph's view, and heights measured on the sky are lower limits

Important validation note:

- Derived magnetic-field values may not be accurate for all events or assumptions.
- Confirm results against already known or independently validated event data before using them for scientific conclusions.

---

# 14. Radio Data Downloaders

Open radio download tools via **Solar Events → Radio Bursts**.

### e-CALLISTO Downloader

Open via **Solar Events → Radio Bursts → e-CALLISTO**.

Features:

- Choose the FITS server, **e-CALLISTO** (default) or **Astrodoncel**, for all downloader tabs; the choice is remembered, and a failing server offers **Retry** instead of switching by itself
- Select station, date, and hour
- Fetch available files from the server
- Preview selected files
- Download multiple FITS files
- Import selected FITS files directly into the Analyzer
- Automatic detection of time-only, frequency-only, or complete time × focus-code grid compatibility
- Clear error messages when selected files cannot be combined
- Generate a station's full UTC-day spectral overview from the **Spectral Overview** tab
- Generate separate preview tabs for every focus code available for the selected station/date, or regenerate one selected code
- Apply a day-wide median_dB background baseline and export the organized six-panel overview
- Browse the [Monstein event catalog](https://soleil.i4ds.ch/solarradio/data/BurstLists/2010-yyyy_Monstein/) in **Burst List**, next to Spectral Overview
- Filter catalog events by UTC date range, burst type, reporting station, minimum station count, and text
- Select a burst, choose all reported stations or a specific archive station, adjust the time padding, and click **Find FITS**
- Preview, download, import, or compare the checked files using the shared FITS cache and import/combination workflow; the search includes overlapping 15-minute files and cross-midnight events
- Follow the visible progress bar for catalog loading, FITS searches, preview preparation, and downloads, including transfer progress and completed-file counts; completed progress remains visible
- Use **Reset Filters** to clear catalog filters while keeping the selected dates, and drag the divider to resize the event and FITS tables

Catalog coverage varies by year. Missing periods, source notices, and loading errors appear below the event list; hover over event rows for the original record and source URL. Station/type metadata may be unavailable in older lists, and catalog detections do not guarantee that matching FITS data is archived.

### Learmonth Station Downloader

Open via **Solar Events → Radio Bursts → Learmonth**.

Features:

- Load or reuse cached Learmonth Station daily archive files for a selected date
- Inspect available Learmonth data chunks and their time ranges
- Download the raw Learmonth daily archive file when needed
- Convert selected Learmonth chunks into FIT files
- Import converted Learmonth FIT files directly into the Analyzer for the same noise reduction, visualization, and analysis workflow used by e-CALLISTO data
- Learmonth FIT files converted by versions before 3.4.0 held frequencies up to 27.5 MHz too high; they are corrected when opened, without changing the file

### STEREO/SWAVES Radio Spectrograph

Open via **Solar Events → Radio Bursts → SWAVES**.

SWAVES covers 2.6 kHz to 16 MHz from space, directly below the CALLISTO band, so a burst that drifts out of the
ground-based range can be followed into the interplanetary medium on the same figure.

Features:

- Choose a UTC start date and time plus a duration; data are NASA/SPDF level-2 one-minute averages served as one file per UTC day, and a window crossing midnight fetches and stitches both days automatically
- Select **STEREO-A (Ahead)** or **STEREO-B (Behind)**; Behind is disabled for dates after 2014-10-01, when contact with that spacecraft was lost
- The archive starts on 2006-10-27; downloaded day files are cached locally and reused
- **Use CALLISTO Window** copies the loaded spectrum's time range widened on both sides by the **Sync padding** value (30 minutes by default), so a slow-drifting type II or III burst is not cut off. **Solar Events → Sync Current Time Window** updates an open SWAVES dialog the same way
- Once loaded, the plotting area splits: CALLISTO above, SWAVES below, on a shared time axis, so panning or zooming either panel moves both. The CALLISTO interval is outlined on the SWAVES panel
- The SWAVES frequency axis is logarithmic and its intensity is decibels above the instrument background, so it keeps its own colorbar and color scaling while following the colormap chosen in the sidebar
- Loading SWAVES with no CALLISTO file open plots it across the full area; it folds into the split view as soon as a FITS file is loaded
- **Solar Events → SWAVES Panel** hides and restores the panel without discarding the loaded data
- The split view is included in **Save Plot** exports, saved in and restored from project files without re-downloading, and added to generated PDF reports

Notes:

- The drawing, lasso, drift, and measurement tools still act on the CALLISTO panel only
- Data-reduction controls do not yet apply to the SWAVES panel

---

# 15. Combine FITS Files

Open **File → Combine FITS Files...** for a unified workflow that detects time-only, frequency-only, and combined time + frequency selections. Compatible multi-file selections made through **File → Open** or imported from the downloader are detected automatically as well.

### **Combine Frequency**
Merge frequency bands with matching time bases. Frequency combining now has improved gap filling and overlap handling before the combined result is imported. When selected files contain a frequency gap or overlap, the app prompts for combine options. Gaps can be filled with interpolated background, average edge background, zeros, or a gray-hatched blank region. Overlapping bands can be split at a connection frequency, kept from the low band, kept from the high band, or rejected. The selected gap/overlap handling is retained in the combined dataset metadata where applicable.

### **Combine Time**
Merge consecutive time segments from the same station and focus code. Consecutive observations may continue across UTC midnight. When a recording stops more than 2 seconds before the next file begins, the missing time stays blank, so later times are right.

### **Combine Time + Frequency**
Merge a complete grid containing two or more consecutive timestamps and two or more focus codes. Every timestamp must contain the same focus-code set. The Analyzer first merges the frequency bands at each timestamp using one shared gap/overlap policy, verifies that every result has the same frequency grid, and then appends the results in time order. Incomplete grids, duplicate timestamp/focus pairs, non-consecutive timestamps, and incompatible axes are rejected with a detailed message.

If files do not meet the required criteria, a message box alerts the user.

The dialog previews the combined spectrum before importing it directly into the Analyzer. Combined exports and saved projects retain the original source list and the `time`, `frequency`, or `time_frequency` combine method.

---

# 16. Save and Reopen Analysis Projects

You can save the full analysis state to a project file and restore it later.

Path:

- **File → Save Project**
- **File → Save Project As...**
- **File → Open Project...**
- **File → Recent Projects:** reopens one of the last ten projects you opened or saved; **Clear Recent Projects** empties the list
- Drop an `.efaproj` file onto the main window to open it

Project format:

- **e-CALLISTO Project:** `*.efaproj`

Saved state includes plot view, thresholds, units, colormap, graph properties, loaded/combined data, and analysis-session state, including the Analyzer's density model and t₀ choice. Projects saved before these options existed open with Newkirk and the file start as t₀, matching how they were calculated.

From v3.2 the project is the one file for every window. It also holds the Solar Image Analysis frames, view, crop, overlay layers and measurements, the GCS window's channels, front points and recorded fits, the geomagnetic response, the event-context strip and the Event Figure composer's settings. `Ctrl+S` in the Solar Image Analysis or GCS window saves the same project.

- **Link or embed.** When the project holds solar or GCS images, **Save Project As** asks how to keep them: **Link data (small)** refers to the files on this computer, and frames that have since been moved or cleared from the cache are fetched from the archive again when the project opens; **Embed data (portable)** stores them in the project (the dialog shows the size), so it opens anywhere, even offline. The choice is remembered for `Ctrl+S`.
- **Reopening.** Every window the project needs opens and is restored; a part that cannot be read is skipped and named while the rest opens. Solar measurements are matched to the reloaded frames by observation time, and a composite that was built is built again.
- **Old files.** v3.1 radio projects open unchanged. A v3.1 `.ecsolar` Solar Image Analysis session opens as a new, unsaved project; the app no longer writes `.ecsolar`. Projects saved by v3.2 cannot be opened by v3.1.

---

# 17. Export Data as FITS

You can now export processed data as a new FITS file with a modified header. This is useful for downstream analysis and **Machine Learning** workflows.

Export options:

- **Raw view**
- **Background-subtracted view**
- **Combined datasets** (time, frequency, or time + frequency) with compatibility-preserving metadata updates

Path:

- **File → Export As → Export to FIT**

**Auto** saves data with decimals or blank samples as 32-bit floating point, and data without decimals as 8, 16 or 32-bit whole numbers. Choose 8, 16 or 32 if another program needs whole numbers; values are then rounded.

---

# 18. Saving and Exporting Plots

All figures across the application can be exported in:

- PNG
- PDF
- EPS
- SVG
- TIFF

**File → Export As → Export Figure** (`Ctrl+E`) always writes the main plot as an **OriginPro-style graph in light mode**, whichever renderer and theme are on screen: Arial type, a closed black frame with inward major and minor ticks on all four sides, a framed colour scale, and ticks on whole UT minutes. The export keeps the current zoom, colormap, display range, log/linear frequency axis, Graph Properties titles and font sizes, and every visible overlay (light curves, annotations, GOES X-ray overlay, ruler measurement, STEREO/SWAVES panel). JPG joins PNG, PDF, EPS, SVG and TIFF. The plot on screen keeps its own look.

Export handling improvements:

- Export errors for PDF, EPS, and SVG formats have been resolved
- On Windows, if the default save location is restricted (for example `C:\Program Files`), the user is prompted to select an alternate folder

This supports publication workflows across operating systems.

Batch plot exports are available from **Processing → Batch Processing**. Background subtraction options include per-channel mean, per-channel median, and **median_dB**, which applies the `2500 / 255 / 25.4` digit-to-dB scale before median background removal and defaults to the median_dB `-1` to `8 dB` display range. Enable **Use current display range** or load a saved `.efaview.json` config to export multiple station spectra with identical time/frequency axes.

For visual station-to-station comparison, open **View → Multi-Station Comparison...**. Add multiple FITS files, choose UT-clock or seconds-from-file-start alignment, select shared/per-station/manual color scaling, set a shared display range, and export the visible comparison view as PNG, PDF, EPS, SVG, or TIFF. If the selected files are combinable across time, frequency, or a complete time × focus-code grid, the workspace renders combined views automatically; mixed-station selections are combined per station before comparison. The comparison workspace follows the app mode: Modern uses hardware-accelerated panels when available, while Classic uses Matplotlib.

### Provenance and Analysis Logs

For reproducibility and audit trails, the app can export two structured report types from **File → Export As**:

- **Export Provenance Report...** writes both Markdown and JSON summaries of the loaded data source, processing settings, RFI configuration, annotations, time-sync state, and operation log.
- **Export Analysis Log...** writes CSV and plain-text summaries of analyzer fit parameters and derived shock metrics.

These reports are useful for lab notebooks, collaboration handoffs, and paper preparation.

### Project Report PDF

Use **File → Generate Project Report...** to create a consolidated PDF for the current project or loaded dataset.

The report opens with an **Event Story**: a headline and a one-line chain (flare → radio burst → CME → shock at Earth → storm), an event-chain graphic with Sun, corona, heliosphere and Earth lanes on a compressed time axis, key numbers, four short chapters, a timeline of every milestone, the event overview and geomagnetic response figures, and the sources and caveats. The pieces are matched by timing and by DONKI's links, and the story says when they do not fit — a storm that peaked before this event's shock arrived is attributed to earlier eruptions. Catalogs and the geomagnetic response that are not loaded yet are fetched first, then kept by the sidebar card, the strip and the project.

The report can include:

- Raw dynamic spectrum
- Background-subtracted dynamic spectrum
- Light curves with the dynamic spectrum
- Maximum-intensity fit, with the fit equation (including t₀ when it is not the file start) and the density model used for the shock parameters
- Type II band-splitting output, with the density-model comparison and the repeated picks
- The radio shock and CME heights on one graph, when the project has both
- Available GOES X-ray, GOES SGPS proton flux, Dst, and Kp context plots
- **Solar Image Analysis:** the current frame as on screen, the instrument, product, frames and processing, overlay layers, and the CME measurements with their kinematics
- **GCS CME Fitting:** the viewpoints and a table of the recorded fits (the GCS window's own report draws every fit on its images)

A project without a radio spectrum gets a report too; its radio sections are then left out, and the story starts from the Solar Image Analysis frames or the GCS event.

Every graph in the report is drawn in the same OriginPro style as **Export Figure**, on a white page even in dark mode. The Solar Events plots are restyled on a copy, so their windows keep their own look.

The obsolete **Burst Isolated Dynamic Spectrum** report section has been removed in v2.6.0.

---

# 19. CME Catalog Viewer (SOHO/LASCO)

Features:

- Retrieve daily CME lists
- Display CME parameters in a structured table
- Show associated LASCO movies
- Event metadata panel

---

# 20. GOES X-Ray Flux Viewer and Overlay

Features:

- Open a standalone GOES X-ray viewer for time-window inspection and flare analysis
- Select from historical and modern GOES XRS spacecraft directly in the standalone viewer
- Enable **Solar Events → GOES Overlay → Long(XRS-B)** and/or **Short(XRS-A)** to draw GOES curves on the current FITS spectrum
- Automatically fall back across date-appropriate **legacy and modern GOES XRS satellites** when loading overlay archives
- Display GOES overlay curves with a dedicated right-side flare-class guide (**A / B / C / M / X**) without modifying the spectrogram data
- Adjust time windows, extract flare parameters, and export plots/data from the standalone GOES viewer

---

# 21. GOES SEP Proton Flux Viewer

Path:

- **Solar Events → Energetic Particles → GOES SEP Proton Flux**

Features:

- Plot GOES SEP proton flux from the NOAA SGPS archive across multi-day UTC ranges
- Automatically try **GOES-19** through **GOES-16**, with manual spacecraft override available in the window
- Show proton channels closest to about **10 MeV** and **100 MeV**, along with hover readouts and selection-based event metrics
- Export both the plotted figure and the stitched flux table as PNG/CSV

### Geomagnetic Indices (Dst and Kp)

Path:

- **Solar Events → Geomagnetic → Kyoto Dst Index**
- **Solar Events → Geomagnetic → GFZ Kp Index**

Features:

- Fetch geomagnetic activity data across custom UTC ranges directly inside the desktop app.
- Visualize Kyoto Dst and GFZ Kp with dedicated storm-level guides for quick contextual interpretation.
- Export both plots and tabular data as PNG/CSV for reporting and comparison with solar-radio observations.

### Geomagnetic Response, Event Context Strip and Event Figure

Path:

- **Solar Events → Geomagnetic → Geomagnetic Response…** (and the **Geomagnetic Response** sidebar card)
- **View → Event Context Strip** and **View → Event Context Sources**
- **File → Export As → Event Figure…**
- **Solar Events → Fetch Event Context Automatically**

Features:

- **Geomagnetic response** to the selected event, from one day before to seven days after (editable): Kyoto Dst (final, provisional or real-time) with SYM-H, GFZ Kp coloured by NOAA G level, the IMF (Bt, Bz, By), plasma (speed, density, temperature, dynamic pressure), Ey, β, Mach and AE/AL/AU, on one UTC axis. Solar wind comes from OMNI 5-minute data time-shifted to the bow shock; where OMNI is not yet published, DSCOVR or SWPC real-time L1 data are used and labelled *L1, not time-shifted*. DONKI shock arrivals at Earth, storms and their linked CMEs are marked; the radio interval is shaded. The card summarises the Dst minimum (and its delay after the event), the Kp maximum and G level, the lowest Bz, the fastest wind and the storm class. Export the figure (OriginPro style) or a CSV whose provenance column names the archive or spacecraft of every value. The event is the loaded data's start, a burst-list row, or a downloader day or file; **Use loaded data** returns to the loaded file.
- **Event context strip:** GOES flares (NOAA SWPC through the HEK), CDAW LASCO CMEs, NASA DONKI events and e-CALLISTO bursts as lanes above the spectrum, in both renderers, with hover details and "n more nearby" edge counts. Catalogs are cached per day; a day an archive cannot answer for yet is asked for again, and its lane is marked (!). The strip is included in **Export Figure** and the report while shown.
- **Event figure composer:** choose and order the panels (spectrum, SWAVES, GOES X-rays and protons, event catalogs), add thumbnails by time and source, add the geomagnetic block on its own days-long axis, pick a journal column width and font scale, preview live, and export PNG, PDF, EPS, SVG, TIFF or JPG. **Fetch missing data** downloads what the chosen panels need.
- **Fetch Event Context Automatically** (on by default, remembered): loading data or selecting an event fetches the geomagnetic response and, while the strip is shown, the catalogs. Off, nothing is downloaded until you press **Refresh**, **Refresh Event Context** or generate a report.

---

# 22. Solar Data Analysis

Path:

- **Analysis -> Solar Data Analysis**

Features:

- Search and download image records using the existing SunPy cache workflow, for SDO/AIA, SDO/HMI, SOHO/EIT (171/195/284/304 A), SOHO/LASCO C2/C3, STEREO-A/B SECCHI (EUVI, COR1, COR2, HI1, HI2) and GOES/SUVI
- Choose the **Product**: *FITS · full resolution* (the archive's calibrated files), *FITS · reduced size* (SDO only: the AIA synoptic 1024² archive with no e-mail, or JSOC's binned and cutout frames with the JSOC notify e-mail) or *JP2 · quicklook* (Helioviewer JPEG2000 for AIA, HMI, EIT, LASCO and STEREO EUVI/COR1/COR2, listed in seconds and a few hundred kilobytes a frame). JP2 pixels are 8-bit display values: viewing, differences, movies, geometry and derotation work, while processing levels, light curves, Region Stats and active-region detection are disabled and the frames are labelled *not calibrated*
- Follow downloads honestly: bytes, speed and time remaining on every source, a busy bar with the reason while nothing can be measured (an archive search, a JSOC export being staged), and **Stop** for any of them
- Load local `.fit`, `.fits`, `.fit.gz`, and `.fits.gz` files
- Plot image sequences with frame stepping, playback, running-difference, and base-difference modes
- Crop image sequences using the plot-window ROI selector
- Detect bright active-region candidates and export centroid/bounding-box/intensity summaries as CSV
- Optionally fetch NOAA/HEK active-region labels and overlay them on detected regions
- Create simple RGB composites from loaded AIA frames
- Export the current plot, cropped FITS products, animated GIFs, and MP4 movies; movies play north up, with an optional frame-label stripe naming the instrument, UTC time and difference mode

**A note on SOHO/EIT products.** The archive serves two files for every EIT
observation — the calibrated Level 1 FITS and the raw level-zero file — and the
server ignores a processing-level filter, so the window picks one per observation
itself: Level 1 wherever it exists, and the raw file otherwise. Level 1
processing runs about a year behind the raw archive, so recent EIT searches
return raw frames while older ones return calibrated ones. Either way you get one
frame per observation, which is what difference imaging and playback need. EIT is
still observing, at a much lower cadence than in SOHO's early years; as with
LASCO, a date ahead of the archive frontier falls back to the nearest available
data and says so. **Live Preview** opens Helioviewer quicklook imagery for both
SOHO instruments, which is the only way to see the last few months of EIT.

### Measurement Tools

Tick **Measurements** in the toolbar above the image to enable the tools; the CME tracking panel on the right
becomes available with them. One tool is active at a time, and right-click or `Esc` cancels a pick in progress
without leaving the tool.

| Tool | What it does |
|---|---|
| **Ruler** | Two clicks give the plane-of-sky distance in arcsec, Mm and R☉, plus the position angle (N→E). |
| **Profile** | Two clicks plot the intensity along the cut — across a loop, a filament or a CME front. |
| **Region Stats** | Summarises the crop rectangle: pixel count, mean/median/min/max/σ and the intensity-weighted centroid. Enable **Rectangle crop** first to choose the region. |
| **Track CME** | One click per frame on the leading edge. The height is its distance from disk centre; the frame auto-advances and each pick lands in the table. Best for limb events. |
| **Circle Fit** | Three or more clicks along a circular front per frame. The CME is taken as a sphere resting on the surface, so the height is 1 R☉ + the circle's diameter (1 R☉ + 2r). Best for eruptions near disk centre. |
| **Length** | Click along a feature (a filament, say) and double-click the last point. The length is deprojected onto the solar sphere; parts beyond the limb are measured in the plane of the sky and reported separately. Results are in the **Surface** tab. |
| **Area** | Draw a polygon, freehand lasso, ellipse or rectangle around a sunspot, arcade or other region, optionally with an intensity threshold inside it. Reported in MSH and km², corrected for foreshortening. Results are in the **Surface** tab. |
| **GCS CME Fitting** | A separate three-viewpoint window (Analysis menu). Match one 3-D Graduated Cylindrical Shell to the flux-rope front, and optionally a spheroid or ellipsoid to the shock, in every view at once. Apex heights are **de-projected under the model assumptions**; derived radial speeds depend on viewing geometry, timing and front selection. |
| **Clear** | Resets every measurement: picks, circles, table and overlays. |

**Circle Fit workflow.** Pick the tool, click along the visible front — the fitted circle appears from the third
click and tightens with each extra point — then press **Commit Circle** (`Ctrl+Return`). The frame advances and
the row appears in the table with the height (1 R☉ + 2r) and the radius in R☉, the position angle of the centre,
and the number of points; the fit residual, centre and leading-edge distance are in the row's tooltip. Repeat across the sequence and
press **Fit** for the kinematics.

- Click a **wide** arc. A short one is fitted happily but constrains the radius very weakly, and the panel says so
  below about 30°.
- **Lock centre** freezes the centre at its current fitted value so later frames fit the radius alone. Useful once
  the dome has stopped drifting; leave it off while the centre is still moving.
- Re-committing a frame replaces its entry, so a bad fit is corrected by clicking it again.

**Fit order.** The dropdown under the table chooses the polynomial:

- **Linear** — one speed for the whole track. The acceleration comes from a companion quadratic fit, the pairing
  the CDAW CME catalogue reports.
- **Quadratic** — constant acceleration, with the speed given at the first and last frame.
- **Cubic** — constant jerk, with the acceleration given at both ends as well.

Every value carries a 1σ error from the fit covariance. A degree-*n* fit needs *n*+1 points to exist and *n*+2
before an error bar can be estimated at all; below that the value is shown without one rather than with a
misleading zero. **Export CSV** saves the table, and the whole analysis — picks, circles, fit order — is stored
in and restored from the `.efaproj` project.

### Surface Measurements (Length and Area)

The **Length** and **Area** buttons in the toolbar measure features on the solar disk, and the **Surface** tab beside
CME Tracking holds their settings, the live result and the table. They work on any on-disk image with a WCS.

- **Shape**: *Polygon (click corners)*, *Freehand lasso (drag)*, *Ellipse (drag)* or *Rectangle (drag)*. **Undo Point**,
  **Finish** and **Clear Shape** edit the shape being drawn.
- **Threshold · fraction of quiet Sun**: *Selected region (whole shape)*, *Sunspot only: umbra / penumbra* (umbra < 0.6,
  penumbra < 0.9 by default), *Darker than* or *Brighter than*. Intensities are divided by a quiet-Sun limb-darkening
  profile fitted over the whole disk, and the frame's own data are used even while a difference image is shown. A
  sunspot patch counts only if its darkest pixel is at least 0.10 below the penumbra level. **Min patch** drops isolated
  pixels and **Tint pixels** shows the selection on the image.
- **Area method**: *Finite-distance* (default) or *Orthographic* geometry, a **Limb cutoff** (μ ≥ 0.30 by default; the
  pixels it excludes are tinted red) and *Pixel centres* or *Subpixel 4×4* boundaries.
- **Values**: *Corrected for curvature* (the true size on the Sun, the default) or *As seen (uncorrected)*. This changes
  only what is displayed; the CSV contains both.
- **Record** adds the result to the table. Rows that share a name are one feature over time: **Track Frames** carries the
  shape through the sequence (optionally rotated with the Sun), and selecting a row plots that feature against time
  with a linear rate. The **Table** menu exports the table as CSV, or as JSON with full provenance, deletes a row or
  clears the table. Everything is saved in the `.efaproj` project.
- The table changes only when you finish a shape or press **Record**; changing the threshold or the frame updates the
  live result, which then shows that it is not yet in the table.
- Measurements are refused when the header's solar radius (RSUN_REF, DSUN_OBS, RSUN_OBS) is inconsistent or the
  image's pixel size does not match its dimensions. Exact 2× or 4× binning left in a stale header is corrected
  automatically, and the check's verdict is shown in the result and exported.
- Sunspot areas from this standard method read about 1.4× NOAA/USAF region areas, which are known to be low (Meadows
  2020, MNRAS 497, 1110). Threshold results on images whose quiet Sun is not radially symmetric (for example AIA 1700
  and 4500) carry a warning.

**North Up** (on by default, in the display options and on the toolbar) turns frames that are stored rotated, such as
raw HMI at about 180°, north up when they are loaded, so the image agrees with NOAA/HEK labels, the coordinate grid and
the hover readout. Switching it reloads the frames and clears the measurements, after asking.

### Overlay Layers (multi-instrument coronagraph composites)

A CME is never visible in one instrument: the eruption starts on the disk (AIA, EIT, EUVI), crosses the low corona
(LASCO C2, COR1), and expands into the outer corona (LASCO C3, COR2), each imager blind to the others' domain
because of its occulter. The **Overlay Layers** panel appears in the sidebar for coronagraph views and blends
them into one image.

Features:

- Add SDO/AIA, SDO/HMI, SOHO/EIT, SOHO/LASCO C2/C3, STEREO SECCHI (EUVI, COR1, COR2, HI), or GOES/SUVI as a layer over the loaded coronagraph series
- Each layer's frames are searched and downloaded automatically, then time-matched to every loaded frame within the **Time match** window (30 minutes by default; widen it for a slow cadence or a patchy archive)
- Layers are reprojected onto the loaded series' WCS, masked to their own field-of-view annulus in solar radii, and alpha-blended widest field of view first
- Set **Colormap**, **Scale** (log/linear), **Opacity**, **Midtones** (gamma), and the **Inner / outer** field-of-view edges in R☉ for each layer independently; un-tick a layer to leave it out without losing its settings
- **Build Composite** runs in the background with a progress bar; the result works with the measurement tools, PNG save, and movie export
- The layers are blended each time a frame is drawn, so the view's colormap, contrast sliders, scale, NRGF filter and running or base difference keep working on the composite, and layer colormap, opacity and midtone edits show at once
- **AIA 193 Sun in the occulter** (Coronagraph Tools, LASCO C2/C3): one tick adds the AIA 193 Å layer from Helioviewer's JP2 archive and builds, filling the occulted centre with the whole AIA image, corona included, at true scale; **AIA colormap** recolours it at once
- A composite is saved in the project as its recipe and is built again when the project reopens; one built after a crop is cut to the same crop
- **Clear** drops the composite and restores the originally loaded frames

Notes:

- Each layer is color-mapped before blending, because the EUV disk and the white-light outer corona differ by orders of magnitude and a single normalization would make one of them invisible
- Coronagraph layers reproject under a spherical-screen assumption rather than the solar-surface assumption used for disk emission, since an optically-thin white-light feature has no unique line-of-sight depth. Layers that use it are flagged as approximate in the build notes: cross-observer coronagraph overlays are morphological context, not photometry
- SOHO/LASCO archive files carry no observer keywords, so an Earth-based observer is assumed (SOHO sits at L1, about 0.99 AU, so this is accurate to roughly 1%). The build notes state this once instead of warning per frame

Notes:

- JSOC's binned and cutout frames are made on the JSOC server and need the JSOC notify e-mail; the **Crop** tools crop locally after files are loaded.
- Metadata overlays require network access, but image-based region detection works on local files.

---

# 23. SunPy Multi-Mission Explorer

Path:

- **Solar Events → Archives → SunPy Multi-Mission Explorer**

Supported v1 instruments:

- **SDO/AIA** (map products)
- **SOHO/EIT** 171/195/284/304 A (map products)
- **SOHO/LASCO C2/C3** (map products)
- **STEREO-A/EUVI** (map products)
- **GOES/XRS** (time-series products)

Features:

- Search SunPy archives using spacecraft/instrument/time filters
- Download selected records into an app-managed cache
- Plot map products with frame stepping and running-difference mode
- Compute ROI image statistics (min/max/mean/median/std/P95/P99)
- Plot GOES/XRS channels and derive basic flare summary metrics
- Export plots and analysis summaries

Known limitations:

- Requires network access for archive search/download (cached files can be reopened offline)
- JSOC/HMI workflows are not part of v1

---

# 24. Support and Research Tools

### Report a Bug

Use **About → Report a Bug...** to open the in-app diagnostics workflow.

- Capture session details, environment information, and user notes in a single report dialog.
- Generate a diagnostics ZIP bundle that can include structured provenance summaries for easier troubleshooting.
- Open a prefilled GitHub issue draft or copy the issue text before submitting.

### Cite this Software

If you use e-CALLISTO FITS Analyzer in your research, please cite:

> G. L. S. S. Liyanage, J. Adassuriya, K. P. S. C. Jayaratne, C. Monstein, and P. K. Manoharan.
> "e-CALLISTO FITS analyzer: a software framework for CALLISTO solar radio data."
> *RAS Techniques and Instruments*, **5**, rzag056, 2026.
> DOI: [10.1093/rasti/rzag056](https://doi.org/10.1093/rasti/rzag056)

```bibtex
@article{liyanage2026ecallistofitsanalyzersoftware,
      title={e-CALLISTO FITS analyzer: a software framework for CALLISTO solar radio data},
      author={Liyanage, G L S S and Adassuriya, J and Jayaratne, K P S C and Monstein, C and Manoharan, P K},
      journal={RAS Techniques and Instruments},
      volume={5},
      pages={rzag056},
      year={2026},
      month={01},
      issn={2752-8200},
      doi={10.1093/rasti/rzag056},
      url={https://doi.org/10.1093/rasti/rzag056},
}
```

The same details are available in the app: use the **Cite this Software** button in the main window to open
the citation dialog, which copies either the formatted citation or the BibTeX entry to the clipboard.

### Donate

e-CALLISTO FITS Analyzer is free and open source. If it helps your work, you can support its development on
[GitHub Sponsors](https://github.com/sponsors/SaanDev/). The **♥ Donate** button beside **Cite this Software**
in the main window, and **About → Donate...**, open that page in your web browser. Lite has the same button.

### Check for Updates

The app asks GitHub for the latest release shortly after it opens. If there is a newer version, a window offers it; otherwise nothing appears. **Close** puts the update off until the next start.

Use **About → Check for Updates...** to check at any other time.

- If a newer version is available, the app shows the current and the latest version.
- **Update and Restart** downloads the update, checks it against the SHA-256 that GitHub lists, installs it and opens the app again. Unsaved project changes are asked about first. The app opens again without a file; open your project from **File → Recent Projects**.
  - Windows asks for permission once. The installers are not signed, so it says "Unknown publisher".
  - The `.deb` and the `.rpm` are installed by the system's package manager, which asks for your password.
  - An AppImage and the macOS app replace themselves. The AppImage keeps its file name.
  - If you refuse the permission, nothing changes and the app stays open.
- **Download** only saves the installer/package to your selected location. It is the only choice when a copy cannot replace itself: one run from source, one opened from the disk image, or one in a folder you cannot write to.
- On Windows and Linux the check offers the installer for the processor the running copy was built for (x64 or ARM64), and the full app and Lite are each offered their own installer.
- On Linux it also offers the package type the copy was installed from: the `.deb`, the `.rpm` or the AppImage. An AppImage it downloads is already executable.
- If you are up to date, the app confirms your current version.
- If the check fails (for example, no network), the app shows a clear error message.

---

## ⚡ Solar Image Playback Performance

High-resolution image sequences (AIA/HMI at 4096x4096, EUVI, LASCO) are rendered
by the Solar Image Analysis window. Three things dominated a frame and have been
fixed:

- Display clip limits were computed with two separate percentile sorts over a
  compacted copy of the frame. They now take a single pass with no copy.
- The matplotlib renderer rebuilt the figure, axes and colorbar for every frame.
  It now updates the existing image in place whenever nothing structural changed.
- Frames were promoted to float64 throughout the render and movie-export paths,
  doubling every allocation for precision an 8-bit image cannot show.

While a sequence is **playing**, and while a **clip slider is being dragged**,
the viewer switches to a fast preview: display limits come from a subsample of
the frame (accurate to well under one of the 256 display levels) and the
matplotlib canvas is fed an image decimated to the widget's own pixel count,
scaled for Retina/4K displays. Both revert the instant playback stops or the
slider settles, so stepping, zooming and inspection stay at full resolution.

**This never affects analysis.** Measurements, statistics, region extraction,
FITS export and movie export all read the full-resolution array; only what is
painted on screen during motion is approximated.

### Row statistics

Background subtraction and RFI cleaning need several quantiles from the same
rows. `np.nanmedian` and `np.nanpercentile` each sort internally, so the chain
used to sort the same rows five or six times over. `src/backend/common/array_stats.py`
sorts once and reads every requested quantile off the sorted rows, matching
`np.nanpercentile(..., axis=1)` semantics exactly — including its treatment of
infinities and all-NaN rows.

---

## 🛠️ Build and Packaging

### All installers at once (GitHub Actions)
- **Actions → Release installers → Run workflow** builds all 18 installers (full app and Lite; Windows x64 and ARM64, macOS, and a `.deb`, `.rpm` and AppImage for Linux x64 and arm64) on GitHub's machines, checks their names, and uploads them to a draft release for you to check and publish.
- Step-by-step guide: [docs/build/github-release.md](docs/build/github-release.md).

### Prerequisites
- Python 3.12 is recommended for Windows local development and packaging.
- Python 3.12+ is recommended for macOS local development and packaging.
- Linux packaging scripts can also work with Python 3.11+ when required by the target system.

### Run from Source
- Create and activate a virtual environment.
- Install dependencies:
  - `python scripts/install_requirements.py`
- Start the app:
  - `python src/main.py`
- On Windows source runs, plotting imports are prepared before the splash appears. The first run after a dependency change may briefly print `Preparing plotting runtime...`; allow it to finish.
- Windows: if `PySide6.QtCore` fails with `ImportError: DLL load failed`, repair the venv and reinstall the pinned runtime stack:
  - `powershell -ExecutionPolicy Bypass -File .\packaging\windows\repair_windows_venv.ps1`
  - `.\venv\Scripts\python.exe src\main.py`
- The Windows repair script requires Python 3.12 by default and will not silently fall back to Python 3.14 or another installed version. To explicitly use another tested version, pass `-PythonVersion`.
- Start the standalone Kyoto Dst index plotter:
  - `python src/ui/space_weather/dst_index_gui.py`
- Start the standalone GFZ Kp index plotter:
  - `python src/ui/space_weather/kp_index_gui.py`
- Start the standalone GOES SEP proton flux plotter:
  - `python src/ui/space_weather/goes_sgps_gui.py`

### Build dependencies
- Install runtime dependencies:
  - `python scripts/install_requirements.py`
- Install build tooling:
  - `python -m pip install pyinstaller pyinstaller-hooks-contrib`
  - macOS only: `python -m pip install py2app`

### Windows (PyInstaller + optional Inno Setup installer)
- Recommended scripted build:
  - `powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_windows_installer.ps1`
- Optional app-folder-only build:
  - `powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_windows_installer.ps1 -SkipInstaller`
- Manual installer script:
  - `packaging/windows/FITS_Analyzer_InnoSetup.iss`

### Windows on ARM (ARM64)
- Build on a Windows 11 ARM64 PC or VM; PyInstaller cannot cross-build, and the script refuses an x64 Python running under emulation.
- It needs the ARM64 Python 3.12 or 3.13 installer from python.org, Visual Studio 2022 Build Tools with the C++ ARM64 build tools and a Windows 11 SDK, Rust from [rustup.rs](https://rustup.rs) and Inno Setup 6.3 or newer. Several dependencies have no ARM64 wheel on PyPI and are compiled on the first run, which takes 20 to 40 minutes.
- Build:
  - `powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_windows_arm64.ps1`
- Expected output:
  - `dist/e-CALLISTO_FITS_Analyzer_v3.4.0-beta_Setup_arm64.exe`
- Lite's ARM64 installer has its own script, which cross-compiles and also runs on an x64 PC:
  - `powershell -ExecutionPolicy Bypass -File .\lite\packaging\windows\build_windows_arm64.ps1`

### Linux (.deb + PyInstaller)
- Build the `.deb` on Linux. Do not run this step on macOS or Windows: PyInstaller bundles binaries for the host OS, and `build_deb_linux.sh` uses Linux tools such as `dpkg`, `apt-get`, and `fpm`.
- Ubuntu 24.04 on `amd64` is recommended for the release package. Other Debian/Ubuntu versions can work if they provide Python `3.11+`.
- Native Debian/Ubuntu prerequisites:
  - `sudo apt-get update`
  - `sudo apt-get install -y python3 python3-venv python3-pip ruby ruby-dev build-essential desktop-file-utils binutils patchelf libgl1 libegl1 libxkbcommon-x11-0 libxcb-cursor0`
  - `sudo gem install --no-document fpm`
- Build the package:
  - `PYTHON_BIN=/usr/bin/python3 PIP_INDEX_URL=https://pypi.org/simple bash packaging/linux/build_deb_linux.sh`
- If the target Linux machine has a different Python `3.11+` interpreter, point at it explicitly:
  - `PYTHON_BIN=/usr/bin/python3.13 PIP_INDEX_URL=https://pypi.org/simple bash packaging/linux/build_deb_linux.sh`
- If the repository was copied from macOS/Windows or contains an existing non-Linux `.venv`, always set `PYTHON_BIN` explicitly. The Linux build script creates its own `.venv-build`, but it otherwise tries to reuse `./.venv` when present.
- If you see `.venv-build/bin/python: bad interpreter: No such file or directory`, remove the stale build virtual environment and rerun the build:
  - `rm -rf .venv-build`
  - `PYTHON_BIN=/usr/bin/python3 PIP_INDEX_URL=https://pypi.org/simple bash packaging/linux/build_deb_linux.sh`
  - Current versions of `build_deb_linux.sh` remove `.venv-build` automatically before recreating it.
- Build from macOS with Docker:
  - `docker run --rm -it --platform linux/amd64 -v "$PWD":/work -w /work ubuntu:24.04 bash`
  - Inside the container, run:
    - `apt-get update`
    - `apt-get install -y python3 python3-venv python3-pip ruby ruby-dev build-essential desktop-file-utils binutils patchelf libgl1 libegl1 libxkbcommon-x11-0 libxcb-cursor0`
    - `gem install --no-document fpm`
    - `PYTHON_BIN=/usr/bin/python3 PIP_INDEX_URL=https://pypi.org/simple bash packaging/linux/build_deb_linux.sh`
- Expected output on `amd64`:
  - `dist/e-callisto-fits-analyzer_3.4.0-beta_amd64.deb`
- Install the generated local package using a path, not a bare filename:
  - `sudo apt install -y ./dist/e-callisto-fits-analyzer_3.4.0-beta_amd64.deb`
  - If you are already inside `dist`, use `sudo apt install -y ./e-callisto-fits-analyzer_3.4.0-beta_amd64.deb`
- A pre-release `.deb` is numbered with `~` inside the package (`3.4.0~beta`), so `apt` sorts it before the final `3.4.0`; the file name keeps `3.4.0-beta`.
- Manual PyInstaller build only creates the Linux app folder, not the `.deb`:
  - `pyinstaller packaging/pyinstaller/FITS_Analyzer_linux.spec`

### Linux arm64 (.deb)
- Build on Ubuntu 24.04 arm64 (an ARM server, a Raspberry Pi or a VM on an Apple silicon Mac). PyInstaller cannot cross-build, and the package needs the glibc of the machine it was built on, so 24.04 gives a package for 24.04 and newer.
- Build:
  - `bash packaging/linux/build_deb_linux_arm64.sh`
- Expected output:
  - `dist/e-callisto-fits-analyzer_3.4.0-beta_arm64.deb`
- Lite's arm64 package has its own script:
  - `bash lite/packaging/linux/build_deb_linux_arm64.sh`

### Linux .rpm and AppImage (other distributions)
- After the `.deb` build, on the same Ubuntu machine and CPU, one script packs the same app folder (`dist/e-callisto-fits-analyzer/`) as an `.rpm` and an AppImage:
  - `bash packaging/linux/build_rpm_appimage_linux.sh`
- It installs `rpm` (for `rpmbuild`) with `apt` and uses `fpm`, as the `.deb` build does, and downloads appimagetool 1.9.1, checked against its published SHA-256. `PACKAGES=rpm` or `PACKAGES=appimage` builds just one; `INSTALL_DEPS=0` installs nothing; `APPIMAGETOOL=/path` uses an appimagetool you already have.
- Expected output (`arm64` on an arm64 machine):
  - `dist/e-callisto-fits-analyzer_3.4.0-beta_amd64.rpm`
  - `dist/e-callisto-fits-analyzer_3.4.0-beta_amd64.AppImage`
- The `.rpm` names its dependencies by library (`libGL.so.1`, `libxcb-cursor.so.0` ...), which every RPM distribution provides under its own package names. It is numbered `3.4.0-0.beta` for the beta, so the final `3.4.0-1` sorts after it.
- Both carry a `package-format` file beside the app's executable, which the update check reads to offer the same package type again.
- Lite's script works the same way, from the files its `.deb` build staged in `lite/dist/deb/`:
  - `bash lite/packaging/linux/build_rpm_appimage_linux.sh`
- Install or run them:
  - Fedora and the RHEL family: `sudo dnf install ./dist/e-callisto-fits-analyzer_3.4.0-beta_amd64.rpm`
  - openSUSE: `sudo zypper install --allow-unsigned-rpm ./dist/e-callisto-fits-analyzer_3.4.0-beta_amd64.rpm`
  - AppImage: `chmod +x ./dist/e-callisto-fits-analyzer_3.4.0-beta_amd64.AppImage` and run it

### macOS (.dmg + py2app)
- For a non-programmer-friendly walkthrough, see
  [Build the macOS app from source](docs/build/macos.md).
- Build the `.app` and the disk image in one step:
  - `bash packaging/macos/build_macos_dmg.sh`
- Expected output on Apple silicon:
  - `dist/e-callisto-fits-analyzer_3.4.0-beta_macOS_arm64.dmg`
- Re-wrap an existing `dist/*.app` without rebuilding it:
  - `SKIP_APP=1 bash packaging/macos/build_macos_dmg.sh`
- Build the app bundle only:
  - `python packaging/macos/setup.py py2app`
- The build needs roughly 6 GB of free disk: the bundle is about 2.2 GB, and the
  temporary read-write image adds another 3.2 GB before it is compressed. The
  script reports both numbers and falls back to a plain `hdiutil` layout when
  there is not enough room for `dmgbuild`; force that path with `DMG_STYLE=plain`.
- Signing: `codesign --deep` is not sufficient for a py2app bundle. py2app
  rewrites Mach-O load commands in every bundled library, which invalidates
  their signatures, and `--deep` never descends into
  `Contents/Resources/lib/python3.13/` where PySide6's Qt frameworks live. The
  app then launches but is killed with `SIGKILL (Code Signature Invalid)` as
  soon as it loads QtWebEngine. `packaging/macos/codesign_macos_bundle.py`
  signs every Mach-O inside-out and is run automatically by the build script.
  Note that `codesign --verify --deep --strict` passes on an affected bundle,
  so it cannot be used to detect this.
- Builds are ad-hoc signed and not notarized, so other machines need
  right-click -> Open on first launch. For public distribution, sign with a
  Developer ID identity:
  - `CODESIGN_IDENTITY="Developer ID Application: ..." bash packaging/macos/build_macos_dmg.sh`
- Notarization is a separate step the build script does not perform. After
  signing with a Developer ID, submit the image yourself:
  - `xcrun notarytool submit dist/<name>.dmg --keychain-profile <profile> --wait`
  - `xcrun stapler staple dist/<name>.dmg`
- Verify a finished build:
  - `python scripts/smoke_test_packaged.py --timeout 25`

### Generic cross-platform spec
- Alternative build entry:
  - `pyinstaller packaging/pyinstaller/FITS_Analyzer.spec`

---

## 📄 Notes

- Supports `.fit`, `.fits`, `.fit.gz`, and `.fits.gz`
- Project save/load format: `.efaproj`
- Live noise reduction with preserved zoom, pan, and axis format
- Cursor-based data readout for time, frequency, and intensity
- Provenance/report export and diagnostics bundles are available from the desktop UI
- Improved plotting area for clearer scientific visualization
- Robust export system with OS-aware save handling
- Major plots are publication ready
- Linux fallback for problematic GPU stacks: `CALLISTO_FORCE_SOFTWARE_OPENGL=1`
- Linux Qt platform fallback: Wayland is used by default when the desktop session provides it. If a specific Ubuntu/Wayland setup has Qt input issues, try `CALLISTO_PREFER_QT_XCB=1`; explicit `QT_QPA_PLATFORM` values are respected.

---

## ⭐ Credits

Developed by **Sahan S. Liyanage**  
Astronomical and Space Science Unit  
University of Colombo, Sri Lanka
