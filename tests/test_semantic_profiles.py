import json
import tempfile
import unittest
from pathlib import Path

from compiler.semantic_profiles import build_semantic_profiles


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
            self.assertEqual(profiles[0]["lexical_meanings"]["status"], "unreviewed")
            self.assertEqual(profiles[1]["pronunciation"]["status"], "registered_candidates")
            self.assertIsNone(profiles[2]["codegen"])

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


if __name__ == "__main__":
    unittest.main()
