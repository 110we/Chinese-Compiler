"""跨平台命令行入口：环境检查、编译、运行。"""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
from pathlib import Path

from .chinese_compiler import CompileError, compile_source
from .character_registry import CharacterRegistryError, build_manifest, inspect_character
from .hanzi_library import HanziLibraryError, build_hanzi_library
from .vm import VMError, bytecode_json, run_bytecode_file, run_source
from .pronunciation import PronunciationError, pronunciation_options, select_pronunciation
from .semantic_profiles import build_semantic_profiles
from .zhss import ZHSSRegistryError, list_zhss, query_zhss
from .encoding import EncodingError, encode_character, decode_symbol_id, validate_encoding_library, build_encoding_manifest
from .cedict_import import LexiconError, import_cedict, lookup_word, segment_text, select_word_entry
from .paths import resolve_data_file
from .syntax_plugins import install_plugin, uninstall_plugin, plugin_report
from .instruction_library import search_instruction, list_instructions


def environment_report() -> int:
    print("中文编译器运行环境")
    print(f"Python：{sys.version.split()[0]}")
    print(f"实现：{platform.python_implementation()}")
    print(f"系统：{platform.system()} {platform.release()}")
    print(f"设备架构：{platform.machine() or '未知'}")
    print(f"字节序：{sys.byteorder}")
    print(f"解释器：{sys.executable}")
    print(f"工作目录：{Path.cwd()}")
    print(f"Rust 工具链：{shutil.which('rustc') or '未安装（可使用 Python VM）'}")
    print(f"Cargo：{shutil.which('cargo') or '未安装（可使用 Python VM）'}")
    print("Python 运行依赖：仅使用标准库")

    required = (
        "semantics/registry.json",
        "semantics/zhss-core.json",
        "hanzi/hanzi.txt",
        "encoding/hzid-spec.json",
        "encoding/character-record.schema.json",
        "ast/zhast-spec.json",
        "bytecode/zhbc-v1.schema.json",
    )
    missing = []
    for relative in required:
        path = resolve_data_file(relative)
        if path.is_file():
            print(f"数据文件 OK：{relative} -> {path}")
        else:
            print(f"数据文件缺失：{relative}（尝试位置：{path}）", file=sys.stderr)
            missing.append(relative)

    if sys.version_info < (3, 10):
        print("错误：需要 Python 3.10 或更高版本", file=sys.stderr)
        return 1
    if missing:
        print("环境检查失败：缺少必要数据文件，请重新安装或设置 CHINESE_COMPILER_DATA_DIR", file=sys.stderr)
        return 1
    print("环境检查通过：Python 前端与全部核心数据库可用")
    return 0


def compile_file(source_path: Path, output_path: Path) -> None:
    source = source_path.read_text(encoding="utf-8")
    generated = compile_source(source)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(generated, encoding="utf-8", newline="\n")


