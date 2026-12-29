# e-CALLISTO FITS Analyzer Lite

The radio part of the e-CALLISTO FITS Analyzer, written in Rust, with the same
user interface as the full app.

## Layout

| Path | Contents |
|---|---|
| `crates/callisto-core` | Everything without a GUI: FITS reading, joining, processing, rendering, archive access |
| `crates/callisto-lite` | The application (egui): theme, fonts, icons, menus, main window, plot canvas, dialogs |
| `parity/` | Checks that Lite's results match the full app's, on real files |
| `reference/windows/` | Layout, menus and plot geometry captured from the full app (the screenshots themselves are not kept in git; see below) |
| `tools/` | Capture and measurement scripts |

Icons come straight from `../assets/icons` and `../assets/icons_dark` and are
embedded when Lite is built.

## Building and running

You need a Rust toolchain ([rustup.rs](https://rustup.rs)); on Windows also the
Visual Studio Build Tools with **Desktop development with C++**. Run cargo from
PowerShell or cmd: in Git Bash, Git's `/usr/bin/link` shadows the MSVC linker.

```powershell
cd lite
cargo run --release -p callisto-lite
```

Drawing uses the GPU when there is one, Windows' or Mesa's software renderer
when there is not, and OpenGL if neither starts. `CALLISTO_LITE_GPU` forces one:
`hardware`, `software` or `opengl`. `tools/check_renderers.ps1` starts Lite each
way and reports which renderer it used.

Lite keeps its settings and its archive download cache in its own folder, apart
from the full app's. On its first start it takes over the full app's settings
(theme, presets, recent files and the like), reading them only.
`CALLISTO_LITE_OFFLINE=1` stops it asking the archive whether adjacent
observations exist and skips the update check at startup;
`CALLISTO_LITE_NO_SPLASH=1` opens the main window without the splash.

## Installers

Each builds into `lite/dist`, beside the full app (its own install folder,
application id and shortcuts), named for the release tag:
`e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite.exe`,
`e-callisto-fits-analyzer_3.3.1_lite_amd64.deb` (package
`e-callisto-fits-analyzer-lite`) and
`e-callisto-fits-analyzer_3.3.1_macOS_lite_arm64.dmg` (Apple Silicon).
From 3.3.0 there are ARM64 builds for Windows and Linux too,
`e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite_arm64.exe` and
`e-callisto-fits-analyzer_3.3.1_lite_arm64.deb`, from
`lite\packaging\windows\build_windows_arm64.ps1` (it cross-compiles, so an
x64 PC works) and `lite/packaging/linux/build_deb_linux_arm64.sh` (on an
arm64 machine; the package needs that machine's glibc).
From 3.4.0 Linux also has an `.rpm` (Fedora, RHEL family, openSUSE) and an
AppImage (any distribution) for each CPU, such as
`e-callisto-fits-analyzer_3.4.0-beta_lite_amd64.rpm` and
`e-callisto-fits-analyzer_3.4.0-beta_lite_arm64.AppImage`:
`lite/packaging/linux/build_rpm_appimage_linux.sh` packs them after the
`.deb` build, from the files it staged in `lite/dist/deb/`.

```powershell
powershell -ExecutionPolicy Bypass -File lite\packaging\windows\build_windows_installer.ps1
```

```bash
bash lite/packaging/macos/build_macos_dmg.sh
bash lite/packaging/linux/build_deb_linux.sh
```

Windows needs Inno Setup 6. On macOS, `CODESIGN_IDENTITY` (a Developer ID
Application certificate) signs the app and `NOTARY_PROFILE` (a
`notarytool` keychain profile) notarises and staples the image; without them
it is signed ad hoc. The Lite workflow builds all three on demand
(Actions → Lite (Rust) → Run workflow).

**Releasing.** One tag per release, `v3.3.1` (pre-releases `v3.4.0-beta`,
marked pre-release on GitHub), with all six installers: the full app's
(`e-CALLISTO_FITS_Analyzer_v3.3.1_Setup.exe`,
`e-callisto-fits-analyzer_3.3.1_amd64.deb`,
`e-callisto-fits-analyzer_3.3.1_macOS_arm64.dmg`) and Lite's. Lite's version
is the full app's with `-lite` (`version` in `lite/Cargo.toml`). Give the
release a title that names no platform, or all three. Keep the names the
build scripts give (`installer_name` in `src/backend/services/update_checker.py`):
GitHub lists a release's assets **by name**, not in upload order, and copies
already installed take the first one listed for their platform (the full app
up to 3.1.x: any; 3.2.x: the first not Lite's, whatever its CPU; Lite 3.2.x:
the first of Lite's). So `lite` and the CPU come after the version, and the
full app's x64 installer sorts first. Upload order makes no difference;
only the names do. Before uploading, and again before announcing, run

```powershell
python packaging/check_release_assets.py v3.3.1 --planned
python packaging/check_release_assets.py v3.3.1
```

It checks the names, and which installer every update check, old and new,
full app and Lite, x64 and ARM64, would download.

## Window text and translations

**View → Language** shows the windows in English, Spanish or German. English text
is written in the code. The translations come from the full app's
`../assets/translations/app_es.ts` and `app_de.ts`, and what only Lite says, or
says shorter, from `crates/callisto-lite/assets/translations/lite_es.ts` and
`lite_de.ts`, which win. `build.rs` packs them into the program.

Every frame is drawn anew, so text is translated where it is drawn, with
`tr("...")` or `trf!("... {name}", name = value)` from `src/i18n.rs`. Text that
is kept, such as a status message, stays English: make it with a plain literal
or `text!`, and pass it through `shown` where it is drawn. Plot titles, axis
labels, saved files, reports and logs stay in English.

`tests/translations.rs` fails when a text has no translation. To add what is
missing to Lite's own files, run it as below, fill in the entries marked
`unfinished` with the words of the
[glossary](../docs/translation_glossary.md), and take the mark out:

```powershell
$env:CALLISTO_LITE_UPDATE_TRANSLATIONS = "1"
cargo test -p callisto-lite --test translations
Remove-Item Env:CALLISTO_LITE_UPDATE_TRANSLATIONS
```

`tests/language_windows.rs` draws every window in the three languages and fails
when text is left in English or does not fit. Add a new window there. With
`CALLISTO_LITE_LANGUAGE_SHOTS=1` it also saves pictures to
`reference/compare/language/`. `CALLISTO_LITE_LANGUAGE=es` (or `de`, `en`)
starts Lite in a language whatever the saved choice.

## Tests

```powershell
cargo test --workspace
```

**Results against the full app.** In the full app's Python environment, from
the repository root:

```powershell
python lite/parity/make_reference.py
cargo test -p callisto-core --test parity -- --nocapture
```

`make_reference.py` runs the full app's own functions on `parity/fixtures`; the
Rust test compares Lite's output value by value. To check that every file in a
folder opens in both:

```powershell
python lite/parity/load_all.py "C:\path\to\files"
cargo run --release -p callisto-core --example load_all -- "C:\path\to\files"
```

**Looks against the full app.** Renders Lite offscreen at 1600 × 1000 and 1.5×
scale and compares it with `reference/windows`:

```powershell
cargo test -p callisto-lite --test screenshots -- --ignored --nocapture --test-threads 1
```

Results land in `reference/compare/`: `side_by_side_*.png` (full app left,
Lite right) and `diff_*.png` (bright where they differ). `tools/probe_offsets.py`
and `tools/probe_menu.py` measure how far individual elements are apart.

The screenshot tests skip any reference image that is missing, and images are
not kept in git, so capture them first on a new checkout.

**New references.** `tools/capture_reference.py` opens the full app's empty main
window with throwaway settings and saves the window, the sidebar, every menu and
submenu, the widget layout and font metrics. `tools/capture_states.py` loads the
fixture files and saves the window in each data state (empty, one file,
combined, background subtracted, dB, UT, log axis), with pyqtgraph's plot
geometry and ticks:

```powershell
python lite/tools/capture_reference.py lite/reference/windows light
python lite/tools/capture_reference.py lite/reference/windows dark
python lite/tools/capture_states.py lite/reference/windows light
python lite/tools/capture_states.py lite/reference/windows dark
```

Run it on macOS and Linux into `reference/macos` and `reference/linux` for
those platforms' references.

**Downloads and import.** `tools/capture_downloader.py` opens the full app's
e-CALLISTO and Learmonth downloaders with throwaway settings, a scratch cache and
canned network answers built from `parity/fixtures`. It saves every tab and
state, the calendar and station popups, the previews and the import progress
dialog. Lite's side runs on the same canned answers:

```powershell
python lite/tools/capture_downloader.py lite/reference/windows/downloads light
python lite/tools/capture_downloader.py lite/reference/windows/downloads dark
cargo test -p callisto-lite --test downloader_screenshots -- --ignored --nocapture --test-threads 1
```

The downloader's results and figure layouts have their own references:

```powershell
python lite/parity/make_download_reference.py
python lite/parity/make_figure_reference.py
cargo test -p callisto-core --test downloads_parity --test figures_parity
```

**Spectra from images.** `parity/make_image_reference.py` draws pictures of
spectra, or takes yours, and saves what the full app reads from them: the plot,
ticks and colour bar it finds, the converted values and the FITS file. The Rust
test replays each case. `tools/export_image_colormaps.py` writes the table of
known colormaps, `image_spectrum/colour_maps.rs`:

```powershell
python lite/parity/make_image_reference.py
cargo test -p callisto-core --test image_parity
```

**Analysis.** `tools/capture_analysis.py` loads a fixture into the full app's
main window and saves its tool states (ruler, drift rate, light curves,
annotations, isolated burst), the Maximum Intensities and Analyzer windows, the
Type II band-splitting window (picked points, fits, results, B versus R) with
its graph settings, and the analysis settings dialogs:

```powershell
python lite/tools/capture_analysis.py lite/reference/windows/analysis light
python lite/tools/capture_analysis.py lite/reference/windows/analysis dark
cargo test -p callisto-lite --test analysis_screenshots --test analysis_windows --test analysis_dialogs -- --ignored --nocapture --test-threads 1
```

**Data tools.** `tools/capture_tools.py` opens the full app's Batch FIT
Processing dialog and Multi-Station Comparison window from a main window with
a fixture loaded, with throwaway settings and a scratch folder. It runs a real
batch over three fixtures and saves the dialog states and output PNGs, the
comparison in six states (one file, four stations, two more that combine,
noise clipping, per-station dB scales, a ruler measurement) with each panel's
extent and levels, the Export Comparison dialog and both exports:

```powershell
python lite/tools/capture_tools.py lite/reference/windows/tools light
python lite/tools/capture_tools.py lite/reference/windows/tools dark
cargo test -p callisto-lite --test tools_windows --test comparison_windows -- --ignored --nocapture --test-threads 1
cargo test -p callisto-core --test comparison_parity
```

The batch and comparison grid figures are also in `make_figure_reference.py`'s
cases, checked by `figures_parity`, as are the main window's Export Figure
graphs and the analysis windows' saved figures.

**Projects, exports and reports.** `parity/make_project_reference.py` drives
the full app (throwaway settings and caches) into raw, processed, analysis and
combined states, saves each as a project, reopens it and records what it writes
back, then exports from it: Export to FIT, the analysis log, the provenance
report and Export Figure (PNG, PDF, EPS, and on a log frequency axis).
`parity/make_report_reference.py` then generates each project's report and
records the report's input and where ReportLab put everything:

```powershell
python lite/parity/make_project_reference.py
python lite/parity/make_report_reference.py
cargo test -p callisto-lite --test project_parity --test export_figure --test project_report
cargo test -p callisto-core --test report_parity
```

`CALLISTO_KEEP_FIGURES=1` keeps Lite's exported figures and reports and prints
where they are.

**Help windows.** `tools/make_user_guide.py` writes Lite's user guide from
the full app's. `tools/capture_help.py` opens the full app's help windows with
throwaway settings and Lite's name, version and guide: the User Guide (with
where Qt put each block), Cite this Software, Report a Bug, About, the update
check's boxes and download dialog, and the splash.
`parity/make_settings_reference.py` writes a settings INI file with Qt for
the first-start import's test:

```powershell
python lite/tools/make_user_guide.py
python lite/tools/capture_help.py lite/reference/windows/help light
python lite/tools/capture_help.py lite/reference/windows/help dark
python lite/parity/make_settings_reference.py
cargo test -p callisto-lite --test help_windows
cargo test -p callisto-lite --test help_windows -- --ignored --nocapture
```

**Speed.** The plan's speed targets, timed on a folder of e-CALLISTO files
(INDIA-GAURI focus code 02, a full day):

```powershell
cargo run --release -p callisto-lite --example bench -- "C:\path\to\files"
```

Start-up: set `CALLISTO_LITE_TRACE_STARTUP` to a file path and start the
release build; it writes the milliseconds to its first complete frame there.
