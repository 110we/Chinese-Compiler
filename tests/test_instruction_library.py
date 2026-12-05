import unittest
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from compiler.instruction_library import search_instruction, list_instructions

class InstructionLibraryTests(unittest.TestCase):
    def test_keyword_has_full_learning_card(self):
        item=search_instruction("显示")[0]
        self.assertEqual(item["pinyin"],"xiǎn shì")
        self.assertIn("输出表达式",item["programming_meaning"])
        self.assertEqual(item["how_to_write"],"显示(表达式)")
        self.assertEqual(len(item["character_breakdown"]),2)
    def test_single_character_has_pronunciation_and_lexical_meaning(self):
        item=search_instruction("显")[0]
        self.assertIn("xiǎn",item["pinyin"])
        self.assertIn("显现",item["character_meaning"])
        self.assertIn("输出",item["programming_meaning"])
    def test_ambiguous_character_semantics_are_not_active(self):
        item=search_instruction("行")[0]
        self.assertIn("xíng",item["pinyin"]); self.assertIn("háng",item["pinyin"])
        self.assertIn("候选",item["programming_semantics"])
        self.assertTrue(item["programming_options"])
    def test_unregistered_hanzi_is_explicit(self):
        item=search_instruction("龘")[0]
        self.assertEqual(item["programming_semantics"],"未登记")
        self.assertEqual(item["status"],"未登记")
        self.assertEqual(item["codepoint"],"U+9F98")
    def test_pinyin_search(self):
        self.assertTrue(any(x["word"]=="显示" for x in search_instruction("xiǎn shì")))
        self.assertTrue(any(x["word"]=="行" for x in search_instruction("hang")))
    def test_operator_meaning_search(self):
        self.assertTrue(any(x["word"]=="+" for x in search_instruction("加")))

    def test_imported_semantic_profile_enriches_character_lookup(self):
        profile = {
            "character": "龘",
            "pronunciation": {"options": [{"value": "da2"}], "source": "test-unihan"},
            "lexical_meanings": {
                "external_glosses": [{"value": "龙行的样子"}],
                "dictionary_glosses": [],
            },
            "composition": {"dictionary_entries": [{"simplified": "龘", "pinyin": "da2"}]},
        }
        with tempfile.TemporaryDirectory() as directory:
            profile_path = Path(directory) / "semantic-profiles.jsonl"
            profile_path.write_text(json.dumps(profile, ensure_ascii=False) + "\n", encoding="utf-8")
            with patch.dict(os.environ, {"CHINESE_COMPILER_SEMANTIC_PROFILES": str(profile_path)}):
                item = search_instruction("龘")[0]
                self.assertIn("da2", item["pinyin"])
                self.assertIn("龙行的样子", item["external_meanings"][0]["value"])
                self.assertIn("常用字义资料尚未收录", item["character_meaning"])
                self.assertEqual(item["dictionary_entries"][0]["simplified"], "龘")
                self.assertEqual(item["programming_semantics"], "未登记")

    def test_imported_profile_pinyin_is_searchable(self):
        profile = {
            "character": "龘",
            "pronunciation": {"options": [{"value": "da2"}]},
            "lexical_meanings": {"external_glosses": []},
            "composition": {"dictionary_entries": []},
        }
        with tempfile.TemporaryDirectory() as directory:
            profile_path = Path(directory) / "semantic-profiles.jsonl"
            profile_path.write_text(json.dumps(profile, ensure_ascii=False) + "\n", encoding="utf-8")
            with patch.dict(os.environ, {"CHINESE_COMPILER_SEMANTIC_PROFILES": str(profile_path)}):
                self.assertTrue(any(x["word"] == "龘" for x in search_instruction("da2")))


    def test_imported_dictionary_word_is_searchable(self):
        profile = {
            "character": "龘",
            "pronunciation": {"options": [{"value": "da2"}]},
            "lexical_meanings": {"external_glosses": []},
            "composition": {"dictionary_entries": [{
                "entry_id": "test-word",
                "simplified": "龘龙",
                "traditional": "龘龍",
                "pinyin": "da2 long2",
                "definitions": ["虚构测试词条释义"],
                "source": "CC-CEDICT",
            }]},
        }
        with tempfile.TemporaryDirectory() as directory:
            profile_path = Path(directory) / "semantic-profiles.jsonl"
            profile_path.write_text(json.dumps(profile, ensure_ascii=False) + "\n", encoding="utf-8")
            with patch.dict(os.environ, {"CHINESE_COMPILER_SEMANTIC_PROFILES": str(profile_path)}):
                item = search_instruction("龘龙")[0]
                self.assertEqual(item["kind"], "词典词条")
                self.assertIn("da2 long2", item["pinyin"])
                self.assertIn("虚构测试词条释义", item["dictionary_meanings"])
                self.assertIn("不是编程指令", item["programming_semantics"])


    def test_profile_pinyin_uses_mandarin_and_dictionary_readings_only(self):
        profile = {
            "character": "龘",
            "pronunciation": {
                "options": [
                    {"value": "da2", "property": "kMandarin"},
                    {"value": "daat6", "property": "kCantonese"},
                    {"value": "74806.090:dá", "property": "kHanyuPinyin"},
                ]
            },
            "lexical_meanings": {
                "dictionary_glosses": [{"pinyin": "da2", "definitions": ["龙行的样子"]}],
                "external_glosses": [],
            },
            "composition": {"dictionary_entries": [], "word_readings": []},
        }
        with tempfile.TemporaryDirectory() as directory:
            profile_path = Path(directory) / "semantic-profiles.jsonl"
            profile_path.write_text(json.dumps(profile, ensure_ascii=False) + "\n", encoding="utf-8")
            with patch.dict(os.environ, {"CHINESE_COMPILER_SEMANTIC_PROFILES": str(profile_path)}):
                item = search_instruction("龘")[0]
                self.assertIn("da2", item["pinyin"])
                self.assertNotIn("daat6", item["pinyin"])
                self.assertIn("dá", item["pinyin"])

    def test_imported_cedict_reading_is_searchable_by_pinyin(self):
        profile = {
            "character": "龘",
            "pronunciation": {"options": []},
            "lexical_meanings": {
                "dictionary_glosses": [{"pinyin": "da2", "definitions": ["龙行的样子"]}],
                "external_glosses": [],
            },
            "composition": {"dictionary_entries": [], "word_readings": []},
        }
        with tempfile.TemporaryDirectory() as directory:
            profile_path = Path(directory) / "semantic-profiles.jsonl"
            profile_path.write_text(json.dumps(profile, ensure_ascii=False) + "\n", encoding="utf-8")
            with patch.dict(os.environ, {"CHINESE_COMPILER_SEMANTIC_PROFILES": str(profile_path)}):
                self.assertTrue(any(x["word"] == "龘" for x in search_instruction("da2")))


    def test_unihan_english_gloss_is_not_mislabeled_as_chinese_meaning(self):
        profile = {
            "character": "龘",
            "pronunciation": {"options": [{"value": "dá", "property": "kMandarin"}]},
            "lexical_meanings": {
                "external_glosses": [{
                    "value": "the appearance of a dragon walking",
                    "source": "Unicode Unihan",
                    "property": "kDefinition",
                }],
                "dictionary_glosses": [],
                "options": [],
            },
            "composition": {"dictionary_entries": [], "word_readings": []},
        }
        with tempfile.TemporaryDirectory() as directory:
            profile_path = Path(directory) / "semantic-profiles.jsonl"
            profile_path.write_text(json.dumps(profile, ensure_ascii=False) + "\n", encoding="utf-8")
            with patch.dict(os.environ, {"CHINESE_COMPILER_SEMANTIC_PROFILES": str(profile_path)}):
                item = search_instruction("龘")[0]
                self.assertIn("常用字义资料尚未收录", item["character_meaning"])
                self.assertEqual(item["external_meanings"][0]["source"], "Unicode Unihan")
                self.assertIn("the appearance of a dragon walking", item["external_meanings"][0]["value"])

    def test_list_contains_core_instructions(self):
        words={x["word"] for x in list_instructions()}
        self.assertTrue({"变量","显示","若","循环","+","=="}.issubset(words))

if __name__=="__main__": unittest.main()
