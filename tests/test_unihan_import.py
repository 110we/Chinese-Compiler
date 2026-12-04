import tempfile
import unittest
import zipfile
from pathlib import Path

from compiler.unihan_import import (
    UNIHAN_SOURCE,
    UNIHAN_VERSION,
    load_unihan,
    normalize_structure,
    write_import_report,
)


class UnihanImportTests(unittest.TestCase):
    def test_reads_only_supported_properties_and_keeps_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "Unihan_Readings.txt"
            source.write_text(
                "# comment\n"
                "U+4E00\tkDefinition\tone; a; an\n"
                "U+4E00\tkMandarin\tyī\n"
                "U+4E00\tkCantonese\tyat1\n"
                "U+4E00\tkTraditionalVariant\tU+58F9\n"
                "U+4E00\tkRSUnicode\t1.1\n"
                "U+4E00\tkTotalStrokes\t1 2\n"
                "U+4E00\tkIICore\tG\n"
                "U+4E00\tkIRG_GSource\tG0- yi\n"
                "not-a-codepoint\tkDefinition\tignored\n"
                "U+4E8C\tkDefinition\ttwo\n",
                encoding="utf-8",
            )
            records = load_unihan(source)

        self.assertEqual(set(records), {"U+4E00", "U+4E8C"})
        self.assertEqual(set(records["U+4E00"]), {"kDefinition", "kMandarin", "kCantonese", "kTraditionalVariant", "kRSUnicode", "kTotalStrokes", "kIICore"})
        item = records["U+4E00"]["kDefinition"][0]
        self.assertEqual(item["value"], "one; a; an")
        self.assertEqual(item["version"], UNIHAN_VERSION)
        self.assertEqual(item["source_url"], UNIHAN_SOURCE)
        structure = normalize_structure(records["U+4E00"])
        self.assertEqual(structure["radical_strokes"][0]["radical_number"], 1)
        self.assertEqual(structure["radical_strokes"][0]["residual_strokes"], 1)
        self.assertEqual([x["count"] for x in structure["total_strokes"]], [1, 2])
        self.assertEqual(structure["iicore"][0]["value"], "G")

    def test_parses_radical_variants_and_multiple_readings(self):
        properties = {"kRSUnicode":[{"value":"1'.2 85.3","source":"Unicode Unihan",
            "version":UNIHAN_VERSION,"source_url":UNIHAN_SOURCE,"property":"kRSUnicode"}]}
        parsed = normalize_structure(properties)["radical_strokes"]
        self.assertEqual(parsed[0]["radical_number"], 1)
        self.assertEqual(parsed[0]["variant_marker"], "'")
        self.assertEqual(parsed[0]["residual_strokes"], 2)
        self.assertEqual(parsed[1]["radical_number"], 85)
        self.assertEqual(parsed[1]["residual_strokes"], 3)

    def test_reads_unihan_text_files_from_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Unihan_DictionaryLikeData.txt").write_text(
                "U+4E09\tkDefinition\tthree\n", encoding="utf-8"
            )
            (root / "unrelated.txt").write_text(
                "U+4E09\tkDefinition\twrong\n", encoding="utf-8"
            )
            records = load_unihan(root)
        self.assertEqual(records["U+4E09"]["kDefinition"][0]["value"], "three")

    def test_reads_unihan_zip_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "Unihan.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr(
                    "Unihan/Unihan_Readings.txt",
                    "U+884C\tkMandarin\txíng\nU+884C\tkMandarin\tháng\n",
                )
                archive.writestr("README.txt", "not Unihan data")
            records = load_unihan(archive_path)
        values = [item["value"] for item in records["U+884C"]["kMandarin"]]
        self.assertEqual(values, ["xíng", "háng"])

    def test_import_report_is_sorted_jsonl(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "Unihan.txt"
            source.write_text(
                "U+884C\tkDefinition\tto go\nU+4E00\tkDefinition\tone\n",
                encoding="utf-8",
            )
            output = root / "report.jsonl"
            count = write_import_report(source, output)
            lines = output.read_text(encoding="utf-8").splitlines()
        self.assertEqual(count, 2)
        self.assertIn('"codepoint": "U+4E00"', lines[0])
        self.assertIn('"codepoint": "U+884C"', lines[1])


if __name__ == "__main__":
    unittest.main()
