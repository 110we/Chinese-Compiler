import gzip
import json
import tempfile
import unittest
from pathlib import Path

from compiler.cedict_import import (
    LexiconError,
    import_cedict,
    lookup_word,
    segment_text,
    select_word_entry,
)


class CedictImportTests(unittest.TestCase):
    def _dictionary(self, root: Path) -> Path:
        source = root / "cedict.txt"
        source.write_text(
            "# CC-CEDICT test fixture\n"
            "#! date=2026-12-02T03:17:50Z\n"
            "中國 中国 [Zhong1 guo2] /China/Middle Kingdom/\n"
            "行 行 [xing2] /to walk/to do/\n"
            "行 行 [hang2] /a row/a line/\n"
            "你好 你好 [ni3 hao3] /hello/hi/\n"
            "重 重 [chong2] /to repeat/\n"
            "重 重 [chong2] /again/\n",
            encoding="utf-8",
        )
        output = root / "lexicon.jsonl"
        report = import_cedict(source, output)
        self.assertEqual(report["entries"], 6)
        return output

    def test_import_keeps_readings_definitions_and_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._dictionary(Path(directory))
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(rows[0]["simplified"], "中国")
            self.assertEqual(rows[0]["definitions"], ["China", "Middle Kingdom"])
            self.assertEqual(rows[0]["source_release"], "2026-12-02T03:17:50Z")
            self.assertEqual(rows[0]["license"], "CC BY-SA 4.0")

    def test_imports_gzip_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "cedict.txt.gz"
            with gzip.open(source, "wt", encoding="utf-8") as stream:
                stream.write("#! date=2026-12-02\\n中國 中国 [Zhong1 guo2] /China/\\n")
            output = root / "lexicon.jsonl"
            report = import_cedict(source, output)
            self.assertEqual(report["entries"], 1)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["simplified"], "中国")

    def test_lookup_preserves_polyphonic_candidates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._dictionary(Path(directory))
            result = lookup_word("行", path)
            self.assertEqual(result["status"], "ambiguous")
            self.assertEqual(result["readings"], ["hang2", "xing2"])
            self.assertTrue(result["requires_explicit_choice"])
            self.assertEqual(select_word_entry("行", "xing2", path)["definitions"][0], "to walk")

    def test_same_reading_keeps_multiple_dictionary_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._dictionary(Path(directory))
            result = lookup_word("重", path)
            self.assertEqual(result["readings"], ["chong2"])
            self.assertFalse(result["requires_explicit_choice"])
            self.assertTrue(result["requires_meaning_choice"])
            selected = select_word_entry("重", "chong2", path)
            self.assertEqual(selected["status"], "reading_selected_meanings_retained")
            self.assertEqual(len(selected["entries"]), 2)

    def test_longest_match_segmentation_never_drops_characters(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._dictionary(Path(directory))
            result = segment_text("你好中国龘", path)
            self.assertEqual([item["text"] for item in result], ["你好", "中国", "龘"])
            self.assertEqual(result[-1]["kind"], "unmatched_character")

    def test_bad_choice_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._dictionary(Path(directory))
            with self.assertRaises(LexiconError):
                select_word_entry("行", "unknown", path)

    def test_invalid_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "bad.txt"
            source.write_text("not a dictionary entry\n", encoding="utf-8")
            with self.assertRaises(LexiconError):
                import_cedict(source, root / "out.jsonl")


if __name__ == "__main__":
    unittest.main()
