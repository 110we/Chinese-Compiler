"""中文字节码虚拟机测试。"""
import io
import tempfile
import unittest
from pathlib import Path

from compiler.bytecode import compile_bytecode
from compiler.chinese_compiler import CompileError
from compiler.vm import VMError, VirtualMachine, bytecode_json, run_bytecode_file, run_source


class VirtualMachineTests(unittest.TestCase):
    def test_natural_chinese_source_runs_through_zhbc_vm(self):
        source = (
            "整数 计数 为 0\\n"
            "如果 计数 等于 0 {\\n"
            "打印(\\\"开始\\\")\\n"
            "} 否则 {\\n"
            "打印(\\\"错误\\\")\\n"
            "}\\n"
            "当 计数 小于 2 {\\n"
            "打印(计数)\\n"
            "计数 加 1\\n"
            "}\\n"
        )
        output = io.StringIO()
        run_source(source, output)
        self.assertEqual(output.getvalue(), "开始\\n0\\n1\\n")

    def test_logical_operators_short_circuit(self):
        source = (
            '函数 副作用() {\n'
            '显示("不应执行")\n'
            '返回 真\n'
            '}\n'
            '显示(假 且 副作用())\n'
            '显示(真 或 副作用())\n'
        )
        output = io.StringIO()
        run_source(source, output)
        self.assertEqual(output.getvalue(), "假\n真\n")

    def test_variable_reassignment_executes_in_vm(self):
        output = io.StringIO()
        variables = run_source("变量 数 = 1\n数 = 数 + 1\n显示(数)\n", output)
        self.assertEqual(output.getvalue(), "2\n")
        self.assertEqual(variables["数"], 2)

    def test_unary_operators_in_python_vm(self):
        output = io.StringIO()
        run_source("显示(-3)\n显示(非假)\n", output)
        self.assertEqual(output.getvalue(), "-3\n真\n")

    def test_unary_opcodes_are_emitted(self):
        code = compile_bytecode("显示(-3)\n显示(非假)\n")
        self.assertIn(["NEG"], code)
        self.assertIn(["NOT"], code)

    def test_null_literal_and_chinese_boolean_display(self):
        output = io.StringIO()
        run_source("显示(空)\n显示(真)\n显示(假)\n显示(空 == 空)\n", output)
        self.assertEqual(output.getvalue(), "空\n真\n假\n真\n")
        code = compile_bytecode("显示(空)")
        self.assertIn(["PUSH_CONST", None], code)

    def test_compile_and_execute(self):
        source = '变量 名称 = "世界"\n显示("你好，" + 名称)\n'
        output = io.StringIO()
        variables = run_source(source, output)
        self.assertEqual(output.getvalue(), "你好，世界\n")
        self.assertEqual(variables["名称"], "世界")

    def test_numeric_addition(self):
        output = io.StringIO()
        run_source("变量 结果 = 20 + 22\n显示(结果)\n", output)
        self.assertEqual(output.getvalue(), "42\n")

    def test_arithmetic_precedence_and_grouping(self):
        output = io.StringIO()
        run_source("显示(2 + 3 * 4)\n显示((2 + 3) * 4)\n显示(20 - 6 / 2)\n", output)
        self.assertEqual(output.getvalue(), "14\n20\n17.0\n")

    def test_mixed_integer_float_addition_matches_rust_vm(self):
        output = io.StringIO()
        run_source("显示(1 + 2.5)\n显示(2.5 + 1)\n", output)
        self.assertEqual(output.getvalue(), "3.5\n3.5\n")

    def test_mixed_numeric_comparisons_preserve_integer_precision(self):
        output = io.StringIO()
        run_source(
            "显示(1 == 1.0)\n显示(9007199254740993 > 9007199254740992.0)\n",
            output,
        )
        self.assertEqual(output.getvalue(), "真\n真\n")

    def test_integer_float_comparison_handles_i128_boundaries(self):
        vm = VirtualMachine(io.StringIO())
        upper = float(1 << 127)
        result = vm.execute([
            ["PUSH_CONST", (1 << 127) - 1],
            ["PUSH_CONST", upper],
            ["LT"], ["STORE_NAME", "below"],
            ["PUSH_CONST", 0],
            ["PUSH_CONST", -0.5],
            ["GT"], ["STORE_NAME", "above"],
            ["HALT"],
        ])
        self.assertIs(result["below"], True)
        self.assertIs(result["above"], True)

    def test_boolean_and_integer_are_not_equal_in_raw_bytecode(self):
        vm = VirtualMachine(io.StringIO())
        result = vm.execute([
            ["PUSH_CONST", True], ["PUSH_CONST", 1], ["EQ"],
            ["STORE_NAME", "result"], ["HALT"],
        ])
        self.assertIs(result["result"], False)

    def test_nested_numeric_list_equality_matches_rust_vm(self):
        vm = VirtualMachine(io.StringIO())
        result = vm.execute([
            ["PUSH_CONST", 1], ["MAKE_LIST", 1], ["STORE_NAME", "integers"],
            ["PUSH_CONST", 1.0], ["MAKE_LIST", 1], ["STORE_NAME", "floats"],
            ["LOAD_NAME", "integers"], ["LOAD_NAME", "floats"], ["EQ"],
            ["STORE_NAME", "equal"], ["HALT"],
        ])
        self.assertIs(result["equal"], True)

    def test_modulo_executes_and_preserves_integer_result(self):
        output = io.StringIO()
        run_source("显示(17 % 5)\n显示(-17 % 5)\n", output)
        self.assertEqual(output.getvalue(), "2\n3\n")
        self.assertIn(["MOD"], compile_bytecode("显示(17 % 5)"))

    def test_modulo_by_zero_is_rejected(self):
        with self.assertRaises(VMError):
            run_source("显示(10 % 0)\n", io.StringIO())

    def test_division_by_zero_is_rejected(self):
        with self.assertRaises(VMError):
            run_source("显示(10 / 0)\n", io.StringIO())

    def test_type_error_is_caught_before_bytecode_generation(self):
        with self.assertRaises(CompileError):
            compile_bytecode('显示("甲" * 3)')

    def test_non_numeric_subtraction_is_rejected_by_static_type_checker(self):
        with self.assertRaises(CompileError):
            run_source('显示("甲" - "乙")\n', io.StringIO())
    def test_grouped_expression_executes_in_vm(self):
        output = io.StringIO()
        run_source('显示(("甲" + "乙"))\n', output)
        self.assertEqual(output.getvalue(), "甲乙\n")

    def test_if_else_and_boolean_comparison(self):
        output = io.StringIO()
        run_source('变量 n = 2\n若 (n < 3) {\n显示("是")\n} 否则 {\n显示("否")\n}\n', output)
        self.assertEqual(output.getvalue(), "是\n")

    def test_while_loop(self):
        output = io.StringIO()
        run_source('变量 n = 0\n循环 (n < 3) {\n显示(n)\nn = n + 1\n}\n', output)
        self.assertEqual(output.getvalue(), "0\n1\n2\n")

    def test_break_and_continue_in_while_loop(self):
        source = (
            "变量 i = 0\n"
            "变量 total = 0\n"
            "循环 (i < 5) {\n"
            "i = i + 1\n"
            "若 (i == 2) {\n继续\n}\n"
            "若 (i == 4) {\n跳出\n}\n"
            "total = total + i\n"
            "}\n"
            "显示(total)\n"
        )
        output = io.StringIO()
        result = run_source(source, output)
        self.assertEqual(output.getvalue(), "4\n")
        self.assertEqual(result["total"], 4)
        code = compile_bytecode("循环 (假) {\n继续\n}")
        self.assertTrue(any(row[0] == "JUMP" for row in code))

    def test_list_assignment_uses_value_semantics(self):
        source = (
            "变量 原列表 = [[2]]\n"
            "变量 副本 = 原列表\n"
            "变量 内层 = 副本[0]\n"
            "内层[0] = 8\n"
            "显示(原列表)\n"
            "显示(副本)\n"
            "显示(内层)\n"
        )
        output = io.StringIO()
        run_source(source, output)
        self.assertEqual(output.getvalue(), "[[2]]\n[[2]]\n[8]\n")

    def test_list_literal_index_and_mutation(self):
        source = "变量 数组 = [10, 20, 30]\n数组[1] = 99\n显示(数组)\n显示(数组[1])\n"
        output = io.StringIO()
        values = run_source(source, output)
        self.assertEqual(output.getvalue(), "[10, 99, 30]\n99\n")
        self.assertEqual(values["数组"], [10, 99, 30])
        code = compile_bytecode(source)
        self.assertIn(["MAKE_LIST", 3], code)
        self.assertIn(["GET_INDEX"], code)
        self.assertIn(["SET_INDEX"], code)

    def test_nested_lists_and_negative_index(self):
        output = io.StringIO()
        run_source("变量 矩阵 = [[1, 2], [3, 4]]\n显示(矩阵[1][0])\n显示(矩阵[-1][1])\n", output)
        self.assertEqual(output.getvalue(), "3\n4\n")

    def test_list_index_out_of_range_is_rejected(self):
        with self.assertRaisesRegex(VMError, "列表索引越界"):
            run_source("变量 数组 = [1]\n显示(数组[2])\n", io.StringIO())

    def test_list_index_must_be_integer_at_compile_time(self):
        with self.assertRaisesRegex(CompileError, "列表索引必须为整数"):
            run_source("变量 数组 = [1]\n显示(数组[0.5])\n", io.StringIO())

    def test_list_assignment_type_mismatch_is_rejected(self):
        with self.assertRaises(CompileError):
            compile_bytecode('变量 数组 = [1, 2]\n数组[0] = "文字"')

    def test_forward_function_calls_execute(self):
        source = (
            "函数 先调用() {\n返回 后定义()\n}\n"
            "函数 后定义() {\n返回 42\n}\n"
            "显示(先调用())\n"
        )
        output = io.StringIO()
        run_source(source, output)
        self.assertEqual(output.getvalue(), "42\n")
        self.assertIn(["CALL", 1, []], compile_bytecode(source))

    def test_unicode_combining_identifier_executes_in_python_vm(self):
        identifier = "e" + chr(0x0301)
        source = f"变量 {identifier} = 8\n显示({identifier})\n"
        output = io.StringIO()
        run_source(source, output)
        self.assertEqual(output.getvalue(), "8\n")

    def test_reusing_vm_starts_with_clean_execution_state(self):
        vm = VirtualMachine(io.StringIO())
        first = vm.execute([
            ["PUSH_CONST", 1], ["STORE_NAME", "旧变量"], ["HALT"],
        ])
        second = vm.execute([
            ["PUSH_CONST", 2], ["STORE_NAME", "新变量"], ["HALT"],
        ])
        self.assertEqual(first, {"旧变量": 1})
        self.assertEqual(second, {"新变量": 2})

    def test_function_returns_from_both_conditional_paths_in_vm(self):
        source = (
            "函数 取值(条件) {\n"
            "若 (条件) {\n返回 1\n} 否则 {\n返回 2\n}\n"
            "}\n"
            "显示(取值(真))\n"
        )
        output = io.StringIO()
        run_source(source, output)
        self.assertEqual(output.getvalue(), "1\n")

    def test_function_call_and_return(self):
        output = io.StringIO()
        run_source('函数 加一(x) {\n返回 x + 1\n}\n显示(加一(41))\n', output)
        self.assertEqual(output.getvalue(), "42\n")

    def test_zhbc_schema_covers_all_supported_opcodes(self):
        import json
        schema_path = Path(__file__).resolve().parents[1] / "data" / "bytecode" / "zhbc-v1.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        variants = schema["properties"]["instructions"]["items"]["oneOf"]
        declared = set()
        for variant in variants:
            first = variant["prefixItems"][0]
            if "const" in first:
                declared.add(first["const"])
            declared.update(first.get("enum", []))
        expected = {
            "PUSH_CONST", "LOAD_NAME", "STORE_NAME", "MAKE_LIST",
            "GET_INDEX", "SET_INDEX", "ADD", "SUB", "MUL", "DIV",
            "MOD", "NEG", "NOT", "EQ", "NE", "LT", "LE", "GT",
            "GE", "JUMP", "JUMP_IF_FALSE", "CALL", "RETURN",
            "PRINT", "HALT",
        }
        self.assertEqual(declared, expected)
        call_variant = next(v for v in variants if v["prefixItems"][0].get("const") == "CALL")
        self.assertTrue(call_variant["prefixItems"][2].get("uniqueItems"))

    def test_bytecode_has_halt(self):
        code = compile_bytecode('显示("ok")\n')
        self.assertEqual(code[-1], ["HALT"])

    def test_unknown_variable_rejected(self):
        with self.assertRaises(CompileError):
            compile_bytecode("显示(未定义)\n")

    def test_stack_underflow(self):
        with self.assertRaises(VMError):
            VirtualMachine(io.StringIO()).execute([["PRINT"], ["HALT"]])

    def test_integer_constant_outside_i128_is_rejected(self):
        with self.assertRaisesRegex(VMError, "i128"):
            VirtualMachine(io.StringIO()).execute([
                ["PUSH_CONST", 1 << 127], ["PRINT"], ["HALT"]
            ])

    def test_integer_arithmetic_overflow_matches_rust_vm(self):
        with self.assertRaisesRegex(VMError, "溢出"):
            VirtualMachine(io.StringIO()).execute([
                ["PUSH_CONST", (1 << 127) - 1],
                ["PUSH_CONST", 1],
                ["ADD"], ["PRINT"], ["HALT"]
            ])

    def test_minimum_i128_negation_overflow_matches_rust_vm(self):
        with self.assertRaisesRegex(VMError, "取负溢出"):
            VirtualMachine(io.StringIO()).execute([
                ["PUSH_CONST", -(1 << 127)], ["NEG"], ["PRINT"], ["HALT"]
            ])

    def test_invalid_addition(self):
        with self.assertRaises(VMError):
            VirtualMachine(io.StringIO()).execute([
                ["PUSH_CONST", "文字"], ["PUSH_CONST", 1], ["ADD"], ["HALT"]
            ])

    def test_serialized_bytecode_runs_without_source(self):
        source = '显示("字节码可移植")\n'
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "program.zhbc.json"
            artifact.write_text(bytecode_json(source), encoding="utf-8")
            output = io.StringIO()
            run_bytecode_file(artifact, output)
            self.assertEqual(output.getvalue(), "字节码可移植\n")

    def test_unsupported_bytecode_version(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "future.zhbc.json"
            artifact.write_text('{"format":"ZHBC","version":99,"instructions":[["HALT"]]}', encoding="utf-8")
            with self.assertRaises(VMError):
                run_bytecode_file(artifact, io.StringIO())

    def _assert_invalid_artifact(self, instructions, version=1):
        import json
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "invalid.zhbc.json"
            artifact.write_text(json.dumps({
                "format": "ZHBC", "version": version, "instructions": instructions
            }), encoding="utf-8")
            with self.assertRaises(VMError):
                run_bytecode_file(artifact, io.StringIO())

    def test_rejects_boolean_version(self):
        self._assert_invalid_artifact([["HALT"]], version=True)

    def test_rejects_unknown_opcode(self):
        self._assert_invalid_artifact([["EXECUTE", "anything"], ["HALT"]])

    def test_rejects_duplicate_call_parameter_names(self):
        self._assert_invalid_artifact([
            ["CALL", 2, ["x", "x"]],
            ["HALT"],
            ["PUSH_CONST", 1],
            ["RETURN"],
            ["HALT"],
        ])

    def test_rejects_non_string_variable_name(self):
        self._assert_invalid_artifact([["LOAD_NAME", 123], ["HALT"]])

    def test_rejects_compound_constant(self):
        self._assert_invalid_artifact([["PUSH_CONST", {"x": 1}], ["PRINT"], ["HALT"]])

    def test_boolean_constant_is_supported(self):
        output = io.StringIO()
        VirtualMachine(output).execute([["PUSH_CONST", True], ["PRINT"], ["HALT"]])
        self.assertEqual(output.getvalue(), "真\n")

    def test_rejects_non_finite_constant(self):
        self._assert_invalid_artifact([["PUSH_CONST", float("inf")], ["PRINT"], ["HALT"]])

    def test_requires_single_final_halt_and_empty_stack(self):
        self._assert_invalid_artifact([["HALT"], ["HALT"]])
        self._assert_invalid_artifact([["PUSH_CONST", 1], ["HALT"]])

    def test_rejects_function_control_flow_falling_into_halt(self):
        self._assert_invalid_artifact([
            ["CALL", 3, []],
            ["STORE_NAME", "结果"],
            ["JUMP", 5],
            ["JUMP", 4],
            ["JUMP", 5],
            ["HALT"],
        ])

    def test_rejects_return_from_main_control_flow(self):
        self._assert_invalid_artifact([
            ["PUSH_CONST", 1], ["RETURN"], ["HALT"]
        ])


if __name__ == "__main__":
    unittest.main()
