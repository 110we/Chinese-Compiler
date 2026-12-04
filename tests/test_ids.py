import unittest

from compiler.ids import parse_ids


class IdeographicDescriptionSequenceTests(unittest.TestCase):
    def test_parses_binary_and_trinary_prefix_operators(self):
        binary = parse_ids("⿰木本")
        self.assertEqual(binary["status"], "parsed_basic_grammar")
        self.assertEqual(binary["tree"]["value"], "⿰")
        self.assertEqual(binary["component_count"], 2)
        trinary = parse_ids("⿲木木木")
        self.assertEqual(trinary["tree"]["value"], "⿲")
        self.assertEqual(trinary["component_count"], 3)

    def test_preserves_approximation_marker_and_variation_selector(self):
        parsed = parse_ids("〾⿱木⽊")
        self.assertTrue(parsed["approximate"])
        self.assertEqual(parsed["status"], "parsed_basic_grammar")
        atom = parse_ids("木\U000E0100")
        self.assertEqual(atom["tree"]["value"], "木\U000E0100")

    def test_rejects_orphan_variation_selectors_and_whitespace(self):
        self.assertEqual(parse_ids("\\U000E0100")["reason"], "orphan_variation_selector")
        self.assertEqual(parse_ids("⿰木 本")["reason"], "whitespace_in_sequence")

    def test_marks_incomplete_and_trailing_sequences_unparsed(self):
        self.assertEqual(parse_ids("⿰木")["reason"], "missing_operand")
        self.assertEqual(parse_ids("木本")["reason"], "trailing_content")
        self.assertEqual(parse_ids("")["reason"], "empty_sequence")
        self.assertEqual(parse_ids("木" * 513)["reason"], "sequence_too_long")


if __name__ == "__main__":
    unittest.main()
