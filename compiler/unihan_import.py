"""导入 Unicode Unihan 数据；只保留可追溯的字典属性，不推导程序语义。"""
from __future__ import annotations

import json
import re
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
REFERENCE_PROPERTIES = {
    "kCangjie", "kFourCornerCode", "kPhonetic", "kFrequency",
    "kGradeLevel", "kHanyuPinlu", "kPrimaryNumeric",
    "kAccountingNumeric", "kOtherNumeric",
}
KNOWLEDGE_PROPERTIES = VARIANT_PROPERTIES | STRUCTURE_PROPERTIES | REFERENCE_PROPERTIES
SUPPORTED_PROPERTIES = MEANING_PROPERTIES | READING_PROPERTIES | KNOWLEDGE_PROPERTIES


def _iter_lines(source: Path) -> Iterable[str]:
    if source.is_dir():
        for path in sorted(source.rglob("Unihan*.txt")):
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
        line = line.lstrip("\ufeff").strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        codepoint, prop, value = parts
        if not codepoint.startswith("U+") or prop not in SUPPORTED_PROPERTIES:
            continue
        if not re.fullmatch(r"U\+[0-9A-Fa-f]{4,6}", codepoint):
            raise ValueError(f"Unihan 码点格式无效：{codepoint}")
        scalar = int(codepoint[2:], 16)
        if scalar > 0x10FFFF or 0xD800 <= scalar <= 0xDFFF:
            raise ValueError(f"Unihan 码点不是有效 Unicode 标量值：{codepoint}")
        bucket = records.setdefault(codepoint.upper(), {})
        bucket.setdefault(prop, []).append({
            "value": value,
            "source": "Unicode Unihan",
            "version": UNIHAN_VERSION,
            "source_url": UNIHAN_SOURCE,
            "property": prop,
        })
    return records


def normalize_structure(properties: dict[str, list[dict[str, str]]]) -> dict[str, list[dict[str, object]]]:
    """把 Unihan 原始结构属性解析为可查询字段，同时保留来源记录。"""
    normalized: dict[str, list[dict[str, object]]] = {
        "radical_strokes": [], "total_strokes": [], "iicore": [],
    }
    for record in properties.get("kRSUnicode", []):
        for token in record["value"].split():
            match = re.fullmatch(r"(\d+)(['’]*)(?:\.(\d+))?", token)
            if not match:
                continue
            normalized["radical_strokes"].append({
                "radical_number": int(match.group(1)),
                "variant_marker": match.group(2) or None,
                "residual_strokes": int(match.group(3)) if match.group(3) is not None else None,
                "raw_value": token, "source": record["source"], "version": record["version"],
                "source_url": record["source_url"], "property": record["property"],
            })
    for record in properties.get("kTotalStrokes", []):
        for token in record["value"].split():
            if token.isdecimal():
                normalized["total_strokes"].append({
                    "count": int(token), "raw_value": token, "source": record["source"],
                    "version": record["version"], "source_url": record["source_url"],
                    "property": record["property"],
                })
    for record in properties.get("kIICore", []):
        normalized["iicore"].append({
            "value": record["value"], "source": record["source"], "version": record["version"],
            "source_url": record["source_url"], "property": record["property"],
        })
    return normalized



def normalize_reference_data(
    properties: dict[str, list[dict[str, str]]],
) -> dict[str, list[dict[str, object]]]:
    """标准化 Unihan 检索码与参考数据；保留原始值和来源，不推导编程语义。"""
    normalized: dict[str, list[dict[str, object]]] = {}
    for prop in sorted(REFERENCE_PROPERTIES):
        for record in properties.get(prop, []):
            for token in record["value"].split():
                value: object = token
                if prop in {"kFrequency", "kGradeLevel"}:
                    if not token.isdecimal():
                        continue
                    value = int(token)
                normalized.setdefault(prop, []).append({
                    "value": value,
                    "raw_value": token,
                    "source": record["source"],
                    "version": record["version"],
                    "source_url": record["source_url"],
                    "property": prop,
                })
    return normalized


def normalize_variant_relations(
    properties: dict[str, list[dict[str, str]]],
) -> dict[str, list[dict[str, str]]]:
    """解析 Unihan 异体关系目标码点；原始属性仍由调用方完整保留。"""
    normalized: dict[str, list[dict[str, str]]] = {}
    token_pattern = re.compile(r"U\+[0-9A-Fa-f]{4,6}(?:<[^>]*>)?")
    for prop in sorted(VARIANT_PROPERTIES):
        for record in properties.get(prop, []):
            for token in token_pattern.findall(record["value"]):
                codepoint = token.split("<", 1)[0].upper()
                try:
                    scalar = int(codepoint[2:], 16)
                except ValueError:
                    continue
                if scalar > 0x10FFFF or 0xD800 <= scalar <= 0xDFFF:
                    continue
                normalized.setdefault(prop, []).append({
                    "target_codepoint": codepoint,
                    "raw_token": token,
                    "relation": prop,
                    "source": record["source"],
                    "version": record["version"],
                    "source_url": record["source_url"],
                    "property": prop,
                })
    return normalized


