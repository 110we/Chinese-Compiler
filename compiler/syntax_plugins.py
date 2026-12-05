"""可安装的中文语法别名包管理器。插件只能映射到内建语法 token，不执行插件代码。"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .paths import resolve_data_file

PLUGIN_ID = re.compile(r"^[a-z][a-z0-9_-]{1,47}$")
SUPPORTED_TOKENS = {
    "VAR", "SHOW", "IF", "ELSE", "WHILE", "FUNCTION", "RETURN",
    "TRUE", "FALSE", "NULL", "NOT", "AND", "OR", "BREAK", "CONTINUE",
    "EQUAL", "EQEQ", "NE", "LT", "LE", "GT", "GE", "PLUS", "MINUS",
    "STAR", "SLASH", "PERCENT",
}


def user_plugin_dir() -> Path:
    import os
    override = os.environ.get("ZHONG_SYNTAX_PLUGIN_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "zhong" / "syntax"


def builtin_plugin_dir() -> Path:
    return resolve_data_file("syntax-plugins/natural-chinese.json").parent


def _read_plugin(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取语法包 {path.name}：{exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"语法包 {path.name} 必须是 JSON 对象")
    plugin_id = data.get("id")
    if not isinstance(plugin_id, str) or not PLUGIN_ID.fullmatch(plugin_id):
        raise ValueError(f"语法包 ID 无效：{plugin_id!r}")
    aliases = data.get("aliases")
    if not isinstance(aliases, dict) or not aliases:
        raise ValueError(f"语法包 {plugin_id} 缺少 aliases 映射")
    for word, token in aliases.items():
        if not isinstance(word, str) or not word or len(word) > 24 or not word.isidentifier():
            raise ValueError(f"语法包 {plugin_id} 含无效关键字：{word!r}")
        if not isinstance(token, str) or token not in SUPPORTED_TOKENS:
            raise ValueError(f"语法包 {plugin_id} 含不支持的语法目标：{token!r}")
    return data


def discover_plugins() -> list[dict]:
    found: dict[str, dict] = {}
    for directory, installed in ((builtin_plugin_dir(), True), (user_plugin_dir(), False)):
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            data = _read_plugin(path)
            data["_installed"] = installed
            found[data["id"]] = data
    return list(found.values())


def active_aliases() -> dict[str, str]:
    aliases: dict[str, str] = {}
    owners: dict[str, str] = {}
    for plugin in discover_plugins():
        for word, token in plugin["aliases"].items():
            if word in aliases and aliases[word] != token:
                raise ValueError(
                    f"语法关键字冲突：{word!r} 同时映射到 "
                    f"{aliases[word]}（{owners[word]}）和 {token}（{plugin['id']}）"
                )
            aliases[word] = token
            owners[word] = plugin["id"]
    return aliases


def install_plugin(source: Path) -> Path:
    data = _read_plugin(source)
    destination_dir = user_plugin_dir()
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / f"{data['id']}.json"
    if destination.exists():
        raise FileExistsError(f"语法包已安装：{data['id']}；请先卸载或手动备份")
    # Plugin IDs are unique across bundled and user-installed packages.
    if any(plugin["id"] == data["id"] for plugin in discover_plugins()):
        raise FileExistsError(f"语法包 ID 已存在：{data['id']}")
    # Validate the complete merged namespace before writing.
    existing = active_aliases()
    for word, token in data["aliases"].items():
        if word in existing and existing[word] != token:
            raise ValueError(f"关键字冲突：{word!r} 已映射到 {existing[word]}")
    destination.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def uninstall_plugin(plugin_id: str) -> bool:
    if not PLUGIN_ID.fullmatch(plugin_id):
        raise ValueError(f"语法包 ID 无效：{plugin_id!r}")
    path = user_plugin_dir() / f"{plugin_id}.json"
    if not path.is_file():
        return False
    path.unlink()
    return True


def plugin_report() -> list[dict]:
    return [
        {
            "id": plugin["id"],
            "name": plugin.get("name", plugin["id"]),
            "version": plugin.get("version", "0"),
            "description": plugin.get("description", ""),
            "installed": plugin["_installed"],
            "aliases": plugin["aliases"],
        }
        for plugin in discover_plugins()
    ]
