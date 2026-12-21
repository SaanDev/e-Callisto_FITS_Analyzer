#!/usr/bin/env bash
# Build Lite's packages for Linux distributions other than Debian/Ubuntu, from
# the files build_deb_linux.sh (or build_deb_linux_arm64.sh) staged in
# lite/dist/deb/:
#
#   lite/dist/e-callisto-fits-analyzer_<release version>_lite_<amd64|arm64>.rpm
#       Fedora, RHEL/Rocky/AlmaLinux, openSUSE and other RPM systems.
#   lite/dist/e-callisto-fits-analyzer_<release version>_lite_<amd64|arm64>.AppImage
#       any distribution: chmod +x, then run it.
#
# Like the .deb, the RPM's package is e-callisto-fits-analyzer-lite, so it
# installs beside the full app. "_lite" and the CPU go after the version, as
# in every Lite installer name (see installer_name in updates.rs).
#
# Usage, on Ubuntu after the .deb build, from anywhere:
#   bash lite/packaging/linux/build_rpm_appimage_linux.sh
# Optional:
#   VERSION=3.4.0-beta-lite  the version (default: Lite's Cargo version)
#   PACKAGES="rpm appimage"  which packages to build (default: both)
#   INSTALL_DEPS=0           do not apt-get rpm (rpmbuild) or gem-install fpm
#   APPIMAGETOOL=/path       an appimagetool to use instead of downloading 1.9.1
set -euo pipefail

LITE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ROOT="$(cd "$LITE/.." && pwd)"
PKG="e-callisto-fits-analyzer-lite"
VERSION="${VERSION:-$(awk -F'"' '/^version[[:space:]]*=/{print $2; exit}' "$LITE/Cargo.toml")}"
FILE_VERSION="${VERSION%-lite}"
PACKAGES="${PACKAGES:-rpm appimage}"
INSTALL_DEPS="${INSTALL_DEPS:-1}"
DIST="$LITE/dist"
STAGE="$DIST/deb"
WORK="$DIST/linux-packages"
# appimagetool 1.9.1, checked against its GitHub release (sha256 digests) on 2026-12-21.
APPIMAGETOOL_VERSION="1.9.1"
APPIMAGETOOL_SHA256_x86_64="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
APPIMAGETOOL_SHA256_aarch64="f0837e7448a0c1e4e650a93bb3e85802546e60654ef287576f46c71c126a9158"

step() { printf '\n==> %s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

[ -x "$STAGE/usr/bin/$PKG" ] || die "$STAGE/usr/bin/$PKG is missing: run lite/packaging/linux/build_deb_linux.sh first."
case "$(uname -m)" in
  x86_64|amd64) DEB_ARCH=amd64; RPM_ARCH=x86_64; AI_ARCH=x86_64; ELF='x86-64' ;;
  aarch64|arm64) DEB_ARCH=arm64; RPM_ARCH=aarch64; AI_ARCH=aarch64; ELF='aarch64' ;;
  *) die "Unsupported CPU: $(uname -m)" ;;
esac
file -b "$STAGE/usr/bin/$PKG" | grep -q "$ELF" || die "$STAGE/usr/bin/$PKG is not a $RPM_ARCH executable."

OUT_RPM="$DIST/e-callisto-fits-analyzer_${FILE_VERSION}_lite_${DEB_ARCH}.rpm"
OUT_APPIMAGE="$DIST/e-callisto-fits-analyzer_${FILE_VERSION}_lite_${DEB_ARCH}.AppImage"
rm -rf "$WORK"
mkdir -p "$WORK"
for script in postinst postrm; do
  tr -d '\r' < "$LITE/packaging/linux/$script.sh" > "$WORK/$script.sh"
  chmod 755 "$WORK/$script.sh"
done
# What the update check reads to offer this package type again
# (package_format in callisto-core's updates.rs).
mkdir -p "$WORK/share-rpm"
printf 'rpm\n' > "$WORK/share-rpm/package-format"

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
      # RPM versions take no "-": 3.4.0-beta -> version 3.4.0, release 0.beta.lite,
      # which sorts before 3.4.0's release 1.lite.
      RPM_VERSION="${FILE_VERSION%%-*}"
      if [ "$RPM_VERSION" != "$FILE_VERSION" ]; then
        PRE="${FILE_VERSION#*-}"
        RPM_RELEASE="0.${PRE//-/.}.lite"
      else
        RPM_RELEASE="1.lite"
      fi
      rm -f "$OUT_RPM"
      # Dependencies by library name, as every RPM distribution provides them.
      # Vulkan is optional: the window falls back to OpenGL without it.
      fpm -s dir -t rpm \
        -n "$PKG" \
        -v "$RPM_VERSION" \
        --iteration "$RPM_RELEASE" \
        --architecture "$RPM_ARCH" \
        --rpm-os linux \
        --license "MIT" \
        --maintainer "Sahan S Liyanage" \
        --description "e-CALLISTO FITS Analyzer Lite: load, clean and analyse e-CALLISTO solar radio spectra" \
        --url "https://ecallistoanalyzer.org/" \
        --depends 'libxkbcommon.so.0()(64bit)' \
        --depends 'libxkbcommon-x11.so.0()(64bit)' \
        --depends 'libX11.so.6()(64bit)' \
        --depends 'libXcursor.so.1()(64bit)' \
        --depends 'libXrandr.so.2()(64bit)' \
        --depends 'libXi.so.6()(64bit)' \
        --depends 'libwayland-client.so.0()(64bit)' \
        --depends 'libGL.so.1()(64bit)' \
        --depends 'libfontconfig.so.1()(64bit)' \
        --rpm-rpmbuild-define '_build_id_links none' \
        --after-install "$WORK/postinst.sh" \
        --after-remove "$WORK/postrm.sh" \
        -p "$OUT_RPM" \
        "$STAGE/usr/=/usr/" \
        "$WORK/share-rpm/package-format=/usr/share/$PKG/package-format"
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
      mkdir -p "$APPDIR"
      cp -a "$STAGE/usr" "$APPDIR/usr"
      cat > "$APPDIR/AppRun" <<EOF
#!/bin/sh
HERE="\$(dirname "\$(readlink -f "\$0")")"
exec "\$HERE/usr/bin/$PKG" "\$@"
EOF
      chmod 755 "$APPDIR/AppRun"
      cp "$STAGE/usr/share/applications/$PKG.desktop" "$APPDIR/$PKG.desktop"
      ICON="$STAGE/usr/share/icons/hicolor/256x256/apps/$PKG.png"
      [ -f "$ICON" ] || ICON="$(find "$STAGE/usr/share/icons/hicolor" -name "$PKG.png" | sort -V | tail -n1)"
      cp "$ICON" "$APPDIR/$PKG.png"
      ln -sf "$PKG.png" "$APPDIR/.DirIcon"
      rm -f "$OUT_APPIMAGE"
      # appimagetool is itself an AppImage; extract-and-run needs no FUSE.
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
  [ -f "$out" ] && echo "  $out"
done
