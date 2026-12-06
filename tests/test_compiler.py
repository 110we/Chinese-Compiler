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

    def test_keywords_are_loaded_from_registry(self):
        registry = compiler.load_registry()
        self.assertEqual(registry["keywords"]["变量"]["token"], "VAR")
        self.assertEqual(registry["keywords"]["显示"]["token"], "SHOW")

    def test_undefined_single_character_is_not_a_keyword(self):
        tokens = compiler.tokenize("变")
        self.assertEqual(tokens[0].kind, "IDENT")
        registry = compiler.load_registry()
        self.assertEqual(registry["character_policy"]["default_status"], "未定义")

    def test_unknown_keyword_does_not_gain_semantics_automatically(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("显(1)")

    def test_float_number_and_invalid_multiple_dots(self):
        py_code = compiler.compile_source('变量 值 = 3.14\n显示(值)')
        self.assertIn("3.14", py_code)
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("变量 错 = 1.2.3")

    def test_unterminated_string_raises(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source('显示("未闭合)')

    def test_arithmetic_precedence_and_parentheses(self):
        py_code = compiler.compile_source("变量 甲 = (2 + 3) * 4 - 10 / 2\n变量 乙 = -甲\n显示(乙)")
        ns = {}
        exec(py_code, {"print": lambda v: ns.setdefault("out", v)}, ns)
        self.assertEqual(ns["out"], -15.0)


if __name__ == "__main__":
    unittest.main()
