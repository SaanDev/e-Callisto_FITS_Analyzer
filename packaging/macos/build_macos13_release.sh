#!/usr/bin/env bash
# Build the full app's release disk image for Apple silicon Macs on macOS 13
# or later: docs/build/macos.md, "Release build: macOS 13 or later", as one
# script. GitHub Actions runs it (.github/workflows/release.yml), and it runs
# the same way on a maintainer's Mac.
#
# Output:
#   dist/e-callisto-fits-analyzer_<version>_macOS_arm64.dmg
#
# Needs: an Apple silicon Mac, the Xcode command-line tools, CMake and Ninja
# (Homebrew's are fine; its libraries are kept out of the build), and
# python.org Python 3.13 (universal2) in /Library/Frameworks. Homebrew's
# Python would raise the floor to macOS 15.
#
# Usage, from anywhere:
#   bash packaging/macos/build_macos13_release.sh
# Optional:
#   PY313=/path/python3.13   the python.org interpreter (default: /Library/Frameworks/...)
#   TARGET_MACOS=13.0        the oldest macOS the app must run on
#   KEEP_NATIVE=1            reuse .venv-macos13-native from an earlier run
#                            (OpenSSL, liblzma, SQLite, HDF5, netCDF-C)
#   CODESIGN_IDENTITY=...    a Developer ID identity (default: ad hoc)
#
# Everything it builds stays out of build/, which build_macos_dmg.sh deletes.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY313="${PY313:-/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13}"
TARGET_MACOS="${TARGET_MACOS:-13.0}"
KEEP_NATIVE="${KEEP_NATIVE:-0}"
NATIVE="$ROOT/.venv-macos13-native"
VENV="$ROOT/.venv-macos13"
NC_PREFIX="$NATIVE/netcdf-hdf5"
NC_SRC="$NATIVE/src"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/macos13-release.XXXXXX")"
WHEELS="$WORK/wheels"
APP="$ROOT/dist/e-Callisto FITS Analyzer.app"

HDF5_VERSION=1.14.6
NETCDF_C_VERSION=4.9.3
NETCDF4_PY_VERSION="$(awk -F'==' '/^netCDF4==/{print $2; exit}' "$ROOT/requirements/requirements-runtime.txt")"
# The build tools the recipe installs beside the app's requirements.
TOOLS=(py2app==0.28.10 dmgbuild setuptools==80.9.0 wheel==0.45.1 delocate)

