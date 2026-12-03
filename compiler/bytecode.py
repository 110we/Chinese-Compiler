"""把中文语言 AST 编译为与 Python 无关的栈式字节码。"""
from __future__ import annotations

from .chinese_compiler import CompileError, Node, Parser, tokenize, load_registry


def _expression(node: Node, code: list[list[object]]) -> None:
    if node.kind in {"string", "number"}:
        code.append(["PUSH_CONST", node.value])
    elif node.kind == "name":
        code.append(["LOAD_NAME", node.value])
    elif node.kind in {"add", "subtract", "multiply", "divide"}:
        children = node.children or []
        if len(children) != 2:
            raise CompileError(f"表达式节点结构错误：{node.kind}")
        _expression(children[0], code)
        _expression(children[1], code)
        opcode = {"add": "ADD", "subtract": "SUB", "multiply": "MUL", "divide": "DIV"}[node.kind]
        code.append([opcode])
    else:
        raise CompileError(f"无法生成字节码表达式：{node.kind}")


def compile_bytecode(source: str, registry: dict | None = None) -> list[list[object]]:
    registry = registry or load_registry()
    tree = Parser(tokenize(source, registry)).parse()
    from .chinese_compiler import check_types
    check_types(tree)
    code: list[list[object]] = []
    defined: set[str] = set()
    for node in tree:
        if node.kind == "assign":
            name = str(node.value)
            if not name.isidentifier():
                raise CompileError(f"不是有效的变量名称：{name}")
            expression = (node.children or [])[0]
            _check_names(expression, defined)
            _expression(expression, code)
            code.append(["STORE_NAME", name])
            defined.add(name)
        elif node.kind == "show":
            expression = (node.children or [])[0]
            _check_names(expression, defined)
            _expression(expression, code)
            code.append(["PRINT"])
        else:
            raise CompileError(f"未知语句节点：{node.kind}")
    code.append(["HALT"])
    return code


def _check_names(node: Node, defined: set[str]) -> None:
    if node.kind == "name" and str(node.value) not in defined:
        raise CompileError(f"变量尚未定义：{node.value}")
    for child in node.children or []:
        _check_names(child, defined)
