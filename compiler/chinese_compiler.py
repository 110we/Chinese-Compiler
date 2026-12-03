#!/usr/bin/env python3
"""中文原生编程语言的首版字符分析器与编译器。

当前后端生成 Python 源码；不执行生成结果，除非用户自行运行输出文件。
"""
from __future__ import annotations

import argparse
import json
import keyword
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


class CompileError(Exception):
    pass


DEFAULT_REGISTRY = Path(__file__).resolve().parents[1] / "data" / "semantics" / "registry.json"


def load_registry(path: Path | None = None) -> dict:
    registry_path = path or DEFAULT_REGISTRY
    if path is None and not registry_path.is_file():
        installed_registry = Path(sys.prefix) / "share" / "chinese-native-compiler" / "semantics" / "registry.json"
        if installed_registry.is_file():
            registry_path = installed_registry
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CompileError(f"无法读取语义注册表 {registry_path}：{exc}") from exc
    return validate_registry(registry)


def load_registry_from_data(registry: dict) -> dict:
    return validate_registry(registry)


def validate_registry(registry: dict) -> dict:
    if not isinstance(registry, dict) or not isinstance(registry.get("keywords"), dict):
        raise CompileError("语义注册表格式错误：缺少 keywords 对象")
    single_characters = registry.get("single_characters", {})
    if not isinstance(single_characters, dict):
        raise CompileError("语义注册表格式错误：single_characters 必须是对象")
    for character, definition in single_characters.items():
        if len(character) != 1 or not isinstance(definition, dict):
            raise CompileError(f"单字语义定义无效：{character!r}")
        if definition.get("status", "未定义") not in {"未定义", "candidate", "active", "deprecated"}:
            raise CompileError(f"单字 {character!r} 的语义状态无效")
        readings = definition.get("reading_options", [])
        meanings = definition.get("meaning_options", [])
        if not isinstance(readings, list) or not isinstance(meanings, list):
            raise CompileError(f"单字 {character!r} 的读音/含义选项必须是数组")
        reading_ids = set()
        for option in readings:
            if not isinstance(option, dict) or not option.get("id") or not option.get("pinyin"):
                raise CompileError(f"单字 {character!r} 存在无效读音选项")
            if option["id"] in reading_ids:
                raise CompileError(f"单字 {character!r} 的读音选项 ID 重复：{option['id']}")
            reading_ids.add(option["id"])
        meaning_ids = set()
        for option in meanings:
            if not isinstance(option, dict) or not option.get("id") or not option.get("meaning"):
                raise CompileError(f"单字 {character!r} 存在无效含义选项")
            if option.get("status") not in {"candidate", "active", "deprecated"}:
                raise CompileError(f"单字 {character!r} 的含义状态无效")
            token = option.get("token")
            if token is not None and (not isinstance(token, str) or not token):
                raise CompileError(f"单字 {character!r} 的 token 定义无效")
            codegen = option.get("codegen")
            if codegen is not None:
                if not isinstance(codegen, dict) or codegen.get("target") != "ZHBC":
                    raise CompileError(f"单字 {character!r} 的代码生成目标必须为 ZHBC")
                if not isinstance(codegen.get("opcode"), str) or not codegen["opcode"]:
                    raise CompileError(f"单字 {character!r} 的代码生成定义缺少 opcode")
                if codegen.get("status") not in {"candidate", "active"}:
                    raise CompileError(f"单字 {character!r} 的代码生成状态无效")
            if option["id"] in meaning_ids:
                raise CompileError(f"单字 {character!r} 的含义选项 ID 重复：{option['id']}")
            meaning_ids.add(option["id"])
        if definition.get("selection_policy", "context_then_explicit") not in {
            "explicit", "context_then_explicit"
        }:
            raise CompileError(f"单字 {character!r} 的选择策略无效")
    for word, definition in registry["keywords"].items():
        if not word or not isinstance(definition, dict):
            raise CompileError(f"语义注册表关键字定义无效：{word!r}")
        if definition.get("status") != "active":
            continue
        if not isinstance(definition.get("token"), str):
            raise CompileError(f"关键字 {word!r} 缺少 token 类型")
    return registry


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


def is_han_or_identifier_start(ch: str) -> bool:
    if ch == "_":
        return True
    category = unicodedata.category(ch)
    return category.startswith("L")


def is_identifier_continue(ch: str) -> bool:
    return is_han_or_identifier_start(ch) or unicodedata.category(ch).startswith("N")


