# e-CALLISTO FITS Analyzer v3.4.0 (draft)

These are the changes since v3.4.0-beta. The beta's own notes are in [RELEASE_NOTES_v3.4.0-beta.md](RELEASE_NOTES_v3.4.0-beta.md); add them, the downloads table and the release text here when v3.4.0 is prepared.

## The magnetic field B can differ from earlier versions

The band-splitting calculation is more accurate, so B, and with it the B-versus-R curve, can change for the same picked points. Results saved by the beta or by v3.3.1 and earlier are **not** changed: they are shown as saved, marked "Made with an earlier method", until you press **Calculate**.

- **Density from the lower band.** The formula for B needs the plasma ahead of the shock, which the lower band shows in the usual interpretation of band splitting. Earlier versions used the Analyzer's starting frequency, normally that of the upper band, which gives a B higher by a factor of √X (about 20% at X = 1.44). **Options → Density for B from** sets it back to the upper band.
- **Harmonic lanes in B versus R.** When the Analyzer's session is set to harmonic emission, the curve now uses half the observed frequency, as the single B value already did. Before, B on the curve was twice too high.
- **The Analyzer's density model in B versus R.** Shock heights follow the density model chosen in the Analyzer. Before, they always used Newkirk.
- **The Analyzer's t₀.** The fits of both bands use the time origin of the session that supplies the shock speed, so both windows fit a lane in the same way.
- **Averages where both bands were picked.** X and the averages use the time both bands cover, instead of extending the lower fit. When the bands do not overlap, the window says so.
- **Errors.** X, M<sub>A</sub>, V<sub>A</sub> and B have ± errors from the scatter of the points and the Analyzer's shock-speed error. The uncertainty of the density model is not included. Two points on a band leave no scatter, so no error is given.

## Some frequencies and times differ from earlier versions

Five older faults are fixed, in the full app and in Lite. The first three can change results that depend on a frequency or a time.

