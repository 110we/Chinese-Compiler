import unittest

from compiler.instruction_library import search_instruction, list_instructions


class InstructionLibraryTests(unittest.TestCase):
    def test_search_existing_keyword(self):
        entries = search_instruction("显示")
        self.assertTrue(entries)
        self.assertEqual(entries[0]["token"], "SHOW")
        self.assertIn("显示", entries[0]["example"])

    def test_search_natural_chinese_alias(self):
        entries = search_instruction("打印")
        self.assertTrue(any(item["token"] == "SHOW" for item in entries))

    def test_search_operator_by_plain_chinese_meaning(self):
        entries = search_instruction("加")
        self.assertTrue(any(item["word"] == "+" for item in entries))

    def test_search_registered_character(self):
        entries = search_instruction("行")
        self.assertTrue(entries)
        self.assertEqual(entries[0]["token"], "尚未定义为指令")
        self.assertIn("汉字本身不自动等于编程指令", entries[0]["child_explanation"])

    def test_search_unregistered_hanzi(self):
        entries = search_instruction("龘")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["word"], "龘")
        self.assertEqual(entries[0]["token"], "尚未定义为指令")
        self.assertEqual(entries[0]["status"], "未登记")
        self.assertEqual(entries[0]["codepoint"], "U+9F98")

    def test_search_by_pinyin_with_or_without_tone(self):
        self.assertTrue(any(item["word"] == "行" for item in search_instruction("xíng")))
        self.assertTrue(any(item["word"] == "行" for item in search_instruction("hang")))

    def test_list_contains_core_instructions(self):
        words = {item["word"] for item in list_instructions()}
        self.assertTrue({"变量", "显示", "若", "循环", "+", "=="}.issubset(words))


if __name__ == "__main__":
    unittest.main()
