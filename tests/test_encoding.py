import tempfile
import unittest
from pathlib import Path

from compiler.encoding import (
    EncodingError,
    decode_symbol_id,
    encode_character,
    build_encoding_manifest,
    validate_encoding_library,
)


class EncodingTests(unittest.TestCase):
    def test_hzid_is_reversible_for_bmp_and_supplementary_characters(self):
        self.assertEqual(encode_character("中")["symbol_id"], "HZ_4E2D")
        self.assertEqual(encode_character("𠀀")["symbol_id"], "HZ_20000")
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory) / "hanzi.txt"
            corpus.write_text("中\n𠀀\n", encoding="utf-8")
            self.assertEqual(decode_symbol_id("HZ_4E2D", corpus), "中")
            self.assertEqual(decode_symbol_id("HZ_20000", corpus), "𠀀")

    def test_rejects_malformed_or_non_scalar_ids(self):
        for value in ("hz_4E2D", "HZ_4E2", "HZ_D800", "HZ_110000", "HZ_0000"):
            with self.subTest(value=value), self.assertRaises(EncodingError):
                decode_symbol_id(value, Path("/nonexistent/hanzi.txt"))

    def test_rejects_character_outside_hanzi_corpus(self):
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory) / "hanzi.txt"
            corpus.write_text("中\n", encoding="utf-8")
            with self.assertRaises(EncodingError):
                decode_symbol_id("HZ_6587", corpus)

    def test_builds_one_hzid_record_per_character(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("一\\n中\\n𠀀\\n", encoding="utf-8")
            output = root / "hzid.jsonl"
            count = build_encoding_manifest(output, corpus)
            rows = [__import__("json").loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(count, 3)
            self.assertEqual([row["symbol_id"] for row in rows], ["HZ_4E00", "HZ_4E2D", "HZ_20000"])

    def test_validate_small_corpus(self):
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory) / "hanzi.txt"
            corpus.write_text("一\n中\n𠀀\n", encoding="utf-8")
            result = validate_encoding_library(corpus, expected_count=3)
            self.assertEqual(result["count"], 3)
            self.assertEqual(result["unique_symbol_ids"], 3)
            self.assertTrue(result["round_trip"])

    def test_encode_rejects_character_outside_custom_corpus(self):
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory) / "hanzi.txt"
            corpus.write_text("中\n", encoding="utf-8")
            with self.assertRaises(EncodingError):
                encode_character("文", corpus)

    def test_encode_requires_one_unicode_scalar(self):
        for value in ("", "中文", "😀😀"):
            with self.subTest(value=value), self.assertRaises(EncodingError):
                encode_character(value)


if __name__ == "__main__":
    unittest.main()
