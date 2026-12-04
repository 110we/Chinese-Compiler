import json
import tempfile
import unittest
from pathlib import Path

from compiler.hanzi_library import HanziLibraryError, build_hanzi_library, _validate_profile_integrity


class HanziLibraryTests(unittest.TestCase):
    def test_validates_identity_and_codegen_safety_invariants(self):
        profile = {
            "character": "中",
            "codepoint": "U+4E2D",
            "symbol_id": "HZ_4E2D",
            "encoding": {"standard": "HZID", "value": "HZ_4E2D"},
            "zhss": {"standard": "ZHSS", "semantic_slot": "ZHSS.CHAR.U+4E2D"},
            "programming_semantics": {"status": "unassigned"},
            "codegen": None,
            "unicode_knowledge": {"ideographic_description_sequences": []},
        }
        _validate_profile_integrity(profile, 1)
        wrong_identity = {**profile, "codepoint": "U+4E01"}
        with self.assertRaisesRegex(HanziLibraryError, "码点与字符不一致"):
            _validate_profile_integrity(wrong_identity, 2)
        wrong_ids = {
            **profile,
            "unicode_knowledge": {
                "ideographic_description_sequences": [{"codepoint": "U+4E01"}]
            },
        }
        with self.assertRaisesRegex(HanziLibraryError, "IDS 来源码点与字符不一致"):
            _validate_profile_integrity(wrong_ids, 3)
        unsafe_codegen = {**profile, "codegen": {"opcode": "DISPLAY"}}
        with self.assertRaisesRegex(HanziLibraryError, "代码生成目标未经过激活审核"):
            _validate_profile_integrity(unsafe_codegen, 4)
        candidate_codegen = {
            **profile,
            "programming_semantics": {"status": "active"},
            "codegen": {"status": "candidate", "opcode": "DISPLAY"},
        }
        with self.assertRaisesRegex(HanziLibraryError, "代码生成目标未经过激活审核"):
            _validate_profile_integrity(candidate_codegen, 5)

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

    def test_reports_per_property_unihan_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("一\n", encoding="utf-8")
            unihan = root / "Unihan_Readings.txt"
            unihan.write_text(
                "U+4E00\tkDefinition\tone\n"
                "U+4E00\tkMandarin\tyī\n"
                "U+4E00\tkRSUnicode\t1.1\n"
                "U+4E00\tkCangjie\t一弓人\n"
                "U+4E00\tkFrequency\t1\n",
                encoding="utf-8",
            )
            report = build_hanzi_library(
                root / "out", hanzi_path=corpus, unihan_path=unihan, expected_count=1
            )
            coverage = report["coverage"]
            self.assertEqual(coverage["characters_with_external_glosses"], 1)
            self.assertEqual(coverage["unihan_property_character_coverage"]["kDefinition"], 1)
            self.assertEqual(coverage["unihan_property_character_coverage"]["kMandarin"], 1)
            self.assertEqual(coverage["unihan_property_character_coverage"]["kRSUnicode"], 1)
            self.assertEqual(coverage["unihan_property_character_coverage"]["kCangjie"], 1)
            self.assertEqual(coverage["unihan_property_character_coverage"]["kFrequency"], 1)

    def test_reports_single_character_dictionary_gloss_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("行\n", encoding="utf-8")
            lexicon = root / "cedict.jsonl"
            lexicon.write_text(
                json.dumps({
                    "entry_id": "CEDICT_XING", "simplified": "行", "traditional": "行",
                    "pinyin": "xing2", "syllables": ["xing2"], "definitions": ["to walk"],
                    "source": "CC-CEDICT", "source_release": "test",
                    "license": "CC BY-SA 4.0",
                }, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            report = build_hanzi_library(
                root / "out", hanzi_path=corpus, lexicon_path=lexicon, expected_count=1
            )
            self.assertEqual(report["coverage"]["characters_with_dictionary_character_glosses"], 1)
            self.assertEqual(report["coverage"]["characters_with_lexical_glosses"], 1)

    def test_reports_u_source_ids_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("一\n𠂔\n", encoding="utf-8")
            usource = root / "USourceData.txt"
            usource.write_text("UTC-00005;ExtB;U+20094;4.3;;𠂔;ABC2;;5;3\n", encoding="utf-8")
            report = build_hanzi_library(root / "out", hanzi_path=corpus, usource_path=usource, expected_count=2)
            self.assertEqual(report["coverage"]["characters_with_ideographic_description_sequences"], 1)
            self.assertEqual(report["coverage"]["usource_source_characters_with_ids"], 1)
            self.assertEqual(report["coverage"]["ids_sequences_parsed"], 1)
            self.assertEqual(report["source_integrity"]["usource"]["file_count"], 1)
            self.assertEqual(len(report["source_integrity"]["usource"]["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
