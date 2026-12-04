import json
import tempfile
import unittest
from pathlib import Path

from compiler.hanzi_library import HanziLibraryError, build_hanzi_library


class HanziLibraryTests(unittest.TestCase):
    def test_builds_consistent_outputs_and_coverage_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("一\n行\n龘\n", encoding="utf-8")
            registry = root / "registry.json"
            registry.write_text(json.dumps({
                "character_policy": {"default_status": "未定义"},
                "single_characters": {
                    "行": {
                        "status": "candidate",
                        "reading_options": [
                            {"id": "xing2", "pinyin": "xíng", "status": "candidate"},
                            {"id": "hang2", "pinyin": "háng", "status": "candidate"}
                        ],
                        "meaning_options": []
                    }
                }
            }, ensure_ascii=False), encoding="utf-8")
            output = root / "out"
            report = build_hanzi_library(
                output, hanzi_path=corpus, registry_path=registry, expected_count=3
            )
            self.assertEqual(report["character_count"], 3)
            self.assertEqual(report["coverage"]["characters_with_pronunciation_candidates"], 1)
            self.assertEqual(report["coverage"]["characters_with_active_programming_semantics"], 0)
            self.assertEqual(sum(report["coverage"]["semantic_statuses"].values()), 3)
            for filename in ("hanzi-manifest.jsonl", "hzid-map.jsonl", "semantic-profiles.jsonl"):
                self.assertEqual(len((output / filename).read_text(encoding="utf-8").splitlines()), 3)
            persisted = json.loads((output / "build-report.json").read_text(encoding="utf-8"))
            self.assertTrue(persisted["semantic_safety"]["unreviewed_characters_receive_no_opcode"])

    def test_rejects_incorrect_expected_character_count(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("一\n二\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                build_hanzi_library(root / "out", hanzi_path=corpus, expected_count=3)

    def test_reports_u_source_ids_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("𠂔\n一\n", encoding="utf-8")
            usource = root / "USourceData.txt"
            usource.write_text("UTC-00005;ExtB;U+20094;4.3;;𠂔;ABC2;;5;3\n", encoding="utf-8")
            report = build_hanzi_library(root / "out", hanzi_path=corpus, usource_path=usource, expected_count=2)
            self.assertEqual(report["coverage"]["characters_with_ideographic_description_sequences"], 1)
            self.assertEqual(report["coverage"]["usource_source_characters_with_ids"], 1)


if __name__ == "__main__":
    unittest.main()
