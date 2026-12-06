import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).parents[1] / "compiler" / "chinese_compiler.py"
SPEC = importlib.util.spec_from_file_location("chinese_compiler", MODULE_PATH)
compiler = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = compiler
SPEC.loader.exec_module(compiler)


class CompilerTests(unittest.TestCase):
    def test_natural_chinese_comparison_words_support_all_relations(self):
        cases = {
            "等于": "==", "不等于": "!=", "小于": "<",
            "小于等于": "<=", "大于": ">", "大于等于": ">=",
        }
        for word, symbol in cases.items():
            with self.subTest(operator=word):
                normalized = compiler.normalize_natural_syntax(
                    f"如果 左 {word} 右 {{\n"
                )
                self.assertIn(f"左 {symbol} 右", normalized)

    def test_compile_display(self):
        result = compiler.compile_source('显示("你好")')
        self.assertIn('__zh_builtins.print(\'你好\')', result)

    def test_compile_variable_and_concat(self):
        result = compiler.compile_source('变量 名称 = "世界"\n显示("你好，" + 名称)')
        self.assertIn("名称 = '世界'", result)
        self.assertIn("__zh_builtins.print(('你好，' + 名称))", result)

    def test_null_literal_has_ast_type_and_compiles(self):
        ast = compiler.Parser(compiler.tokenize("显示(空)")).parse()
        self.assertEqual(ast[0].children[0].kind, "null")
        compiler.check_types(ast)
        self.assertEqual(ast[0].children[0].inferred_type, "null")
        generated = compiler.compile_source("显示(空)")
        self.assertIn("__zh_builtins.print(None)", generated)

    def test_null_only_supports_equality_comparison(self):
        compiler.compile_source("显示(空 == 空)")
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("显示(空 < 空)")

    def test_list_literal_index_and_assignment_compile(self):
        source = "变量 数组 = [1, 2, 3]\n数组[1] = 8\n显示(数组[1])"
        generated = compiler.compile_source(source)
        compile(generated, "<zhong>", "exec")
        self.assertIn("数组 = [1, 2, 3]", generated)
        self.assertIn("数组[1] = 8", generated)
        self.assertIn("__zh_builtins.print(数组[1])", generated)

    def test_list_ast_has_stable_type_ids(self):
        ast = compiler.Parser(compiler.tokenize("变量 数组 = [[1], [2]]")).parse()
        self.assertEqual(ast[0].children[0].node_type_id, "ZHAST.EXPR.LIST")
        compiler.check_types(ast)
        self.assertEqual(ast[0].inferred_type, "list[list[integer]]")

    def test_list_rejects_mixed_element_types(self):
        with self.assertRaisesRegex(compiler.CompileError, "列表元素类型必须一致"):
            compiler.compile_source('变量 数组 = [1, "二"]')

    def test_indexing_non_list_is_rejected(self):
        with self.assertRaisesRegex(compiler.CompileError, "索引操作只支持列表"):
            compiler.compile_source('变量 数字 = 1\n显示(数字[0])')

    def test_loop_control_keywords_compile(self):
        source = "循环 (假) {\n继续\n跳出\n}"
        generated = compiler.compile_source(source)
        compile(generated, "<zhong>", "exec")
        self.assertIn("continue", generated)
        self.assertIn("break", generated)

    def test_loop_control_outside_loop_is_rejected(self):
        for source in ("跳出", "继续"):
            with self.assertRaises(compiler.CompileError):
                compiler.compile_source(source)

    def test_undefined_variable(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("显示(不存在)")
    def test_grouped_expression(self):
        result = compiler.compile_source('显示(("甲" + "乙"))')
        self.assertIn("__zh_builtins.print(('甲' + '乙'))", result)

    def test_python_backend_respects_arithmetic_precedence(self):
        result = compiler.compile_source("显示(2 + 3 * 4)")
        self.assertIn("__zh_builtins.print((2 + (3 * 4)))", result)

    def test_ast_nodes_receive_stable_ids_and_type_ids(self):
        first = compiler.Parser(compiler.tokenize('变量 数 = 2 + 3\n显示(数)')).parse()
        second = compiler.Parser(compiler.tokenize('变量 数 = 2 + 3\n显示(数)')).parse()
        self.assertEqual([n.node_id for n in first], [n.node_id for n in second])
        self.assertEqual(first[0].node_type_id, "ZHAST.STMT.ASSIGN")
        self.assertEqual(first[0].children[0].node_type_id, "ZHAST.EXPR.ADD")
        compiler.check_types(first)
        self.assertEqual(first[0].inferred_type, "integer")
        self.assertEqual(first[0].children[0].inferred_type, "integer")

    def test_modulo_expression_compiles_to_python(self):
        generated = compiler.compile_source("显示(17 % 5)")
        self.assertIn("__zh_builtins.print((17 % 5))", generated)

    def test_static_type_checker_rejects_string_modulo(self):
        with self.assertRaisesRegex(compiler.CompileError, "算术运算只支持数字"):
            compiler.compile_source('显示("甲" % 2)')

    def test_static_type_checker_rejects_string_subtraction(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source('显示("甲" - "乙")')

    def test_static_type_checker_rejects_mixed_addition(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source('显示("甲" + 1)')

    def test_static_type_checker_accepts_numeric_and_string_addition(self):
        compiler.compile_source('显示(1 + 2)\n显示("甲" + "乙")')

    def test_control_flow_function_ast_ids(self):
        source = '函数 加一(x) {\n返回 x + 1\n}\n若 (真) {\n显示(加一(2))\n} 否则 {\n显示(0)\n}'
        ast = compiler.Parser(compiler.tokenize(source)).parse()
        self.assertEqual(ast[0].node_type_id, "ZHAST.DECL.FUNCTION")
        self.assertEqual(ast[1].node_type_id, "ZHAST.STMT.IF")
        self.assertEqual(ast[0].extra["body"][-1].node_type_id, "ZHAST.STMT.RETURN")

    def test_python_backend_compiles_control_flow_and_functions(self):
        source = '函数 加一(x) {\n返回 x + 1\n}\n若 (真) {\n显示(加一(2))\n} 否则 {\n显示(0)\n}'
        generated = compiler.compile_source(source)
        compile(generated, "<zhong>", "exec")
        self.assertIn("def 加一(x):", generated)
        self.assertIn("if True:", generated)

    def test_invalid_statement(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("执行()")

    def test_unary_operators_compile(self):
        generated = compiler.compile_source('显示(-3)\n显示(非假)')
        compile(generated, "<zhong>", "exec")
        self.assertIn("__zh_builtins.print((-3))", generated)
        self.assertIn("__zh_builtins.print((not False))", generated)

    def test_unary_minus_rejects_boolean(self):
        with self.assertRaisesRegex(compiler.CompileError, "负号只支持数字"):
            compiler.compile_source("显示(-真)")

    def test_logical_not_rejects_number(self):
        with self.assertRaisesRegex(compiler.CompileError, "非运算只支持布尔值"):
            compiler.compile_source("显示(非1)")

    def test_logical_operators_compile_with_precedence(self):
        generated = compiler.compile_source("显示(真 且 非 假)\n显示(假 或 真)")
        compile(generated, "<zhong>", "exec")
        self.assertIn("(True and (not False))", generated)
        self.assertIn("(False or True)", generated)

    def test_logical_operators_require_boolean_operands(self):
        with self.assertRaisesRegex(compiler.CompileError, "逻辑与/或两侧必须为布尔值"):
            compiler.compile_source("显示(真 且 1)")

    def test_forward_function_return_types_are_propagated(self):
        source = (
            "函数 A() {\n返回 B()\n}\n"
            "函数 B() {\n返回 1\n}\n"
            "显示(A() + \"文字\")"
        )
        with self.assertRaisesRegex(compiler.CompileError, "加法类型不兼容"):
            compiler.compile_source(source)

    def test_variable_reassignment_is_supported(self):
        generated = compiler.compile_source("变量 数 = 1\n数 = 数 + 1\n显示(数)")
        self.assertIn("数 = (数 + 1)", generated)

    def test_reassignment_requires_existing_variable(self):
        with self.assertRaisesRegex(compiler.CompileError, "尚未定义的变量"):
            compiler.compile_source("数 = 1")

    def test_reassignment_preserves_static_type(self):
        with self.assertRaisesRegex(compiler.CompileError, "不能从 integer 改为 string"):
            compiler.compile_source('变量 数 = 1\n数 = "一"')

    def test_unknown_string_escape_is_rejected(self):
        with self.assertRaisesRegex(compiler.CompileError, "不支持的字符串转义"):
            compiler.compile_source('显示("甲' + chr(92) + 'q")')

    def test_decimal_requires_digits_after_decimal_point(self):
        with self.assertRaisesRegex(compiler.CompileError, "小数点后必须至少有一位数字"):
            compiler.tokenize("显示(1.)")

    def test_unicode_decimal_digits_are_supported(self):
        generated = compiler.compile_source("显示(１２３)")
        self.assertIn("__zh_builtins.print(123)", generated)
        generated_arabic = compiler.compile_source("显示(١٢٣)")
        self.assertIn("__zh_builtins.print(123)", generated_arabic)

    def test_non_decimal_numeric_characters_are_not_misparsed(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("显示(²)")

    def test_combining_mark_can_continue_identifier(self):
        identifier = "e" + chr(0x0301)
        generated = compiler.compile_source(f"变量 {identifier} = 7\n显示({identifier})")
        compile(generated, "<zhong>", "exec")

    def test_python_reserved_constants_are_rejected_as_variable_names(self):
        for name in ("True", "False", "None"):
            with self.assertRaisesRegex(compiler.CompileError, "保留名称冲突"):
                compiler.compile_source(f"变量 {name} = 1")

    def test_python_keyword_is_rejected_as_variable_name(self):
        with self.assertRaisesRegex(compiler.CompileError, "保留名称冲突"):
            compiler.compile_source("变量 class = 1")

    def test_multiple_decimal_points_are_rejected(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("显示(1..2)")

    def test_valid_decimal_literal_is_preserved(self):
        generated = compiler.compile_source("显示(12.50)")
        self.assertIn("__zh_builtins.print(12.5)", generated)

    def test_data_resolver_finds_current_source_checkout(self):
        from compiler.paths import resolve_data_file
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory)
            registry_path = checkout / "data" / "semantics" / "registry.json"
            registry_path.parent.mkdir(parents=True)
            registry_path.write_text("{}", encoding="utf-8")
            with patch("compiler.paths.Path.cwd", return_value=checkout):
                resolved = resolve_data_file("semantics/registry.json")
            self.assertEqual(resolved, registry_path)

    def test_natural_chinese_syntax_without_parentheses(self):
        source = (
            "整数 计数 为 0\n"
            "如果 计数 等于 0 {\n"
            '    打印("你好，中文编译器！")\n'
            "} 否则 {\n"
            '    打印("程序出错了")\n'
            "}\n"
            "当 计数 小于 3 {\n"
            "    打印(计数)\n"
            "    计数 加 1\n"
            "}\n"
        )
        self.assertEqual(self.run_compiled(source), "你好，中文编译器！\n0\n1\n2\n")

    def test_natural_typed_declaration_rejects_mismatched_value(self):
        with self.assertRaisesRegex(compiler.CompileError, "声明为 integer"):
            compiler.compile_source('整数 计数 为 "不是整数"')

    def test_natural_chinese_output_without_parentheses(self):
        self.assertEqual(self.run_compiled('打印 "你好"'), "你好\n")

    def test_keywords_are_loaded_from_registry(self):
        registry = compiler.load_registry()
        self.assertEqual(registry["keywords"]["变量"]["token"], "VAR")
        self.assertEqual(registry["keywords"]["显示"]["token"], "SHOW")

    def test_undefined_single_character_is_not_a_keyword(self):
        tokens = compiler.tokenize("变")
        self.assertEqual(tokens[0].kind, "IDENT")
        registry = compiler.load_registry()
        self.assertEqual(registry["character_policy"]["default_status"], "未定义")

    def test_unknown_keyword_does_not_gain_semantics_automatically(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_source("显(1)")

    def test_polyphonic_character_has_multiple_reading_choices(self):
        registry = compiler.load_registry()
        options = registry["single_characters"]["行"]["reading_options"]
        self.assertGreaterEqual(len(options), 2)
        self.assertEqual({item["pinyin"] for item in options}, {"xíng", "háng"})

    def test_single_character_meanings_are_separate_from_readings(self):
        registry = compiler.load_registry()
        definition = registry["single_characters"]["重"]
        self.assertGreaterEqual(len(definition["reading_options"]), 2)
        self.assertEqual(definition["meaning_options"], [])
        self.assertEqual(definition["status"], "candidate")


    def test_active_single_character_token_is_compiled(self):
        registry = compiler.load_registry()
        registry["single_characters"]["显"] = {
            "status": "active",
            "reading_options": [],
            "meaning_options": [
                {
                    "id": "show_alias",
                    "meaning": "输出表达式的值",
                    "status": "active",
                    "token": "SHOW",
                }
            ],
            "selection_policy": "explicit",
        }
        result = compiler.compile_source('显("你好")', registry)
        self.assertIn("__zh_builtins.print('你好')", result)

    def test_combined_keyword_uses_longest_match(self):
        tokens = compiler.tokenize('变量名称 = "甲"')
        self.assertEqual(tokens[0].kind, "VAR")
        self.assertEqual(tokens[0].value, "变量")
        self.assertEqual(tokens[1].kind, "IDENT")
        self.assertEqual(tokens[1].value, "名称")


    def test_registry_rejects_unknown_keyword_token(self):
        registry = compiler.load_registry()
        registry["keywords"]["执行"] = {
            "token": "EXECUTE",
            "status": "active",
        }
        with self.assertRaisesRegex(compiler.CompileError, "不受支持的 token"):
            compiler.load_registry_from_data(registry)

    def test_registry_rejects_unknown_single_character_token(self):
        registry = compiler.load_registry()
        registry["single_characters"]["显"] = {
            "status": "active",
            "reading_options": [],
            "meaning_options": [{
                "id": "unknown",
                "meaning": "测试",
                "status": "active",
                "token": "EXECUTE",
            }],
        }
        with self.assertRaisesRegex(compiler.CompileError, "不受支持的 token"):
            compiler.load_registry_from_data(registry)

    def test_registry_rejects_surrogate_character_key(self):
        registry = compiler.load_registry()
        registry["single_characters"][chr(0xD800)] = {"status": "candidate"}
        with self.assertRaisesRegex(compiler.CompileError, "单字语义定义无效"):
            compiler.load_registry_from_data(registry)

    def test_registry_rejects_malformed_reading_status(self):
        registry = compiler.load_registry()
        registry["single_characters"]["行"]["reading_options"][0]["status"] = "enabled"
        with self.assertRaisesRegex(compiler.CompileError, "无效读音选项"):
            compiler.load_registry_from_data(registry)

    def test_registry_rejects_invalid_keyword_status(self):
        registry = compiler.load_registry()
        registry["keywords"]["显示"]["status"] = "enabled"
        with self.assertRaisesRegex(compiler.CompileError, "关键字 .*的状态无效"):
            compiler.load_registry_from_data(registry)


    def test_registry_malformed_values_raise_compile_error_not_type_error(self):
        mutations = (
            lambda registry: registry["keywords"]["显示"].update(status=[]),
            lambda registry: registry["keywords"]["显示"].update(token=[]),
            lambda registry: registry["single_characters"]["行"].update(selection_policy=[]),
            lambda registry: registry["single_characters"]["行"]["reading_options"][0].update(status=[]),
        )
        for mutate in mutations:
            registry = compiler.load_registry()
            mutate(registry)
            with self.subTest(registry=registry):
                with self.assertRaises(compiler.CompileError):
                    compiler.load_registry_from_data(registry)


    def run_compiled(self, source):
        generated = compiler.compile_source(source)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exec(compile(generated, "<zhong>", "exec"), {})
        return output.getvalue()

    def test_output_builtin_cannot_be_shadowed_by_user_names(self):
        self.assertEqual(
            self.run_compiled("变量 print = 7\n显示(print)"),
            "7\n",
        )
        source = "函数 print() {\n返回 9\n}\n显示(print())"
        self.assertEqual(self.run_compiled(source), "9\n")

    def test_backend_internal_alias_is_reserved(self):
        with self.assertRaisesRegex(compiler.CompileError, "保留名称冲突"):
            compiler.compile_source("变量 __zh_builtins = 1")

    def test_compiled_unicode_identifier_and_digits_execute(self):
        self.assertEqual(
            self.run_compiled("变量 数值 = １２３\n显示(数值)"),
            "123\n",
        )

    def test_compiled_string_escapes_execute_as_expected(self):
        self.assertEqual(
            self.run_compiled('显示("第一行\\n第二行")'),
            "第一行\n第二行\n",
        )

    def test_compiled_function_and_control_flow_execute(self):
        source = (
            "函数 加一(x) {\n返回 x + 1\n}\n"
            "变量 数 = 0\n"
            "循环 (数 < 3) {\n显示(加一(数))\n数 = 数 + 1\n}"
        )
        self.assertEqual(self.run_compiled(source), "1\n2\n3\n")

    def test_branch_type_promotion_prevents_invalid_decimal_index(self):
        source = (
            "变量 索引 = 0\n"
            "若 (真) {\n索引 = 0.5\n}\n"
            "变量 数组 = [10, 20]\n"
            "显示(数组[索引])"
        )
        with self.assertRaisesRegex(compiler.CompileError, "列表索引必须为整数"):
            compiler.compile_source(source)

    def test_loop_type_promotion_prevents_invalid_decimal_index(self):
        source = (
            "变量 索引 = 0\n"
            "循环 (假) {\n索引 = 0.5\n}\n"
            "变量 数组 = [10, 20]\n"
            "显示(数组[索引])"
        )
        with self.assertRaisesRegex(compiler.CompileError, "列表索引必须为整数"):
            compiler.compile_source(source)

    def test_list_reassignment_promotes_element_type(self):
        source = (
            "变量 数组 = [10, 20]\n"
            "数组 = [1.5, 2.5]\n"
            "变量 另一组 = [30, 40]\n"
            "显示(另一组[数组[0]])"
        )
        with self.assertRaisesRegex(compiler.CompileError, "列表索引必须为整数"):
            compiler.compile_source(source)

    def test_nested_list_literal_promotes_numeric_element_types(self):
        source = (
            "变量 表 = [[1], [1.5]]\n"
            "变量 数组 = [10, 20]\n"
            "显示(数组[表[1][0]])"
        )
        with self.assertRaisesRegex(compiler.CompileError, "列表索引必须为整数"):
            compiler.compile_source(source)

    def test_nested_list_element_type_promotes_recursively(self):
        source = (
            "变量 表 = [[1, 2]]\n"
            "表[0] = [1.5, 2.5]\n"
            "变量 数组 = [10, 20]\n"
            "显示(数组[表[0][0]])"
        )
        with self.assertRaisesRegex(compiler.CompileError, "列表索引必须为整数"):
            compiler.compile_source(source)

    def test_list_element_type_promotes_after_decimal_mutation(self):
        source = (
            "变量 数组 = [10, 20]\n"
            "数组[0] = 1.5\n"
            "变量 另一组 = [30, 40]\n"
            "显示(另一组[数组[0]])"
        )
        with self.assertRaisesRegex(compiler.CompileError, "列表索引必须为整数"):
            compiler.compile_source(source)

    def test_integer_literal_outside_i128_is_rejected(self):
        source = "变量 数 = 170141183460469231731687303715884105728"
        with self.assertRaisesRegex(compiler.CompileError, "i128"):
            compiler.compile_source(source)

    def test_decimal_list_index_is_rejected_statically(self):
        for source in (
            "变量 数组 = [1, 2]\n显示(数组[1.5])",
            "变量 数组 = [1, 2]\n变量 索引 = 1.5\n显示(数组[索引])",
        ):
            with self.assertRaisesRegex(compiler.CompileError, "列表索引必须为整数"):
                compiler.compile_source(source)

    def test_integer_expression_is_valid_list_index(self):
        self.assertEqual(
            self.run_compiled("变量 数组 = [10, 20, 30]\n显示(数组[1 + 1])"),
            "30\n",
        )

    def test_compiled_nested_list_indexing_executes(self):
        source = "变量 表 = [[1, 2], [3, 4]]\n显示(表[1][0])"
        self.assertEqual(self.run_compiled(source), "3\n")

    def test_function_rejects_inconsistent_return_types_across_branches(self):
        source = (
            "函数 取值(条件) {\n"
            "若 (条件) {\n返回 \"文本\"\n}\n"
            "返回 1\n"
            "}\n"
            "显示(取值(真))"
        )
        with self.assertRaisesRegex(compiler.CompileError, "返回类型不一致"):
            compiler.compile_source(source)

    def test_function_allows_compatible_nested_numeric_list_returns(self):
        source = (
            "函数 取值(条件) {\n"
            "若 (条件) {\n返回 [1]\n} 否则 {\n返回 [2.5]\n}\n"
            "}\n"
            "显示(取值(真)[0])"
        )
        self.assertEqual(self.run_compiled(source), "1\n")

    def test_function_allows_compatible_numeric_return_types(self):
        source = (
            "函数 取值(条件) {\n"
            "若 (条件) {\n返回 1\n}\n"
            "返回 2.5\n"
            "}\n"
            "显示(取值(真))"
        )
        self.assertEqual(self.run_compiled(source), "1\n")

    def test_invalid_duplicate_reading_option_is_rejected(self):
        registry = compiler.load_registry()
        registry["single_characters"]["行"]["reading_options"].append(
            dict(registry["single_characters"]["行"]["reading_options"][0])
        )
        with self.assertRaises(compiler.CompileError):
            compiler.load_registry_from_data(registry)


    def test_natural_comparison_words_inside_string_literals_are_not_operators(self):
        source = (
            '如果 "文本 小于 阈值" 等于 "文本 小于 阈值" {\\n'
            '    打印 "加 减 小于 等于 # 仍然是字符串"\\n'
            '}\\n'
        )
        self.assertEqual(
            self.run_compiled(source),
            "加 减 小于 等于 # 仍然是字符串\\n",
        )

    def test_inline_comments_are_preserved_during_natural_syntax_normalization(self):
        source = (
            '变量 计数 为 1\\n'
            '计数 加 1 # 加 小于 等于 都是注释\\n'
            '打印 计数 # 不应改写注释\\n'
        )
        self.assertEqual(self.run_compiled(source), "2\\n")

    def test_hash_inside_string_does_not_start_an_inline_comment(self):
        self.assertEqual(
            self.run_compiled('打印 "文本 # 加 小于"\\n'),
            "文本 # 加 小于\\n",
        )


if __name__ == "__main__":
    unittest.main()
