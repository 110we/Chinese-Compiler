"""中文 AST 到 ZHBC v1 字节码的编译器。"""
from __future__ import annotations

from .chinese_compiler import CompileError, Node, Parser, tokenize, load_registry, check_types


def compile_bytecode(source: str, registry: dict | None = None) -> list[list[object]]:
    ast = Parser(tokenize(source, registry or load_registry())).parse()
    check_types(ast)
    functions = {n.value:n for n in ast if n.kind == "function"}
    code: list[list[object]] = [["JUMP", -1]]
    function_targets: dict[str,int] = {}
    pending_calls: list[tuple[int,str]] = []
    loop_stack: list[dict[str, object]] = []

    def expression(node: Node) -> None:
        if node.kind in {"string","number","boolean","null"}:
            code.append(["PUSH_CONST", node.value])
        elif node.kind == "name":
            code.append(["LOAD_NAME", node.value])
        elif node.kind == "list":
            for item in node.children or []: expression(item)
            code.append(["MAKE_LIST", len(node.children or [])])
        elif node.kind == "index":
            expression(node.children[0]); expression(node.children[1])
            code.append(["GET_INDEX"])
        elif node.kind == "logical_and":
            expression(node.children[0])
            branch = len(code)
            code.append(["JUMP_IF_FALSE", -1])
            expression(node.children[1])
            finish = len(code)
            code.append(["JUMP", -1])
            code[branch][1] = len(code)
            code.append(["PUSH_CONST", False])
            code[finish][1] = len(code)
        elif node.kind == "logical_or":
            expression(node.children[0])
            branch = len(code)
            code.append(["JUMP_IF_FALSE", -1])
            code.append(["PUSH_CONST", True])
            finish = len(code)
            code.append(["JUMP", -1])
            code[branch][1] = len(code)
            expression(node.children[1])
            code[finish][1] = len(code)
        elif node.kind in {"negate", "logical_not"}:
            expression(node.children[0])
            code.append(["NEG" if node.kind == "negate" else "NOT"])
        elif node.kind == "call":
            for arg in node.children or []: expression(arg)
            if node.value not in functions: raise CompileError(f"函数尚未定义：{node.value}")
            params=[p.value for p in functions[node.value].extra.get("parameters",[])]
            pending_calls.append((len(code),str(node.value)))
            code.append(["CALL",-1,params])
        elif node.kind in {"add","subtract","multiply","divide","modulo","compare_eq","compare_ne","compare_lt","compare_le","compare_gt","compare_ge"}:
            for child in node.children or []: expression(child)
            opcode={"add":"ADD","subtract":"SUB","multiply":"MUL","divide":"DIV","modulo":"MOD",
              "compare_eq":"EQ","compare_ne":"NE","compare_lt":"LT","compare_le":"LE",
              "compare_gt":"GT","compare_ge":"GE"}[node.kind]
            code.append([opcode])
        else: raise CompileError(f"无法生成字节码表达式：{node.kind}")

    def statements(body: list[Node]) -> None:
        for node in body:
            if node.kind in {"assign", "reassign"}:
                expression(node.children[0]); code.append(["STORE_NAME",str(node.value)])
            elif node.kind == "index_assign":
                code.append(["LOAD_NAME",str(node.value)])
                expression(node.children[0]); expression(node.children[1])
                code.append(["SET_INDEX"]); code.append(["STORE_NAME",str(node.value)])
            elif node.kind == "show":
                expression(node.children[0]); code.append(["PRINT"])
            elif node.kind == "if":
                expression(node.children[0])
                branch=len(code); code.append(["JUMP_IF_FALSE",-1])
                statements(node.extra.get("body",[]))
                if node.extra.get("else_body"):
                    skip=len(code); code.append(["JUMP",-1])
                    code[branch][1]=len(code)
                    statements(node.extra["else_body"])
                    code[skip][1]=len(code)
                else: code[branch][1]=len(code)
            elif node.kind == "while":
                start=len(code); expression(node.children[0])
                exit_jump=len(code); code.append(["JUMP_IF_FALSE",-1])
                loop_context={"continue_target":start,"break_jumps":[]}
                loop_stack.append(loop_context)
                statements(node.extra.get("body",[]))
                loop_stack.pop()
                code.append(["JUMP",start]); code[exit_jump][1]=len(code)
                for jump_index in loop_context["break_jumps"]:
                    code[jump_index][1]=len(code)
            elif node.kind == "break":
                if not loop_stack: raise CompileError("跳出只能出现在循环内部")
                loop_stack[-1]["break_jumps"].append(len(code))
                code.append(["JUMP",-1])
            elif node.kind == "continue":
                if not loop_stack: raise CompileError("继续只能出现在循环内部")
                code.append(["JUMP",loop_stack[-1]["continue_target"]])
            elif node.kind == "return":
                expression(node.children[0]); code.append(["RETURN"])
            elif node.kind == "function":
                continue
            else: raise CompileError(f"未知语句节点：{node.kind}")

    for name,fn in functions.items():
        function_targets[name]=len(code)
        for statement in fn.extra.get("body",[]): 
            if statement.kind == "return":
                expression(statement.children[0]); code.append(["RETURN"])
            else:
                statements([statement])
    main_start=len(code)
    code[0][1]=main_start
    statements([n for n in ast if n.kind!="function"])
    code.append(["HALT"])
    for index,name in pending_calls:
        code[index][1]=function_targets[name]
    return code
