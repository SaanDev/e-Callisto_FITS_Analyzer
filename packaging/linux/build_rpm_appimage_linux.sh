#!/usr/bin/env bash
# Build the full app's packages for Linux distributions other than
# Debian/Ubuntu, from the app folder build_deb_linux.sh (x64) or
# build_deb_linux_arm64.sh (arm64) already made in dist/e-callisto-fits-analyzer/:
#
#   dist/e-callisto-fits-analyzer_<version>_<amd64|arm64>.rpm
#       Fedora, RHEL/Rocky/AlmaLinux, openSUSE and other RPM systems
#       (sudo dnf install ./<file>.rpm, or sudo zypper install ./<file>.rpm).
#   dist/e-callisto-fits-analyzer_<version>_<amd64|arm64>.AppImage
#       any distribution (Arch, Manjaro, ...): chmod +x, then run it.
#
# The file names keep the .deb's pattern (amd64/arm64 after the version), so
# the update check sees the CPU in every name; installer_name in
# src/backend/services/update_checker.py gives the same names.
#
# Usage, on Ubuntu after the .deb build, from anywhere:
#   bash packaging/linux/build_rpm_appimage_linux.sh
# Optional:
#   VERSION=3.4.0-beta     the full app's version (default: src/version.py)
#   PACKAGES="rpm appimage" which packages to build (default: both)
#   INSTALL_DEPS=0         do not apt-get rpm (rpmbuild) or gem-install fpm
#   APPIMAGETOOL=/path     an appimagetool to use instead of downloading 1.9.1
#
# Both packages carry the same PyInstaller folder as the .deb, so they need
# the same glibc: 2.35 or newer for x64 (built on Ubuntu 22.04: Fedora 36+,
# RHEL/Rocky/Alma 10, openSUSE Tumbleweed/Leap 16), 2.39 or newer for arm64
# (built on Ubuntu 24.04: Fedora 40+, RHEL/Rocky/Alma 10).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP_ID="e-callisto-fits-analyzer"
APP_NAME="e-CALLISTO FITS Analyzer"
VERSION="${VERSION:-$(awk -F'"' '/^APP_VERSION[[:space:]]*=/{print $2; exit}' "$ROOT/src/version.py")}"
PACKAGES="${PACKAGES:-rpm appimage}"
INSTALL_DEPS="${INSTALL_DEPS:-1}"
APP_DIR="$ROOT/dist/$APP_ID"
WORK="$ROOT/build/linux-packages"
# appimagetool 1.9.1, checked against its GitHub release (sha256 digests) on 2026-12-21.
APPIMAGETOOL_VERSION="1.9.1"
APPIMAGETOOL_SHA256_x86_64="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
APPIMAGETOOL_SHA256_aarch64="f0837e7448a0c1e4e650a93bb3e85802546e60654ef287576f46c71c126a9158"

step() { printf '\n==> %s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

[ -n "$VERSION" ] || die "Could not read APP_VERSION from src/version.py. Set VERSION."
[ -x "$APP_DIR/$APP_ID" ] || die "$APP_DIR/$APP_ID is missing: run build_deb_linux.sh (or build_deb_linux_arm64.sh) first."

case "$(uname -m)" in
  x86_64|amd64) DEB_ARCH=amd64; RPM_ARCH=x86_64; AI_ARCH=x86_64 ;;
  aarch64|arm64) DEB_ARCH=arm64; RPM_ARCH=aarch64; AI_ARCH=aarch64 ;;
  *) die "Unsupported CPU: $(uname -m)" ;;
esac
# The app folder must be for this CPU: PyInstaller cannot cross-build.
file -b "$APP_DIR/$APP_ID" | grep -qE "$([ "$DEB_ARCH" = arm64 ] && echo 'aarch64' || echo 'x86-64')" \
  || die "$APP_DIR/$APP_ID is not a $RPM_ARCH executable."

OUT_RPM="$ROOT/dist/${APP_ID}_${VERSION}_${DEB_ARCH}.rpm"
OUT_APPIMAGE="$ROOT/dist/${APP_ID}_${VERSION}_${DEB_ARCH}.AppImage"
rm -rf "$WORK"
mkdir -p "$WORK"

# Files shared with the .deb. Line endings stripped: a checkout made on
# Windows has CRLF, which breaks the #!/bin/sh line.
LAUNCHER="$WORK/$APP_ID.sh"
printf '#!/bin/sh\nexec /opt/%s/%s "$@"\n' "$APP_ID" "$APP_ID" > "$LAUNCHER"
chmod 755 "$LAUNCHER"
DESKTOP="$WORK/$APP_ID.desktop"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=${APP_NAME}
Comment=View and analyse e-CALLISTO solar radio spectra and solar data
Exec=${APP_ID}
Icon=${APP_ID}
Terminal=false
Categories=Science;Education;
StartupNotify=true
EOF
for script in postinst postrm; do
  tr -d '\r' < "$ROOT/packaging/linux/$script.sh" > "$WORK/$script.sh"
  chmod 755 "$WORK/$script.sh"
done
# What the update check reads to offer this package type again
# (update_checker.linux_package_format).
printf 'rpm\n' > "$WORK/package-format.rpm"
printf 'appimage\n' > "$WORK/package-format.appimage"

