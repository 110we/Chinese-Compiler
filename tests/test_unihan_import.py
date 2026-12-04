import tempfile
import unittest
import zipfile
from pathlib import Path

from compiler.unihan_import import (
    UNIHAN_SOURCE,
    UNIHAN_VERSION,
    load_unihan,
    normalize_structure,
    load_usource_ids,
    normalize_variant_relations,
    normalize_reference_data,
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
                "U+4E00\tkCangjie\t一弓人\n"
                "U+4E00\tkFourCornerCode\t1000.0\n"
                "U+4E00\tkFrequency\t1\n"
                "U+4E00\tkGradeLevel\t1\n"
                "U+4E00\tkPhonetic\t一\n"
                "U+4E00\tkIRG_GSource\tG0- yi\n"
                "not-a-codepoint\tkDefinition\tignored\n"
                "U+4E8C\tkDefinition\ttwo\n",
                encoding="utf-8",
            )
            records = load_unihan(source)

        self.assertEqual(set(records), {"U+4E00", "U+4E8C"})
        self.assertEqual(set(records["U+4E00"]), {"kDefinition", "kMandarin", "kCantonese", "kTraditionalVariant", "kRSUnicode", "kTotalStrokes", "kIICore", "kCangjie", "kFourCornerCode", "kFrequency", "kGradeLevel", "kPhonetic"})
        item = records["U+4E00"]["kDefinition"][0]
        self.assertEqual(item["value"], "one; a; an")
        self.assertEqual(item["version"], UNIHAN_VERSION)
        self.assertEqual(item["source_url"], UNIHAN_SOURCE)
        structure = normalize_structure(records["U+4E00"])
        self.assertEqual(structure["radical_strokes"][0]["radical_number"], 1)
        self.assertEqual(structure["radical_strokes"][0]["residual_strokes"], 1)
        self.assertEqual([x["count"] for x in structure["total_strokes"]], [1, 2])
        self.assertEqual(structure["iicore"][0]["value"], "G")

    def test_normalizes_unihan_reference_codes_and_numeric_levels(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "Unihan_DictionaryLikeData.txt"
            source.write_text(
                "U+4E00\tkCangjie\t一弓人\n"
                "U+4E00\tkFourCornerCode\t1000.0\n"
                "U+4E00\tkFrequency\t1\n"
                "U+4E00\tkGradeLevel\t1\n"
                "U+4E00\tkPhonetic\t一\n",
                encoding="utf-8",
            )
            properties = load_unihan(source)["U+4E00"]
        normalized = normalize_reference_data(properties)
        self.assertEqual(normalized["kCangjie"][0]["value"], "一弓人")
        self.assertEqual(normalized["kFourCornerCode"][0]["raw_value"], "1000.0")
        self.assertEqual(normalized["kFrequency"][0]["value"], 1)
        self.assertEqual(normalized["kGradeLevel"][0]["value"], 1)
        self.assertEqual(normalized["kPhonetic"][0]["value"], "一")

    def test_rejects_non_scalar_unihan_codepoints(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "Unihan_Readings.txt"
            source.write_text("U+110000\tkDefinition\tinvalid\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "有效 Unicode 标量值"):
                load_unihan(source)

    def test_parses_radical_variants_and_multiple_readings(self):
        properties = {"kRSUnicode":[{"value":"1'.2 85.3","source":"Unicode Unihan",
            "version":UNIHAN_VERSION,"source_url":UNIHAN_SOURCE,"property":"kRSUnicode"}]}
        parsed = normalize_structure(properties)["radical_strokes"]
        self.assertEqual(parsed[0]["radical_number"], 1)
        self.assertEqual(parsed[0]["variant_marker"], "'")
        self.assertEqual(parsed[0]["residual_strokes"], 2)
        self.assertEqual(parsed[1]["radical_number"], 85)
        self.assertEqual(parsed[1]["residual_strokes"], 3)


    def test_normalizes_variant_targets_without_losing_raw_relation(self):
        properties = {
            "kTraditionalVariant": [{
                "value": "U+58F9 U+58F9<kMatthews>",
                "source": "Unicode Unihan",
                "version": UNIHAN_VERSION,
                "source_url": UNIHAN_SOURCE,
                "property": "kTraditionalVariant",
            }]
        }
        parsed = normalize_variant_relations(properties)
        self.assertEqual(
            [item["target_codepoint"] for item in parsed["kTraditionalVariant"]],
            ["U+58F9", "U+58F9"],
        )
        self.assertEqual(parsed["kTraditionalVariant"][1]["raw_token"], "U+58F9<kMatthews>")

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

    def test_reads_nested_unihan_directory_and_utf8_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "Unihan"
            nested.mkdir()
            (nested / "Unihan_Readings.txt").write_text(
                "\ufeffU+4E00\tkMandarin\tyī\n",
                encoding="utf-8",
            )
            records = load_unihan(root)
        self.assertEqual(records["U+4E00"]["kMandarin"][0]["value"], "yī")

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

    def test_imports_uax45_ids_and_skips_unencoded_records(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "USourceData.txt"
            source.write_text(
                "# fixture\nUTC-00001;ExtB;U+20094;4.3;;⿰木本;ABC2;;5;3\n"
                "UTC-00002;NoAction;;12.8;;⿳丷人一;DYC;;;2\n",
                encoding="utf-8",
            )
            records = load_usource_ids(source)
            self.assertEqual(list(records), ["U+20094"])
            item = records["U+20094"][0]
            self.assertEqual(item["u_source_id"], "UTC-00001")
            self.assertEqual(item["ids"], "⿰木本")
            self.assertEqual(item["version"], "18.0.0")

    def test_maps_multiple_codepoints_from_one_u_source_record(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "USourceData.txt"
            source.write_text(
                "UTC-00003;ExtB;U+3696 U+209F5 U+21605;4.3;;⿰木本;ABC2;;5;3\n",
                encoding="utf-8",
            )
            records = load_usource_ids(source)
        self.assertEqual(set(records), {"U+3696", "U+209F5", "U+21605"})
        for codepoint, items in records.items():
            self.assertEqual(items[0]["codepoint"], codepoint)
            self.assertEqual(items[0]["source_codepoints"], ["U+3696", "U+209F5", "U+21605"])

    def test_preserves_rejected_records_linked_to_another_u_source_id(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "USourceData.txt"
            source.write_text(
                "UTC-03214;ExtJ;U+33143;162.36;;⿺辶⿳⿲日日日⿲日日日⿲日日日;ABC2;;39;2\n"
                "UTC-03220;Rejected;UTC-03214;162.35;;⿺辶⿳⿲日日日⿲日日日⿲日日巾;ABC2;;38;2\n",
                encoding="utf-8",
            )
            records = load_usource_ids(source)
        self.assertEqual(len(records["U+33143"]), 2)
        related = records["U+33143"][1]
        self.assertEqual(related["relation_type"], "related_to_u_source_id")
        self.assertEqual(related["related_u_source_id"], "UTC-03214")
        self.assertEqual(related["status"], "Rejected")

    def test_marks_variant_status_as_related_not_canonical_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "USourceData.txt"
            source.write_text(
                "UTC-00088;Variant;U+6291;64.6;;⿰扌𢑏;ABC2;;7;3\n",
                encoding="utf-8",
            )
            records = load_usource_ids(source)
        record = records["U+6291"][0]
        self.assertEqual(record["relation_type"], "related_to_codepoint")
        self.assertEqual(record["related_codepoint"], "U+6291")
        self.assertEqual(record["status"], "Variant")

    def test_preserves_unresolved_u_source_id_references(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "USourceData.txt"
            source.write_text(
                "UTC-00262;UTC-02641;;50.11;;⿱執巾;ABC2;;9;4\n",
                encoding="utf-8",
            )
            records = load_usource_ids(source)
        unresolved = records["@unresolved"]
        self.assertEqual(len(unresolved), 1)
        self.assertEqual(unresolved[0]["u_source_id"], "UTC-00262")
        self.assertEqual(unresolved[0]["related_u_source_id"], "UTC-02641")
        self.assertEqual(unresolved[0]["relation_type"], "unresolved_u_source_reference")

    def test_rejects_malformed_u_source_row(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "USourceData.txt"
            source.write_text("UTC-00001;ExtB;U+20094\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_usource_ids(source)



    def test_rejects_invalid_u_source_identifiers(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "USourceData.txt"
            source.write_text(
                "BAD-00001;ExtB;U+20094;4.3;;⿰木本;ABC2;;5;3\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "编号无效"):
                load_usource_ids(source)

    def test_rejects_non_scalar_u_source_codepoints(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "USourceData.txt"
            source.write_text(
                "UTC-00001;ExtB;U+110000;4.3;;⿰木本;ABC2;;5;3\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "有效 Unicode 标量值"):
                load_usource_ids(source)


if __name__ == "__main__":
    unittest.main()