def tokenize(source: str, registry: dict | None = None) -> list[Token]:
    registry = registry or load_registry()
    keyword_tokens = {
        word: definition["token"]
        for word, definition in registry["keywords"].items()
        if definition.get("status") == "active"
    }
    # 只有已激活且显式声明 token 的单字语义才进入词法关键字表。
    for character, definition in registry.get("single_characters", {}).items():
        if definition.get("status") != "active":
            continue
        active_meanings = [item for item in definition.get("meaning_options", []) if item.get("status") == "active"]
        if len(active_meanings) == 1 and isinstance(active_meanings[0].get("token"), str):
            keyword_tokens[character] = active_meanings[0]["token"]
    # 组合词与单字采用最长匹配；未登记字符仍按普通标识符处理。
    keyword_trie: dict = {}
    for word, token_kind in keyword_tokens.items():
        node = keyword_trie
        for char in word:
            node = node.setdefault(char, {})
        node[""] = token_kind
    tokens: list[Token] = []
    i, line, col = 0, 1, 1
    punctuation = {"(": "LPAREN", ")": "RPAREN", "=": "EQUAL", "+": "PLUS", "-": "MINUS", "*": "STAR", "/": "SLASH"}
    while i < len(source):
        ch = source[i]
        if ch in " \t\r":
            i += 1
            col += 1
            continue
        if ch == "\n":
            tokens.append(Token("NEWLINE", "\n", line, col))
            i += 1
            line += 1
            col = 1
            continue
        if ch == "#":
            while i < len(source) and source[i] != "\n":
                i += 1
                col += 1
            continue
        if ch in ("'", '"'):
            quote, start_line, start_col = ch, line, col
            i += 1
            col += 1
            chars: list[str] = []
            while i < len(source) and source[i] != quote:
                if source[i] == "\n":
                    raise CompileError(f"{line}:{col}: 字符串不能直接跨行")
                if source[i] == "\\":
                    i += 1
                    col += 1
                    if i >= len(source):
                        raise CompileError(f"{line}:{col}: 字符串转义不完整")
                    escapes = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", "'": "'", '"': '"'}
                    chars.append(escapes.get(source[i], source[i]))
                else:
                    chars.append(source[i])
                i += 1
                col += 1
            if i >= len(source):
                raise CompileError(f"{start_line}:{start_col}: 字符串缺少结束引号")
            i += 1
            col += 1
            tokens.append(Token("STRING", "".join(chars), start_line, start_col))
            continue
        if ch.isdigit():
            start, start_col = i, col
            while i < len(source) and (source[i].isdigit() or source[i] == "."):
                i += 1
                col += 1
            tokens.append(Token("NUMBER", source[start:i], line, start_col))
            continue
        if is_han_or_identifier_start(ch):
            start, start_col = i, col
            node = keyword_trie
            cursor = i
            best: tuple[int, str] | None = None
            while cursor < len(source) and source[cursor] in node:
                node = node[source[cursor]]
                cursor += 1
                if "" in node:
                    best = (cursor, node[""])
            if best is not None:
                end, kind = best
                value = source[i:end]
                tokens.append(Token(kind, value, line, col))
                col += end - i
                i = end
                continue
            while i < len(source) and is_identifier_continue(source[i]):
                i += 1
                col += 1
            value = source[start:i]
            tokens.append(Token("IDENT", value, line, start_col))
            continue
        if ch in punctuation:
            tokens.append(Token(punctuation[ch], ch, line, col))
            i += 1
            col += 1
            continue
        raise CompileError(f"{line}:{col}: 不支持的字符 {ch!r}")
    tokens.append(Token("EOF", "", line, col))
    return tokens


@dataclass
class Node:
    kind: str
    value: object = None
    children: list["Node"] | None = None
    node_id: str | None = None
    node_type_id: str | None = None
    inferred_type: str | None = None


AST_NODE_TYPE_IDS = {
    "assign": "ZHAST.STMT.ASSIGN",
    "show": "ZHAST.STMT.SHOW",
    "string": "ZHAST.EXPR.STRING",
    "number": "ZHAST.EXPR.NUMBER",
    "name": "ZHAST.EXPR.NAME",
    "add": "ZHAST.EXPR.ADD",
    "subtract": "ZHAST.EXPR.SUBTRACT",
    "multiply": "ZHAST.EXPR.MULTIPLY",
    "divide": "ZHAST.EXPR.DIVIDE",
}


