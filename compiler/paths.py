"""Installed/source-tree data-file discovery shared by compiler subsystems."""
from __future__ import annotations

import os
import site
import sys
import sysconfig
from pathlib import Path, PureWindowsPath

PACKAGE_DATA = Path(__file__).resolve().parents[1] / "data"
DATA_ENVIRONMENT_VARIABLE = "CHINESE_COMPILER_DATA_DIR"


def _data_roots() -> list[Path]:
    roots: list[Path] = []
    override = os.environ.get(DATA_ENVIRONMENT_VARIABLE)
    if override:
        roots.append(Path(override).expanduser())

    current = Path.cwd()
    for directory in (current, *current.parents):
        roots.append(directory / "data")

    roots.append(PACKAGE_DATA)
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
        expanded = root.expanduser()
        key = str(expanded)
        if key not in seen:
            seen.add(key)
            unique.append(expanded)
    return unique


def _validated_relative_path(value: str | Path) -> Path:
    raw = str(value)
    normalized = raw.replace("\\", "/")
    windows_path = PureWindowsPath(raw)
    relative = Path(normalized)
    if (
        not raw
        or "\x00" in raw
        or relative.is_absolute()
        or windows_path.is_absolute()
        or bool(windows_path.drive)
        or any(part == ".." for part in normalized.split("/"))
    ):
        raise ValueError("数据文件路径必须是数据目录内的相对路径")
    return relative


def resolve_data_file(relative_path: str | Path) -> Path:
    """Find a packaged data file without following links outside its data root."""
    relative = _validated_relative_path(relative_path)
    roots = _data_roots()

    for root in roots:
        candidate = root / relative
        try:
            resolved_root = root.resolve(strict=False)
            resolved_candidate = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            continue

        try:
            resolved_candidate.relative_to(resolved_root)
        except ValueError as exc:
            if candidate.exists() or candidate.is_symlink():
                raise ValueError("数据文件符号链接不能越过数据目录") from exc
            continue

        if resolved_candidate.is_file():
            # Preserve the caller-visible path spelling and symlink path. The
            # resolved target was checked above, so this does not weaken safety.
            return candidate

    return (roots[0] / relative) if roots else (PACKAGE_DATA / relative)
