# Project structure

The application keeps scientific processing in `src/backend`, Qt presentation in
`src/ui`, and process/resource paths in `src/core`. Both application layers are
organized by feature so related files stay together.

```text
src/
  __main__.py              # python -m src
  main.py                  # Startup, platform setup, helper-process modes
  version.py               # Shared application metadata
  core/                    # Source and packaged-app paths
  backend/
    common/                # Array statistics and figure export
    radio/                 # FITS, instrument readers, archives, spectrum processing
    solar/                 # Solar archives, images, calibration, reprojection
    gcs/                   # CME/shock models, figures and fitting reports
    space_weather/         # GOES, Dst, Kp and proton data
    session/               # Projects, sessions, annotations, history and reports
    services/              # Downloads, settings, updates and bug reports
  ui/
    app/                   # Main window, workers and startup loading
    common/                # Shared UI helpers, fonts, themes and URL opening
    widgets/               # Reusable plotting and measurement widgets
    downloads/             # Radio archive downloaders and download queue
    radio/                 # Burst views, FITS headers and radio analysis dialogs
    solar/                 # Solar image viewers, analysis and measurement tools
    gcs/                   # Fitting window, viewpoint panels and export actions
    cme/                   # CME catalogue/movie viewer and helper IPC
    space_weather/         # GOES, Dst and Kp windows
    help/                  # User guide, citation and bug-report dialogs
    gui_main.py            # Existing aggregate GUI facade
assets/
  branding/                # One canonical app logo plus ICO and ICNS files
  icons/                   # Light UI icons
  icons_dark/              # Dark UI icons
  band_splitting_icons/    # Feature-specific light/dark icons
  screenshots/             # Documentation screenshots
  translations/            # Spanish and German window text (.ts to edit, .qm for the app)
packaging/
  pyinstaller/             # Freezer specs, hooks and runtime hooks
  windows/                 # Windows build, repair and Inno Setup scripts
  macos/                   # py2app, signing, repair and DMG scripts
  linux/                   # Debian build, desktop integration and launcher
requirements/              # Runtime, build and development dependencies
scripts/                   # Dependency installation, translations and packaged-app smoke test
tests/
  backend/                 # Scientific processing and services
  ui/                      # Qt presentation and integration
  packaging/               # Build configuration and resource-path checks
  helpers/                 # Reusable FITS/instrument test data builders
docs/
  build/                   # Platform build guides
  release_notes/           # Versioned release notes
```

## Running and testing

Run commands from the repository root with the project's virtual environment active:

```sh
python scripts/install_requirements.py
python -m src

# The direct script also supports helper subprocesses and freezer entry points.
python src/main.py

python -m pip install -r requirements/requirements-dev.txt
python -m pytest
python -m pytest tests/backend
python -m pytest tests/ui --timeout=60
python -m pytest tests/packaging

# Every window test file in a process of its own, several at a time.
python tests/run_ui_tests.py
```

## Spectra read from an image

`src/backend/radio/image_spectrum.py` (no Qt) finds the plot, ticks and colour bar of a picture, turns its colours into values and writes a FITS file. `src/ui/radio/dialogs/image_import_dialog.py` is the window, and the main window then opens the file as any other.

Such a file has the header key `IMGDATA = T`. Ask `describe_image_source(header)` for its unit, file name and colour scale, never the station name: an ARTEMIS plot must not be read as an ARTEMIS file. Code that offers dB, steps through the archive, combines files or reads peaks has to ask first:

- **Units:** the file has its own unit, and no dB (`_db_available()` in the main window, `IMAGE_HAS_NO_DB` elsewhere).
- **Colours:** the header carries the picture's colours (`IMGCLR1`…). The main window registers them with Matplotlib as `IMAGE_CMAP` ("From Image") while the file is open, and `_display_levels()` gives the picture's range until thresholds are set or the data are processed.
- **Mixing:** `check_sources_match(headers)` refuses files from an image together with files from a receiver. `describe_combined_images()` gives a joined file the names of all its images, their whole range, and in `IMGCLIP` the lowest value at which one of them was cut off.
- **Peaks:** `ImagePicks` in `src/backend/radio/image_picks.py` knows where the picture is clipped. Points there are not snapped, and `image_point_notes()` in `src/ui/radio/image_notes.py` gives the warnings that the analysis windows show.

Lite does the same in Rust: the conversion is in `callisto-core/src/radio/image_spectrum/`, the rules in `image_source.rs` and `image_picks.rs`, the window in `callisto-lite/src/tools/image_import/`. Both apps must read a picture alike and write the same file, so a change to one belongs in the other too. `lite/parity/make_image_reference.py` records what the full app reads from a set of pictures, and Lite's `image_parity` test compares every value.

## Frequency and time axes

- **Drawing:** many receivers have uneven channel steps, and an image has rows of equal height. Pass data through `rows_for_image(data, freqs)` in `src/backend/radio/frequency_axis.py` wherever they are drawn with `matplotlib_extent()`, and give the fast plot the `freqs`. Data, masks and peaks keep the channels of the file.
- **Joined files:** `_stitch_time_segments()` in `src/backend/radio/burst_processor.py` fills time that no file covers with NaN columns. Calculations have to accept them.
- **Learmonth:** `src/backend/radio/learmonth_axis.py` has the two bands. `load_callisto_fits()` corrects files that an earlier version wrote with one even scale, and marks the header in memory with `FREQCORR`.