step() { printf '\n==> %s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
trap 'rm -rf "$WORK"' EXIT

# --- Preflight -----------------------------------------------------------------
[ "$(uname -s)" = Darwin ] || die "This builds the macOS app: run it on a Mac."
[ "$(uname -m)" = arm64 ] || die "This builds the Apple silicon app: run it on an arm64 Mac."
[ -x "$PY313" ] || die "python.org Python 3.13 not found at $PY313. Install it from python.org (not Homebrew), or set PY313."
"$PY313" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 13) else 1)' || die "$PY313 is not Python 3.13."
case "$("$PY313" -c 'import sys; print(sys.prefix)')" in
  /Library/Frameworks/*) ;;
  *) echo "Warning: $PY313 is not python.org's framework build; the app may need a newer macOS than $TARGET_MACOS." >&2 ;;
esac
command -v cmake >/dev/null || die "cmake not found (brew install cmake)."
command -v ninja >/dev/null || die "ninja not found (brew install ninja)."
[ -n "$NETCDF4_PY_VERSION" ] || die "No netCDF4 pin in requirements/requirements-runtime.txt."
export MACOSX_DEPLOYMENT_TARGET="$TARGET_MACOS"
# python.org Python has no CA certificates until its "Install Certificates"
# command runs, so its downloads (build_compat_libs.sh) fail certificate
# checks. macOS's own bundle does the job without changing the install.
if [ -z "${SSL_CERT_FILE:-}" ] && [ -f /etc/ssl/cert.pem ]; then
  export SSL_CERT_FILE=/etc/ssl/cert.pem
fi
echo "Python:$PY313 ($("$PY313" -V 2>&1)); target macOS $TARGET_MACOS; netCDF4 $NETCDF4_PY_VERSION"

# --- 1. OpenSSL, liblzma and SQLite for the target macOS ----------------------------
if [ "$KEEP_NATIVE" = 1 ] && [ -d "$NATIVE/lib" ]; then
  step "1. Reusing $NATIVE/lib"
else
  step "1. OpenSSL, liblzma and SQLite for macOS $TARGET_MACOS (build_compat_libs.sh)"
  PYTHON_BIN="$PY313" MACOS_NATIVE_PREFIX="$NATIVE" bash "$ROOT/packaging/macos/build_compat_libs.sh"
fi

# --- 2. The environment, from wheels built for the target macOS ---------------------
step "2. Python environment from macOS ${TARGET_MACOS%%.*} wheels"
rm -rf "$VENV"
"$PY313" -m venv "$VENV"
PY="$VENV/bin/python"
"$PY" -m pip install --quiet --upgrade pip
grep -v '^netCDF4' "$ROOT/requirements/requirements-runtime.txt" > "$WORK/requirements.txt"
# pip on a newer macOS would take the macosx_14_0 NumPy/SciPy wheels from PyPI;
# --no-index makes it install exactly what was downloaded for the target.
WHEEL_TAG="macosx_${TARGET_MACOS//./_}_arm64"
"$PY" -m pip download --quiet --platform "$WHEEL_TAG" --python-version 3.13 --implementation cp \
  --only-binary=:all: -d "$WHEELS" -r "$WORK/requirements.txt" "${TOOLS[@]}"
"$PY" -m pip install --quiet --no-index --find-links "$WHEELS" -r "$WORK/requirements.txt" "${TOOLS[@]}"

# --- 3. HDF5 and netCDF-C for the target macOS --------------------------------------
if [ "$KEEP_NATIVE" = 1 ] && [ -d "$NC_PREFIX/lib" ]; then
  step "3. Reusing $NC_PREFIX"
else
  step "3. HDF5 $HDF5_VERSION and netCDF-C $NETCDF_C_VERSION for macOS $TARGET_MACOS"
  rm -rf "$NC_PREFIX" "$NC_SRC/hdf5-build" "$NC_SRC/netcdf-build"
  mkdir -p "$NC_SRC"
  [ -f "$NC_SRC/hdf5-$HDF5_VERSION.tar.gz" ] || curl -fsSL -o "$NC_SRC/hdf5-$HDF5_VERSION.tar.gz" \
    "https://github.com/HDFGroup/hdf5/releases/download/hdf5_$HDF5_VERSION/hdf5-$HDF5_VERSION.tar.gz"
  [ -f "$NC_SRC/netcdf-c-$NETCDF_C_VERSION.tar.gz" ] || curl -fsSL -o "$NC_SRC/netcdf-c-$NETCDF_C_VERSION.tar.gz" \
    "https://github.com/Unidata/netcdf-c/archive/refs/tags/v$NETCDF_C_VERSION.tar.gz"
  tar -xzf "$NC_SRC/hdf5-$HDF5_VERSION.tar.gz" -C "$NC_SRC"
  tar -xzf "$NC_SRC/netcdf-c-$NETCDF_C_VERSION.tar.gz" -C "$NC_SRC"
  COMMON=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$NC_PREFIX"
    -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET="$TARGET_MACOS"
    -DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew -DCMAKE_SYSTEM_IGNORE_PREFIX_PATH=/opt/homebrew
    -DCMAKE_PREFIX_PATH="$NC_PREFIX" -DCMAKE_INSTALL_NAME_DIR="$NC_PREFIX/lib" -DBUILD_TESTING=OFF)
  cmake -S "$NC_SRC/hdf5-$HDF5_VERSION" -B "$NC_SRC/hdf5-build" "${COMMON[@]}" \
    -DBUILD_SHARED_LIBS=ON -DBUILD_STATIC_LIBS=OFF -DHDF5_BUILD_TOOLS=OFF -DHDF5_BUILD_EXAMPLES=OFF \
    -DHDF5_BUILD_UTILS=OFF -DHDF5_BUILD_FORTRAN=OFF -DHDF5_BUILD_CPP_LIB=OFF -DHDF5_BUILD_HL_LIB=ON \
    -DHDF5_ENABLE_Z_LIB_SUPPORT=ON -DHDF5_ENABLE_SZIP_SUPPORT=OFF -DZLIB_USE_EXTERNAL=OFF \
    -DHDF5_ENABLE_PLUGIN_SUPPORT=OFF
  cmake --build "$NC_SRC/hdf5-build"
  cmake --install "$NC_SRC/hdf5-build"
  cmake -S "$NC_SRC/netcdf-c-$NETCDF_C_VERSION" -B "$NC_SRC/netcdf-build" "${COMMON[@]}" \
    -DBUILD_SHARED_LIBS=ON -DNETCDF_ENABLE_HDF5=ON -DHDF5_ROOT="$NC_PREFIX" -DNETCDF_ENABLE_DAP=OFF \
    -DNETCDF_ENABLE_BYTERANGE=OFF -DNETCDF_ENABLE_NCZARR=OFF -DNETCDF_ENABLE_PLUGINS=OFF \
    -DNETCDF_ENABLE_FILTER_SZIP=OFF -DNETCDF_ENABLE_FILTER_BZ2=OFF -DNETCDF_ENABLE_FILTER_ZSTD=OFF \
    -DNETCDF_ENABLE_FILTER_BLOSC=OFF -DNETCDF_ENABLE_LIBXML2=OFF -DNETCDF_BUILD_UTILITIES=OFF \
    -DNETCDF_ENABLE_TESTS=OFF
  cmake --build "$NC_SRC/netcdf-build"
  cmake --install "$NC_SRC/netcdf-build"
  # The rpath lets delocate find HDF5 from libnetcdf in step 4.
  for lib in "$NC_PREFIX"/lib/libnetcdf.*.dylib "$NC_PREFIX"/lib/libhdf5_hl.*.dylib; do
    [ -L "$lib" ] && continue
    install_name_tool -add_rpath "$NC_PREFIX/lib" "$lib"
    codesign --force --sign - "$lib"
  done
fi

# --- 4. netCDF4 against those libraries -------------------------------------------
step "4. netCDF4 $NETCDF4_PY_VERSION for macOS $TARGET_MACOS"
# python.org Python is universal2; ARCHFLAGS keeps the build to arm64, the only
# slice the libraries from step 3 have.
MACOSX_DEPLOYMENT_TARGET="$TARGET_MACOS" ARCHFLAGS="-arch arm64" \
  _PYTHON_HOST_PLATFORM="macosx-$TARGET_MACOS-arm64" NETCDF4_DIR="$NC_PREFIX" HDF5_DIR="$NC_PREFIX" \
  PATH="$NC_PREFIX/bin:$PATH" \
  "$PY" -m pip wheel --quiet --no-deps --no-binary netCDF4 -w "$WORK/netcdf4-raw" "netCDF4==$NETCDF4_PY_VERSION"
"$VENV/bin/delocate-wheel" --require-archs arm64 --require-target-macos-version "$TARGET_MACOS" \
  -w "$WHEELS" "$WORK"/netcdf4-raw/netcdf4-"$NETCDF4_PY_VERSION"-*.whl
"$PY" -m pip install --quiet --no-index --find-links "$WHEELS" "netCDF4==$NETCDF4_PY_VERSION"

# --- 5. Relabel the PySide6 bindings -------------------------------------------------
# PySide6 6.11.2 labels its *.abi3.so bindings macOS 15.0, though its Qt
# frameworks are 13.0 and the bindings import nothing newer than macOS 13
# (checked with `nm -m -u`). Check again before trusting this for another
# PySide6 version.
step "5. Relabelling PySide6 bindings to macOS $TARGET_MACOS"
"$PY" - "$TARGET_MACOS" <<'PY'
import pathlib, subprocess, sys
import PySide6, shiboken6

target = sys.argv[1]
count = 0
for package in (PySide6, shiboken6):
    for path in pathlib.Path(package.__file__).parent.rglob("*"):
        if path.suffix not in (".so", ".dylib") or path.is_symlink():
            continue
        info = subprocess.run(["vtool", "-arch", "arm64", "-show-build", str(path)],
                              capture_output=True, text=True).stdout.split()
        if "minos" not in info:
            continue
        minos = info[info.index("minos") + 1]
        if tuple(int(p) for p in minos.split(".")) <= tuple(int(p) for p in target.split(".")):
            continue
        if minos != "15.0":
            sys.exit(f"{path} needs macOS {minos}: not a known PySide6 mislabel, so it is not relabelled.")
        sdk = info[info.index("sdk") + 1]
        tmp = path.with_name(path.name + ".tmp")
        subprocess.run(["vtool", "-set-build-version", "macos", target, sdk, "-replace",
                        "-output", str(tmp), str(path)], check=True)
        tmp.replace(path)
        subprocess.run(["codesign", "--force", "--sign", "-", str(path)], check=True, capture_output=True)
        count += 1
print(f"relabelled {count} files")
PY

# --- 6. The app ----------------------------------------------------------------------
BUILD_ENV=(PYTHON_BIN="$PY" MACOSX_DEPLOYMENT_TARGET="$TARGET_MACOS"
  MACOS_NATIVE_LIB_DIR="$NATIVE/lib" OPENSSL_LIB_DIR="$NATIVE/lib")
step "6. py2app, signing and the disk image (build_macos_dmg.sh)"
env "${BUILD_ENV[@]}" bash "$ROOT/packaging/macos/build_macos_dmg.sh"

# --- 7. Thin to arm64, then sign and package again ---------------------------------
# The bundle inherits universal2 files from python.org Python and the Qt
# wheels. On an Intel Mac a universal app would start and crash instead of
# being refused, so keep only the arm64 slice.
step "7. Thinning universal files to arm64"
"$PY" - "$APP" <<'PY'
import os, subprocess, sys

count = 0
for folder, _, names in os.walk(sys.argv[1]):
    for name in names:
        path = os.path.join(folder, name)
        if os.path.islink(path):
            continue
        with open(path, "rb") as handle:
            if handle.read(4) != b"\xca\xfe\xba\xbe":
                continue
        mode = os.stat(path).st_mode
        subprocess.run(["lipo", path, "-thin", "arm64", "-output", path + ".arm64"], check=True)
        os.replace(path + ".arm64", path)
        os.chmod(path, mode)
        count += 1
print(f"thinned {count} files")
PY
step "8. Signing and packaging the thinned app (build_macos_dmg.sh, SKIP_APP=1)"
env "${BUILD_ENV[@]}" SKIP_APP=1 bash "$ROOT/packaging/macos/build_macos_dmg.sh"

# --- Check ------------------------------------------------------------------------------
MIN="$(/usr/libexec/PlistBuddy -c 'Print :LSMinimumSystemVersion' "$APP/Contents/Info.plist")"
[ "$MIN" = "$TARGET_MACOS" ] || die "Info.plist says LSMinimumSystemVersion $MIN, not $TARGET_MACOS."
VERSION="$(awk -F'"' '/^APP_VERSION[[:space:]]*=/{print $2; exit}' "$ROOT/src/version.py")"
DMG="$ROOT/dist/e-callisto-fits-analyzer_${VERSION}_macOS_arm64.dmg"
[ -f "$DMG" ] || die "$DMG was not produced."
step "Done"
echo "$DMG (runs on macOS $MIN or later, Apple silicon)"
