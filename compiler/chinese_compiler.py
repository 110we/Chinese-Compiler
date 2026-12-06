#!/usr/bin/env python3
"""中文原生编程语言的首版字符分析器与编译器。

当前后端生成 Python 源码；不执行生成结果，除非用户自行运行输出文件。
"""
from __future__ import annotations

import argparse
import json
import keyword
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from compiler.paths import resolve_data_file
from compiler.syntax_plugins import active_aliases


class CompileError(Exception):
    pass


DEFAULT_REGISTRY = resolve_data_file("semantics/registry.json")


def load_registry(path: Path | None = None) -> dict:
    registry_path = path or resolve_data_file("semantics/registry.json")
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CompileError(f"无法读取语义注册表 {registry_path}：{exc}") from exc
    try:
        for alias, token in active_aliases().items():
            if alias in registry["keywords"]:
                raise CompileError(f"已安装语法包与内置关键字冲突：{alias!r}")
            registry["keywords"][alias] = {
                "token": token,
                "status": "active",
                "source": "syntax-plugin",
            }
    except ValueError as exc:
        raise CompileError(str(exc)) from exc
    return validate_registry(registry)


def load_registry_from_data(registry: dict) -> dict:
    return validate_registry(registry)


def validate_registry(registry: dict) -> dict:
    if not isinstance(registry, dict) or not isinstance(registry.get("keywords"), dict):
        raise CompileError("语义注册表格式错误：缺少 keywords 对象")
    # 这些 token 必须与词法分析器和 Parser 的真实语法入口保持一致。
    supported_tokens = {
        "VAR", "SHOW", "IF", "ELSE", "WHILE", "FUNCTION", "RETURN",
        "TRUE", "FALSE", "NULL", "NOT", "AND", "OR", "BREAK", "CONTINUE",
        "EQUAL", "EQEQ", "NE", "LT", "LE", "GT", "GE", "PLUS", "MINUS",
        "STAR", "SLASH", "PERCENT",
    }
    single_characters = registry.get("single_characters", {})
    if not isinstance(single_characters, dict):
        raise CompileError("语义注册表格式错误：single_characters 必须是对象")
    for character, definition in single_characters.items():
        if (
            not isinstance(character, str) or len(character) != 1
            or 0xD800 <= ord(character) <= 0xDFFF
        ) or not isinstance(definition, dict):
            raise CompileError(f"单字语义定义无效：{character!r}")
        definition_status = definition.get("status", "未定义")
        if not isinstance(definition_status, str) or definition_status not in {"未定义", "candidate", "active", "deprecated"}:
            raise CompileError(f"单字 {character!r} 的语义状态无效")
        readings = definition.get("reading_options", [])
        meanings = definition.get("meaning_options", [])
        if not isinstance(readings, list) or not isinstance(meanings, list):
            raise CompileError(f"单字 {character!r} 的读音/含义选项必须是数组")
        reading_ids = set()
        for option in readings:
            if (
                not isinstance(option, dict)
                or not isinstance(option.get("id"), str) or not option["id"]
                or not isinstance(option.get("pinyin"), str) or not option["pinyin"]
                or not isinstance(option.get("status", "candidate"), str)
                or option.get("status", "candidate") not in {"candidate", "active", "deprecated"}
            ):
                raise CompileError(f"单字 {character!r} 存在无效读音选项")
            if option["id"] in reading_ids:
                raise CompileError(f"单字 {character!r} 的读音选项 ID 重复：{option['id']}")
            reading_ids.add(option["id"])
        meaning_ids = set()
        for option in meanings:
            if (
                not isinstance(option, dict)
                or not isinstance(option.get("id"), str) or not option["id"]
                or not isinstance(option.get("meaning"), str) or not option["meaning"]
            ):
                raise CompileError(f"单字 {character!r} 存在无效含义选项")
            if option.get("status") not in {"candidate", "active", "deprecated"}:
                raise CompileError(f"单字 {character!r} 的含义状态无效")
            token = option.get("token")
            if token is not None and (not isinstance(token, str) or token not in supported_tokens):
                raise CompileError(f"单字 {character!r} 使用了不受支持的 token：{token!r}")
            codegen = option.get("codegen")
            if codegen is not None:
                if not isinstance(codegen, dict) or codegen.get("target") != "ZHBC":
                    raise CompileError(f"单字 {character!r} 的代码生成目标必须为 ZHBC")
                if not isinstance(codegen.get("opcode"), str) or not codegen["opcode"]:
                    raise CompileError(f"单字 {character!r} 的代码生成定义缺少 opcode")
                if not isinstance(codegen.get("status"), str) or codegen.get("status") not in {"candidate", "active"}:
                    raise CompileError(f"单字 {character!r} 的代码生成状态无效")
            if option["id"] in meaning_ids:
                raise CompileError(f"单字 {character!r} 的含义选项 ID 重复：{option['id']}")
            meaning_ids.add(option["id"])
        selection_policy = definition.get("selection_policy", "context_then_explicit")
        if not isinstance(selection_policy, str) or selection_policy not in {
            "explicit", "context_then_explicit"
        }:
            raise CompileError(f"单字 {character!r} 的选择策略无效")
    for word, definition in registry["keywords"].items():
        if not isinstance(word, str) or not word or not isinstance(definition, dict):
            raise CompileError(f"语义注册表关键字定义无效：{word!r}")
        status = definition.get("status", "candidate")
        if not isinstance(status, str) or status not in {"candidate", "active", "deprecated"}:
            raise CompileError(f"关键字 {word!r} 的状态无效：{status!r}")
        if status != "active":
            continue
        token = definition.get("token")
        if not isinstance(token, str) or token not in supported_tokens:
            raise CompileError(f"关键字 {word!r} 使用了不受支持的 token：{token!r}")
    return registry


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


