"""ZHSS registry loader, validator and query API."""
from __future__ import annotations
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "data" / "semantics" / "zhss-core.json"
INSTALLED_REGISTRY = Path(sys.prefix) / "share" / "chinese-native-compiler" / "semantics" / "zhss-core.json"
ALLOWED_ZHBC_OPCODES = {"PUSH_CONST", "LOAD_NAME", "STORE_NAME", "ADD", "SUB", "MUL", "DIV", "EQ", "NE", "LT", "LE", "GT", "GE", "JUMP", "JUMP_IF_FALSE", "CALL", "RETURN", "PRINT", "HALT"}

class ZHSSRegistryError(ValueError):
    """ZHSS registry is invalid or ambiguous."""

def load_zhss_registry(path: Path | None = None) -> dict:
    source = path or DEFAULT_REGISTRY
    if path is None and not source.is_file():
        source = INSTALLED_REGISTRY
    try:
        value = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ZHSSRegistryError(f"无法读取 ZHSS 注册表 {source}：{exc}") from exc
    validate_zhss_registry(value)
    return value

def validate_zhss_registry(registry: dict) -> None:
    if not isinstance(registry, dict) or registry.get("standard") != "ZHSS":
        raise ZHSSRegistryError("注册表 standard 必须为 ZHSS")
    if registry.get("version") != "0.1.0":
        raise ZHSSRegistryError("当前校验器仅支持 ZHSS 0.1.0")
    entries = registry.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ZHSSRegistryError("entries 必须是非空数组")
    seen_ids: set[str] = set()
    for index, item in enumerate(entries):
        if not isinstance(item, dict):
            raise ZHSSRegistryError(f"entries[{index}] 必须是对象")
        required = ("character", "symbol_id", "semantic_id", "category", "label_zh",
                    "definition", "status", "origin", "codegen", "selection_policy")
        if any(key not in item for key in required):
            raise ZHSSRegistryError(f"entries[{index}] 缺少必需字段")
        character = item["character"]
        if not isinstance(character, str) or len(character) != 1:
            raise ZHSSRegistryError(f"entries[{index}] character 必须恰好是一个 Unicode 码点")
        expected = f"HZ_{ord(character):04X}"
        if item["symbol_id"] != expected:
            raise ZHSSRegistryError(f"{character} 的 symbol_id 应为 {expected}")
        semantic_id = item["semantic_id"]
        if not isinstance(semantic_id, str) or not semantic_id.startswith("ZHSS."):
            raise ZHSSRegistryError(f"{character} 的 semantic_id 必须以 ZHSS. 开头")
        if semantic_id in seen_ids:
            raise ZHSSRegistryError(f"semantic_id 重复：{semantic_id}")
        seen_ids.add(semantic_id)
        if item["status"] not in {"draft", "candidate", "reviewed", "active", "deprecated"}:
            raise ZHSSRegistryError(f"{semantic_id} 的 status 无效")
        if item["origin"] != "ZHSS_PROJECT_DEFINED":
            raise ZHSSRegistryError(f"{semantic_id} 必须标记为项目自定义语义")
        codegen = item["codegen"]
        if item["status"] != "active" and codegen is not None:
            raise ZHSSRegistryError(f"非 active 语义不得绑定可执行 codegen：{semantic_id}")
        if codegen is not None:
            if not isinstance(codegen, dict) or codegen.get("target") != "ZHBC" or codegen.get("status") != "active":
                raise ZHSSRegistryError(f"{semantic_id} 的 codegen 状态无效")
            if codegen.get("opcode") not in ALLOWED_ZHBC_OPCODES:
                raise ZHSSRegistryError(f"{semantic_id} 使用了未支持的 ZHBC opcode")

def query_zhss(character: str, path: Path | None = None, choice: str | None = None) -> dict:
    if len(character) != 1:
        raise ZHSSRegistryError("语义查询必须提供一个汉字")
    registry = load_zhss_registry(path)
    matches = [item for item in registry["entries"] if item["character"] == character]
    if not matches:
        return {"standard": "ZHSS", "character": character, "status": "unassigned", "options": []}
    if choice is not None:
        matches = [item for item in matches if item["semantic_id"] == choice or item["label_zh"] == choice]
        if not matches:
            raise ZHSSRegistryError(f"字符“{character}”没有匹配的语义选项：{choice}")
    elif len(matches) > 1:
        return {"standard": "ZHSS", "character": character, "status": "ambiguous",
                "requires_explicit_choice": True, "options": matches}
    return {"standard": "ZHSS", "character": character, "status": matches[0]["status"], "options": matches}

def list_zhss(status: str | None = None, path: Path | None = None) -> list[dict]:
    entries = load_zhss_registry(path)["entries"]
    return [item for item in entries if status is None or item["status"] == status]
