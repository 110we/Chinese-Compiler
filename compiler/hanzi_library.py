"""一键构建完整汉字数据资产：身份编码、逐字语义档案与覆盖率报告。

本模块只汇总可追溯的数据来源，不会把自然语言字义自动转换为可执行指令。
"""
from __future__ import annotations

import json
from pathlib import Path

from .character_registry import build_manifest
from .encoding import build_encoding_manifest, validate_encoding_library
from .semantic_profiles import build_semantic_profiles
from .unihan_import import load_unihan, load_usource_ids

DEFAULT_CHARACTER_COUNT = 101997


class HanziLibraryError(ValueError):
    """汉字库构建失败或数据覆盖不符合预期。"""


def _count_jsonl(path: Path) -> int:
    with path.open("r", encoding="utf-8") as stream:
        return sum(1 for line in stream if line.strip())


def build_hanzi_library(
    output_dir: Path,
    *,
    unihan_path: Path | None = None,
    lexicon_path: Path | None = None,
    usource_path: Path | None = None,
    hanzi_path: Path | None = None,
    registry_path: Path | None = None,
    expected_count: int | None = DEFAULT_CHARACTER_COUNT,
) -> dict:
    """生成全量汉字清单、HZID 映射、语义档案和来源/覆盖率报告。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    encoding_report = validate_encoding_library(hanzi_path, expected_count=expected_count)
    manifest_path = output_dir / "hanzi-manifest.jsonl"
    encoding_path = output_dir / "hzid-map.jsonl"
    profiles_path = output_dir / "semantic-profiles.jsonl"
    report_path = output_dir / "build-report.json"

    manifest_count = build_manifest(manifest_path, hanzi_path, registry_path)
    encoding_count = build_encoding_manifest(encoding_path, hanzi_path)
    profile_count = build_semantic_profiles(
        profiles_path,
        hanzi_path,
        registry_path,
        unihan_path,
        lexicon_path,
        usource_path,
    )
    if not (manifest_count == encoding_count == profile_count == encoding_report["count"]):
        raise HanziLibraryError(
            "汉字库各输出数量不一致："
            f"manifest={manifest_count}, HZID={encoding_count}, profiles={profile_count}, "
            f"source={encoding_report['count']}"
        )

    semantic_statuses: dict[str, int] = {}
    pronunciation_coverage = 0
    lexical_coverage = 0
    dictionary_word_links = 0
    programming_semantics = 0
    characters_with_ids = 0
    for line_number, line in enumerate(profiles_path.open("r", encoding="utf-8"), 1):
        try:
            profile = json.loads(line)
        except json.JSONDecodeError as exc:
            raise HanziLibraryError(f"语义档案第 {line_number} 行 JSON 无效：{exc}") from exc
        status = profile.get("semantic_status", "未定义")
        semantic_statuses[status] = semantic_statuses.get(status, 0) + 1
        if profile.get("pronunciation", {}).get("options"):
            pronunciation_coverage += 1
        lexical = profile.get("lexical_meanings", {})
        if lexical.get("options") or lexical.get("external_glosses"):
            lexical_coverage += 1
        if profile.get("composition", {}).get("dictionary_entries"):
            dictionary_word_links += 1
        if profile.get("programming_semantics", {}).get("status") == "active":
            programming_semantics += 1
        if profile.get("unicode_knowledge", {}).get("ideographic_description_sequences"):
            characters_with_ids += 1

    unihan_characters = len(load_unihan(unihan_path)) if unihan_path else 0
    usource_characters = len(load_usource_ids(usource_path)) if usource_path else 0
    report = {
        "library": "Chinese Hanzi Data Library",
        "library_version": "1.0.0",
        "character_count": encoding_report["count"],
        "identity_encoding": encoding_report,
        "outputs": {
            "character_manifest": str(manifest_path),
            "hzid_map": str(encoding_path),
            "semantic_profiles": str(profiles_path),
        },
        "coverage": {
            "characters_with_pronunciation_candidates": pronunciation_coverage,
            "characters_with_lexical_glosses": lexical_coverage,
            "characters_linked_to_dictionary_words": dictionary_word_links,
            "characters_with_active_programming_semantics": programming_semantics,
            "characters_with_ideographic_description_sequences": characters_with_ids,
            "usource_source_characters_with_ids": usource_characters,
            "semantic_statuses": semantic_statuses,
            "unihan_source_characters": unihan_characters,
            "lexicon_source": str(lexicon_path) if lexicon_path else None,
        },
        "sources": {
            "character_corpus": {
                "name": "Unicode Unified_Ideograph repertoire",
                "version": "18.0.0",
                "project_file": "data/hanzi/hanzi.txt",
            },
            "unihan": {
                "version": "18.0.0" if unihan_path else None,
                "source": "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip" if unihan_path else None,
            },
            "usource": {
                "version": "18.0.0" if usource_path else None,
                "source": "https://www.unicode.org/Public/18.0.0/ucd/USourceData.txt" if usource_path else None,
            },
            "lexicon": {
                "name": "CC-CEDICT" if lexicon_path else None,
                "license": "CC BY-SA 4.0" if lexicon_path else None,
            },
        },
        "semantic_safety": {
            "identity_is_not_meaning": True,
            "dictionary_glosses_are_not_programming_semantics": True,
            "unreviewed_characters_receive_no_opcode": True,
        },
    }
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    report["outputs"]["build_report"] = str(report_path)
    return report
