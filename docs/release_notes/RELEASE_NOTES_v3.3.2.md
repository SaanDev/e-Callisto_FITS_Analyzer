# e-CALLISTO FITS Analyzer v3.3.2

v3.3.2 is a small update to v3.3.1. It makes the Type II band-splitting window easier to use on a zoomed view, shows its times in UT, and exports its results to Excel.

v3.3.2 opens every v3.3.1, v3.3.0 and v3.2.0 project. Projects it saves open in v3.3.1, which ignores the new band-splitting settings.

## What's new

### Type II band-splitting

- **Zoom while picking points.** Scroll the wheel, or use the new **Zoom Box** button and drag a rectangle around the split lanes. **Pan** drags the view and **Reset View** shows the whole spectrum again. The zoom now stays put while you add points, so both bands can be picked at the same zoom; before, the view jumped back to the whole file after every click. Save Plot and the project report use the zoom on screen, and the project keeps it.
- **UT times.** The time axis reads in UT, and the averaging interval and t<sub>start</sub> show UT with the seconds in brackets. **Time Axis** switches back to seconds.
- **Your own titles and axis labels.** **Settings → Labels** sets the title and axis labels of the spectrum and of the B-versus-R plot. Empty fields keep the defaults, and the default spectrum title now includes the UT interval of the picked points.
- **One Analyzer run per band.** Each Analyzer run is remembered, even when the band-splitting window is closed. A run goes to the band selected in the band-splitting window, or else to the next band without a run. The new **Analyzer Runs** box shows the run used for each band and lets you choose which one supplies the shock speed and starting frequency for **Calculate** (the upper band by default). Before, the last Analyzer run was used whichever band it was made on. The results show which run was used.
- **Export Results** writes an Excel workbook with a **Summary** row (UT interval, compression ratio X, Alfvén Mach number M<sub>A</sub>, Alfvén speed V<sub>A</sub>, magnetic field B, bandwidth, drift, the shock speed and Analyzer run used, and both fits), the picked **Points**, and the **BvR** profile. It can also add a row to a workbook it made earlier.

## Fixes

- The Analyzer's Excel export wrote `UNKNOWN` as the station for files named by station code, such as `GAURI_20141105_...`. It now finds the station (`INDIA-GAURI`).
