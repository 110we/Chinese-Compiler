"""跨平台运行环境测试。"""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from compiler.cli import environment_report, run_file


class RuntimeTests(unittest.TestCase):
    def test_environment_report(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = environment_report()
        self.assertEqual(result, 0)
        self.assertIn("环境检查通过", output.getvalue())

    def test_run_chinese_source(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "hello.zhong"
            source.write_text('显示("运行成功")\\n', encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                result = run_file(source)
            self.assertEqual(result, 0)
            self.assertIn("运行成功", output.getvalue())


if __name__ == "__main__":
    unittest.main()
