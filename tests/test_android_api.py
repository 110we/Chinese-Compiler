import json
import unittest

from compiler.android_api import compile_to_bytecode, execute_source


class AndroidApiTests(unittest.TestCase):
    def test_execute_source_returns_captured_output(self):
        result = json.loads(execute_source('显示("你好，世界")'))
        self.assertTrue(result["ok"])
        self.assertEqual(result["output"], "你好，世界\n")

    def test_execute_source_returns_structured_error(self):
        result = json.loads(execute_source("显示("))
        self.assertFalse(result["ok"])
        self.assertTrue(result["error"])

    def test_compile_to_bytecode_returns_zhbc(self):
        result = json.loads(compile_to_bytecode('显示("APK")'))
        self.assertTrue(result["ok"])
        artifact = json.loads(result["bytecode"])
        self.assertEqual(artifact["format"], "ZHBC")
        self.assertEqual(artifact["version"], 1)


if __name__ == "__main__":
    unittest.main()
