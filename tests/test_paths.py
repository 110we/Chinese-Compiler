import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from compiler.paths import resolve_data_file


class DataPathTests(unittest.TestCase):
    def test_environment_override_is_used(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "semantics" / "registry.json"
            target.parent.mkdir(parents=True)
            target.write_text("{}", encoding="utf-8")
            with patch.dict(os.environ, {"CHINESE_COMPILER_DATA_DIR": directory}):
                self.assertEqual(resolve_data_file("semantics/registry.json"), target.resolve())

    def test_path_traversal_is_rejected(self):
        for value in ("../outside.json", "..\\outside.json", "safe/../../outside.json"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                resolve_data_file(value)

    def test_windows_drive_path_is_rejected_on_posix_too(self):
        with self.assertRaises(ValueError):
            resolve_data_file(r"C:\\Windows\\system.ini")

    def test_null_byte_is_rejected(self):
        with self.assertRaises(ValueError):
            resolve_data_file("semantics/registry.json\x00")

    def test_symlink_cannot_escape_configured_data_root(self):
        with tempfile.TemporaryDirectory() as root_dir, tempfile.TemporaryDirectory() as outside_dir:
            root = Path(root_dir)
            outside = Path(outside_dir) / "registry.json"
            outside.write_text("{}", encoding="utf-8")
            link = root / "semantics" / "registry.json"
            link.parent.mkdir(parents=True)
            try:
                link.symlink_to(outside)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"当前环境不支持创建符号链接：{exc}")

            with patch.dict(os.environ, {"CHINESE_COMPILER_DATA_DIR": root_dir}):
                with self.assertRaisesRegex(ValueError, "符号链接"):
                    resolve_data_file("semantics/registry.json")

    def test_symlink_inside_configured_data_root_is_allowed(self):
        with tempfile.TemporaryDirectory() as root_dir:
            root = Path(root_dir)
            target = root / "semantics" / "real.json"
            target.parent.mkdir(parents=True)
            target.write_text("{}", encoding="utf-8")
            link = target.parent / "registry.json"
            try:
                link.symlink_to(target)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"当前环境不支持创建符号链接：{exc}")

            with patch.dict(os.environ, {"CHINESE_COMPILER_DATA_DIR": root_dir}):
                self.assertEqual(resolve_data_file("semantics/registry.json"), target.resolve())


if __name__ == "__main__":
    unittest.main()
