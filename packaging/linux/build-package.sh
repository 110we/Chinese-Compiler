#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
cd "$ROOT"
if [[ ! -f "$ROOT/pyproject.toml" ]]; then
  echo "项目根目录识别失败：$ROOT" >&2
  exit 1
fi

VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -n 1)"
if [[ ! "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+([.-][A-Za-z0-9.-]+)?$ ]]; then
  echo "无法从 pyproject.toml 读取有效版本号：$VERSION" >&2
  exit 1
fi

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
Version: ${VERSION}
Section: devel
Priority: optional
Architecture: ${ARCH}
Depends: libc6
Maintainer: Chinese Native Compiler Project
Description: Chinese native programming language compiler and ZHBC virtual machine
CONTROL

dpkg-deb --build --root-owner-group "$PKG_ROOT" "dist/zhong_${VERSION}_${ARCH}.deb"
tar -czf "dist/zhong-linux-${VERSION}-$(uname -m).tar.gz" -C dist zhong
