"""导入 Unicode Unihan 数据；只保留可追溯的字典属性，不推导程序语义。"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Iterable

UNIHAN_VERSION = "18.0.0"
UNIHAN_SOURCE = "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
MEANING_PROPERTIES = {"kDefinition"}
READING_PROPERTIES = {
    "kMandarin", "kHanyuPinyin", "kCantonese", "kJapaneseOn",
    "kJapaneseKun", "kKorean", "kTang",
}
VARIANT_PROPERTIES = {
    "kTraditionalVariant", "kSimplifiedVariant", "kZVariant", "kCompatibilityVariant",
}
STRUCTURE_PROPERTIES = {"kRSUnicode", "kTotalStrokes", "kIICore"}
KNOWLEDGE_PROPERTIES = VARIANT_PROPERTIES | STRUCTURE_PROPERTIES
SUPPORTED_PROPERTIES = MEANING_PROPERTIES | READING_PROPERTIES | KNOWLEDGE_PROPERTIES


def _iter_lines(source: Path) -> Iterable[str]:
    if source.is_dir():
        for path in sorted(source.glob("Unihan*.txt")):
            yield from path.read_text(encoding="utf-8").splitlines()
    elif zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as archive:
            for name in sorted(n for n in archive.namelist() if n.endswith(".txt") and "Unihan" in n):
                with archive.open(name) as stream:
                    for raw in stream:
                        yield raw.decode("utf-8").rstrip("\r\n")
    else:
        yield from source.read_text(encoding="utf-8").splitlines()


def load_unihan(source: Path) -> dict[str, dict[str, list[dict[str, str]]]]:
    """读取 Unihan ZIP、目录或文本文件，按 U+ 码点归档原始属性值。"""
    records: dict[str, dict[str, list[dict[str, str]]]] = {}
    for line in _iter_lines(source):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        codepoint, prop, value = parts
        if not codepoint.startswith("U+") or prop not in SUPPORTED_PROPERTIES:
            continue
        bucket = records.setdefault(codepoint.upper(), {})
        bucket.setdefault(prop, []).append({
            "value": value,
            "source": "Unicode Unihan",
            "version": UNIHAN_VERSION,
            "source_url": UNIHAN_SOURCE,
            "property": prop,
        })
    return records


def write_import_report(source: Path, output: Path) -> int:
    records = load_unihan(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as target:
        for codepoint in sorted(records):
            target.write(json.dumps({"codepoint": codepoint, "properties": records[codepoint]}, ensure_ascii=False) + "\n")
    return len(records)
