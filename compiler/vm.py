"""中文语言最小栈式虚拟机，不依赖 Python 代码生成后端。"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import TextIO

from .bytecode import compile_bytecode


class VMError(Exception):
    """字节码执行错误。"""


class VirtualMachine:
    def __init__(self, output: TextIO | None = None):
        self.output = output or sys.stdout
        self.stack: list[object] = []
        self.globals: dict[str, object] = {}

    def execute(self, program: list[list[object]]) -> dict[str, object]:
        _validate_instructions(program)
        pc = 0
        while pc < len(program):
            instruction = program[pc]
            opcode, *operands = instruction
            if opcode == "PUSH_CONST":
                self.stack.append(operands[0])
            elif opcode == "LOAD_NAME":
                name = operands[0]
                if name not in self.globals:
                    raise VMError(f"变量尚未定义：{name}")
                self.stack.append(self.globals[name])
            elif opcode == "STORE_NAME":
                self.globals[operands[0]] = self._pop(opcode)
            elif opcode in {"ADD", "SUB", "MUL", "DIV"}:
                right, left = self._pop(opcode), self._pop(opcode)
                if opcode == "ADD":
                    try:
                        result = left + right
                    except TypeError as exc:
                        raise VMError(f"不能执行加法：{left!r} + {right!r}") from exc
                else:
                    if isinstance(left, bool) or isinstance(right, bool) or not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
                        raise VMError(f"{opcode} 只支持数字")
                    if opcode == "SUB":
                        result = left - right
                    elif opcode == "MUL":
                        result = left * right
                    else:
                        if right == 0:
                            raise VMError("除数不能为零")
                        result = left / right
                if isinstance(result, float) and not math.isfinite(result):
                    raise VMError(f"{opcode} 运算结果不是有限数")
                self.stack.append(result)
            elif opcode == "PRINT":
                print(self._pop(opcode), file=self.output)
            elif opcode == "HALT":
                return dict(self.globals)
            pc += 1
        raise VMError("字节码缺少 HALT 指令")

    def _pop(self, opcode: str) -> object:
        if not self.stack:
            raise VMError(f"{opcode}：运行栈下溢")
        return self.stack.pop()


def _validate_instructions(instructions: object) -> None:
    if not isinstance(instructions, list) or not instructions:
        raise VMError("字节码 instructions 必须是非空数组")

    expected_arity = {
        "PUSH_CONST": 1,
        "LOAD_NAME": 1,
        "STORE_NAME": 1,
        "ADD": 0,
        "SUB": 0,
        "MUL": 0,
        "DIV": 0,
        "PRINT": 0,
        "HALT": 0,
    }
    depth = 0
    halt_count = 0
    for index, instruction in enumerate(instructions):
        if not isinstance(instruction, list) or not instruction:
            raise VMError(f"第 {index + 1} 条指令结构错误")
        opcode, *operands = instruction
        if not isinstance(opcode, str) or opcode not in expected_arity:
            raise VMError(f"第 {index + 1} 条指令操作码无效：{opcode!r}")
        if len(operands) != expected_arity[opcode]:
            raise VMError(f"{opcode} 指令参数数量错误")
        if opcode == "PUSH_CONST":
            value = operands[0]
            if isinstance(value, bool) or not isinstance(value, (str, int, float)):
                raise VMError("PUSH_CONST 只允许字符串或数字常量")
            if isinstance(value, float) and not math.isfinite(value):
                raise VMError("PUSH_CONST 不允许非有限浮点数")
            depth += 1
        elif opcode in {"LOAD_NAME", "STORE_NAME"}:
            name = operands[0]
            if not isinstance(name, str) or not name.isidentifier():
                raise VMError(f"{opcode} 的变量名必须是有效字符串")
            if opcode == "LOAD_NAME":
                depth += 1
            else:
                depth -= 1
        elif opcode in {"ADD", "SUB", "MUL", "DIV"}:
            depth -= 1
        elif opcode == "PRINT":
            depth -= 1
        elif opcode == "HALT":
            halt_count += 1
            if index != len(instructions) - 1:
                raise VMError("HALT 必须是最后一条指令")
            if depth != 0:
                raise VMError("HALT 时运行栈必须为空")
        if depth < 0:
            raise VMError(f"第 {index + 1} 条指令会导致运行栈下溢")
    if halt_count != 1:
        raise VMError("字节码必须且只能包含一条 HALT 指令")


def run_source(source: str, output: TextIO | None = None) -> dict[str, object]:
    program = compile_bytecode(source)
    return VirtualMachine(output=output).execute(program)


def bytecode_json(source: str) -> str:
    artifact = {
        "format": "ZHBC",
        "version": 1,
        "instructions": compile_bytecode(source),
    }
    return json.dumps(artifact, ensure_ascii=False, indent=2)


def load_bytecode(path: Path) -> list[list[object]]:
    try:
        artifact = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VMError(f"无法读取字节码文件：{exc}") from exc
    if not isinstance(artifact, dict):
        raise VMError("字节码文件格式错误：根节点必须是对象")
    if artifact.get("format") != "ZHBC":
        raise VMError("不支持的字节码格式标识")
    version = artifact.get("version")
    if type(version) is not int or version != 1:
        raise VMError(f"不支持的字节码版本：{version!r}")
    instructions = artifact.get("instructions")
    _validate_instructions(instructions)
    return instructions


def run_bytecode_file(path: Path, output: TextIO | None = None) -> dict[str, object]:
    return VirtualMachine(output=output).execute(load_bytecode(path))
