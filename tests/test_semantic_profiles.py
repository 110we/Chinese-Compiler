import json
import tempfile
import unittest
from pathlib import Path

from compiler.semantic_profiles import build_semantic_profiles
from compiler.unihan_import import load_unihan


class SemanticProfileTests(unittest.TestCase):
    def test_builds_one_structured_profile_per_character(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("一\n行\n龘\n", encoding="utf-8")
            output = root / "profiles.jsonl"
            count = build_semantic_profiles(output, corpus)
            profiles = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(count, 3)
            self.assertEqual([p["character"] for p in profiles], ["一", "行", "龘"])
            self.assertEqual(profiles[0]["symbol_id"], "HZ_4E00")
            self.assertEqual(profiles[0]["encoding"]["standard"], "HZID")
            self.assertEqual(profiles[0]["encoding"]["value"], "HZ_4E00")
            self.assertEqual(profiles[0]["lexical_meanings"]["status"], "unreviewed")
            self.assertEqual(profiles[0]["unicode_knowledge"]["status"], "unreviewed")
            self.assertEqual(profiles[1]["pronunciation"]["status"], "registered_candidates")
            self.assertIsNone(profiles[2]["codegen"])
            self.assertEqual(profiles[2]["zhss"]["status"], "unassigned")
            self.assertEqual(profiles[2]["zhss"]["semantic_slot"], "ZHSS.CHAR.U+9F98")
            self.assertEqual(profiles[1]["zhss"]["status"], "ambiguous")
            self.assertTrue(profiles[1]["zhss"]["requires_explicit_choice"])

    def test_imports_unihan_glosses_and_readings_with_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "Unihan_Readings.txt"
            source.write_text(
                "U+4E00\tkDefinition\tone; a; an\n"
                "U+4E00\tkMandarin\tyī\n"
                "U+4E00\tkTraditionalVariant\tU+58F9\n"
                "U+4E00\tkRSUnicode\t1.1\n"
                "U+4E00\tkCangjie\t一弓人\n"
                "U+4E00\tkFrequency\t1\n"
                "U+4E00\tkGradeLevel\t1\n",
                encoding="utf-8",
            )
            records = load_unihan(source)
            self.assertEqual(records["U+4E00"]["kDefinition"][0]["value"], "one; a; an")
            self.assertEqual(records["U+4E00"]["kMandarin"][0]["version"], "18.0.0")
            corpus = root / "hanzi.txt"
            corpus.write_text("一\n", encoding="utf-8")
            output = root / "profiles.jsonl"
            build_semantic_profiles(output, corpus, unihan_path=source)
            profile = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(profile["lexical_meanings"]["external_glosses"][0]["value"], "one; a; an")
            self.assertEqual(profile["pronunciation"]["options"][-1]["value"], "yī")
            self.assertEqual(profile["programming_semantics"]["status"], "unassigned")
            self.assertEqual(profile["zhss"]["status"], "unassigned")
            self.assertEqual(profile["zhss"]["semantic_slot"], "ZHSS.CHAR.U+4E00")
            self.assertEqual(profile["unicode_knowledge"]["status"], "registered")
            self.assertEqual(profile["unicode_knowledge"]["variant_relations"]["kTraditionalVariant"][0]["value"], "U+58F9")
            self.assertEqual(profile["unicode_knowledge"]["normalized_variant_relations"]["kTraditionalVariant"][0]["target_codepoint"], "U+58F9")
            self.assertEqual(profile["unicode_knowledge"]["structure"]["kRSUnicode"][0]["value"], "1.1")
            self.assertEqual(profile["unicode_knowledge"]["reference_data"]["kCangjie"][0]["value"], "一弓人")
            self.assertEqual(profile["unicode_knowledge"]["normalized_reference_data"]["kFrequency"][0]["value"], 1)
            self.assertEqual(profile["unicode_knowledge"]["normalized_reference_data"]["kGradeLevel"][0]["value"], 1)
            normalized = profile["unicode_knowledge"]["normalized_structure"]["radical_strokes"][0]
            self.assertEqual(normalized["radical_number"], 1)
            self.assertEqual(normalized["residual_strokes"], 1)

    def test_links_imported_words_back_to_each_character_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("中\n国\n行\n", encoding="utf-8")
            lexicon = root / "cedict.jsonl"
            lexicon.write_text(
                json.dumps({"entry_id": "CEDICT_TEST", "simplified": "中国", "traditional": "中國", "pinyin": "Zhong1 guo2", "syllables": ["Zhong1", "guo2"], "definitions": ["China", "Middle Kingdom"], "source": "CC-CEDICT", "source_release": "2026-12-02", "license": "CC BY-SA 4.0"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            output = root / "profiles.jsonl"
            build_semantic_profiles(output, corpus, lexicon_path=lexicon)
            profiles = {p["character"]: p for p in map(json.loads, output.read_text(encoding="utf-8").splitlines())}
            self.assertEqual(profiles["中"]["composition"]["word_entries"], ["中国", "中國"])
            linked = profiles["中"]["composition"]["dictionary_entries"]
            self.assertEqual(len(linked), 1)
            self.assertEqual(linked[0]["pinyin"], "Zhong1 guo2")
            self.assertEqual(linked[0]["definitions"], ["China", "Middle Kingdom"])
            self.assertEqual(linked[0]["license"], "CC BY-SA 4.0")
            self.assertEqual(profiles["中"]["lexical_meanings"]["dictionary_glosses"], [])
            self.assertEqual(profiles["国"]["lexical_meanings"]["dictionary_glosses"], [])
            self.assertEqual(profiles["国"]["composition"]["status"], "registered")
            self.assertEqual(profiles["行"]["composition"]["status"], "unreviewed")

    def test_links_word_level_readings_to_character_positions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("行\n", encoding="utf-8")
            lexicon = root / "cedict.jsonl"
            rows = [
                {"entry_id":"CEDICT_XING","simplified":"行","traditional":"行","pinyin":"xing2","syllables":["xing2"],"definitions":["walk"],"source":"CC-CEDICT","source_url":"https://example.test/dict","source_release":"test","license":"CC BY-SA 4.0","license_url":"https://creativecommons.org/licenses/by-sa/4.0/"},
                {"entry_id":"CEDICT_HANG","simplified":"行","traditional":"行","pinyin":"hang2","syllables":["hang2"],"definitions":["row"],"source":"CC-CEDICT","source_url":"https://example.test/dict","source_release":"test","license":"CC BY-SA 4.0","license_url":"https://creativecommons.org/licenses/by-sa/4.0/"},
            ]
            lexicon.write_text("".join(json.dumps(row, ensure_ascii=False)+"\n" for row in rows), encoding="utf-8")
            output = root / "profiles.jsonl"
            build_semantic_profiles(output, corpus, lexicon_path=lexicon)
            profile = json.loads(output.read_text(encoding="utf-8"))
            composition = profile["composition"]
            self.assertEqual(composition["word_reading_status"], "ambiguous")
            dictionary_glosses = profile["lexical_meanings"]["dictionary_glosses"]
            self.assertEqual({item["pinyin"] for item in dictionary_glosses}, {"xing2", "hang2"})
            self.assertEqual({item["license"] for item in dictionary_glosses}, {"CC BY-SA 4.0"})
            self.assertTrue(composition["requires_context_for_reading"])
            self.assertEqual({item["syllable"] for item in composition["word_readings"]}, {"xing2", "hang2"})
            self.assertTrue(all(item["alignment_status"] == "aligned_by_character_position" for item in composition["word_readings"]))
            self.assertTrue(all(item["position"] == 0 for item in composition["word_readings"]))

    def test_preserves_dictionary_candidates_without_entry_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("行\n", encoding="utf-8")
            lexicon = root / "cedict.jsonl"
            rows = [
                {"simplified": "行", "traditional": "行", "pinyin": "xing2",
                 "syllables": ["xing2"], "definitions": ["to walk"],
                 "source": "test", "license": "CC BY-SA 4.0"},
                {"simplified": "行", "traditional": "行", "pinyin": "hang2",
                 "syllables": ["hang2"], "definitions": ["row"],
                 "source": "test", "license": "CC BY-SA 4.0"},
            ]
            lexicon.write_text(
                "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
                encoding="utf-8",
            )
            output = root / "profiles.jsonl"
            build_semantic_profiles(output, corpus, lexicon_path=lexicon)
            profile = json.loads(output.read_text(encoding="utf-8"))
            composition = profile["composition"]
            self.assertEqual(len(composition["word_readings"]), 2)
            self.assertEqual(len(composition["dictionary_entries"]), 2)
            self.assertEqual(
                {item["pinyin"] for item in profile["lexical_meanings"]["dictionary_glosses"]},
                {"xing2", "hang2"},
            )
            self.assertEqual(composition["word_reading_status"], "ambiguous")

    def test_related_u_source_records_are_not_parsed_as_canonical_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("抑\n", encoding="utf-8")
            usource = root / "USourceData.txt"
            usource.write_text(
                "UTC-00088;Variant;U+6291;64.6;;⿰扌𢑏;ABC2;;7;3\n",
                encoding="utf-8",
            )
            output = root / "profiles.jsonl"
            build_semantic_profiles(output, corpus, usource_path=usource)
            profile = json.loads(output.read_text(encoding="utf-8"))
        item = profile["unicode_knowledge"]["ideographic_description_sequences"][0]
        self.assertEqual(item["relation_type"], "related_to_codepoint")
        self.assertEqual(item["parsed_structure"]["status"], "unparsed")
        self.assertEqual(item["parsed_structure"]["reason"], "related_source_entry")

    def test_does_not_invent_programming_semantics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("龘\n", encoding="utf-8")
            output = root / "profiles.jsonl"
            build_semantic_profiles(output, corpus)
            profile = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(profile["programming_semantics"]["status"], "unassigned")
            self.assertEqual(profile["programming_semantics"]["options"], [])
            self.assertTrue(profile["review"]["requires_dictionary_evidence"])

    def test_links_uax45_ids_to_encoded_character(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "hanzi.txt"
            corpus.write_text("𠂔\n", encoding="utf-8")
            usource = root / "USourceData.txt"
            usource.write_text("UTC-00005;ExtB;U+20094;4.3;;𠂔;ABC2;;5;3\n", encoding="utf-8")
            output = root / "profiles.jsonl"
            build_semantic_profiles(output, corpus, usource_path=usource)
            profile = json.loads(output.read_text(encoding="utf-8"))
            ids = profile["unicode_knowledge"]["ideographic_description_sequences"]
            self.assertEqual(ids[0]["ids"], "𠂔")
            self.assertEqual(ids[0]["u_source_id"], "UTC-00005")
            self.assertEqual(ids[0]["parsed_structure"]["status"], "parsed_basic_grammar")
            self.assertEqual(ids[0]["parsed_structure"]["component_count"], 1)
            self.assertEqual(profile["unicode_knowledge"]["status"], "registered")


if __name__ == "__main__":
    unittest.main()
