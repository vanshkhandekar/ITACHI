#!/usr/bin/env bash
# Build Linux packages from dist/ binaries. Each format builds only if its
# tool exists; missing tool = labelled NOT BUILT, never faked.
# Status 2026-12-24: .deb built in VM; .rpm/AppImage tools absent (scripts
# ready, NOT TESTED). Windows NSIS: see itachi-companion.nsi (NOT TESTED).
set -u
cd "$(dirname "$0")/.."
VERSION="${VERSION:-0.2.0}"
mkdir -p dist/pkg

# ---- .deb (Ubuntu/Debian) ----
if command -v dpkg-deb >/dev/null && [ -f dist/itachi-companion-linux-amd64 ]; then
  root="dist/pkg/deb"
  rm -rf "$root"; mkdir -p "$root/DEBIAN" "$root/usr/bin" \
    "$root/usr/share/applications"
  install -m755 dist/itachi-companion-linux-amd64 "$root/usr/bin/itachi-companion"
  cat > "$root/DEBIAN/control" <<EOF
Package: itachi-companion
Version: $VERSION
Architecture: amd64
Maintainer: ITACHI (personal project)
Description: ITACHI lightweight PC companion (tray, outbound-only)
Recommends: libnotify-bin, brightnessctl, playerctl, network-manager, bluez
EOF
  cat > "$root/usr/share/applications/itachi-companion.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=ITACHI Companion
Exec=itachi-companion
Icon=itachi-companion
Categories=Utility;
EOF
  chmod 0755 "$root"; chmod g-s "$root" "$root/DEBIAN" "$root/usr" "$root/usr/bin" "$root/usr/share" "$root/usr/share/applications"; chmod 755 "$root/DEBIAN" "$root/usr" "$root/usr/bin" "$root/usr/share" "$root/usr/share/applications"
  dpkg-deb --build --root-owner-group "$root" "dist/itachi-companion_${VERSION}_amd64.deb" \
    && echo "BUILT dist/itachi-companion_${VERSION}_amd64.deb" || echo "FAIL deb"
else
  echo "NOT BUILT deb (dpkg-deb or binary missing)"
fi

# ---- .rpm (Fedora) ----
if command -v rpmbuild >/dev/null && [ -f dist/itachi-companion-linux-amd64 ]; then
  top="$(pwd)/dist/pkg/rpmbuild"
  mkdir -p "$top"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}
  cp dist/itachi-companion-linux-amd64 "$top/SOURCES/itachi-companion"
  cat > "$top/SPECS/itachi-companion.spec" <<EOF
Name: itachi-companion
Version: $VERSION
Release: 1
Summary: ITACHI lightweight PC companion (tray, outbound-only)
License: Proprietary (personal project)
BuildArch: x86_64
%description
ITACHI lightweight PC companion.
%install
mkdir -p %{buildroot}/usr/bin
install -m755 %{_sourcedir}/itachi-companion %{buildroot}/usr/bin/itachi-companion
%files
/usr/bin/itachi-companion
EOF
  rpmbuild --define "_topdir $top" -bb "$top/SPECS/itachi-companion.spec" \
    && cp "$top"/RPMS/x86_64/*.rpm dist/ && echo "BUILT rpm" || echo "FAIL rpm"
else
  echo "NOT BUILT rpm (rpmbuild missing — script ready, NOT TESTED)"
fi

# ---- AppImage (universal fallback) ----
if command -v appimagetool >/dev/null && [ -f dist/itachi-companion-linux-amd64 ]; then
  appdir="dist/pkg/ITACHICompanion.AppDir"
  rm -rf "$appdir"; mkdir -p "$appdir/usr/bin"
  install -m755 dist/itachi-companion-linux-amd64 "$appdir/usr/bin/itachi-companion"
  cp icon.png "$appdir/itachi-companion.png"
  cat > "$appdir/itachi-companion.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=ITACHI Companion
Exec=itachi-companion
Icon=itachi-companion
Categories=Utility;
EOF
  printf '#!/bin/sh\nexec "$(dirname "$0")/usr/bin/itachi-companion" "$@"\n' > "$appdir/AppRun"
  chmod +x "$appdir/AppRun"
  appimagetool "$appdir" "dist/ITACHICompanion-x86_64.AppImage" \
    && echo "BUILT AppImage" || echo "FAIL AppImage"
else
  echo "NOT BUILT AppImage (appimagetool missing — script ready, NOT TESTED)"
fi