## Updates from inside the app

**Update and Restart** is in `src/backend/services/update_installer.py` (how each kind of copy is replaced) and `src/ui/app/update_install.py` (the questions, the progress and the closing). Lite has the same in `callisto-core/src/update_install.rs` and `callisto-lite/src/help/updates.rs`.

- **After opening,** both apps check once (`check_for_startup_updates`, `schedule_startup`). An update opens its window as soon as no other dialog is open; no update or no network opens nothing.
- **Order:** download, compare with GitHub's SHA-256, unpack, ask about unsaved changes, ask for permission, close, install, open again. Nothing is replaced before the app has closed, so refusing changes nothing.
- **Windows:** the new release's own installer runs with `/SILENT /UPDATEPID=<process>`. `packaging/windows/in_app_update.iss`, included by both installer scripts, makes a mutex when Setup has permission, waits for the app to close and opens it again. An installer built without this file cannot be used for updates.
- **Linux and macOS:** the scripts run from text, never from a file, because one part runs as root. The full app has them as Python constants and Lite as files in `update_scripts/`; change both.
- **The next start** reads `updates/pending_version` from the settings and says whether the update was installed.
- **Tests:** `tests/packaging/test_in_app_update.py` updates a small stand-in app with the real installer scripts. On Windows it needs Inno Setup 6 and is skipped without it.

## Window text and translations

Window text goes through `tr("...")` from `src/ui/common/i18n.py`, with values filled in afterwards: `tr("Saved {path}").format(path=path)`. An f-string inside `tr()` is never translated. Text from `src/backend` stays in English there and is translated where a window shows it, with `src/ui/common/backend_texts.py`. Saved files, exports and plots stay in English.

Choosing a language calls `switch_language()` in `src/ui/common/live_language.py`, which changes every open window. The text that `tr()` returns remembers what it was made from, and so do `.format()`, `+` and `.upper()`. An f-string or `", ".join(...)` around it loses that, so the text would stay in the old language. Use `joined(", ", parts)` or `filled("<b>{name}</b>", name=...)` from `i18n.py` there. A new window needs nothing more unless it has:

- **text that Qt does not hold**, such as a caption drawn on an image: give the widget a `live_texts()` method that yields each shown text with the function that sets it;
- **a hint drawn in an empty matplotlib plot**: pass `gid=HINT` to `ax.text()`;
- **text or sizes that are worked out from results**: give the widget a `language_changed()` method, which is called at the end;
- **names that the user typed, or names that stay in English**: mark the widget with `keep_text()`, or a table column with `keep_column()`.

Add the window to `WINDOWS` in `tests/helpers/ui_language.py`. The tests then compare it after a switch with a window opened in that language. The CME movie window is a process of its own and gets the choice as an `apply_language` message.

After changing text, run `python scripts/update_translations.py --missing`, translate the listed text in `assets/translations/app_<language>.ts`, and run the script again. The terms to use are in the [glossary](translation_glossary.md).

Lite takes its Spanish and German text from the same two files, so a corrected or removed text can change Lite as well: run its tests too (`cargo test -p callisto-lite --test translations --test language_windows` in `lite/`). See [Lite's README](../lite/README.md#window-text-and-translations).

`.github/workflows/tests.yml` runs the same tests on Windows, macOS and Linux for
every push and pull request that changes `src/`, `tests/` or `requirements/`.

For headless runs, set `QT_QPA_PLATFORM=offscreen`. In a sandbox, point
`SUNPY_CONFIGDIR` and `MPLCONFIGDIR` at writable temporary directories. The
download-manager tests start a loopback HTTP server and require local socket
permissions.

## Connections and placement rules

- Import application modules by their complete package path, for example
  `from src.backend.radio.fits_io import load_callisto_fits`.
  Package initializers stay lightweight; feature modules load optional scientific
  dependencies when needed.
- Backend modules do not import Qt UI modules. Shared computation belongs in
  `backend/common`; shared Qt behavior belongs in `ui/common` or `ui/widgets`.
- Source subprocesses use `src.core.paths.source_main_path()` rather than counting
  parent directories. Frozen subprocesses relaunch the packaged executable with
  a helper mode.
- Resource lookup uses `src.core.paths` and `ui.common.gui_shared.resource_path()`.
  All freezer configurations preserve the `assets/...` layout inside the bundle.
- New dynamically imported modules may require updates to the PyInstaller
  hidden-import lists and the py2app includes in `packaging/macos/setup.py`.
- Test helpers belong in `tests/helpers`, and test-to-test imports use the complete
  `tests.ui...` or `tests.backend...` package path.
- Local observations and saved projects remain in the ignored `projects/` folder.
  Virtual environments, IDE settings, caches, and generated build outputs remain
  local and are not application source.

## Migration from the previous layout

`src/Backend` and `src/UI` have been replaced by the feature packages above.
`src/Installation` has been split among `packaging`, `requirements`, and `scripts`.
Update local IDE run configurations to use module `src` or script `src/main.py`.
Internal imports use the new paths; the previous flat module paths are no longer
entry points. The main window and helper modes retain their existing behavior.