- **Learmonth frequencies.** The spectrograph has two bands, 25–75 and 75–180 MHz, with [different channel steps](https://sws.bom.gov.au/World_Data_Centre/2/8/8). The app gave both one step, which put frequencies up to 27.5 MHz too high. New conversions are right, and files converted by earlier versions are corrected when you open them; the files themselves are not changed. **Saved projects keep their old frequencies:** drift rates and shock speeds from Learmonth data should be measured again from the file.
- **Channels at their own frequency.** Plots drew the channels evenly spaced, although many receivers use uneven steps. In a HUMAIN file, a burst at 50 to 150 MHz appeared at about 75 to 230 MHz; most stations differ by a few MHz. Every plot and saved figure now follows the frequency table of the file. The lasso cuts out the channels you surround in the new picture. Points, annotations and drift lines placed by hand on such a plot in earlier versions have the frequencies of the old picture. The test rows at the end of a file, which all have the same frequency, are no longer visible; the data still contain them.
- **Missing time between files.** When a recording stopped early, the next file was joined directly to it, and everything after it appeared too early. Gaps of more than 2 seconds now stay blank. Complete files are joined as before.
- **Decimals in Export to FIT.** **Auto** rounded processed data to whole numbers, so 3.7 dB was saved as 4. It now saves data with decimals or blank samples as 32-bit floating point. Files without decimals are saved as before, and the whole-number formats are still in the list.
- **Station names with an underscore**, such as Malaysia_Banting, were cut at the underscore, and their files could not be combined.

## How far a Type II result can be trusted

- **Compare Models.** A card in the band-splitting window lists the shock speed, V<sub>A</sub> and B of the event for all five density models, for the initial and the average shock speed, and the range between them. X and M<sub>A</sub> do not depend on the model, and B changes only through the shock speed.
- **Repeat Picks.** Pick the same two lanes at least three times, without seeing the earlier points, and the window gives the mean and the spread of X, M<sub>A</sub>, V<sub>A</sub> and B beside the fit's own error. The shock speed stays fixed, so the spread shows only how much the band picking matters. The event keeps its own points and results, and the attempts are saved with the project.
- Both are in the **Export** file, as the new sheets **Models** and **Repeats**, and in the project report.
- **Shock speed checked against a published event.** The Arecibo burst of 2 March 2022 ([arXiv:2603.26086](https://arxiv.org/abs/2603.26086)) is now one of the automatic tests. The published averages come back from the same picks: a drift of −0.0400 MHz/s, a shock speed of 449 km/s and a height of 1.715 R☉. The paper's Table 3 was made with the averaging of versions up to 2.4.1, over the picked points. Since v2.5.0 the Analyzer averages along the fitted curve, as the paper's Eq. 41 describes, and v3.4.0 keeps that. It gives 443 km/s for these picks, and was 5 to 7 km/s below the older averaging each time the lane was drawn again. Drawing the lane again also moves either speed by up to about 9 km/s. The ± of an average speed or height is the scatter along the fitted curve only: it leaves out the choice of lane and of density model, so the real uncertainty is larger.
- **Band splitting checked against a published event.** For the burst of 13 June 2010 ([Vasanth et al. 2014](https://arxiv.org/abs/1305.1760), Table 2), the app's formulas give the published M<sub>A</sub>, V<sub>A</sub> and B at all three times to within half a percent, from the paper's X, frequency and shock speed. The paper also takes the density from the lower band; the upper band would give a B about 20% higher or more. The picking of the lanes is not part of this check, because the paper does not list its points.

## Shock and CME heights on one graph

**Analysis → Shock and CME Heights** draws the radio shock of an Analyzer session and the CME recorded in the project on one UT axis:

- the shock's height with the session's density model, and a band for all five models;
- the front points and circles recorded in Solar Image Analysis, marked as measured on the sky;
- the recorded GCS apex and GCS shock heights with their errors.

The CME's height-time fit is extended back to the burst, with its 95% range. The window says whether the shock was above, level with or below the CME front, and gives the ratio of the heights. It calls the shock above or below only when all five density models lie outside that range, and says when the CME's track is too short or too uncertain, or when another fit degree would change the answer. The result suggests a shock at the CME's nose or flank but does not prove it, because metric Type II bursts usually start below a coronagraph's view.

**Save Graph** and **Save Data** save what is shown, and the graph is in the project report when the project has both sides.

## A simpler band-splitting window

- **Automatic or manual fitting.** With **Fitting: Automatic** (the default) a band is fitted from its second point, and the results update with every change. With **Manual**, nothing is fitted until you press **Fit** and **Calculate**, and changing a point clears the fit and results that no longer belong to it. The choice is remembered. One **Fit** button, shown for manual fitting, replaces **Fit Active** and **Fit Both**. X and M<sub>A</sub> no longer need an Analyzer run.
- **V<sub>A</sub> and B for both shock speeds.** The results show them for the initial and for the average shock speed, each with its error. X and M<sub>A</sub> do not depend on the shock speed.
- **Stop picking.** **Stop Picking** in the side panel, a second press of **Points**, or Esc ends picking; clicks then add nothing.
- **Lanes named by event and band.** The graph labels read "A1-Upper Band" and "A1-Lower Band" for the event A1, on screen and in saved figures. The beta used the session names. On screen, a name with no room at the left of its lane moves above or below it.
- **Results at the top** of the side panel, with one line saying what is still missing. The fits, averages and Analyzer values are under **Details**; the density band, time axis, colormap and the shock speed for B versus R are under **Options**.
- **Correct a point directly.** In **Points** mode, drag a point to move it and right-click it to delete it. **Undo** (Ctrl+Z) takes back any change to the points.
- **Snap to peak** (off by default) moves a click to the intensity maximum near it.
- **Sessions chosen for you when it is clear.** When exactly one named session follows the picked points, the window chooses it and says so. **Shock speed from** appears only when both bands have a session.
- **Labelled buttons** and one **Export** dialog that asks for the events and for a new or existing file.
- **Faster.** Adding a point no longer redraws the spectrum: a click takes about 9 ms on a 15 minute or a 1 hour file, against 17 to 89 ms before.

## A spectrum from an image

Older observations often survive only as a picture. **File → Import from Image…** turns a PNG, JPG, GIF, TIFF or BMP into a FITS file with real time and frequency axes, and opens it for the same analysis as any other file. A picture can also be dropped on the main window or pasted.

- **You confirm the axes.** The app finds the plot, the ticks and the colour bar; you type the values of two ticks for each axis, or those at the edges of the data where the picture has no ticks. The rebuilt spectrum is drawn below the picture as you type.
- **Intensity from the colours.** With two values from the colour bar, the data have its unit. Otherwise the intensity is relative, from 0 to 255. Palettes, known colormaps and brightness work too.
- **Several bands in one picture**, as in Culgoora plots, are joined into one spectrum. Logarithmic frequency axes are supported.
- **It looks like the picture.** The file opens with the colours and the range of the picture. They are the colormap **From Image** in **Graph Properties**, and any other colormap can be chosen instead.
- **Saved layouts.** The next picture of the same kind needs only its times and date.
- **Always marked.** The title, FITS header, provenance report and project report say that the data came from an image. dB and archive stepping are off for these files, and they cannot be combined with files from a receiver.

**How far to trust it.** I converted 18 public e-CALLISTO pictures and compared them with their own FITS files, with the same simulated picks on both:

| Bursts | Speed from the picture against the FITS file |
|---|---|
| Type II, little or no clipping (8 lanes) | 0.3 to 3% higher, less than the scatter of repeated picks |
| Type II, clipped (4 lanes, two events) | about 2% higher in one event, **about 12% in the other** |
| Type III (9 bursts) | 5 to 16% off, one 33% |

A picture draws every strong signal beyond its colour scale in one colour, so the true peak of a clipped lane is lost. The app shows how much of the picture is clipped, warns when picked points lie there, does not snap those points to a peak, and marks the drift rates of fast bursts as approximate. Tilted scans are not corrected.

**Lite has the same import**, with the same results and the same warnings. See [Lite](#lite).

## Windows that fit any screen

- **Every window opens inside the screen**, from a 1024 × 768 or 1280 × 720 laptop to a portrait or 4K monitor. Rows of controls continue on a second line instead of being cut, and tall panels scroll. Plot windows open larger on large screens.
- **More compact controls** in the modern view: fields and buttons are lower, ticked boxes show a tick, the active mode is highlighted, and the main action of a window is blue.
- **Main window.** A long file name no longer pushes the colorbar out of view, and the toolbar uses smaller icons on a narrow window instead of hiding **Donate** and **Cite this Software**.
- **Maximum Intensities** has its controls in one row above the plot.
- **Analyzer.** The plot buttons are above the plot, and **Save Graph**, **Save Data** and **Extra Plots** are below it, always in view. The density model, fit, shock results and model comparison are cards that fold.
- **Downloader.** The server is chosen beside the tabs, the buttons sit with the file list they act on, and the Burst List scrolls instead of drawing controls over each other on small screens.
- **Solar Image Analysis, GCS and the event figure composer.** The CME tracking tab scrolls on short windows, the GCS controls move beside the images when that shows the images larger, and the composer's tables show their rows.
- **Geomagnetic Response** shortens long download errors; the full text is in the tooltip.

## Spanish and German (beta)

**View → Language** shows the windows in **Español** or **Deutsch**. Every open window changes at once, without a restart, and keeps its data, selections and unsaved work. The choice is also used at the next start. English stays the default.

- **Translated:** the menus, buttons, tooltips, status messages and dialogs of every window.
- **In English in every language:** plot titles and axis labels, exported files and saved figures, project reports, project files, this software's citation, the User Guide, and the technical detail under an error message.
- **Lite has both languages too**, in the same menu and with almost the same wording. See [Lite](#lite).
- **Same results.** Measurements, exports and projects do not depend on the language, and a project saved in one language opens in the others.
- **Beta** means that no fluent speaker with a solar physics background has checked the wording yet, so some terms may be unusual or wrong. **View → Language → Report Wrong Wording…** opens a report. The [glossary](../translation_glossary.md) lists the main terms and marks the ones that could not be confirmed in a published text.

## Updates without the installer

When a newer version is out, a window offers it shortly after the app opens. **Update and Restart** downloads the new version, checks it, installs it and opens the app again, in the full app and in Lite, on Windows, macOS and Linux. **About → Check for Updates…** opens the same window at any time.

- Unsaved project changes are asked about first. If you refuse the permission that Windows or Linux asks for, nothing changes and the app stays open.
- The download is compared with the SHA-256 that GitHub lists for the release. A damaged file is deleted, not installed.
- **Download** still saves the installer, as before.
- **From v3.4.0 on.** The beta and earlier versions do not have the button, so v3.4.0 itself is installed as before.

## Exports and report

- The Summary table gives the shock speed, V<sub>A</sub> and B for both the initial and the average speed, in columns ending in `_initial` and `_average` (these replace `alfven_speed_VA`, `magnetic_field_B`, `shock_speed_used` and `shock_speed_mode`); `BvR_shock_speed` says which one the B-versus-R curve used. It also has new columns for the errors, `density_band`, `harmonic_number`, `t0_s` and `method` (2 for this method, 1 for results of earlier versions). Rows cannot be added to a file exported by the beta, which has other columns; the export says so and leaves the file as it is.
- The project report shows V<sub>A</sub> and B for both shock speeds with their errors, and says how B was made.

## Also new

- **Help → Solar Observer (Live Spectra)** opens [solarobserver.org](https://solarobserver.org/), which shows live e-CALLISTO spectra.
- For developers: `python scripts/update_translations.py` collects new window text and compiles the translations, and the tests fail when text is left untranslated.
- For developers: the full app's tests run on GitHub for Windows, macOS and Linux with every change to the code, and `python tests/run_ui_tests.py` runs the window tests side by side.

## Fixes

- In narrow panels, the last line of a longer note or result could be hidden, for example a warning in the surface measurements of Solar Image Analysis. Sections now make room for the whole text.
- Refitting a session left the results of band-splitting events not on show as they were, while the export wrote the new shock speed beside them. Every event that uses the session is now recalculated.
- The height axis of the B-versus-R graph on screen showed clock times when the spectrum was in UT.
- With hardware acceleration, a spectrum with empty pixels or gaps, such as a combined file with missing frequencies, could be drawn in only a few harsh colours when the thresholds were narrow. The same happened in the SWAVES panel, the band-splitting window and Lite. The data were not affected.
- Without hardware acceleration, the title of a newly opened file could still say "Background Subtracted" from the file before.

## Lite

- **A spectrum from an image** under **File → Import from Image…**, as in the full app: drop, paste or open a picture, type the values of two ticks for each axis, and analyse the result like any other file. Lite reads the same values from a picture as the full app and writes the same FITS file. The title, header and reports name the picture, the file opens with the picture's colours, and Maximum Intensities, the Analyzer, band-splitting and **Estimate Drift Rate** warn about clipped points and fast bursts. The first start of Lite takes over the full app's saved layouts.
- **Spanish and German (beta)** under **View → Language**, as in the full app: every open window changes at once and keeps its data and unsaved work, and plots, exported files, reports and the User Guide stay in English. The first start of Lite takes over the language chosen in the full app; after that, each has its own setting.
- Lite's buttons and input fields now have the full app's new, lower shape, so its dialogs are smaller. Check boxes show a tick mark, and the button that **Enter** presses in a message box has a blue outline.
- Fixed in Lite: in light mode on a dark-mode Windows, the Analyzer's results, the dates in the date pop-up and other areas were dark with dark text. Light mode now looks the same whatever Windows uses.
- Fixed in Lite: the color dialog's brightness slider had no arrow.
- Fixed in Lite: a list whose last row was only partly visible drew that row's tick mark below the list.
- Lite uses the same formulas, with the density from the lower band unless the project says otherwise. It shows results saved by earlier versions as they are, until you press **Calculate** again.
- Lite's project report gives V<sub>A</sub> and B for the initial and the average shock speed, as the full app's does.
- Fixed in Lite: a project whose maximum intensities cover only part of the recording, such as an isolated burst or points left after removing outliers, opened with a warning and without its analysis windows.
- Fixed in Lite: the project report showed a Type II figure without any band points. It now says that there is no band-splitting analysis.
- A new fit in Lite's Analyzer clears band-splitting results that came from the old shock speed. Before, they stayed on show beside the new speed.
- Lite keeps every named session and band-splitting event when it saves a project from the full app. In the beta, only the ones on show were saved. Lite still shows one session and one event, the ones on show when the project was saved, and its Analysis Summary names them. Changes made in Lite go to those two, and the full app brings the other events up to date when it opens the project.
- Lite has no **Compare Models**, **Repeat Picks** or **Shock and CME Heights**. The repeated picks of a project stay in it when Lite saves it.
- In Lite, an event whose shock speed comes from another session than the one on show now uses that session's values. Before, it used those of the session on show.
