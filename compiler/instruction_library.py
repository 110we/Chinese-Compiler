"""面向初学者的汉字与编程指令查询库。"""
from __future__ import annotations

import json

from .chinese_compiler import load_registry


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
        "非": "若 (非 完成) { 显示(\"继续\") }",
        "且": "若 (有钥匙 且 有门) { 显示(\"可以进入\") }",
        "或": "若 (周末 或 假期) { 显示(\"休息\") }",
        "空": "变量 暂无 = 空",
        "跳出": "跳出",
        "继续": "继续",
        "+": "变量 总数 = 2 + 3",
        "-": "变量 差 = 5 - 2",
        "*": "变量 积 = 2 * 3",
        "/": "变量 商 = 6 / 2",
        "%": "变量 余数 = 7 % 3",
        "=": "变量 分数 = 100",
        "==": "若 (分数 == 100) { 显示(\"满分\") }",
        "<": "若 (年龄 < 18) { 显示(\"未成年\") }",
        ">": "若 (年龄 > 18) { 显示(\"成年\") }",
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
    }


def search_instruction(query: str) -> list[dict]:
    query = query.strip()
    if not query:
        return []
    registry = load_registry()
    results = []
    for word, definition in registry.get("keywords", {}).items():
        if query in word or word in query or query == definition.get("token"):
            results.append(_entry(word, definition, "关键字/指令"))
    for word, definition in registry.get("operators", {}).items():
        if query == word or query in definition.get("meaning", ""):
            results.append(_entry(word, definition, "运算符"))
    for character, definition in registry.get("single_characters", {}).items():
        if query == character or character in query:
            readings = [item.get("pinyin", "") for item in definition.get("reading_options", [])]
            meanings = [item.get("meaning", "") for item in definition.get("meaning_options", [])]
            results.append({
                "word": character,
                "kind": "单字",
                "token": "尚未定义为指令",
                "meaning": "；".join(meanings) if meanings else "这个字目前只登记了字符/读音资料，还没有正式编程指令含义。",
                "child_explanation": "不是每个汉字都必须是一条指令。只有经过语言定义并审核的字或词，才能作为编程指令使用。",
                "readings": readings,
                "example": "",
                "difficulty": "字库资料",
                "status": definition.get("status", "candidate"),
                "source": "单字语义库",
            })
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
