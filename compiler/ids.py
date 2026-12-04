"""基础 IDS 前缀表达式解析器。

解析结果只描述构形序列的语法树，不代表字形规范、字义或唯一渲染方式。
"""
from __future__ import annotations

BINARY_OPERATORS = frozenset("⿰⿱⿴⿵⿶⿷⿸⿹⿺⿻")
TRINARY_OPERATORS = frozenset("⿲⿳")
VARIATION_SELECTORS = (
    range(0xFE00, 0xFE10),
    range(0xE0100, 0xE01F0),
)


def _is_variation_selector(character: str) -> bool:
    value = ord(character)
    return any(value in values for values in VARIATION_SELECTORS)


def parse_ids(sequence: str) -> dict:
    """解析常见二元/三元 IDS 前缀语法，并保留不支持项的显式状态。"""
    approximate = sequence.startswith("〾")
    source = sequence[1:] if approximate else sequence
    index = 0
    component_count = 0
    operator_count = 0

    def parse_node(depth: int = 0) -> dict:
        nonlocal index, component_count, operator_count
        if depth > 128:
            raise ValueError("nesting_limit")
        if index >= len(source):
            raise ValueError("missing_operand")
        token = source[index]
        index += 1
        scalar = ord(token)
        if 0xD800 <= scalar <= 0xDFFF or scalar > 0x10FFFF:
            raise ValueError("invalid_unicode_scalar")
        if _is_variation_selector(token):
            raise ValueError("orphan_variation_selector")
        if token.isspace():
            raise ValueError("whitespace_in_sequence")
        if token in BINARY_OPERATORS or token in TRINARY_OPERATORS:
            operator_count += 1
            arity = 3 if token in TRINARY_OPERATORS else 2
            children = [parse_node(depth + 1) for _ in range(arity)]
            return {"type": "operator", "value": token, "children": children}
        atom = token
        while index < len(source) and _is_variation_selector(source[index]):
            atom += source[index]
            index += 1
        component_count += 1
        return {"type": "component", "value": atom}

    if len(source) > 512:
        return {
            "status": "unparsed", "reason": "sequence_too_long",
            "approximate": approximate, "tree": None,
            "component_count": 0, "operator_count": 0,
        }
    if not source:
        return {
            "status": "unparsed", "reason": "empty_sequence",
            "approximate": approximate, "tree": None,
            "component_count": 0, "operator_count": 0,
        }
    try:
        tree = parse_node()
        if index != len(source):
            raise ValueError("trailing_content")
    except ValueError as exc:
        return {
            "status": "unparsed", "reason": str(exc),
            "approximate": approximate, "tree": None,
            "component_count": component_count, "operator_count": operator_count,
        }
    return {
        "status": "parsed_basic_grammar",
        "grammar": "UAX38_IDS_BASIC",
        "grammar_version": "Unicode 18.0.0",
        "approximate": approximate,
        "tree": tree,
        "component_count": component_count,
        "operator_count": operator_count,
    }
