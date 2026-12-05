"""面向编程初学者的汉字、关键字与指令查询库。"""
from __future__ import annotations

import json
import unicodedata

from .chinese_compiler import load_registry


def _normalize_pinyin(value: str) -> str:
    """同时接受带声调和不带声调的拼音输入。"""
    decomposed = unicodedata.normalize("NFD", value.strip().lower())
    return "".join(
        char for char in decomposed
        if unicodedata.category(char) != "Mn" and not char.isspace()
    )


def _is_han(character: str) -> bool:
    codepoint = ord(character)
    return (
        0x3400 <= codepoint <= 0x4DBF
        or 0x4E00 <= codepoint <= 0x9FFF
        or 0xF900 <= codepoint <= 0xFAFF
        or 0x20000 <= codepoint <= 0x2FA1F
    )


def _entry(word: str, definition: dict, kind: str) -> dict:
    token = definition.get("token")
    meaning = definition.get("meaning", definition.get("description", ""))
    examples = {
        "变量": '变量 名字 = "小明"',
        "显示": '显示("你好")',
        "打印": '打印("你好")',
        "若": '若 (分数 >= 60) { 显示("及格") }',
        "如果": '如果 (分数 >= 60) { 打印("及格") }',
        "否则": '否则 { 显示("再试一次") }',
        "循环": '循环 (计数 < 3) { 显示(计数) }',
        "当": '当 (计数 < 3) { 打印(计数) }',
        "函数": '函数 打招呼(名字) { 显示(名字) }',
        "返回": "返回 结果",
        "真": "变量 开关 = 真",
        "假": "变量 开关 = 假",
        "非": '若 (非 完成) { 显示("继续") }',
        "且": '若 (有钥匙 且 有门) { 显示("可以进入") }',
        "或": '若 (周末 或 假期) { 显示("休息") }',
        "空": "变量 暂无 = 空",
        "跳出": "跳出",
        "继续": "继续",
        "+": "变量 总数 = 2 + 3",
        "-": "变量 差 = 5 - 2",
        "*": "变量 积 = 2 * 3",
        "/": "变量 商 = 6 / 2",
        "%": "变量 余数 = 7 % 3",
        "=": "变量 分数 = 100",
        "==": '若 (分数 == 100) { 显示("满分") }',
        "<": '若 (年龄 < 18) { 显示("未成年") }',
        ">": '若 (年龄 > 18) { 显示("成年") }',
    }
    friendly = {
        "VAR": "创建一个名字，用来保存数据。",
        "SHOW": "把文字或计算结果显示给人看。",
        "IF": "先检查条件；条件成立才执行里面的内容。",
        "ELSE": "当前面的条件不成立时，执行这里的内容。",
        "WHILE": "只要条件成立，就重复执行里面的内容。",
        "FUNCTION": "把一段操作打包起来，之后可以按名字调用。",
        "RETURN": "结束当前函数，并把结果交回去。",
        "TRUE": "表示“是”或“成立”。",
        "FALSE": "表示“不是”或“不成立”。",
        "NOT": "把真假反过来。",
        "AND": "两个条件都成立，结果才成立。",
        "OR": "两个条件中至少一个成立，结果就成立。",
        "NULL": "表示这里暂时没有数据。",
        "BREAK": "马上结束当前这一层循环。",
        "CONTINUE": "跳过这一次循环，开始下一次。",
    }
    return {
        "word": word,
        "kind": kind,
        "token": token or "运算符",
        "meaning": meaning or friendly.get(token, "该符号用于表达式计算。"),
        "child_explanation": friendly.get(token, meaning or "这是编程语言中的一个符号。"),
        "example": examples.get(word, ""),
        "difficulty": "入门" if token in {"SHOW", "VAR", "TRUE", "FALSE"} else "基础",
        "status": definition.get("status", "active"),
        "source": definition.get("source", "内置语义注册表"),
        "readings": [],
    }


def _single_character_entry(character: str, definition: dict | None = None) -> dict:
    definition = definition or {}
    readings_data = definition.get("reading_options", [])
    meanings_data = definition.get("meaning_options", [])
    readings = [item.get("pinyin", "") for item in readings_data]
    meanings = [item.get("meaning", "") for item in meanings_data]
    registered = bool(definition)
    return {
        "word": character,
        "kind": "单字",
        "token": "尚未定义为指令",
        "meaning": "；".join(meanings) if meanings else (
            "这个字尚未登记编程含义。它可以作为普通文字或标识符，不能因此被当作指令。"
        ),
        "child_explanation": "汉字本身不自动等于编程指令；只有语言规范明确登记并启用后，才能作为指令使用。",
        "readings": readings,
        "example": "",
        "difficulty": "字库资料" if registered else "未登记",
        "status": definition.get("status", "未登记"),
        "source": "单字语义库" if registered else "Unicode 字符资料",
        "codepoint": f"U+{ord(character):04X}",
        "unicode_name": unicodedata.name(character, "Unicode 名称暂未收录"),
    }


def search_instruction(query: str) -> list[dict]:
    query = query.strip()
    if not query:
        return []

    normalized_query = _normalize_pinyin(query)
    registry = load_registry()
    results: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(item: dict) -> None:
        key = (item["word"], item["kind"])
        if key not in seen:
            seen.add(key)
            results.append(item)

    for word, definition in registry.get("keywords", {}).items():
        item = _entry(word, definition, "关键字/指令")
        searchable = " ".join((
            word, str(item["token"]), str(item["meaning"]),
            str(item["child_explanation"]), str(item["example"]),
        ))
        if query in searchable or word in query or query == item["token"]:
            add(item)

    for word, definition in registry.get("operators", {}).items():
        item = _entry(word, definition, "运算符")
        searchable = " ".join((word, str(item["meaning"]), str(item["child_explanation"])))
        if query == word or query in searchable:
            add(item)

    single_characters = registry.get("single_characters", {})
    for character, definition in single_characters.items():
        item = _single_character_entry(character, definition)
        pinyin_matches = any(
            normalized_query in _normalize_pinyin(reading)
            or _normalize_pinyin(reading) in normalized_query
            for reading in item["readings"] if reading
        )
        if query == character or character in query or pinyin_matches:
            add(item)

    # 单字检索不局限于已登记的语义字典：未知汉字也会显示字符信息，
    # 但明确标记为“未登记”，绝不虚构指令含义。
    if len(query) == 1 and _is_han(query) and not any(
        item["word"] == query for item in results
    ):
        add(_single_character_entry(query))

    return results


def list_instructions() -> list[dict]:
    registry = load_registry()
    words = list(registry.get("keywords", {}).items())
    operators = list(registry.get("operators", {}).items())
    return [_entry(word, definition, "关键字/指令") for word, definition in words] + [
        _entry(word, definition, "运算符") for word, definition in operators
    ]


def search_instruction_json(query: str) -> str:
    return json.dumps(search_instruction(query), ensure_ascii=False)
