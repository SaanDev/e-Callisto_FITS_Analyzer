# e-CALLISTO FITS Analyzer v3.4.0-beta

v3.4.0-beta is a test release of v3.4.0. It updates the Type II analysis for spectra with several events: each lane gets its own named analysis session, the band-splitting window holds several events, and figures, data exports and the project report cover all of them. The band-splitting window is also easier to use on a zoomed view, shows its times in UT, and exports its results to Excel, CSV, TXT or JSON. Linux gets an `.rpm` and an AppImage beside the `.deb`, so the app installs on Fedora, RHEL-family systems, openSUSE and other distributions, on x64 and arm64.

Lite is released with it as **e-CALLISTO FITS Analyzer Lite v3.4.0-beta-lite**, under the same `v3.4.0-beta` tag.

This is a pre-release. The update check in installed copies does not offer pre-releases, so download it from this page to try it. When v3.4.0 is out, the update check in the beta offers it.

v3.4.0-beta opens every v3.3.1, v3.3.0 and v3.2.0 project; their analysis becomes **Session 1** (rename it as you like) and band-splitting event **Event 1**. Projects it saves still open in v3.3.1, which shows the selected session and the active event only.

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

### Linux packages for more distributions

- Each Linux release now has three packages, for x64 and arm64, of both the full app and Lite:
  - `.deb` for Debian, Ubuntu, Linux Mint and other Debian-based systems, as before;
  - `.rpm` for Fedora, RHEL, Rocky Linux, AlmaLinux, openSUSE and other RPM-based systems;
  - **AppImage** for any distribution, such as Arch, Manjaro or Void. It needs no installation: make it executable and run it.
- The `.rpm` installs like the `.deb`: the app goes to `/opt/e-callisto-fits-analyzer`, with a menu entry and a desktop launcher. Lite's `.rpm` installs beside the full app, as its `.deb` does.
- The update check offers each copy the package type it was installed from. A copy installed from the `.rpm` is offered the next `.rpm` and an AppImage the next AppImage; a `.deb` install is still offered the `.deb`. An AppImage downloaded by the update check is already executable.
- All three packages carry the same build, so they need the same C library (glibc):
  - x64 needs glibc 2.35 or newer: Fedora 36 or later, RHEL, Rocky Linux and AlmaLinux 10, openSUSE Tumbleweed and Leap 16, Arch and Manjaro.
  - arm64 needs glibc 2.39 or newer: Fedora 40 or later, and RHEL, Rocky Linux and AlmaLinux 10.
  - RHEL, Rocky Linux and AlmaLinux 9 (glibc 2.34) cannot run them.

## Fixes

- After a lasso, the band-splitting window showed only the isolated lane. It now shows the whole spectrum, so every lane can be picked.
- The Analyzer's Excel export wrote `UNKNOWN` as the station for files named by station code, such as `GAURI_20141105_...`. It now finds the station (`INDIA-GAURI`).
- A pre-release `.deb` is now numbered `3.4.0~beta` inside the package, which `apt` sorts before `3.4.0`. Installing v3.4.0 over the beta is then an upgrade, not a downgrade.

## Downloads

Each version is published under a single tag (`v3.4.0-beta`) that carries every installer for both the full app and Lite. Choose the file for your system:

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

Installers with `lite` in their names are for Lite; the others are the full application. Each installer upgrades an existing installation of the same edition in place.

On Linux:

- `.deb`: `sudo apt install ./e-callisto-fits-analyzer_3.4.0-beta_amd64.deb`
- `.rpm` on Fedora and the RHEL family: `sudo dnf install ./e-callisto-fits-analyzer_3.4.0-beta_amd64.rpm`
- `.rpm` on openSUSE: `sudo zypper install --allow-unsigned-rpm ./e-callisto-fits-analyzer_3.4.0-beta_amd64.rpm`
- AppImage: `chmod +x e-callisto-fits-analyzer_3.4.0-beta_amd64.AppImage`, then run it. If it does not start because your system has no FUSE, run it with `--appimage-extract-and-run`.

Downloads and help are on [ecallistoanalyzer.org](https://ecallistoanalyzer.org/). Please report problems with the beta through **About → Report a Bug...**, with the steps to reproduce them and a diagnostics bundle when available.
