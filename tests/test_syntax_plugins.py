from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from compiler import chinese_compiler
from compiler import syntax_plugins


class SyntaxPluginTests(unittest.TestCase):
    def test_builtin_natural_chinese_aliases_are_loaded(self):
        tokens = chinese_compiler.tokenize('打印("你好")')
        self.assertEqual([token.kind for token in tokens[:3]], ["SHOW", "LPAREN", "STRING"])

    def test_aliases_compile_to_existing_language_semantics(self):
        source = '打印("你好")'
        generated = chinese_compiler.compile_source(source)
        self.assertIn("__zh_builtins.print('你好')", generated)

    def test_custom_plugin_can_be_installed_and_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plugin = root / "custom.json"
            plugin.write_text(json.dumps({
                "id": "custom-test",
                "name": "测试语法",
                "aliases": {"输出": "SHOW"},
            }, ensure_ascii=False), encoding="utf-8")
            with patch.dict(os.environ, {"ZHONG_SYNTAX_PLUGIN_DIR": str(root / "installed")}):
                destination = syntax_plugins.install_plugin(plugin)
                self.assertTrue(destination.is_file())
                self.assertIn("输出", syntax_plugins.active_aliases())
                self.assertTrue(syntax_plugins.uninstall_plugin("custom-test"))
                self.assertNotIn("输出", syntax_plugins.active_aliases())

    def test_plugin_rejects_unsupported_token(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plugin = root / "unsafe.json"
            plugin.write_text(json.dumps({
                "id": "unsafe-test",
                "aliases": {"执行任意代码": "PYTHON"},
            }, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "不支持的语法目标"):
                syntax_plugins._read_plugin(plugin)


if __name__ == "__main__":
    unittest.main()
