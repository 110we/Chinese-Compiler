"""ZHSS registry loader, validator and query API."""
from __future__ import annotations

import json
from pathlib import Path

from .paths import resolve_data_file

DEFAULT_REGISTRY = resolve_data_file("semantics/zhss-core.json")
ALLOWED_ZHBC_OPCODES = {
    "PUSH_CONST", "MAKE_LIST", "GET_INDEX", "SET_INDEX",
    "LOAD_NAME", "STORE_NAME", "NEG",
    "ADD", "SUB", "MUL", "DIV", "MOD",
    "EQ", "NE", "LT", "LE", "GT", "GE",
    "JUMP", "JUMP_IF_FALSE", "CALL", "RETURN", "PRINT", "HALT",
}
ALLOWED_STATUSES = {"draft", "candidate", "reviewed", "active", "deprecated"}
ALLOWED_SELECTION_POLICIES = {
    "single_candidate", "explicit", "context_then_explicit",
}
ENTRY_FIELDS = {
    "character", "symbol_id", "semantic_id", "category", "label_zh",
    "definition", "status", "origin", "codegen", "selection_policy",
}


class ZHSSRegistryError(ValueError):
    """ZHSS registry is invalid or ambiguous."""


def load_zhss_registry(path: Path | None = None) -> dict:
    source = path or resolve_data_file("semantics/zhss-core.json")
    try:
        value = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ZHSSRegistryError(f"无法读取 ZHSS 注册表 {source}：{exc}") from exc
    validate_zhss_registry(value)
    return value


def validate_zhss_registry(registry: dict) -> None:
    if not isinstance(registry, dict) or registry.get("standard") != "ZHSS":
        raise ZHSSRegistryError("注册表 standard 必须为 ZHSS")
    if registry.get("version") != "0.1.0":
        raise ZHSSRegistryError("当前校验器仅支持 ZHSS 0.1.0")
    if not isinstance(registry.get("language"), str) or not registry["language"].strip():
        raise ZHSSRegistryError("注册表 language 必须是非空文本")
    if not isinstance(registry.get("policy"), dict):
        raise ZHSSRegistryError("注册表 policy 必须是对象")

    entries = registry.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ZHSSRegistryError("entries 必须是非空数组")

    seen_ids: set[str] = set()
    for index, item in enumerate(entries):
        prefix = f"entries[{index}]"
        if not isinstance(item, dict):
            raise ZHSSRegistryError(f"{prefix} 必须是对象")
        missing = ENTRY_FIELDS - item.keys()
        unknown = item.keys() - ENTRY_FIELDS
        if missing:
            raise ZHSSRegistryError(f"{prefix} 缺少必需字段：{', '.join(sorted(missing))}")
        if unknown:
            raise ZHSSRegistryError(f"{prefix} 包含未定义字段：{', '.join(sorted(unknown))}")

        character = item["character"]
        if (
            not isinstance(character, str)
            or len(character) != 1
            or 0xD800 <= ord(character) <= 0xDFFF
        ):
            raise ZHSSRegistryError(f"{prefix} character 必须是一个有效 Unicode 字符")

        expected = f"HZ_{ord(character):04X}"
        if item["symbol_id"] != expected:
            raise ZHSSRegistryError(f"{character} 的 symbol_id 应为 {expected}")

        semantic_id = item["semantic_id"]
        if not isinstance(semantic_id, str) or not semantic_id.startswith("ZHSS.") or len(semantic_id) <= 5:
            raise ZHSSRegistryError(f"{character} 的 semantic_id 必须是非空 ZHSS 命名空间 ID")
        if semantic_id in seen_ids:
            raise ZHSSRegistryError(f"semantic_id 重复：{semantic_id}")
        seen_ids.add(semantic_id)

        for field in ("category", "label_zh", "definition"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ZHSSRegistryError(f"{semantic_id} 的 {field} 必须是非空文本")

        status = item["status"]
        if not isinstance(status, str) or status not in ALLOWED_STATUSES:
            raise ZHSSRegistryError(f"{semantic_id} 的 status 无效")
        if item["origin"] != "ZHSS_PROJECT_DEFINED":
            raise ZHSSRegistryError(f"{semantic_id} 必须标记为项目自定义语义")

        selection_policy = item["selection_policy"]
        if not isinstance(selection_policy, str) or selection_policy not in ALLOWED_SELECTION_POLICIES:
            raise ZHSSRegistryError(f"{semantic_id} 的 selection_policy 无效")

        codegen = item["codegen"]
        if status == "active" and codegen is None:
            raise ZHSSRegistryError(f"active 语义必须绑定已实现的 ZHBC codegen：{semantic_id}")
        if status != "active" and codegen is not None:
            raise ZHSSRegistryError(f"非 active 语义不得绑定可执行 codegen：{semantic_id}")
        if codegen is None:
            continue
        if not isinstance(codegen, dict):
            raise ZHSSRegistryError(f"{semantic_id} 的 codegen 必须是对象或 null")
        if codegen.get("target") != "ZHBC" or codegen.get("status") != "active":
            raise ZHSSRegistryError(f"{semantic_id} 的 codegen 状态无效")
        opcode = codegen.get("opcode")
        if not isinstance(opcode, str) or opcode not in ALLOWED_ZHBC_OPCODES:
            raise ZHSSRegistryError(f"{semantic_id} 使用了未支持的 ZHBC opcode")


def query_zhss(character: str, path: Path | None = None, choice: str | None = None) -> dict:
    if (
        not isinstance(character, str)
        or len(character) != 1
        or 0xD800 <= ord(character) <= 0xDFFF
    ):
        raise ZHSSRegistryError("语义查询必须提供一个有效汉字")
    registry = load_zhss_registry(path)
    matches = [item for item in registry["entries"] if item["character"] == character]
    if not matches:
        return {"standard": "ZHSS", "character": character, "status": "unassigned", "options": []}
    if choice is not None:
        matches = [
            item for item in matches
            if item["semantic_id"] == choice or item["label_zh"] == choice
        ]
        if not matches:
            raise ZHSSRegistryError(f"字符“{character}”没有匹配的语义选项：{choice}")
    elif len(matches) > 1:
        return {
            "standard": "ZHSS",
            "character": character,
            "status": "ambiguous",
            "requires_explicit_choice": True,
            "options": matches,
        }
    return {
        "standard": "ZHSS",
        "character": character,
        "status": matches[0]["status"],
        "options": matches,
    }


def list_zhss(status: str | None = None, path: Path | None = None) -> list[dict]:
    entries = load_zhss_registry(path)["entries"]
    return [item for item in entries if status is None or item["status"] == status]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="查询中文原生语义标准（ZHSS）")
    parser.add_argument("character", nargs="?")
    parser.add_argument("--status")
    parser.add_argument("--choice")
    args = parser.parse_args()
    if args.status:
        print(json.dumps(list_zhss(args.status), ensure_ascii=False, indent=2))
    elif args.character:
        print(json.dumps(query_zhss(args.character, choice=args.choice), ensure_ascii=False, indent=2))
    else:
        parser.error("请提供汉字，或使用 --status 列出语义")
