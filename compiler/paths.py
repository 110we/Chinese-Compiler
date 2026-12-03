"""Installed/source-tree data-file discovery shared by compiler subsystems."""
from __future__ import annotations

import os
import site
import sys
import sysconfig
from pathlib import Path

PACKAGE_DATA = Path(__file__).resolve().parents[1] / "data"
DATA_ENVIRONMENT_VARIABLE = "CHINESE_COMPILER_DATA_DIR"


def _data_roots() -> list[Path]:
    roots: list[Path] = []
    override = os.environ.get(DATA_ENVIRONMENT_VARIABLE)
    if override:
        roots.append(Path(override).expanduser())

    # Also support running a checkout while the imported Python package comes
    # from site-packages (a common situation after an earlier pip installation).
    current = Path.cwd()
    for directory in (current, *current.parents):
        roots.append(directory / "data")

    roots.append(PACKAGE_DATA)
    # data_files are installed below the active scheme's data directory.
    for scheme in (None, "posix_user", "nt_user"):
        try:
            value = sysconfig.get_path("data", scheme=scheme) if scheme else sysconfig.get_path("data")
        except (KeyError, ValueError):
            continue
        if value:
            roots.append(Path(value) / "share" / "chinese-native-compiler")

    for base in (site.getuserbase(), sys.prefix, sys.base_prefix):
        if base:
            roots.append(Path(base) / "share" / "chinese-native-compiler")

    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root.expanduser())
        if key not in seen:
            seen.add(key)
            unique.append(root.expanduser())
    return unique


def resolve_data_file(relative_path: str | Path) -> Path:
    """Find a packaged data file; reject paths escaping configured data roots."""
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("数据文件路径必须是数据目录内的相对路径")

    roots = _data_roots()
    for root in roots:
        candidate = root / relative
        if candidate.is_file():
            return candidate

    # Return the source-tree candidate so callers can produce a useful missing-file error.
    return roots[0] / relative if roots else PACKAGE_DATA / relative
