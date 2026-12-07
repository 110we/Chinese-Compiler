import tempfile
import unittest
from pathlib import Path

from compiler.pronunciation import (
    PronunciationError,
    pronunciation_options,
    select_pronunciation,
)


class PronunciationTests(unittest.TestCase):
    def test_lists_all_registered_readings(self):
        options = pronunciation_options("行")
        self.assertEqual([item["pinyin"] for item in options], ["xíng", "háng"])

    def test_ambiguous_candidate_requires_explicit_choice(self):
        with self.assertRaises(PronunciationError):
            select_pronunciation("行")

    def test_selects_by_id_or_pinyin(self):
        self.assertEqual(select_pronunciation("行", "xing2")["pinyin"], "xíng")
        self.assertEqual(select_pronunciation("行", "háng")["id"], "hang2")

    def test_unknown_character_has_no_reading(self):
        with self.assertRaises(PronunciationError):
            select_pronunciation("龘", "long2")

    def test_invalid_choice_reports_error(self):
        with self.assertRaises(PronunciationError):
            select_pronunciation("行", "xíng2")


if __name__ == "__main__":
    unittest.main()
