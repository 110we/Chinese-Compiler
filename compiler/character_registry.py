"""逐字字符注册表：为字库中的每个汉字生成稳定身份与语义绑定记录。

注意：字符身份编码不等于可执行操作码。只有经过显式审核的语义定义才可绑定 codegen。
"""
from __future__ import annotations

import json
import unicodedata
import sys
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HANZI = ROOT / "data" / "hanzi" / "hanzi.txt"
DEFAULT_REGISTRY = ROOT / "data" / "semantics" / "registry.json"
INSTALLED_DATA = Path(sys.prefix) / "share" / "chinese-native-compiler"


class CharacterRegistryError(ValueError):
    """字符库或语义定义不符合规范。"""


def _read_registry(path: Path | None = None) -> dict:
    registry_path = path or DEFAULT_REGISTRY
    if path is None and not registry_path.is_file():
        registry_path = INSTALLED_DATA / "semantics" / "registry.json"
    try:
        value = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CharacterRegistryError(f"无法读取语义注册表 {registry_path}：{exc}") from exc
    if not isinstance(value, dict):
        raise CharacterRegistryError("语义注册表根节点必须是对象")
    return value


def iter_hanzi(path: Path | None = None) -> Iterator[str]:
    corpus_path = path or DEFAULT_HANZI
    if path is None and not corpus_path.is_file():
        corpus_path = INSTALLED_DATA / "hanzi" / "hanzi.txt"
    previous = -1
    seen: set[str] = set()
    try:
        source = corpus_path.open("r", encoding="utf-8")
    except OSError as exc:
        raise CharacterRegistryError(f"无法读取汉字库 {corpus_path}：{exc}") from exc
    with source:
        for line_number, line in enumerate(source, 1):
            character = line.rstrip("\r\n")
            if not character:
                continue
            if len(character) != 1:
                raise CharacterRegistryError(
                    f"字库第 {line_number} 行必须恰好包含一个 Unicode 码点：{character!r}"
                )
            if character in seen:
                raise CharacterRegistryError(f"字库存在重复字符：{character!r}")
            codepoint = ord(character)
            if codepoint <= previous:
                raise CharacterRegistryError(
                    f"字库未按 Unicode 码点升序排列：第 {line_number} 行 {character!r}"
                )
            previous = codepoint
            seen.add(character)
            yield character


def character_record(character: str, registry: dict) -> dict:
    if len(character) != 1:
        raise CharacterRegistryError("单字记录只能接受一个 Unicode 码点")
    definition = registry.get("single_characters", {}).get(character, {})
    status = definition.get("status", registry.get("character_policy", {}).get("default_status", "未定义"))
    readings = definition.get("reading_options", [])
    meanings = definition.get("meaning_options", [])
    active_meanings = [item for item in meanings if item.get("status") == "active"]
    codegen = None
    if len(active_meanings) == 1:
        candidate_codegen = active_meanings[0].get("codegen")
        if isinstance(candidate_codegen, dict) and candidate_codegen.get("status") == "active":
            codegen = candidate_codegen
    return {
        "character": character,
        "symbol_id": f"HZ_{ord(character):04X}",
        "encoding": {
            "standard": "HZID",
            "version": "1.0.0",
            "value": f"HZ_{ord(character):04X}",
            "normalization": "none",
        },
        "codepoint": f"U+{ord(character):04X}",
        "unicode_name": unicodedata.name(character, None),
        "runtime_unicode_category": unicodedata.category(character),
        "corpus_property": "Unified_Ideograph",
        "corpus_unicode_version": "18.0.0",
        "semantic_status": status,
        "reading_options": readings,
        "meaning_options": meanings,
        "codegen": codegen,
    }


def build_manifest(
    output: Path,
    hanzi_path: Path | None = None,
    registry_path: Path | None = None,
) -> int:
    registry = _read_registry(registry_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output.open("w", encoding="utf-8", newline="\n") as target:
        for character in iter_hanzi(hanzi_path):
            target.write(json.dumps(character_record(character, registry), ensure_ascii=False) + "\n")
            count += 1
    return count


def inspect_character(character: str, registry_path: Path | None = None) -> dict:
    return character_record(character, _read_registry(registry_path))
