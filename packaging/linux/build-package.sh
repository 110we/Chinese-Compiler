#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

python -m pip install --upgrade pip pyinstaller
pyinstaller --clean --noconfirm packaging/zhong.spec
test -x dist/zhong
./dist/zhong 环境

ARCH="$(dpkg --print-architecture)"
PKG_ROOT="$(mktemp -d)"
trap 'rm -rf "$PKG_ROOT"' EXIT
mkdir -p "$PKG_ROOT/DEBIAN" "$PKG_ROOT/usr/bin" "$PKG_ROOT/usr/share/doc/zhong"
install -m 0755 dist/zhong "$PKG_ROOT/usr/bin/zhong"
install -m 0644 LICENSE "$PKG_ROOT/usr/share/doc/zhong/copyright"
cat > "$PKG_ROOT/DEBIAN/control" <<CONTROL
Package: zhong
Version: 0.1.0
Section: devel
Priority: optional
Architecture: ${ARCH}
Depends: libc6
Maintainer: Chinese Native Compiler Project
Description: Chinese native programming language compiler and ZHBC virtual machine
CONTROL

dpkg-deb --build --root-owner-group "$PKG_ROOT" "dist/zhong_0.1.0_${ARCH}.deb"
tar -czf "dist/zhong-linux-$(uname -m).tar.gz" -C dist zhong