def assign_node_ids(nodes: list[Node]) -> list[Node]:
    """Assign deterministic path IDs and stable node-kind IDs to a parsed AST."""
    def visit(node: Node, path: str) -> None:
        try:
            node.node_type_id = AST_NODE_TYPE_IDS[node.kind]
        except KeyError as exc:
            raise CompileError(f"AST 节点类型未登记：{node.kind}") from exc
        node.node_id = path
        for index, child in enumerate(node.children or [], 1):
            visit(child, f"{path}_{index:04d}")

    for index, node in enumerate(nodes, 1):
        visit(node, f"ZHAST_{index:04d}")
    return nodes


def check_types(nodes: list[Node]) -> dict[str, str]:
    """Perform declaration-order type inference for the current scalar language."""
    symbols: dict[str, str] = {}

    def infer(node: Node) -> str:
        if node.kind == "string":
            result = "string"
        elif node.kind == "number":
            result = "number"
        elif node.kind == "name":
            name = str(node.value)
            if name not in symbols:
                raise CompileError(f"变量尚未定义：{name}")
            result = symbols[name]
        elif node.kind in {"add", "subtract", "multiply", "divide"}:
            children = node.children or []
            if len(children) != 2:
                raise CompileError(f"表达式节点结构错误：{node.kind}")
            left, right = infer(children[0]), infer(children[1])
            if node.kind == "add":
                if left != right or left not in {"number", "string"}:
                    raise CompileError(f"加法两侧类型不兼容：{left} + {right}")
                result = left
            else:
                if left != "number" or right != "number":
                    raise CompileError(f"{node.kind} 只支持数字，实际为 {left} 与 {right}")
                result = "number"
        else:
            raise CompileError(f"无法推导 AST 节点类型：{node.kind}")
        node.inferred_type = result
        return result

    for statement in nodes:
        if statement.kind == "assign":
            name = str(statement.value)
            expression = (statement.children or [])[0]
            statement.inferred_type = infer(expression)
            symbols[name] = statement.inferred_type
        elif statement.kind == "show":
            statement.inferred_type = infer((statement.children or [])[0])
        else:
            raise CompileError(f"未知语句节点：{statement.kind}")
    return symbols


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0

    def current(self) -> Token:
        return self.tokens[self.pos]

    def take(self, kind: str) -> Token:
        token = self.current()
        if token.kind != kind:
            raise CompileError(
                f"{token.line}:{token.column}: 需要 {kind}，实际得到 {token.value or token.kind}"
            )
        self.pos += 1
        return token

    def parse(self) -> list[Node]:
        statements: list[Node] = []
        while self.current().kind != "EOF":
            if self.current().kind == "NEWLINE":
                self.pos += 1
                continue
            statements.append(self.statement())
            if self.current().kind == "NEWLINE":
                while self.current().kind == "NEWLINE":
                    self.pos += 1
            elif self.current().kind != "EOF":
                token = self.current()
                raise CompileError(f"{token.line}:{token.column}: 每条语句必须独占一行")
        return assign_node_ids(statements)

    def statement(self) -> Node:
        if self.current().kind == "VAR":
            self.take("VAR")
            name = self.take("IDENT").value
            self.take("EQUAL")
            return Node("assign", name, [self.expression()])
        if self.current().kind == "SHOW":
            self.take("SHOW")
            self.take("LPAREN")
            expr = self.expression()
            self.take("RPAREN")
            return Node("show", children=[expr])
        token = self.current()
        raise CompileError(f"{token.line}:{token.column}: 不认识的语句 {token.value!r}")

    def expression(self) -> Node:
        node = self.term()
        while self.current().kind in {"PLUS", "MINUS"}:
            operator = self.current().kind
            self.pos += 1
            right = self.term()
            node = Node({"PLUS": "add", "MINUS": "subtract"}[operator], children=[node, right])
        return node

    def term(self) -> Node:
        node = self.factor()
        while self.current().kind in {"STAR", "SLASH"}:
            operator = self.current().kind
            self.pos += 1
            right = self.factor()
            node = Node({"STAR": "multiply", "SLASH": "divide"}[operator], children=[node, right])
        return node

    def factor(self) -> Node:
        token = self.current()
        if token.kind == "STRING":
            self.pos += 1
            return Node("string", token.value)
        if token.kind == "NUMBER":
            self.pos += 1
            try:
                value = float(token.value) if "." in token.value else int(token.value)
            except ValueError:
                raise CompileError(f"{token.line}:{token.column}: 数字格式错误 {token.value!r}")
            return Node("number", value)
        if token.kind == "IDENT":
            self.pos += 1
            return Node("name", token.value)
        if token.kind == "LPAREN":
            self.take("LPAREN")
            expression = self.expression()
            self.take("RPAREN")
            return expression
        raise CompileError(f"{token.line}:{token.column}: 此处需要字符串、数字、变量或括号表达式")