def is_han_or_identifier_start(ch: str) -> bool:
    # 采用 Python Unicode XID_Start 规则，允许汉字、字母和下划线。
    return ch == "_" or ch.isidentifier()


def is_identifier_continue(ch: str) -> bool:
    # 通过前缀字母判断 XID_Continue，兼容组合附加符号等合法续接字符。
    return ("A" + ch).isidentifier()


def validate_backend_identifier(name: str, label: str = "标识符") -> None:
    if not isinstance(name, str) or not name.isidentifier():
        raise CompileError(f"{label}无效：{name!r}")
    if keyword.iskeyword(name) or name in {"True", "False", "None", "__zh_builtins"}:
        raise CompileError(f"{label}与 Python 后端保留名称冲突：{name}")


def normalize_natural_syntax(source: str) -> str:
    """将有限、无歧义的自然中文语句糖衣转换为 0.2 语法；不猜测自由文本。"""
    comparison = {
        "等于": "==", "不等于": "!=", "小于等于": "<=",
        "大于等于": ">=", "小于": "<", "大于": ">",
    }
    declared_types = {
        "整数": "integer", "小数": "decimal", "文本": "string",
        "字符串": "string", "布尔": "boolean", "布尔值": "boolean",
        "逻辑值": "boolean", "列表": "list",
    }

    def literal_type(expression: str) -> str | None:
        value = expression.strip()
        if re.fullmatch(r"-?\d+", value):
            return "integer"
        if re.fullmatch(r"-?(?:\d+\.\d*|\d*\.\d+)", value):
            return "decimal"
        if len(value) >= 2 and value[0] in {"'", '"'} and value[-1] == value[0]:
            return "string"
        if value in {"真", "假", "真值", "假值"}:
            return "boolean"
        if value == "空":
            return "null"
        if value.startswith("[") and value.endswith("]"):
            return "list"
        return None

    output = []
    for line in source.splitlines(keepends=True):
        ending = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
        body = line[:-len(ending)] if ending else line
        if not body.strip() or body.lstrip().startswith("#"):
            output.append(line)
            continue

        declaration = re.fullmatch(
            r"(\s*)(整数|小数|文本|字符串|布尔|布尔值|逻辑值|列表)\s+([\w]+)\s+为\s+(.+?)\s*",
            body,
        )
        if declaration:
            indent, type_name, name, expression = declaration.groups()
            expected = declared_types[type_name]
            actual = literal_type(expression)
            compatible = actual == expected or (expected == "decimal" and actual == "integer")
            if actual is not None and not compatible:
                raise CompileError(
                    f"变量 {name} 声明为 {expected}，但初始化值类型为 {actual}"
                )
            body = f"{indent}变量 {name} = {expression}"
        else:
            declaration = re.fullmatch(r"(\s*)变量\s+([\w]+)\s+为\s+(.+?)\s*", body)
            if declaration:
                indent, name, expression = declaration.groups()
                body = f"{indent}变量 {name} = {expression}"

        # 分离行内注释，并屏蔽字符串字面量，避免把字符串中的自然词误认成运算符。
        comment = ""
        quote = None
        escaped = False
        for position, char in enumerate(body):
            if quote is not None:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
            elif char in {"'", '"'}:
                quote = char
            elif char == "#":
                comment = body[position:]
                body = body[:position]
                break

        protected_strings: dict[str, str] = {}

        def mask_string(match: re.Match[str]) -> str:
            placeholder = f"__ZHONG_STRING_{len(protected_strings)}__"
            protected_strings[placeholder] = match.group(0)
            return placeholder

        body = re.sub(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*\"""", mask_string, body)

        condition = re.fullmatch(
            r"(\s*)(如果|当)\s+(.+?)\s+(不等于|小于等于|大于等于|等于|小于|大于)\s+(.+?)\s*\{\s*",
            body,
        )
        if condition:
            indent, keyword_text, left, operator, right = condition.groups()
            statement = "若" if keyword_text == "如果" else "循环"
            body = f"{indent}{statement} ({left} {comparison[operator]} {right}) {{"
        else:
            condition = re.fullmatch(r"(\s*)(如果|当)\s+(.+?)\s*\{\s*", body)
            if condition:
                indent, keyword_text, expression = condition.groups()
                statement = "若" if keyword_text == "如果" else "循环"
                body = f"{indent}{statement} ({expression}) {{"

        update = re.fullmatch(r"(\s*)([\w]+)\s+(加|减)\s+(.+?)\s*", body)
        if update:
            indent, name, operator, expression = update.groups()
            symbol = "+" if operator == "加" else "-"
            body = f"{indent}{name} = {name} {symbol} {expression}"

        for placeholder, literal in protected_strings.items():
            body = body.replace(placeholder, literal)

        output_statement = re.fullmatch(r"(\s*)(打印|显示)\s+(.+?)\s*", body)
        if output_statement:
            indent, keyword_text, expression = output_statement.groups()
            if not expression.startswith("("):
                body = f"{indent}{keyword_text}({expression})"

        body += comment
        output.append(body + ending)
    return "".join(output)

def tokenize(source: str, registry: dict | None = None) -> list[Token]:
    source = normalize_natural_syntax(source)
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
    # 自然中文运算词必须独立成词，避免把“加一”“小于阈值”等合法标识符拆开。
    boundary_tokens = {"EQUAL", "EQEQ", "NE", "LT", "LE", "GT", "GE", "PLUS", "MINUS", "STAR", "SLASH", "PERCENT"}
    i, line, col = 0, 1, 1
    punctuation = {"(": "LPAREN", ")": "RPAREN", "{": "LBRACE", "}": "RBRACE", "[": "LBRACKET", "]": "RBRACKET", ",": "COMMA", "=": "EQUAL", "+": "PLUS", "-": "MINUS", "*": "STAR", "/": "SLASH", "%": "PERCENT", "<": "LT", ">": "GT"}
    multi = {"==": "EQEQ", "!=": "NE", "<=": "LE", ">=": "GE"}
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
                    escapes = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", "'": "'", '"': '"' }
                    if source[i] not in escapes:
                        raise CompileError(
                            f"{line}:{col}: 不支持的字符串转义 \\\\{source[i]}"
                        )
                    chars.append(escapes[source[i]])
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
        if ch.isdecimal():
            start, start_col = i, col
            while i < len(source) and source[i].isdecimal():
                i += 1
                col += 1
            if i < len(source) and source[i] == ".":
                i += 1
                col += 1
                fraction_start = i
                while i < len(source) and source[i].isdecimal():
                    i += 1
                    col += 1
                if fraction_start == i:
                    raise CompileError(f"{line}:{start_col}: 小数点后必须至少有一位数字")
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
                if kind in boundary_tokens:
                    left_is_identifier = i > 0 and is_identifier_continue(source[i - 1])
                    right_is_identifier = end < len(source) and is_identifier_continue(source[end])
                    if left_is_identifier or right_is_identifier:
                        best = None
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
        pair = source[i:i + 2]
        if pair in multi:
            tokens.append(Token(multi[pair], pair, line, col))
            i += 2
            col += 2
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
    extra: dict | None = None

AST_NODE_TYPE_IDS = {
    "assign":"ZHAST.STMT.ASSIGN","reassign":"ZHAST.STMT.REASSIGN","show":"ZHAST.STMT.SHOW","string":"ZHAST.EXPR.STRING",
    "number":"ZHAST.EXPR.NUMBER","boolean":"ZHAST.EXPR.BOOLEAN","null":"ZHAST.EXPR.NULL","name":"ZHAST.EXPR.NAME",
    "add":"ZHAST.EXPR.ADD","subtract":"ZHAST.EXPR.SUBTRACT","multiply":"ZHAST.EXPR.MULTIPLY",
    "divide":"ZHAST.EXPR.DIVIDE","modulo":"ZHAST.EXPR.MODULO","negate":"ZHAST.EXPR.NEGATE","logical_not":"ZHAST.EXPR.NOT","logical_and":"ZHAST.EXPR.LOGICAL.AND","logical_or":"ZHAST.EXPR.LOGICAL.OR","compare_eq":"ZHAST.EXPR.COMPARE.EQ","compare_ne":"ZHAST.EXPR.COMPARE.NE",
    "compare_lt":"ZHAST.EXPR.COMPARE.LT","compare_le":"ZHAST.EXPR.COMPARE.LE","compare_gt":"ZHAST.EXPR.COMPARE.GT",
    "compare_ge":"ZHAST.EXPR.COMPARE.GE","list":"ZHAST.EXPR.LIST","index":"ZHAST.EXPR.INDEX","index_assign":"ZHAST.STMT.INDEX_ASSIGN","if":"ZHAST.STMT.IF","while":"ZHAST.STMT.WHILE",
    "function":"ZHAST.DECL.FUNCTION","return":"ZHAST.STMT.RETURN","break":"ZHAST.STMT.BREAK","continue":"ZHAST.STMT.CONTINUE","call":"ZHAST.EXPR.CALL","parameter":"ZHAST.DECL.PARAMETER"
}

def assign_node_ids(nodes):
    def visit(node,path):
        if node.kind not in AST_NODE_TYPE_IDS: raise CompileError(f"AST 节点类型未登记：{node.kind}")
        node.node_type_id=AST_NODE_TYPE_IDS[node.kind]; node.node_id=path
        for i,ch in enumerate(node.children or [],1): visit(ch,f"{path}_{i:04d}")
        for key,prefix in (("body","B"),("else_body","E"),("parameters","P")):
            for i,ch in enumerate((node.extra or {}).get(key,[]),1): visit(ch,f"{path}_{prefix}{i:04d}")
    for i,node in enumerate(nodes,1): visit(node,f"ZHAST_{i:04d}")
    return nodes

class Parser:
    def __init__(self,tokens): self.tokens=tokens; self.pos=0
    def current(self): return self.tokens[self.pos]
    def take(self,kind):
        token=self.current()
        if token.kind!=kind: raise CompileError(f"{token.line}:{token.column}: 需要 {kind}，实际得到 {token.value or token.kind}")
        self.pos+=1; return token
    def skip_newlines(self):
        while self.current().kind=="NEWLINE": self.pos+=1
    def parse(self):
        result=self.block("EOF"); self.take("EOF"); return assign_node_ids(result)
    def block(self,end):
        result=[]; self.skip_newlines()
        while self.current().kind!=end:
            if self.current().kind=="EOF" and end!="EOF": raise CompileError("代码块缺少右花括号")
            result.append(self.statement())
            if self.current().kind not in {"NEWLINE",end,"EOF"}: raise CompileError("语句之间需要换行")
            self.skip_newlines()
        return result
    def braced(self):
        self.take("LBRACE"); result=self.block("RBRACE"); self.take("RBRACE"); return result
    def statement(self):
        k=self.current().kind
        if k == "IDENT" and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1].kind == "EQUAL":
            name = self.take("IDENT").value
            self.take("EQUAL")
            return Node("reassign", name, [self.expression()])
        if k == "IDENT" and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1].kind in {"PLUS", "MINUS"}:
            name = self.take("IDENT").value
            operation = self.current().kind
            self.pos += 1
            right = self.expression()
            kind = "add" if operation == "PLUS" else "subtract"
            return Node("reassign", name, [Node(kind, children=[Node("name", name), right])])
        if k == "IDENT" and self.pos + 1 < len(self.tokens) and self.tokens[self.pos + 1].kind == "LBRACKET":
            saved = self.pos
            name = self.take("IDENT").value
            self.take("LBRACKET")
            index = self.expression()
            self.take("RBRACKET")
            if self.current().kind == "EQUAL":
                self.take("EQUAL")
                return Node("index_assign", name, [index, self.expression()])
            self.pos = saved
        if k=="VAR":
            declaration=self.take("VAR")
            name=self.take("IDENT").value
            self.take("EQUAL")
            expression=self.expression()
            declared_type={
                "整数":"integer", "小数":"decimal",
                "文本":"string", "布尔值":"boolean",
            }.get(declaration.value)
            return Node("assign",name,[expression],extra={"declared_type":declared_type} if declared_type else None)
        if k=="SHOW":
            self.take("SHOW")
            if self.current().kind == "LPAREN":
                self.take("LPAREN"); e=self.expression(); self.take("RPAREN")
            else:
                e=self.expression()
            return Node("show",children=[e])
        if k=="IF":
            self.take("IF")
            if self.current().kind == "LPAREN":
                self.take("LPAREN"); cond=self.expression(); self.take("RPAREN")
            else:
                cond=self.expression()
            body=self.braced()
            after_body = self.pos
            self.skip_newlines()
            other=[]
            if self.current().kind=="ELSE": self.take("ELSE"); other=self.braced()
            else: self.pos = after_body
            return Node("if",children=[cond],extra={"body":body,"else_body":other})
        if k=="WHILE":
            self.take("WHILE")
            if self.current().kind == "LPAREN":
                self.take("LPAREN"); cond=self.expression(); self.take("RPAREN")
            else:
                cond=self.expression()
            return Node("while",children=[cond],extra={"body":self.braced()})
        if k=="FUNCTION":
            self.take("FUNCTION"); name=self.take("IDENT").value; self.take("LPAREN"); params=[]
            if self.current().kind!="RPAREN":
                while True:
                    params.append(Node("parameter",self.take("IDENT").value))
                    if self.current().kind!="COMMA": break
                    self.take("COMMA")
            self.take("RPAREN"); return Node("function",name,extra={"parameters":params,"body":self.braced()})
        if k=="RETURN": self.take("RETURN"); return Node("return",children=[self.expression()])
        if k=="BREAK": self.take("BREAK"); return Node("break")
        if k=="CONTINUE": self.take("CONTINUE"); return Node("continue")
        t=self.current(); raise CompileError(f"{t.line}:{t.column}: 不认识的语句 {t.value!r}")
    def expression(self):
        return self.logical_or()

    def logical_or(self):
        node = self.logical_and()
        while self.current().kind == "OR":
            self.pos += 1
            node = Node("logical_or", children=[node, self.logical_and()])
        return node

    def logical_and(self):
        node = self.comparison()
        while self.current().kind == "AND":
            self.pos += 1
            node = Node("logical_and", children=[node, self.comparison()])
        return node

    def comparison(self):
        node=self.arithmetic()
        ops={"EQEQ":"compare_eq","NE":"compare_ne","LT":"compare_lt","LE":"compare_le","GT":"compare_gt","GE":"compare_ge"}
        if self.current().kind in ops:
            op=ops[self.current().kind]; self.pos+=1; node=Node(op,children=[node,self.arithmetic()])
            if self.current().kind in ops: raise CompileError("不支持连续比较")
        return node
    def arithmetic(self):
        node=self.term()
        while self.current().kind in {"PLUS","MINUS"}:
            op=self.current().kind; self.pos+=1; node=Node({"PLUS":"add","MINUS":"subtract"}[op],children=[node,self.term()])
        return node
    def term(self):
        node=self.factor()
        while self.current().kind in {"STAR","SLASH","PERCENT"}:
            op=self.current().kind; self.pos+=1; node=Node({"STAR":"multiply","SLASH":"divide","PERCENT":"modulo"}[op],children=[node,self.factor()])
        return node
    def factor(self):
        t=self.current()
        if t.kind == "MINUS":
            self.pos += 1
            return Node("negate", children=[self.factor()])
        if t.kind == "NOT":
            self.pos += 1
            return Node("logical_not", children=[self.factor()])
        if t.kind=="STRING":
            self.pos+=1; node=Node("string",t.value)
        elif t.kind=="NUMBER":
            self.pos+=1
            try: v=float(t.value) if "." in t.value else int(t.value)
            except ValueError as exc: raise CompileError("数字格式错误") from exc
            node=Node("number",v)
        elif t.kind in {"TRUE","FALSE"}:
            self.pos+=1; node=Node("boolean",t.kind=="TRUE")
        elif t.kind=="NULL":
            self.pos+=1; node=Node("null",None)
        elif t.kind=="LBRACKET":
            self.take("LBRACKET"); items=[]
            if self.current().kind!="RBRACKET":
                while True:
                    items.append(self.expression())
                    if self.current().kind!="COMMA": break
                    self.take("COMMA")
                    if self.current().kind=="RBRACKET": break
            self.take("RBRACKET"); node=Node("list",children=items)
        elif t.kind=="IDENT":
            self.pos+=1
            if self.current().kind=="LPAREN":
                self.take("LPAREN"); args=[]
                if self.current().kind!="RPAREN":
                    while True:
                        args.append(self.expression())
                        if self.current().kind!="COMMA": break
                        self.take("COMMA")
                self.take("RPAREN"); node=Node("call",t.value,args)
            else: node=Node("name",t.value)
        elif t.kind=="LPAREN":
            self.take("LPAREN"); node=self.expression(); self.take("RPAREN")
        else:
            raise CompileError("此处需要字符串、数字、布尔值、列表、变量或函数调用")
        while self.current().kind=="LBRACKET":
            self.take("LBRACKET"); index=self.expression(); self.take("RBRACKET")
            node=Node("index",children=[node,index])
        return node

def check_types(nodes):
    funcs={n.value:n for n in nodes if n.kind=="function"}
    if len(funcs)!=sum(n.kind=="function" for n in nodes): raise CompileError("函数名称重复")
    sig={}
    numeric_types={"integer","decimal","number","any"}
    def numeric(typ):
        return typ in numeric_types
    def compatible(expected, actual):
        if expected == actual or "any" in {expected, actual}:
            return True
        if numeric(expected) and numeric(actual):
            return True
        if expected.startswith("list[") and actual.startswith("list["):
            return compatible(expected[5:-1], actual[5:-1])
        return False

    def merge_types(left, right):
        if left == right:
            return left
        if "any" in {left, right}:
            return "any"
        if numeric(left) and numeric(right):
            return "decimal" if "decimal" in {left, right} else "integer"
        if left.startswith("list[") and right.startswith("list["):
            return f"list[{merge_types(left[5:-1], right[5:-1])}]"
        # 当前版本不表达联合类型；无法静态统一的分支退化为 any。
        return "any"
    for name,fn in funcs.items():
        validate_backend_identifier(name, "函数名")
        ps=[p.value for p in fn.extra.get("parameters",[])]
        for parameter in ps:
            validate_backend_identifier(parameter, "函数参数名")
        if len(ps)!=len(set(ps)): raise CompileError(f"函数 {name} 参数重复")
        body=fn.extra.get("body",[])
        def guarantees_return(statements):
            for statement in statements:
                if statement.kind == "return":
                    return True
                if statement.kind == "if":
                    then_body = statement.extra.get("body", [])
                    else_body = statement.extra.get("else_body", [])
                    if then_body and else_body and guarantees_return(then_body) and guarantees_return(else_body):
                        return True
            return False
        if not guarantees_return(body):
            raise CompileError(f"函数 {name} 并非所有执行路径都会返回值")
        sig[name]={"params":ps,"return":"any"}
    def infer(n,env):
        if n.kind=="string": typ="string"
        elif n.kind=="number":
            if type(n.value) is int and n.value > (1 << 127) - 1:
                raise CompileError("整数常量超出 Rust VM 的 i128 范围")
            typ="decimal" if isinstance(n.value,float) else "integer"
        elif n.kind=="boolean": typ="boolean"
        elif n.kind=="null": typ="null"
        elif n.kind=="list":
            item_types=[infer(item,env) for item in n.children or []]
            if not item_types: element_type="any"
            else:
                element_type = item_types[0]
                for item_type in item_types[1:]:
                    if element_type == "any" or item_type == "any":
                        element_type = "any"
                    elif compatible(element_type, item_type):
                        element_type = merge_types(element_type, item_type)
                    else:
                        raise CompileError(f"列表元素类型必须一致：{element_type} 与 {item_type}")
            typ=f"list[{element_type}]"
        elif n.kind=="index":
            base,index=[infer(child,env) for child in n.children or []]
            if not base.startswith("list["): raise CompileError("索引操作只支持列表")
            if index not in {"integer","any"}: raise CompileError("列表索引必须为整数")
            typ=base[5:-1]
        elif n.kind=="name":
            if n.value not in env: raise CompileError(f"变量尚未定义：{n.value}")
            typ=env[n.value]
        elif n.kind=="call":
            if n.value not in sig: raise CompileError(f"函数尚未定义：{n.value}")
            args=n.children or []; spec=sig[n.value]
            if len(args)!=len(spec["params"]): raise CompileError(f"函数 {n.value} 参数数量错误")
            for arg in args: infer(arg,env)
            typ=spec["return"]
        elif n.kind in {"logical_and", "logical_or"}:
            left, right = [infer(child, env) for child in n.children or []]
            if left not in {"boolean", "any"} or right not in {"boolean", "any"}:
                raise CompileError("逻辑与/或两侧必须为布尔值")
            typ = "boolean"
        elif n.kind in {"negate","logical_not"}:
            operand = infer(n.children[0], env)
            if n.kind == "negate":
                if not numeric(operand): raise CompileError("负号只支持数字")
                typ = operand
            else:
                if operand not in {"boolean", "any"}: raise CompileError("非运算只支持布尔值")
                typ = "boolean"
        elif n.kind in {"add","subtract","multiply","divide","modulo"}:
            l,r=[infer(x,env) for x in n.children or []]
            if n.kind=="add" and l==r=="string":
                typ="string"
            elif numeric(l) and numeric(r):
                typ="decimal" if n.kind=="divide" or "decimal" in {l,r} else ("any" if "any" in {l,r} else "integer")
            elif "any" in {l,r}:
                typ="any"
            else:
                if n.kind=="add": raise CompileError(f"加法类型不兼容：{l} + {r}")
                raise CompileError("算术运算只支持数字")
        elif n.kind.startswith("compare_"):
            l,r=[infer(x,env) for x in n.children or []]
            if not compatible(l,r): raise CompileError("比较两侧类型不一致")
            if n.kind not in {"compare_eq","compare_ne"} and not (numeric(l) and numeric(r)):
                raise CompileError("大小比较只支持数字")
            typ="boolean"
        else: raise CompileError(f"无法推导节点类型：{n.kind}")
        n.inferred_type=typ; return typ
    def block(body,env,in_fn=False,loop_depth=0):
        local=dict(env)
        for st in body:
            if st.kind=="assign":
                validate_backend_identifier(str(st.value), "变量名")
                st.inferred_type=infer(st.children[0],local)
                declared_type=(st.extra or {}).get("declared_type")
                if declared_type and st.inferred_type != declared_type:
                    raise CompileError(
                        f"变量 {st.value} 声明为 {declared_type}，但初始值类型为 {st.inferred_type}"
                    )
                local[st.value]=st.inferred_type
            elif st.kind=="index_assign":
                validate_backend_identifier(str(st.value), "列表变量名")
                if st.value not in local: raise CompileError(f"不能修改尚未定义的列表：{st.value}")
                list_type=local[st.value]
                if not list_type.startswith("list["): raise CompileError(f"变量 {st.value} 不是列表")
                index_type=infer(st.children[0],local)
                if index_type not in {"integer","any"}: raise CompileError("列表索引必须为整数")
                value_type=infer(st.children[1],local)
                element_type=list_type[5:-1]
                if not compatible(element_type,value_type):
                    raise CompileError(f"列表元素类型不匹配：需要 {element_type}，得到 {value_type}")
                merged_element_type = merge_types(element_type, value_type)
                list_type = f"list[{merged_element_type}]"
                st.inferred_type=list_type
                local[st.value] = list_type
            elif st.kind=="reassign":
                validate_backend_identifier(str(st.value), "变量名")
                if st.value not in local: raise CompileError(f"不能重新赋值尚未定义的变量：{st.value}")
                assigned_type = infer(st.children[0], local)
                previous_type = local[st.value]
                if not compatible(previous_type, assigned_type):
                    raise CompileError(f"变量 {st.value} 不能从 {previous_type} 改为 {assigned_type}")
                st.inferred_type = merge_types(previous_type, assigned_type)
                local[st.value] = st.inferred_type
            elif st.kind=="show": st.inferred_type=infer(st.children[0],local)
            elif st.kind in {"if","while"}:
                if infer(st.children[0],local) not in {"boolean","any"}: raise CompileError("条件表达式必须为布尔值")
                if st.kind == "while":
                    loop_env = block(st.extra.get("body", []), local, in_fn, loop_depth + 1)
                    # 循环体可能执行零次，因此把入口类型与循环后类型合并。
                    for name in list(local):
                        local[name] = merge_types(local[name], loop_env.get(name, local[name]))
                else:
                    then_env = block(st.extra.get("body", []), local, in_fn, loop_depth)
                    else_env = block(st.extra.get("else_body", []), local, in_fn, loop_depth)
                    # 只合并进入分支前已存在的变量；分支中新建变量不会泄漏到外层。
                    for name in list(local):
                        local[name] = merge_types(
                            then_env.get(name, local[name]),
                            else_env.get(name, local[name]),
                        )
            elif st.kind=="return":
                if not in_fn: raise CompileError("返回只能出现在函数内")
                st.inferred_type=infer(st.children[0],local)
            elif st.kind in {"break","continue"}:
                if loop_depth <= 0:
                    action = "跳出" if st.kind == "break" else "继续"
                    raise CompileError(f"{action}只能出现在循环内部")
            elif st.kind=="function": raise CompileError("函数定义只能出现在顶层")
        return local
    for _ in range(len(funcs) + 1):
        changed = False
        for name, fn in funcs.items():
            block(fn.extra["body"], {p: "any" for p in sig[name]["params"]}, True, 0)

            # 函数可能在条件分支或循环中提前返回；所有可见 return
            # 都必须保持同一返回类型，不能只检查函数体最后一条语句。
            return_nodes = []
            def collect_returns(statements):
                for statement in statements:
                    if statement.kind == "return":
                        return_nodes.append(statement)
                    elif statement.kind in {"if", "while"}:
                        collect_returns(statement.extra.get("body", []))
                        collect_returns(statement.extra.get("else_body", []))
            collect_returns(fn.extra["body"])
            return_types = [node.inferred_type or "any" for node in return_nodes]
            inferred_return = return_types[0] if return_types else "any"
            for return_type in return_types[1:]:
                if not compatible(inferred_return, return_type):
                    raise CompileError(
                        f"函数 {name} 的返回类型不一致：{inferred_return} 与 {return_type}"
                    )
                inferred_return = merge_types(inferred_return, return_type)
            if inferred_return != sig[name]["return"]:
                sig[name]["return"] = inferred_return
                changed = True
            fn.inferred_type = inferred_return
        if not changed:
            break
    block([n for n in nodes if n.kind!="function"],{})
    return {}

def py_expr(node):
    if node.kind == "negate": return f"(-{py_expr(node.children[0])})"
    if node.kind == "logical_not": return f"(not {py_expr(node.children[0])})"
    if node.kind == "logical_and": return f"({py_expr(node.children[0])} and {py_expr(node.children[1])})"
    if node.kind == "logical_or": return f"({py_expr(node.children[0])} or {py_expr(node.children[1])})"
    if node.kind=="string": return repr(node.value)
    if node.kind=="number": return repr(node.value)
    if node.kind=="boolean": return "True" if node.value else "False"
    if node.kind=="null": return "None"
    if node.kind=="list": return "[" + ", ".join(py_expr(x) for x in node.children or []) + "]"
    if node.kind=="index": return f"{py_expr(node.children[0])}[{py_expr(node.children[1])}]"
    if node.kind=="name": return str(node.value)
    if node.kind=="call": return f"{node.value}({', '.join(py_expr(x) for x in node.children or [])})"
    ops={"add":"+","subtract":"-","multiply":"*","divide":"/","modulo":"%","compare_eq":"==","compare_ne":"!=","compare_lt":"<","compare_le":"<=","compare_gt":">","compare_ge":">="}
    if node.kind in ops: return f"({py_expr(node.children[0])} {ops[node.kind]} {py_expr(node.children[1])})"
    raise CompileError(f"无法生成表达式：{node.kind}")

def compile_source(source,registry=None):
    ast=Parser(tokenize(source,registry or load_registry())).parse(); check_types(ast)
    output=["# 由中文原生编译器生成；请检查后再运行。","import sys","import builtins as __zh_builtins","if hasattr(sys.stdout, 'reconfigure'):","    sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')"]
    def emit(body,indent=0):
        pad="    "*indent
        for n in body:
            if n.kind == "index_assign":
                if not str(n.value).isidentifier() or keyword.iskeyword(str(n.value)): raise CompileError(f"无效标识符：{n.value}")
                output.append(pad+f"{n.value}[{py_expr(n.children[0])}] = {py_expr(n.children[1])}")
            elif n.kind in {"assign", "reassign"}:
                if not str(n.value).isidentifier() or keyword.iskeyword(str(n.value)): raise CompileError(f"无效标识符：{n.value}")
                output.append(pad+f"{n.value} = {py_expr(n.children[0])}")
            elif n.kind=="show": output.append(pad+f"__zh_builtins.print({py_expr(n.children[0])})")
            elif n.kind=="if":
                output.append(pad+f"if {py_expr(n.children[0])}:"); emit(n.extra.get("body",[]) or [Node("pass")],indent+1)
                if n.extra.get("else_body"): output.append(pad+"else:"); emit(n.extra["else_body"],indent+1)
            elif n.kind=="while":
                output.append(pad+f"while {py_expr(n.children[0])}:"); emit(n.extra.get("body",[]) or [Node("pass")],indent+1)
            elif n.kind=="break": output.append(pad+"break")
            elif n.kind=="continue": output.append(pad+"continue")
            elif n.kind=="function":
                if not str(n.value).isidentifier() or keyword.iskeyword(str(n.value)): raise CompileError(f"无效函数名：{n.value}")
                params=[p.value for p in n.extra.get("parameters",[])]
                if any(not p.isidentifier() or keyword.iskeyword(p) for p in params): raise CompileError("函数参数名称无效")
                ps=", ".join(params); output.append(pad+f"def {n.value}({ps}):"); emit(n.extra["body"],indent+1)
            elif n.kind=="return": output.append(pad+f"return {py_expr(n.children[0])}")
            elif n.kind=="pass": output.append(pad+"pass")
    emit([n for n in ast if n.kind=="function"])
    emit([n for n in ast if n.kind!="function"])
    return "\n".join(output)+"\n"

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