def write_import_report(source: Path, output: Path) -> int:
    records = load_unihan(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as target:
        for codepoint in sorted(records):
            target.write(json.dumps({"codepoint": codepoint, "properties": records[codepoint]}, ensure_ascii=False) + "\n")
    return len(records)


USOURCE_VERSION = "18.0.0"
USOURCE_SOURCE = "https://www.unicode.org/Public/18.0.0/ucd/USourceData.txt"
USOURCE_ID_PATTERN = re.compile(r"(?:UTC|UCI|UK)-[0-9]{5}")


def load_usource_ids(source: Path) -> dict[str, list[dict[str, str]]]:
    """导入 Unicode UAX #45 Data45，并解析多码点、变体及关联编号。"""
    rows: list[dict[str, object]] = []
    id_to_codepoints: dict[str, list[str]] = {}

    for line_number, raw in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.lstrip("\ufeff").strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split(";")
        if len(fields) != 10:
            raise ValueError(f"U-source 第 {line_number} 行字段数应为 10，实际为 {len(fields)}")
        identifier, status, codepoint_field, radical_strokes, _kangxi, ids, sources, comments, total_strokes, first_stroke = fields
        if not USOURCE_ID_PATTERN.fullmatch(identifier):
            raise ValueError(f"U-source 第 {line_number} 行编号无效：{identifier}")

        codepoints: list[str] = []
        related_id: str | None = None
        if codepoint_field.strip().startswith("U+"):
            for token in codepoint_field.split():
                if not token.startswith("U+"):
                    raise ValueError(f"U-source 第 {line_number} 行码点无效：{token}")
                try:
                    scalar = int(token[2:], 16)
                except ValueError as exc:
                    raise ValueError(f"U-source 第 {line_number} 行码点无效：{token}") from exc
                if scalar > 0x10FFFF or 0xD800 <= scalar <= 0xDFFF:
                    raise ValueError(f"U-source 第 {line_number} 行不是有效 Unicode 标量值：{token}")
                codepoints.append(token.upper())
            codepoints = sorted(set(codepoints), key=lambda value: int(value[2:], 16))
        elif USOURCE_ID_PATTERN.fullmatch(codepoint_field.strip()):
            related_id = codepoint_field.strip()
        elif codepoint_field.strip():
            raise ValueError(f"U-source 第 {line_number} 行码点或关联编号无效：{codepoint_field}")

        relation_type: str | None = None
        related_codepoints: list[str] = []
        if status in {"Variant", "Rejected"}:
            relation_type = "related_to_u_source_id" if related_id else "related_to_codepoint"
            related_codepoints = codepoints
            codepoints = []
        elif USOURCE_ID_PATTERN.fullmatch(status):
            relation_type = "related_to_u_source_id"
            related_id = status
            related_codepoints = codepoints
            codepoints = []
        elif related_id:
            relation_type = "related_to_u_source_id"

        mapped_codepoints = codepoints or related_codepoints
        if mapped_codepoints:
            id_to_codepoints[identifier] = mapped_codepoints
        rows.append({
            "line_number": line_number, "identifier": identifier, "status": status,
            "codepoints": codepoints, "related_codepoints": related_codepoints,
            "related_id": related_id, "relation_type": relation_type,
            "radical_strokes": radical_strokes, "ids": ids, "sources": sources,
            "comments": comments, "total_strokes": total_strokes,
            "first_residual_stroke": first_stroke,
        })

    records: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        ids = str(row["ids"])
        if not ids:
            continue
        line_number = int(row["line_number"])
        identifier = str(row["identifier"])
        codepoints = list(row["codepoints"])
        related_codepoints = list(row["related_codepoints"])
        related_id = row["related_id"]
        relation_type = row["relation_type"]

        if relation_type == "related_to_u_source_id":
            target_id = str(related_id) if related_id else ""
            target_codepoints = id_to_codepoints.get(target_id, [])
            if not target_codepoints:
                target_codepoints = related_codepoints
            if not target_codepoints:
                records.setdefault("@unresolved", []).append({
                    "u_source_id": identifier,
                    "status": str(row["status"]),
                    "codepoint": "",
                    "source_codepoints": [],
                    "relation_type": "unresolved_u_source_reference",
                    "related_u_source_id": target_id,
                    "radical_strokes": str(row["radical_strokes"]),
                    "ids": ids,
                    "sources": str(row["sources"]),
                    "comments": str(row["comments"]),
                    "total_strokes": str(row["total_strokes"]),
                    "first_residual_stroke": str(row["first_residual_stroke"]),
                    "source": "Unicode U-source (UAX #45)",
                    "version": USOURCE_VERSION,
                    "source_url": USOURCE_SOURCE,
                })
                continue
            codepoints = target_codepoints
        elif relation_type == "related_to_codepoint":
            codepoints = related_codepoints

        if not codepoints:
            # 无 Unicode 码点且无可解析关联的候选/未编码记录，不伪装成已编码字符。
            continue
        for codepoint in codepoints:
            item = {
                "u_source_id": identifier,
                "status": str(row["status"]),
                "codepoint": codepoint,
                "source_codepoints": codepoints,
                "radical_strokes": str(row["radical_strokes"]),
                "ids": ids,
                "sources": str(row["sources"]),
                "comments": str(row["comments"]),
                "total_strokes": str(row["total_strokes"]),
                "first_residual_stroke": str(row["first_residual_stroke"]),
                "source": "Unicode U-source (UAX #45)",
                "version": USOURCE_VERSION,
                "source_url": USOURCE_SOURCE,
            }
            if relation_type:
                item["relation_type"] = str(relation_type)
                if related_id:
                    item["related_u_source_id"] = str(related_id)
                if relation_type == "related_to_codepoint":
                    item["related_codepoint"] = codepoint
            records.setdefault(codepoint, []).append(item)
    return records
