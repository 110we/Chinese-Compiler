"""中文字节码虚拟机测试。"""
import io
import unittest

from compiler.bytecode import compile_bytecode
from compiler.vm import VMError, VirtualMachine, run_source


class VirtualMachineTests(unittest.TestCase):
    def test_compile_and_execute(self):
        source = '变量 名称 = "世界"\n显示("你好，" + 名称)\n'
        output = io.StringIO()
        variables = run_source(source, output)
        self.assertEqual(output.getvalue(), "你好，世界\n")
        self.assertEqual(variables["名称"], "世界")

    def test_numeric_addition(self):
        output = io.StringIO()
        run_source("变量 结果 = 20 + 22\n显示(结果)\n", output)
        self.assertEqual(output.getvalue(), "42\n")

    def test_bytecode_has_halt(self):
        code = compile_bytecode('显示("ok")\n')
        self.assertEqual(code[-1], ["HALT"])

    def test_unknown_variable_rejected(self):
        with self.assertRaises(Exception):
            compile_bytecode("显示(未定义)\n")

    def test_stack_underflow(self):
        with self.assertRaises(VMError):
            VirtualMachine(io.StringIO()).execute([["PRINT"], ["HALT"]])

    def test_invalid_addition(self):
        with self.assertRaises(VMError):
            VirtualMachine(io.StringIO()).execute([
                ["PUSH_CONST", "文字"], ["PUSH_CONST", 1], ["ADD"], ["HALT"]
            ])


if __name__ == "__main__":
    unittest.main()
