# Build and packaging

Run all commands from the repository root.

## All installers at once (GitHub Actions)
- **Actions → Release installers → Run workflow** builds all 18 installers (full app and Lite; Windows x64 and ARM64, macOS, and a `.deb`, `.rpm` and AppImage for Linux x64 and arm64) on GitHub's machines, checks their names, and uploads them to a draft release for you to check and publish.
- Step-by-step guide: [github-release.md](github-release.md).

## Prerequisites
- Python 3.12 is recommended for Windows local development and packaging.
- Python 3.12+ is recommended for macOS local development and packaging.
- Linux packaging scripts can also work with Python 3.11+ when required by the target system.

## Run from Source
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

## Build dependencies
- Install runtime dependencies:
  - `python scripts/install_requirements.py`
- Install build tooling:
  - `python -m pip install pyinstaller pyinstaller-hooks-contrib`
  - macOS only: `python -m pip install py2app`

## Windows (PyInstaller + optional Inno Setup installer)
- Recommended scripted build:
  - `powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_windows_installer.ps1`
- Optional app-folder-only build:
  - `powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_windows_installer.ps1 -SkipInstaller`
- Manual installer script:
  - `packaging/windows/FITS_Analyzer_InnoSetup.iss`

## Windows on ARM (ARM64)
- Build on a Windows 11 ARM64 PC or VM; PyInstaller cannot cross-build, and the script refuses an x64 Python running under emulation.
- It needs the ARM64 Python 3.12 or 3.13 installer from python.org, Visual Studio 2022 Build Tools with the C++ ARM64 build tools and a Windows 11 SDK, Rust from [rustup.rs](https://rustup.rs) and Inno Setup 6.3 or newer. Several dependencies have no ARM64 wheel on PyPI and are compiled on the first run, which takes 20 to 40 minutes.
- Build:
  - `powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_windows_arm64.ps1`
- Expected output:
  - `dist/e-CALLISTO_FITS_Analyzer_v3.4.0_Setup_arm64.exe`
- Lite's ARM64 installer has its own script, which cross-compiles and also runs on an x64 PC:
  - `powershell -ExecutionPolicy Bypass -File .\lite\packaging\windows\build_windows_arm64.ps1`

## Linux (.deb + PyInstaller)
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
  - `dist/e-callisto-fits-analyzer_3.4.0_amd64.deb`
- Install the generated local package using a path, not a bare filename:
  - `sudo apt install -y ./dist/e-callisto-fits-analyzer_3.4.0_amd64.deb`
  - If you are already inside `dist`, use `sudo apt install -y ./e-callisto-fits-analyzer_3.4.0_amd64.deb`
- A pre-release `.deb` is numbered with `~` inside the package (`3.4.0~beta`), so `apt` sorts it before the final `3.4.0`; the file name keeps `3.4.0-beta`.
- Manual PyInstaller build only creates the Linux app folder, not the `.deb`:
  - `pyinstaller packaging/pyinstaller/FITS_Analyzer_linux.spec`

## Linux arm64 (.deb)
- Build on Ubuntu 24.04 arm64 (an ARM server, a Raspberry Pi or a VM on an Apple silicon Mac). PyInstaller cannot cross-build, and the package needs the glibc of the machine it was built on, so 24.04 gives a package for 24.04 and newer.
- Build:
  - `bash packaging/linux/build_deb_linux_arm64.sh`
- Expected output:
  - `dist/e-callisto-fits-analyzer_3.4.0_arm64.deb`
- Lite's arm64 package has its own script:
  - `bash lite/packaging/linux/build_deb_linux_arm64.sh`

## Linux .rpm and AppImage (other distributions)
- After the `.deb` build, on the same Ubuntu machine and CPU, one script packs the same app folder (`dist/e-callisto-fits-analyzer/`) as an `.rpm` and an AppImage:
  - `bash packaging/linux/build_rpm_appimage_linux.sh`
- It installs `rpm` (for `rpmbuild`) with `apt` and uses `fpm`, as the `.deb` build does, and downloads appimagetool 1.9.1, checked against its published SHA-256. `PACKAGES=rpm` or `PACKAGES=appimage` builds just one; `INSTALL_DEPS=0` installs nothing; `APPIMAGETOOL=/path` uses an appimagetool you already have.
- Expected output (`arm64` on an arm64 machine):
  - `dist/e-callisto-fits-analyzer_3.4.0_amd64.rpm`
  - `dist/e-callisto-fits-analyzer_3.4.0_amd64.AppImage`
- The `.rpm` names its dependencies by library (`libGL.so.1`, `libxcb-cursor.so.0` ...), which every RPM distribution provides under its own package names. It is numbered `3.4.0-0.beta` for the beta, so the final `3.4.0-1` sorts after it.
- Both carry a `package-format` file beside the app's executable, which the update check reads to offer the same package type again.
- Lite's script works the same way, from the files its `.deb` build staged in `lite/dist/deb/`:
  - `bash lite/packaging/linux/build_rpm_appimage_linux.sh`
- Install or run them:
  - Fedora and the RHEL family: `sudo dnf install ./dist/e-callisto-fits-analyzer_3.4.0_amd64.rpm`
  - openSUSE: `sudo zypper install --allow-unsigned-rpm ./dist/e-callisto-fits-analyzer_3.4.0_amd64.rpm`
  - AppImage: `chmod +x ./dist/e-callisto-fits-analyzer_3.4.0_amd64.AppImage` and run it

## macOS (.dmg + py2app)
- For a non-programmer-friendly walkthrough, see
  [Build the macOS app from source](macos.md).
- Build the `.app` and the disk image in one step:
  - `bash packaging/macos/build_macos_dmg.sh`
- Expected output on Apple silicon:
  - `dist/e-callisto-fits-analyzer_3.4.0_macOS_arm64.dmg`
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

## Generic cross-platform spec
- Alternative build entry:
  - `pyinstaller packaging/pyinstaller/FITS_Analyzer.spec`
