# e-CALLISTO FITS Analyzer v3.3.2

v3.3.2 updates the Type II analysis for spectra with several events. Each lane gets its own named analysis session, the band-splitting window holds several events, and figures, data exports and the project report cover all of them. The band-splitting window is also easier to use on a zoomed view, shows its times in UT, and exports its results to Excel, CSV, TXT or JSON.

v3.3.2 opens every v3.3.1, v3.3.0 and v3.2.0 project; their analysis becomes **Session 1** (rename it as you like) and band-splitting event **Event 1**. Projects it saves still open in v3.3.1, which shows the selected session and the active event only.

## What's new

### Several events on one spectrum

- **Named analysis sessions.** The main window's **Analysis Summary** panel is now **Analysis Sessions**: a list of named sessions (A1f, A1h, B1, B2 ...), each with its own maximum intensities and Analyzer fit. Lasso a lane and press **New**, and type any name; nothing is named for you. **Rename**, **Copy** and **Delete** manage them. **Max Intensities** asks whether to start a new session when the selected one already has maxima. The Maximum Intensities and Analyzer windows show the selected session, with an **Analysis session** box to switch it, and its name in their titles and suggested file names.
- **Several band-splitting events.** The new **Events** box adds, renames and deletes events. Each event has its own points, fits and results, and chooses the named session of its upper and lower band. The other events are drawn faded while you pick.
- **Annotations.** **Settings → Annotations** chooses what is drawn over the spectrum: lane names, points and fit lines, a results box with X, M<sub>A</sub>, V<sub>A</sub> and B, and the averaging intervals. Switch all off for a clean spectrum.
- **Save Plot** asks whether to save the active event or all events on one graph; both are OriginPro-style graphs. The B-versus-R graph draws one curve per event.
- **Colormap.** The band-splitting window has its own colormap choice.
- **Data exports in four formats.** The band-splitting **Export Results** and the Analyzer's **Save Data** write Excel, CSV, TXT (tab-separated) or JSON; choose the file type when saving. A CSV export puts the Points and BvR tables in files beside the Summary file. Each format can add rows to a file of its type saved earlier. The band-splitting export writes one Summary row per event, with the event and session names; the Points and BvR tables name the event. The Analyzer export has a `session_name` column.
- **Project report.** An **Analysis Overview** with a table of sessions and one of events, a part for each session and event, a figure of all events and each event's own figures.

### Type II band-splitting

- **Zoom while picking points.** Scroll the wheel, or use the new **Zoom Box** button and drag a rectangle around the split lanes. **Pan** drags the view and **Reset View** shows the whole spectrum again. The zoom now stays put while you add points, so both bands can be picked at the same zoom; before, the view jumped back to the whole file after every click. Save Plot and the project report use the zoom on screen, and the project keeps it.
- **UT times.** The time axis reads in UT, and the averaging interval and t<sub>start</sub> show UT with the seconds in brackets. **Time Axis** switches back to seconds.
- **Your own titles and axis labels.** **Settings → Labels** sets the title and axis labels of the spectrum and of the B-versus-R plot. Empty fields keep the defaults, and the default spectrum title now includes the UT interval of the picked points.
- **A named session per band.** Each event chooses which session supplies the shock speed and starting frequency for **Calculate** (the upper band by default). Before, the last Analyzer run was used whichever band it was made on. The results name the session used, and are cleared when that session's fit changes.
- **Export Results** writes a **Summary** row per event (UT interval, compression ratio X, Alfvén Mach number M<sub>A</sub>, Alfvén speed V<sub>A</sub>, magnetic field B, bandwidth, drift, the shock speed and session used, and both fits), the picked **Points**, and the **BvR** profile. It can also add rows to a file it made earlier.

## Fixes

- After a lasso, the band-splitting window showed only the isolated lane. It now shows the whole spectrum, so every lane can be picked.
- The Analyzer's Excel export wrote `UNKNOWN` as the station for files named by station code, such as `GAURI_20141105_...`. It now finds the station (`INDIA-GAURI`).