for pkg in $PACKAGES; do
  case "$pkg" in
    rpm)
      step "RPM ($RPM_ARCH)"
      if [ "$INSTALL_DEPS" = 1 ]; then
        command -v rpmbuild >/dev/null 2>&1 || { sudo apt-get update; sudo apt-get install -y rpm; }
        if ! command -v fpm >/dev/null 2>&1; then
          sudo apt-get install -y ruby ruby-dev build-essential
          sudo gem install --no-document fpm
        fi
      fi
      command -v rpmbuild >/dev/null 2>&1 || die "rpmbuild not found: sudo apt-get install -y rpm"
      command -v fpm >/dev/null 2>&1 || die "fpm not found: sudo gem install --no-document fpm"
      # RPM versions take no "-": 3.4.0-beta -> version 3.4.0, release 0.beta,
      # which sorts before 3.4.0's release 1.
      RPM_VERSION="${VERSION%%-*}"
      if [ "$RPM_VERSION" != "$VERSION" ]; then
        PRE="${VERSION#*-}"
        RPM_RELEASE="0.${PRE//-/.}"
      else
        RPM_RELEASE="1"
      fi
      # Dependencies by library name, which every RPM distribution provides
      # under its own package names. No build-id links: the bundled Qt
      # libraries would otherwise claim /usr/lib/.build-id entries.
      rm -f "$OUT_RPM"
      fpm -s dir -t rpm \
        -n "$APP_ID" \
        -v "$RPM_VERSION" \
        --iteration "$RPM_RELEASE" \
        --architecture "$RPM_ARCH" \
        --rpm-os linux \
        --license "MIT" \
        --maintainer "Sahan S Liyanage" \
        --description "e-CALLISTO FITS Analyzer desktop application" \
        --url "https://ecallistoanalyzer.org/" \
        --depends 'libGL.so.1()(64bit)' \
        --depends 'libEGL.so.1()(64bit)' \
        --depends 'libxkbcommon-x11.so.0()(64bit)' \
        --depends 'libxcb-cursor.so.0()(64bit)' \
        --depends 'libfontconfig.so.1()(64bit)' \
        --rpm-rpmbuild-define '_build_id_links none' \
        --after-install "$WORK/postinst.sh" \
        --after-remove "$WORK/postrm.sh" \
        -p "$OUT_RPM" \
        "$APP_DIR/=/opt/$APP_ID/" \
        "$WORK/package-format.rpm=/opt/$APP_ID/package-format" \
        "$LAUNCHER=/usr/bin/$APP_ID" \
        "$DESKTOP=/usr/share/applications/$APP_ID.desktop" \
        "$ROOT/assets/branding/FITS_analyzer.png=/usr/share/icons/hicolor/256x256/apps/$APP_ID.png"
      rpm -qip "$OUT_RPM" | sed -n '1,12p'
      [ "$(rpm -qp --qf '%{ARCH}' "$OUT_RPM")" = "$RPM_ARCH" ] || die "$OUT_RPM is not marked $RPM_ARCH."
      echo "Built: $OUT_RPM"
      ;;
    appimage)
      step "AppImage ($AI_ARCH)"
      TOOL="${APPIMAGETOOL:-}"
      if [ -z "$TOOL" ]; then
        TOOL="$WORK/appimagetool-$AI_ARCH.AppImage"
        curl -fsSL -o "$TOOL" \
          "https://github.com/AppImage/appimagetool/releases/download/$APPIMAGETOOL_VERSION/appimagetool-$AI_ARCH.AppImage"
        want_var="APPIMAGETOOL_SHA256_$AI_ARCH"
        echo "${!want_var}  $TOOL" | sha256sum -c - || die "appimagetool's checksum does not match."
        chmod +x "$TOOL"
      fi
      APPDIR="$WORK/AppDir"
      mkdir -p "$APPDIR/opt" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
      cp -a "$APP_DIR" "$APPDIR/opt/$APP_ID"
      cp "$WORK/package-format.appimage" "$APPDIR/opt/$APP_ID/package-format"
      cat > "$APPDIR/AppRun" <<EOF
#!/bin/sh
HERE="\$(dirname "\$(readlink -f "\$0")")"
exec "\$HERE/opt/$APP_ID/$APP_ID" "\$@"
EOF
      chmod 755 "$APPDIR/AppRun"
      cp "$DESKTOP" "$APPDIR/$APP_ID.desktop"
      cp "$DESKTOP" "$APPDIR/usr/share/applications/$APP_ID.desktop"
      cp "$ROOT/assets/branding/FITS_analyzer.png" "$APPDIR/$APP_ID.png"
      cp "$ROOT/assets/branding/FITS_analyzer.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/$APP_ID.png"
      ln -sf "$APP_ID.png" "$APPDIR/.DirIcon"
      rm -f "$OUT_APPIMAGE"
      # appimagetool is itself an AppImage; extract-and-run needs no FUSE
      # (CI runners and containers have none).
      APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$AI_ARCH" "$TOOL" --no-appstream "$APPDIR" "$OUT_APPIMAGE"
      chmod 755 "$OUT_APPIMAGE"
      # Its runtime opens it: the image's own files come back out.
      rm -rf "$WORK/squashfs-root"
      (cd "$WORK" && "$OUT_APPIMAGE" --appimage-extract AppRun >/dev/null)
      [ -x "$WORK/squashfs-root/AppRun" ] || die "$OUT_APPIMAGE does not open."
      echo "Built: $OUT_APPIMAGE"
      ;;
    *) die "Unknown package type '$pkg' (rpm, appimage)." ;;
  esac
done

step "Done"
for out in "$OUT_RPM" "$OUT_APPIMAGE"; do
  [ -f "$out" ] && echo "  $out ($(du -h "$out" | cut -f1))"
done
if [ -f "$OUT_RPM" ]; then
  echo "Fedora/RHEL:  sudo dnf install ./$(basename "$OUT_RPM")"
  echo "openSUSE:     sudo zypper install --allow-unsigned-rpm ./$(basename "$OUT_RPM")"
fi
if [ -f "$OUT_APPIMAGE" ]; then
  echo "AppImage:     chmod +x $(basename "$OUT_APPIMAGE") && ./$(basename "$OUT_APPIMAGE")"
fi