def py_expr(node: Node) -> str:
    if node.kind == "string":
        return repr(node.value)
    if node.kind == "number":
        return repr(node.value)
    if node.kind == "name":
        return str(node.value)
    operators = {"add": "+", "subtract": "-", "multiply": "*", "divide": "/"}
    if node.kind in operators:
        children = node.children or []
        if len(children) != 2:
            raise CompileError(f"表达式节点结构错误：{node.kind}")
        return f"({py_expr(children[0])} {operators[node.kind]} {py_expr(children[1])})"
    raise CompileError(f"无法生成表达式：{node.kind}")


def compile_source(source: str, registry: dict | None = None) -> str:
    registry = registry or load_registry()
    ast = Parser(tokenize(source, registry)).parse()
    check_types(ast)
    output = [
        "# 由中文原生编译器生成；请检查后再运行。",
        "import sys",
        "if hasattr(sys.stdout, \"reconfigure\"):",
        "    sys.stdout.reconfigure(encoding=\"utf-8\", errors=\"backslashreplace\")",
    ]
    defined: set[str] = set()
    for node in ast:
        if node.kind == "assign":
            name = str(node.value)
            if not name.isidentifier() or keyword.iskeyword(name):
                raise CompileError(f"不是有效的变量名称：{name}")
            expr = (node.children or [])[0]
            for used_name in walk_names(expr):
                if used_name not in defined:
                    raise CompileError(f"变量尚未定义：{used_name}")
            output.append(f"{name} = {py_expr(expr)}")
            defined.add(name)
        elif node.kind == "show":
            expr = (node.children or [])[0]
            for used_name in walk_names(expr):
                if used_name not in defined:
                    raise CompileError(f"变量尚未定义：{used_name}")
            output.append(f"print({py_expr(expr)})")
        else:
            raise CompileError(f"未知语句节点：{node.kind}")
    return "\n".join(output) + "\n"


def walk_names(node: Node) -> Iterable[str]:
    if node.kind == "name":
        yield str(node.value)
    for child in node.children or []:
        yield from walk_names(child)


def analyze_hanzi(path: Path, output: Path) -> int:
    count = 0
    with path.open("r", encoding="utf-8") as source, output.open("w", encoding="utf-8") as target:
        for line_number, line in enumerate(source, 1):
            ch = line.rstrip("\r\n")
            if not ch:
                continue
            if len(ch) != 1:
                raise CompileError(f"字库第 {line_number} 行不是单个 Unicode 字符：{ch!r}")
            # 字库按 Unicode 18.0 构建；运行环境自带的 unicodedata 可能较旧，
            # 因此较新扩展区字符可能暂时显示为 Cn（未分配），不能据此误删。
            category = unicodedata.category(ch)
            if not (category.startswith("Lo") or category == "Cn"):
                raise CompileError(f"字库第 {line_number} 行不是汉字类字符：{ch!r}")
            record = {
                "字符": ch,
                "码位": f"U+{ord(ch):04X}",
                "Unicode名称": unicodedata.name(ch, "当前 Python Unicode 数据库未收录"),
                "通用类别": category,
            }
            target.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    return count


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="中文原生编程语言：字符分析与编译器")
    parser.add_argument("source", nargs="?", help="中文源文件路径")
    parser.add_argument("-o", "--output", help="输出文件路径")
    parser.add_argument("--analyze", metavar="HANZI_FILE", help="逐字解析汉字库并输出 JSONL")
    args = parser.parse_args()

    try:
        if args.analyze:
            output = Path(args.output or "hanzi-analysis.jsonl")
            count = analyze_hanzi(Path(args.analyze), output)
            print(f"完成：解析 {count} 个字符，输出到 {output}")
            return 0
        if not args.source:
            parser.error("请提供源文件，或使用 --analyze")
        source_path = Path(args.source)
        source = source_path.read_text(encoding="utf-8")
        generated = compile_source(source)
        output = Path(args.output or source_path.with_suffix(".py"))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(generated, encoding="utf-8")
        print(f"编译完成：{output}")
        return 0
    except (OSError, CompileError) as exc:
        print(f"编译失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
