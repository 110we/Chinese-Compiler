import unittest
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
    def test_list_contains_core_instructions(self):
        words={x["word"] for x in list_instructions()}
        self.assertTrue({"变量","显示","若","循环","+","=="}.issubset(words))

if __name__=="__main__": unittest.main()
