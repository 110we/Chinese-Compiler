"""中文语言最小栈式虚拟机，不依赖 Python 代码生成后端。"""
from __future__ import annotations

import json
import sys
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
        pc = 0
        while pc < len(program):
            instruction = program[pc]
            if not isinstance(instruction, list) or not instruction:
                raise VMError(f"无效指令：{instruction!r}")
            opcode, *operands = instruction
            if opcode == "PUSH_CONST":
                self._arity(opcode, operands, 1)
                self.stack.append(operands[0])
            elif opcode == "LOAD_NAME":
                self._arity(opcode, operands, 1)
                name = str(operands[0])
                if name not in self.globals:
                    raise VMError(f"变量尚未定义：{name}")
                self.stack.append(self.globals[name])
            elif opcode == "STORE_NAME":
                self._arity(opcode, operands, 1)
                self.globals[str(operands[0])] = self._pop(opcode)
            elif opcode == "ADD":
                self._arity(opcode, operands, 0)
                right, left = self._pop(opcode), self._pop(opcode)
                try:
                    self.stack.append(left + right)
                except TypeError as exc:
                    raise VMError(f"不能执行加法：{left!r} + {right!r}") from exc
            elif opcode == "PRINT":
                self._arity(opcode, operands, 0)
                print(self._pop(opcode), file=self.output)
            elif opcode == "HALT":
                self._arity(opcode, operands, 0)
                if pc != len(program) - 1:
                    raise VMError("HALT 后不允许存在指令")
                return dict(self.globals)
            else:
                raise VMError(f"未知字节码指令：{opcode!r}")
            pc += 1
        raise VMError("字节码缺少 HALT 指令")

    def _pop(self, opcode: str) -> object:
        if not self.stack:
            raise VMError(f"{opcode}：运行栈下溢")
        return self.stack.pop()

    @staticmethod
    def _arity(opcode: str, operands: list[object], expected: int) -> None:
        if len(operands) != expected:
            raise VMError(f"{opcode} 指令参数数量错误：需要 {expected}，得到 {len(operands)}")


def run_source(source: str, output: TextIO | None = None) -> dict[str, object]:
    program = compile_bytecode(source)
    return VirtualMachine(output=output).execute(program)


def bytecode_json(source: str) -> str:
    return json.dumps(compile_bytecode(source), ensure_ascii=False, indent=2)
