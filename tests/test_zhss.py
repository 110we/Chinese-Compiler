import unittest

from compiler.zhss import (
    ZHSSRegistryError,
    list_zhss,
    load_zhss_registry,
    query_zhss,
    validate_zhss_registry,
)


class ZHSSTests(unittest.TestCase):
    def test_loads_project_defined_core_semantics(self):
        registry = load_zhss_registry()
        self.assertEqual(registry["standard"], "ZHSS")
        self.assertGreaterEqual(len(registry["entries"]), 20)
        self.assertTrue(all(x["origin"] == "ZHSS_PROJECT_DEFINED" for x in registry["entries"]))

    def test_ambiguous_character_requires_explicit_choice(self):
        result = query_zhss("行")
        self.assertEqual(result["status"], "ambiguous")
        self.assertTrue(result["requires_explicit_choice"])
        selected = query_zhss("行", choice="ZHSS.AMBIGUOUS.EXECUTE")
        self.assertEqual(selected["options"][0]["label_zh"], "行：执行")

    def test_unknown_character_is_not_guessed(self):
        self.assertEqual(query_zhss("龘")["status"], "unassigned")

    def test_query_rejects_non_character_inputs(self):
        for value in (None, 1, "", "中文", "\ud800"):
            with self.subTest(value=value):
                with self.assertRaises(ZHSSRegistryError):
                    query_zhss(value)

    def test_lists_by_status(self):
        self.assertTrue(list_zhss("draft"))
        self.assertTrue(all(x["status"] == "draft" for x in list_zhss("draft")))

    def test_duplicate_semantic_ids_are_rejected(self):
        registry = load_zhss_registry()
        registry["entries"].append(dict(registry["entries"][0]))
        with self.assertRaisesRegex(ZHSSRegistryError, "semantic_id 重复"):
            validate_zhss_registry(registry)

    def test_non_active_entry_cannot_have_codegen(self):
        registry = load_zhss_registry()
        registry["entries"][0]["codegen"] = {"target": "ZHBC", "opcode": "ADD", "status": "active"}
        with self.assertRaises(ZHSSRegistryError):
            validate_zhss_registry(registry)

    def test_active_entry_requires_codegen(self):
        registry = load_zhss_registry()
        registry["entries"][0]["status"] = "active"
        with self.assertRaises(ZHSSRegistryError):
            validate_zhss_registry(registry)

    def test_unsupported_opcode_is_rejected(self):
        registry = load_zhss_registry()
        registry["entries"][0]["status"] = "active"
        registry["entries"][0]["codegen"] = {"target": "ZHBC", "opcode": "MAGIC", "status": "active"}
        with self.assertRaises(ZHSSRegistryError):
            validate_zhss_registry(registry)

    def test_new_arithmetic_opcodes_are_accepted(self):
        for opcode in ("SUB", "MUL", "DIV", "MOD", "NEG", "MAKE_LIST", "GET_INDEX", "SET_INDEX"):
            registry = load_zhss_registry()
            registry["entries"][0]["status"] = "active"
            registry["entries"][0]["codegen"] = {
                "target": "ZHBC", "opcode": opcode, "status": "active"
            }
            validate_zhss_registry(registry)

    def test_unhashable_status_returns_registry_error(self):
        registry = load_zhss_registry()
        registry["entries"][0]["status"] = []
        with self.assertRaisesRegex(ZHSSRegistryError, "status 无效"):
            validate_zhss_registry(registry)

    def test_non_object_codegen_returns_registry_error(self):
        registry = load_zhss_registry()
        registry["entries"][0]["status"] = "active"
        registry["entries"][0]["codegen"] = []
        with self.assertRaisesRegex(ZHSSRegistryError, "codegen 必须是对象"):
            validate_zhss_registry(registry)

    def test_invalid_selection_policy_returns_registry_error(self):
        registry = load_zhss_registry()
        registry["entries"][0]["selection_policy"] = []
        with self.assertRaisesRegex(ZHSSRegistryError, "selection_policy 无效"):
            validate_zhss_registry(registry)

    def test_surrogate_character_is_rejected(self):
        registry = load_zhss_registry()
        registry["entries"][0]["character"] = "\ud800"
        registry["entries"][0]["symbol_id"] = "HZ_D800"
        with self.assertRaisesRegex(ZHSSRegistryError, "有效 Unicode 字符"):
            validate_zhss_registry(registry)


if __name__ == "__main__":
    unittest.main()
