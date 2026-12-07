"""多音字读音查询与显式选择。

只有注册表明确提供上下文规则时才允许自动消歧；当前候选数据没有规则时，
必须由调用者通过读音 ID 或拼音明确选择。
"""
from __future__ import annotations

from pathlib import Path

from .character_registry import CharacterRegistryError, _read_registry


class PronunciationError(ValueError):
    """读音缺失、冲突或选择无效。"""


def pronunciation_options(character: str, registry_path: Path | None = None) -> list[dict]:
    if len(character) != 1:
        raise PronunciationError("读音查询必须提供恰好一个汉字")
    registry = _read_registry(registry_path)
    definition = registry.get("single_characters", {}).get(character, {})
    options = definition.get("reading_options", [])
    return [item for item in options if item.get("status") != "deprecated"]


def select_pronunciation(
    character: str,
    choice: str | None = None,
    registry_path: Path | None = None,
) -> dict:
    options = pronunciation_options(character, registry_path)
    if not options:
        raise PronunciationError(f"字符“{character}”尚无已登记读音")
    if choice is None:
        active = [item for item in options if item.get("status") == "active"]
        if len(active) == 1:
            return active[0]
        if len(options) == 1 and options[0].get("status") == "active":
            return options[0]
        raise PronunciationError(
            f"字符“{character}”存在多个或未审核读音，请显式选择："
            + "、".join(f"{item['id']}（{item['pinyin']}）" for item in options)
        )
    matches = [
        item for item in options
        if choice == item.get("id") or choice == item.get("pinyin")
    ]
    if len(matches) != 1:
        available = "、".join(f"{item['id']}（{item['pinyin']}）" for item in options)
        raise PronunciationError(f"“{choice}”不是字符“{character}”的唯一有效选项；可选：{available}")
    return matches[0]
