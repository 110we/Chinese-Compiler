"""逐字字符注册表：为字库中的每个汉字生成稳定身份与语义绑定记录。

注意：字符身份编码不等于可执行操作码。只有经过显式审核的语义定义才可绑定 codegen。
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HANZI = ROOT / "data" / "hanzi" / "hanzi.txt"
DEFAULT_REGISTRY = ROOT / "data" / "semantics" / "registry.json"


class CharacterRegistryError(ValueError):
    """字符库或语义定义不符合规范。"""


def _read_registry(path: Path = DEFAULT_REGISTRY) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CharacterRegistryError(f"无法读取语义注册表：{exc}") from exc
    if not isinstance(value, dict):
        raise CharacterRegistryError("语义注册表根节点必须是对象")
    return value


def iter_hanzi(path: Path = DEFAULT_HANZI) -> Iterator[str]:
    previous = -1
    seen: set[str] = set()
    try:
        source = path.open("r", encoding="utf-8")
    except OSError as exc:
        raise CharacterRegistryError(f"无法读取汉字库 {path}：{exc}") from exc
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
        codegen = active_meanings[0].get("codegen")
    return {
        "character": character,
        "symbol_id": f"HZ_{ord(character):04X}",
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
    hanzi_path: Path = DEFAULT_HANZI,
    registry_path: Path = DEFAULT_REGISTRY,
) -> int:
    registry = _read_registry(registry_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output.open("w", encoding="utf-8", newline="\n") as target:
        for character in iter_hanzi(hanzi_path):
            target.write(json.dumps(character_record(character, registry), ensure_ascii=False) + "\n")
            count += 1
    return count


def inspect_character(character: str, registry_path: Path = DEFAULT_REGISTRY) -> dict:
    return character_record(character, _read_registry(registry_path))
