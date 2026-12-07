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
                self.assertEqual(resolve_data_file("semantics/registry.json"), target)

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(ValueError):
            resolve_data_file("../outside.json")


if __name__ == "__main__":
    unittest.main()
