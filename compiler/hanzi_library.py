"""一键构建完整汉字数据资产：身份编码、逐字语义档案与覆盖率报告。

本模块只汇总可追溯的数据来源，不会把自然语言字义自动转换为可执行指令。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .character_registry import DEFAULT_HANZI, DEFAULT_REGISTRY, build_manifest
from .encoding import build_encoding_manifest, validate_encoding_library
from .semantic_profiles import build_semantic_profiles
from .unihan_import import load_unihan, load_usource_ids

DEFAULT_CHARACTER_COUNT = 101997


class HanziLibraryError(ValueError):
    """汉字库构建失败或数据覆盖不符合预期。"""


def _count_jsonl(path: Path) -> int:
    with path.open("r", encoding="utf-8") as stream:
        return sum(1 for line in stream if line.strip())


def _source_fingerprint(path: Path | None) -> dict | None:
    """为单文件或数据目录生成稳定 SHA-256 清单，便于复现构建。"""
    if path is None:
        return None
    if not path.exists():
        raise HanziLibraryError(f"数据源不存在：{path}")
    digest = hashlib.sha256()
    total_bytes = 0
    if path.is_file():
        files = [(path.name, path)]
    elif path.is_dir():
        files = [(item.relative_to(path).as_posix(), item)
                 for item in sorted(path.rglob("*")) if item.is_file()]
    else:
        raise HanziLibraryError(f"数据源既不是普通文件也不是目录：{path}")
    for relative_name, file_path in files:
        encoded_name = relative_name.encode("utf-8")
        digest.update(len(encoded_name).to_bytes(4, "big"))
        digest.update(encoded_name)
        file_size = file_path.stat().st_size
        digest.update(file_size.to_bytes(8, "big"))
        with file_path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
                total_bytes += len(chunk)
    return {
        "path": str(path),
        "sha256": digest.hexdigest(),
        "file_count": len(files),
        "byte_size": total_bytes,
    }


def _validate_profile_integrity(profile: dict, line_number: int) -> None:
    """校验逐字档案的身份绑定与语义安全不变量。"""
    character = profile.get("character")
    if not isinstance(character, str) or len(character) != 1:
        raise HanziLibraryError(f"语义档案第 {line_number} 行不是单码点字符")
    expected_codepoint = f"U+{ord(character):04X}"
    expected_symbol = f"HZ_{ord(character):04X}"
    if profile.get("codepoint") != expected_codepoint:
        raise HanziLibraryError(f"语义档案第 {line_number} 行码点与字符不一致")
    if profile.get("symbol_id") != expected_symbol:
        raise HanziLibraryError(f"语义档案第 {line_number} 行 HZID 与字符不一致")
    encoding = profile.get("encoding", {})
    if encoding.get("standard") != "HZID" or encoding.get("value") != expected_symbol:
        raise HanziLibraryError(f"语义档案第 {line_number} 行身份编码绑定无效")
    zhss = profile.get("zhss", {})
    if zhss.get("standard") != "ZHSS" or zhss.get("semantic_slot") != f"ZHSS.CHAR.{expected_codepoint}":
        raise HanziLibraryError(f"语义档案第 {line_number} 行 ZHSS 语义槽与字符不一致")
    programming = profile.get("programming_semantics", {})
    codegen = profile.get("codegen")
    if codegen is not None and (
        programming.get("status") != "active"
        or not isinstance(codegen, dict)
        or codegen.get("status") != "active"
    ):
        raise HanziLibraryError(f"语义档案第 {line_number} 行代码生成目标未经过激活审核")
    for item in profile.get("unicode_knowledge", {}).get("ideographic_description_sequences", []):
        if item.get("codepoint") != expected_codepoint:
            raise HanziLibraryError(f"语义档案第 {line_number} 行 IDS 来源码点与字符不一致")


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
    project_meaning_coverage = 0
    external_gloss_coverage = 0
    dictionary_gloss_coverage = 0
    dictionary_word_links = 0
    unihan_property_characters: dict[str, int] = {}
    programming_semantics = 0
    characters_with_ids = 0
    characters_with_parsed_ids = 0
    ids_sequences_parsed = 0
    ids_sequences_unparsed = 0
    characters_with_related_source_records = 0
    related_source_records = 0
    characters_with_variants = 0
    normalized_variant_records = 0
    characters_with_radical_strokes = 0
    characters_with_total_strokes = 0
    for line_number, line in enumerate(profiles_path.open("r", encoding="utf-8"), 1):
        try:
            profile = json.loads(line)
        except json.JSONDecodeError as exc:
            raise HanziLibraryError(f"语义档案第 {line_number} 行 JSON 无效：{exc}") from exc
        _validate_profile_integrity(profile, line_number)
        status = profile.get("semantic_status", "未定义")
        semantic_statuses[status] = semantic_statuses.get(status, 0) + 1
        pronunciation = profile.get("pronunciation", {})
        if pronunciation.get("options"):
            pronunciation_coverage += 1
        lexical = profile.get("lexical_meanings", {})
        if lexical.get("options"):
            project_meaning_coverage += 1
        if lexical.get("external_glosses"):
            external_gloss_coverage += 1
        if lexical.get("dictionary_glosses"):
            dictionary_gloss_coverage += 1
        if lexical.get("options") or lexical.get("external_glosses") or lexical.get("dictionary_glosses"):
            lexical_coverage += 1
        properties_for_character = {
            item.get("property")
            for item in pronunciation.get("options", [])
            if item.get("property")
        }
        properties_for_character.update(
            item.get("property")
            for item in lexical.get("external_glosses", [])
            if item.get("property")
        )
        for group_name in ("variant_relations", "structure", "reference_data"):
            for property_name, records in profile.get("unicode_knowledge", {}).get(group_name, {}).items():
                if records:
                    properties_for_character.add(property_name)
        for property_name in properties_for_character:
            unihan_property_characters[property_name] = (
                unihan_property_characters.get(property_name, 0) + 1
            )
        if profile.get("composition", {}).get("dictionary_entries"):
            dictionary_word_links += 1
        if profile.get("programming_semantics", {}).get("status") == "active":
            programming_semantics += 1
        unicode_knowledge = profile.get("unicode_knowledge", {})
        ids_records = unicode_knowledge.get("ideographic_description_sequences", [])
        canonical_ids = [item for item in ids_records if not item.get("relation_type")]
        related_ids = [item for item in ids_records if item.get("relation_type")]
        if canonical_ids:
            characters_with_ids += 1
        if related_ids:
            characters_with_related_source_records += 1
            related_source_records += len(related_ids)
        for ids_record in canonical_ids:
            parsed = ids_record.get("parsed_structure", {})
            if parsed.get("status") == "parsed_basic_grammar":
                ids_sequences_parsed += 1
            else:
                ids_sequences_unparsed += 1
        if any(item.get("parsed_structure", {}).get("status") == "parsed_basic_grammar"
               for item in canonical_ids):
            characters_with_parsed_ids += 1
        variant_relations = unicode_knowledge.get("normalized_variant_relations", {})
        if variant_relations:
            characters_with_variants += 1
            normalized_variant_records += sum(len(items) for items in variant_relations.values())
        normalized_structure = unicode_knowledge.get("normalized_structure", {})
        if normalized_structure.get("radical_strokes"):
            characters_with_radical_strokes += 1
        if normalized_structure.get("total_strokes"):
            characters_with_total_strokes += 1

    unihan_characters = len(load_unihan(unihan_path)) if unihan_path else 0
    usource_records = load_usource_ids(usource_path) if usource_path else {}
    unresolved_u_source_records = usource_records.get("@unresolved", [])
    usource_characters = sum(
        1 for codepoint, items in usource_records.items()
        if codepoint.startswith("U+")
        and any(not item.get("relation_type") for item in items)
    )
    related_source_records += len(unresolved_u_source_records)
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
            "characters_with_project_meaning_options": project_meaning_coverage,
            "characters_with_external_glosses": external_gloss_coverage,
            "characters_with_dictionary_character_glosses": dictionary_gloss_coverage,
            "unihan_property_character_coverage": dict(sorted(unihan_property_characters.items())),
            "characters_linked_to_dictionary_words": dictionary_word_links,
            "characters_with_active_programming_semantics": programming_semantics,
            "characters_with_ideographic_description_sequences": characters_with_ids,
            "characters_with_parsed_ideographic_description_sequences": characters_with_parsed_ids,
            "ids_sequences_parsed": ids_sequences_parsed,
            "ids_sequences_unparsed": ids_sequences_unparsed,
            "characters_with_related_u_source_records": characters_with_related_source_records,
            "related_u_source_records": related_source_records,
            "unresolved_u_source_record_count": len(unresolved_u_source_records),
            "unresolved_u_source_records": unresolved_u_source_records,
            "characters_with_normalized_variant_relations": characters_with_variants,
            "normalized_variant_relation_records": normalized_variant_records,
            "characters_with_radical_stroke_records": characters_with_radical_strokes,
            "characters_with_total_stroke_records": characters_with_total_strokes,
            "usource_source_characters_with_ids": usource_characters,
            "semantic_statuses": semantic_statuses,
            "unihan_source_characters": unihan_characters,
            "lexicon_source": str(lexicon_path) if lexicon_path else None,
        },
        "source_integrity": {
            "character_corpus": _source_fingerprint(hanzi_path or DEFAULT_HANZI),
            "semantic_registry": _source_fingerprint(registry_path or DEFAULT_REGISTRY),
            "unihan": _source_fingerprint(unihan_path),
            "usource": _source_fingerprint(usource_path),
            "lexicon": _source_fingerprint(lexicon_path),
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
