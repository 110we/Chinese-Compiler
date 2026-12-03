import importlib.util
import sys
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "compiler" / "chinese_compiler.py"
SPEC = importlib.util.spec_from_file_location("chinese_compiler", MODULE_PATH)
compiler = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = compiler
SPEC.loader.exec_module(compiler)


class CompilerTests(unittest.TestCase):
    def test_compile_display(self):
        result = compiler.compile_source('显示("你好")')
        self.assertIn('print(\'你好\')', result)

    def test_compile_variable_and_concat(self):
        result = compiler.compile_source('变量 名称 = "世界"\n显示("你好，" + 名称)')
        self.assertIn("名称 = '世界'", result)
        self.assertIn("print('你好，' + 名称)", result)

    def test_undefined_variable(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("显示(不存在)")

    def test_invalid_statement(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("执行()")


if __name__ == "__main__":
    unittest.main()
