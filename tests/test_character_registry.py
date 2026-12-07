import json
import tempfile
import unittest
from pathlib import Path

from compiler.character_registry import (
    CharacterRegistryError,
    build_manifest,
    character_record,
    inspect_character,
    iter_hanzi,
)


class CharacterRegistryTests(unittest.TestCase):
    def test_each_character_has_stable_symbol_id_and_no_fake_opcode(self):
        record = inspect_character("龘")
        self.assertEqual(record["symbol_id"], "HZ_9F98")
        self.assertEqual(record["codepoint"], "U+9F98")
        self.assertEqual(record["encoding"]["standard"], "HZID")
        self.assertEqual(record["encoding"]["value"], "HZ_9F98")
        self.assertIsNone(record["codegen"])
        self.assertEqual(record["semantic_status"], "未定义")

    def test_polyphonic_character_keeps_all_candidates(self):
        record = inspect_character("行")
        self.assertEqual({item["pinyin"] for item in record["reading_options"]}, {"xíng", "háng"})
        self.assertEqual(record["meaning_options"], [])

    def test_manifest_contains_every_input_character_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("一\n丁\n七\n", encoding="utf-8")
            output = root / "manifest.jsonl"
            count = build_manifest(output, corpus)
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(count, 3)
            self.assertEqual([row["character"] for row in rows], ["一", "丁", "七"])
            self.assertEqual([row["symbol_id"] for row in rows], ["HZ_4E00", "HZ_4E01", "HZ_4E03"])

    def test_duplicate_character_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory) / "hanzi.txt"
            corpus.write_text("一\n一\n", encoding="utf-8")
            with self.assertRaises(CharacterRegistryError):
                list(iter_hanzi(corpus))

    def test_unsorted_corpus_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory) / "hanzi.txt"
            corpus.write_text("丁\n一\n", encoding="utf-8")
            with self.assertRaises(CharacterRegistryError):
                list(iter_hanzi(corpus))


if __name__ == "__main__":
    unittest.main()