def run_file(source_path: Path) -> int:
    source = source_path.read_text(encoding="utf-8")
    run_source(source)
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="zhong", description="中文原生编程语言跨平台工具")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("环境", aliases=["env"], help="检查运行环境")
    compile_parser = commands.add_parser("编译", aliases=["compile"], help="编译中文源文件")
    compile_parser.add_argument("source")
    compile_parser.add_argument("-o", "--output")
    run_parser = commands.add_parser("运行", aliases=["run"], help="使用中文虚拟机运行源文件")
    run_parser.add_argument("source")
    bytecode_parser = commands.add_parser("字节码", aliases=["bytecode"], help="生成中文虚拟机字节码")
    bytecode_parser.add_argument("source")
    bytecode_parser.add_argument("-o", "--output")
    run_bytecode_parser = commands.add_parser("运行字节码", aliases=["run-bytecode"], help="运行已编译的 ZHBC 字节码文件")
    run_bytecode_parser.add_argument("source")
    character_parser = commands.add_parser("字符库", aliases=["hanzi"], help="逐字生成汉字编译清单或查询单字")
    character_commands = character_parser.add_subparsers(dest="character_command")
    manifest_parser = character_commands.add_parser("生成", help="为字库全部汉字生成 JSONL 编译清单")
    manifest_parser.add_argument("-o", "--output", default="build/hanzi-manifest.jsonl")
    inspect_parser = character_commands.add_parser("查询", help="查看单个汉字的身份编号、读音与语义状态")
    inspect_parser.add_argument("character")
    library_build = character_commands.add_parser("构建", help="一键构建身份编码、逐字档案和覆盖率报告")
    library_build.add_argument("--输出目录", dest="output_dir", default="build/hanzi-library")
    library_build.add_argument("--unihan", help="Unicode Unihan 18.0.0 ZIP 或解压目录")
    library_build.add_argument("--usource", help="Unicode U-source 18.0.0 Data45 文本文件")
    library_build.add_argument("--词库", dest="lexicon_path", help="已导入的 CC-CEDICT JSONL 词库")
    library_build.add_argument("--预期数量", dest="expected_count", type=int, default=101997)
    encoding_parser = commands.add_parser("编码库", aliases=["encoding"], help="查询、解码和校验 HZID 汉字身份编码")
    encoding_commands = encoding_parser.add_subparsers(dest="encoding_command")
    encoding_manifest = encoding_commands.add_parser("生成", help="为汉字库全部字符生成 HZID JSONL 映射")
    encoding_manifest.add_argument("-o", "--output", default="build/hzid-map.jsonl")
    encoding_manifest.add_argument("--字库", dest="hanzi_path")
    encode_parser = encoding_commands.add_parser("编码", help="将一个汉字编码为 HZID")
    encode_parser.add_argument("character")
    encode_parser.add_argument("--字库", dest="hanzi_path")
    decode_parser = encoding_commands.add_parser("解码", help="将 HZID 解码为汉字")
    decode_parser.add_argument("symbol_id")
    decode_parser.add_argument("--字库", dest="hanzi_path")
    validate_parser = encoding_commands.add_parser("校验", help="校验汉字库与 HZID 双向编码")
    validate_parser.add_argument("--字库", dest="hanzi_path")
    validate_parser.add_argument("--预期数量", dest="expected_count", type=int, default=101997)

    reading_parser = commands.add_parser("读音", aliases=["pronunciation"], help="列出或明确选择多音字读音")
    reading_parser.add_argument("character")
    reading_parser.add_argument("--选择", "--choose", dest="choice")
    profile_parser = commands.add_parser("语义库", aliases=["semantics"], help="为字库全部汉字建立语义档案")
    profile_commands = profile_parser.add_subparsers(dest="profile_command")
    profile_build = profile_commands.add_parser("建档", help="生成全量逐字语义档案 JSONL")
    profile_build.add_argument("-o", "--output", default="build/semantic-profiles.jsonl")
    profile_build.add_argument("--unihan", help="Unicode Unihan 18.0.0 ZIP 或解压目录")
    profile_build.add_argument("--usource", help="Unicode U-source 18.0.0 Data45 文本文件")
    profile_build.add_argument("--词库", dest="lexicon_path", help="已导入的 CC-CEDICT JSONL 词库，用于建立逐字组合词索引")
    semantic_query = profile_commands.add_parser("查询", help="查询单字的 ZHSS 项目自定义编程语义")
    semantic_query.add_argument("character")
    semantic_query.add_argument("--选择", dest="choice", help="多义字语义 ID 或中文标签")
    semantic_list = profile_commands.add_parser("列出", help="列出 ZHSS 语义条目")
    semantic_list.add_argument("--状态", dest="status", choices=["draft", "candidate", "reviewed", "active", "deprecated"])
    lexicon_parser = commands.add_parser("词库", help="导入、查询和最长匹配分词中文词汇")
    lexicon_commands = lexicon_parser.add_subparsers(dest="lexicon_command")
    lexicon_import = lexicon_commands.add_parser("导入", help="导入 CC-CEDICT UTF-8 文本或 GZip 词库")
    lexicon_import.add_argument("source")
    lexicon_import.add_argument("-o", "--output", default="build/cedict.jsonl")
    lexicon_lookup = lexicon_commands.add_parser("查询", help="查询词语的读音和义项候选")
    lexicon_lookup.add_argument("word")
    lexicon_lookup.add_argument("--词库", dest="lexicon_path", default="build/cedict.jsonl")
    lexicon_lookup.add_argument("--选择", dest="choice")
    lexicon_segment = lexicon_commands.add_parser("分词", help="按最长匹配分析文本，不丢弃未识别字符")
    lexicon_segment.add_argument("text")
    lexicon_segment.add_argument("--词库", dest="lexicon_path", default="build/cedict.jsonl")
    library_parser = commands.add_parser("查询库", aliases=["dictionary"], help="查询汉字、关键字和编程指令")
    library_commands = library_parser.add_subparsers(dest="library_command")
    library_search = library_commands.add_parser("查询", aliases=["search"], help="按汉字、词语或指令查询")
    library_search.add_argument("word")
    library_commands.add_parser("全部", aliases=["list"], help="列出全部已登记指令和运算符")

    syntax_parser = commands.add_parser("语法包", aliases=["syntax"], help="列出、安装和卸载中文语法包")
    syntax_commands = syntax_parser.add_subparsers(dest="syntax_command")
    syntax_commands.add_parser("列出", aliases=["list"], help="列出可用语法包")
    syntax_install = syntax_commands.add_parser("安装", aliases=["install"], help="从本地 JSON 文件安装语法包")
    syntax_install.add_argument("source")
    syntax_remove = syntax_commands.add_parser("卸载", aliases=["remove"], help="卸载用户安装的语法包")
    syntax_remove.add_argument("plugin_id")

    args = parser.parse_args(argv)

    try:
        if args.command in {"查询库", "dictionary"}:
            entries = search_instruction(args.word) if args.library_command in {"查询", "search"} else list_instructions()
            print(json.dumps(entries, ensure_ascii=False, indent=2))
            return 0
        if args.command in {"语法包", "syntax"}:
            if args.syntax_command in {"列出", "list"}:
                print(json.dumps(plugin_report(), ensure_ascii=False, indent=2))
                return 0
            if args.syntax_command in {"安装", "install"}:
                destination = install_plugin(Path(args.source))
                print(f"语法包安装成功：{destination}")
                return 0
            if args.syntax_command in {"卸载", "remove"}:
                if not uninstall_plugin(args.plugin_id):
                    raise ValueError(f"未找到用户安装的语法包：{args.plugin_id}")
                print(f"语法包已卸载：{args.plugin_id}")
                return 0
            syntax_parser.print_help()
            return 0
        if args.command == "词库":
            if args.lexicon_command == "导入":
                report = import_cedict(Path(args.source), Path(args.output))
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return 0
            if args.lexicon_command == "查询":
                result = lookup_word(args.word, Path(args.lexicon_path))
                if args.choice:
                    result = {"word": args.word, "selected": select_word_entry(args.word, args.choice, Path(args.lexicon_path))}
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0
            if args.lexicon_command == "分词":
                print(json.dumps(segment_text(args.text, Path(args.lexicon_path)), ensure_ascii=False, indent=2))
                return 0
            lexicon_parser.print_help()
            return 0
        if args.command in {"环境", "env"}:
            return environment_report()
        if args.command in {"字符库", "hanzi"}:
            if args.character_command == "生成":
                count = build_manifest(Path(args.output))
                print(f"逐字清单生成完成：{count} 个字符 -> {args.output}")
                return 0
            if args.character_command == "查询":
                print(json.dumps(inspect_character(args.character), ensure_ascii=False, indent=2))
                return 0
            if args.character_command == "构建":
                report = build_hanzi_library(
                    Path(args.output_dir),
                    unihan_path=Path(args.unihan) if args.unihan else None,
                    lexicon_path=Path(args.lexicon_path) if args.lexicon_path else None,
                    usource_path=Path(args.usource) if args.usource else None,
                    expected_count=args.expected_count,
                )
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return 0
            character_parser.print_help()
            return 0
        if args.command in {"语义库", "semantics"}:
            if args.profile_command == "建档":
                count = build_semantic_profiles(
                    Path(args.output),
                    unihan_path=Path(args.unihan) if args.unihan else None,
                    lexicon_path=Path(args.lexicon_path) if args.lexicon_path else None,
                    usource_path=Path(args.usource) if args.usource else None,
                )
                print(f"逐字语义档案生成完成：{count} 个汉字 -> {args.output}")
                print("Unihan 字典释义与读音保留来源；它们不会自动成为编程语义或机器指令。")
                return 0
            if args.profile_command == "查询":
                print(json.dumps(query_zhss(args.character, choice=args.choice), ensure_ascii=False, indent=2))
                return 0
            if args.profile_command == "列出":
                print(json.dumps(list_zhss(args.status), ensure_ascii=False, indent=2))
                return 0
            profile_parser.print_help()
            return 0
        if args.command in {"编码库", "encoding"}:
            if args.encoding_command == "生成":
                count = build_encoding_manifest(
                    Path(args.output), Path(args.hanzi_path) if args.hanzi_path else None
                )
                print(f"HZID 映射生成完成：{count} 个字符 -> {args.output}")
                return 0
            if args.encoding_command == "编码":
                print(json.dumps(encode_character(args.character, Path(args.hanzi_path) if args.hanzi_path else None), ensure_ascii=False, indent=2))
                return 0
            if args.encoding_command == "解码":
                print(json.dumps({"symbol_id": args.symbol_id, "character": decode_symbol_id(
                    args.symbol_id, Path(args.hanzi_path) if args.hanzi_path else None
                )}, ensure_ascii=False, indent=2))
                return 0
            if args.encoding_command == "校验":
                report = validate_encoding_library(
                    Path(args.hanzi_path) if args.hanzi_path else None,
                    expected_count=args.expected_count,
                )
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return 0
            encoding_parser.print_help()
            return 0
        if args.command in {"读音", "pronunciation"}:
            if args.choice is None:
                options = pronunciation_options(args.character)
                if not options:
                    raise PronunciationError(f"字符“{args.character}”尚无已登记读音")
                print(json.dumps(options, ensure_ascii=False, indent=2))
                if len(options) > 1:
                    print("该字存在多个读音；请使用 --选择 <读音ID或拼音> 明确选择。")
                return 0
            selected = select_pronunciation(args.character, args.choice)
            print(json.dumps({"character": args.character, "selected": selected}, ensure_ascii=False, indent=2))
            return 0
        if args.command in {"编译", "compile"}:
            source = Path(args.source)
            output = Path(args.output) if args.output else source.with_suffix(".py")
            compile_file(source, output)
            print(f"编译完成：{output}")
            return 0
        if args.command in {"运行", "run"}:
            return run_file(Path(args.source))
        if args.command in {"运行字节码", "run-bytecode"}:
            run_bytecode_file(Path(args.source))
            return 0
        if args.command in {"字节码", "bytecode"}:
            source_path = Path(args.source)
            result = bytecode_json(source_path.read_text(encoding="utf-8"))
            if args.output:
                Path(args.output).parent.mkdir(parents=True, exist_ok=True)
                Path(args.output).write_text(result + "\n", encoding="utf-8")
                print(f"字节码已生成：{args.output}")
            else:
                print(result)
            return 0
        parser.print_help()
        return 0
    except (OSError, UnicodeError, CompileError, VMError, CharacterRegistryError, PronunciationError, ZHSSRegistryError, EncodingError, LexiconError, HanziLibraryError, ValueError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
