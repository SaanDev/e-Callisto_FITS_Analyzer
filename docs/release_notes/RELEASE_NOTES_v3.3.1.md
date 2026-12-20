# e-CALLISTO FITS Analyzer v3.3.1

v3.3.1 is a small update to v3.3.0. It adds a way to support the project from inside the app and fixes a few problems found since v3.3.0.

Lite is released with it as **e-CALLISTO FITS Analyzer Lite v3.3.1-lite**, under the same `v3.3.1` tag.

v3.3.1 opens every v3.3.0 and v3.2.0 project, and projects it saves open in v3.3.0.

## What's new

### Donate

A **♥ Donate** button now sits on the main toolbar, just left of **Cite this Software**, and **About → Donate...** does the same. Both open the developer's [GitHub Sponsors page](https://github.com/sponsors/SaanDev/) in your web browser. If the browser cannot be opened, the app shows the link so you can copy it.

e-CALLISTO FITS Analyzer is free and open source. If it helps your research or teaching, a sponsorship helps keep it maintained.

Lite has the same button and menu item.

## Fixes

- In Solar Image Analysis, **Polygon** and **Freehand lasso** areas measured with **Subpixel 4×4** boundaries failed with an error. They now work, and a boundary pixel counts by how much of it the shape covers, as it already did for ellipses and rectangles.
- Closing the app while an update is downloading now asks first. Stopping the download deletes the partial file; answering **No** keeps the app open and the download going.
- The build scripts now put `lite` and the processor after the version in installer names (for example `e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite_arm64.exe`). GitHub lists a release's files by name, not in upload order, so the full app's x64 installer is listed first and the update check in older copies downloads the right file. The file name the update check suggests when saving a download follows the same names.

## Downloads

Each version is published under a single tag (`v3.3.1`) that carries every installer for both the full app and Lite. Choose the file for your system:

| Platform | Full application | Lite |
|---|---|---|
| Windows 10 / 11 (x64) | `e-CALLISTO_FITS_Analyzer_v3.3.1_Setup.exe` | `e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite.exe` |
| Windows 11 on ARM (ARM64) | `e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_arm64.exe` | `e-CALLISTO_FITS_Analyzer_v3.3.1_Setup_lite_arm64.exe` |
| macOS 13 Ventura or later (Apple silicon) | `e-callisto-fits-analyzer_3.3.1_macOS_arm64.dmg` | `e-callisto-fits-analyzer_3.3.1_macOS_lite_arm64.dmg` |
| Linux x64 (Debian, Ubuntu and derivatives) | `e-callisto-fits-analyzer_3.3.1_amd64.deb` | `e-callisto-fits-analyzer_3.3.1_lite_amd64.deb` |
| Linux arm64 (Ubuntu 24.04 or later) | `e-callisto-fits-analyzer_3.3.1_arm64.deb` | `e-callisto-fits-analyzer_3.3.1_lite_arm64.deb` |

Installers with `lite` in their names are for Lite; the others are the full application. Each installer upgrades an existing installation of the same edition in place. Downloads and help are on [ecallistoanalyzer.org](https://ecallistoanalyzer.org/).

Please report problems through **About → Report a Bug...**, with the steps to reproduce them and a diagnostics bundle when available.
