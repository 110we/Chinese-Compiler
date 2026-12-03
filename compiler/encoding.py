"""HZID 汉字稳定身份编码与双向编解码。"""
from __future__ import annotations

import re
import json
from functools import lru_cache
from pathlib import Path

from .character_registry import DEFAULT_HANZI, CharacterRegistryError, iter_hanzi

_HZID = re.compile(r"^HZ_([0-9A-F]{4,6})$")
ENCODING_STANDARD = "HZID"
ENCODING_VERSION = "1.0.0"


class EncodingError(ValueError):
    """汉字身份编码无效或不属于当前字库。"""


def encode_character(character: str, hanzi_path: Path | None = None) -> dict[str, str]:
    """将一个已登记汉字编码为可逆 HZID 身份记录。"""
    if not isinstance(character, str) or len(character) != 1:
        raise EncodingError("编码输入必须恰好是一个 Unicode 码点")
    codepoint = ord(character)
    if 0xD800 <= codepoint <= 0xDFFF:
        raise EncodingError("代理码点不是有效的 Unicode 标量值")
    source_key = str(hanzi_path.resolve()) if hanzi_path else ""
    if character not in _corpus_index(source_key):
        raise EncodingError(f"字符“{character}”不在当前汉字库中")
    return {
        "standard": ENCODING_STANDARD,
        "version": ENCODING_VERSION,
        "character": character,
        "codepoint": f"U+{codepoint:04X}",
        "symbol_id": f"HZ_{codepoint:04X}",
    }


@lru_cache(maxsize=8)
def _corpus_index(path_text: str) -> frozenset[str]:
    try:
        source = Path(path_text) if path_text else None
        return frozenset(iter_hanzi(source))
    except CharacterRegistryError as exc:
        raise EncodingError(str(exc)) from exc


def decode_symbol_id(symbol_id: str, hanzi_path: Path | None = None) -> str:
    """把 HZID 解码为字符；拒绝格式错误及当前字库之外的码点。"""
    if not isinstance(symbol_id, str):
        raise EncodingError("HZID 必须是字符串")
    match = _HZID.fullmatch(symbol_id)
    if not match:
        raise EncodingError(f"无效 HZID：{symbol_id!r}")
    codepoint = int(match.group(1), 16)
    if codepoint > 0x10FFFF or 0xD800 <= codepoint <= 0xDFFF:
        raise EncodingError(f"HZID 指向无效 Unicode 标量值：{symbol_id}")
    character = chr(codepoint)
    source_key = str(hanzi_path.resolve()) if hanzi_path else ""
    if character not in _corpus_index(source_key):
        raise EncodingError(f"{symbol_id} 对应字符不在当前汉字库中")
    return character


def validate_encoding_library(hanzi_path: Path | None = None,
                              expected_count: int | None = 101997) -> dict:
    """流式校验字库排序、唯一性、数量和 HZID 可逆性。"""
    source = hanzi_path or DEFAULT_HANZI
    count = 0
    first = None
    last = None
    previous = -1
    seen_ids: set[str] = set()
    for character in iter_hanzi(source):
        codepoint = ord(character)
        symbol_id = f"HZ_{codepoint:04X}"
        if codepoint <= previous:
            raise EncodingError(f"字库顺序错误：{symbol_id}")
        if symbol_id in seen_ids:
            raise EncodingError(f"HZID 重复：{symbol_id}")
        if chr(codepoint) != character:
            raise EncodingError(f"HZID 无法往返还原：{symbol_id}")
        previous = codepoint
        seen_ids.add(symbol_id)
        first = first or symbol_id
        last = symbol_id
        count += 1
    if expected_count is not None and count != expected_count:
        raise EncodingError(f"字库数量不匹配：预期 {expected_count}，实际 {count}")
    return {
        "standard": ENCODING_STANDARD,
        "version": ENCODING_VERSION,
        "count": count,
        "unique_symbol_ids": len(seen_ids),
        "first_symbol_id": first,
        "last_symbol_id": last,
        "round_trip": True,
        "status": "valid",
    }


def build_encoding_manifest(output: Path, hanzi_path: Path | None = None) -> int:
    """流式导出字库中全部字符的 HZID 映射，一字一行。"""
    source = hanzi_path or DEFAULT_HANZI
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output.open("w", encoding="utf-8", newline="\n") as target:
        for character in iter_hanzi(source):
            codepoint = ord(character)
            record = {
                "standard": ENCODING_STANDARD,
                "version": ENCODING_VERSION,
                "character": character,
                "codepoint": f"U+{codepoint:04X}",
                "symbol_id": f"HZ_{codepoint:04X}",
            }
            target.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    return count
