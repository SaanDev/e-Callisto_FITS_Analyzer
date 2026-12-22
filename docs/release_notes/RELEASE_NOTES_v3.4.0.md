# e-CALLISTO FITS Analyzer v3.4.0 (draft)

These are the changes since v3.4.0-beta. The beta's own notes are in [RELEASE_NOTES_v3.4.0-beta.md](RELEASE_NOTES_v3.4.0-beta.md); add them, the downloads table and the release text here when v3.4.0 is prepared.

## The magnetic field B can differ from earlier versions

The band-splitting calculation is more accurate, so B, and with it the B-versus-R curve, can change for the same picked points. Results saved by the beta or by v3.3.1 and earlier are **not** changed: they are shown as saved, marked "Made with an earlier method", until you press **Update**.

- **Density from the lower band.** The formula for B needs the plasma ahead of the shock, which the lower band shows in the usual interpretation of band splitting. Earlier versions used the Analyzer's starting frequency, normally that of the upper band, which gives a B higher by a factor of √X (about 20% at X = 1.44). **Options → Density for B from** sets it back to the upper band.
- **Harmonic lanes in B versus R.** When the Analyzer's session is set to harmonic emission, the curve now uses half the observed frequency, as the single B value already did. Before, B on the curve was twice too high.
- **The Analyzer's density model in B versus R.** Shock heights follow the density model chosen in the Analyzer. Before, they always used Newkirk.
- **The Analyzer's t₀.** The fits of both bands use the time origin of the session that supplies the shock speed, so both windows fit a lane in the same way.
- **Averages where both bands were picked.** X and the averages use the time both bands cover, instead of extending the lower fit. When the bands do not overlap, the window says so.
- **Errors.** X, M<sub>A</sub>, V<sub>A</sub> and B have ± errors from the scatter of the points and the Analyzer's shock-speed error. The uncertainty of the density model is not included. Two points on a band leave no scatter, so no error is given.

## A simpler band-splitting window

- **Results follow the points.** A band is fitted from its second point, and X, M<sub>A</sub>, V<sub>A</sub> and B update with every change. **Fit Active**, **Fit Both** and **Calculate** are gone. X and M<sub>A</sub> no longer need an Analyzer run.
- **Results at the top** of the side panel, with one line saying what is still missing. The fits, averages and Analyzer values are under **Details**; the shock speed, density band, time axis and colormap are under **Options**.
- **Correct a point directly.** In **Points** mode, drag a point to move it and right-click it to delete it. **Undo** (Ctrl+Z) takes back any change to the points.
- **Snap to peak** (off by default) moves a click to the intensity maximum near it.
- **Sessions chosen for you when it is clear.** When exactly one named session follows the picked points, the window chooses it and says so. **Shock speed from** appears only when both bands have a session.
- **Labelled buttons** and one **Export** dialog that asks for the events and for a new or existing file.
- **Faster.** Adding a point no longer redraws the spectrum: a click takes about 9 ms on a 15 minute or a 1 hour file, against 17 to 89 ms before.

## Exports and report

- The Summary table has new columns: the four errors, `density_band`, `harmonic_number`, `t0_s` and `method` (2 for this method, 1 for results of earlier versions). Rows cannot be added to a file exported by the beta, which has other columns; the export says so and leaves the file as it is.
- The project report shows the errors and says how B was made.

## Fixes

- Refitting a session left the results of band-splitting events not on show as they were, while the export wrote the new shock speed beside them. Every event that uses the session is now recalculated.
- The height axis of the B-versus-R graph on screen showed clock times when the spectrum was in UT.

## Lite

- Lite uses the same formulas, with the density from the lower band unless the project says otherwise. It shows results saved by earlier versions as they are, until you press **Calculate** again.
- A new fit in Lite's Analyzer clears band-splitting results that came from the old shock speed. Before, they stayed on show beside the new speed.
- Lite keeps every named session and band-splitting event when it saves a project from the full app. In the beta, only the ones on show were saved. Lite still shows one session and one event, the ones on show when the project was saved, and its Analysis Summary names them. Changes made in Lite go to those two, and the full app brings the other events up to date when it opens the project.
- In Lite, an event whose shock speed comes from another session than the one on show now uses that session's values. Before, it used those of the session on show.
