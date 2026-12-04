"""为字符库中的每个汉字建立结构化语义档案。"""
from __future__ import annotations

import json
from pathlib import Path

from .character_registry import _read_registry, character_record, iter_hanzi
from .unihan_import import load_unihan, load_usource_ids, normalize_structure, normalize_variant_relations, normalize_reference_data, VARIANT_PROPERTIES, STRUCTURE_PROPERTIES, REFERENCE_PROPERTIES
from .ids import parse_ids
from .zhss import load_zhss_registry

PROFILE_VERSION = 1


def build_semantic_profiles(output: Path, hanzi_path: Path | None = None,
                            registry_path: Path | None = None,
                            unihan_path: Path | None = None,
                            lexicon_path: Path | None = None,
                            usource_path: Path | None = None) -> int:
    """生成全量 JSONL 档案；有来源的 Unihan 属性与编程语义严格分离。"""
    registry = _read_registry(registry_path)
    unihan = load_unihan(unihan_path) if unihan_path else {}
    usource_ids = load_usource_ids(usource_path) if usource_path else {}
    zhss_entries = load_zhss_registry()['entries']
    words_by_character: dict[str, set[str]] = {}
    dictionary_entries_by_character: dict[str, dict[str, dict]] = {}
    single_character_glosses_by_character: dict[str, dict[tuple, dict]] = {}
    word_readings_by_character: dict[str, dict[tuple, dict]] = {}
    if lexicon_path:
        if not lexicon_path.is_file():
            raise ValueError(f"找不到中文词库：{lexicon_path}")
        with lexicon_path.open("r", encoding="utf-8") as lexicon_stream:
            for line_number, line in enumerate(lexicon_stream, 1):
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"词库第 {line_number} 行 JSON 无效：{exc}") from exc
                syllables = entry.get("syllables", [])
                entry_key = entry.get("entry_id") or json.dumps(
                    [
                        entry.get("simplified", ""),
                        entry.get("traditional", ""),
                        entry.get("pinyin", ""),
                        entry.get("definitions", []),
                    ],
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                forms = []
                simplified = entry.get("simplified", "")
                traditional = entry.get("traditional", "")
                if simplified:
                    forms.append((simplified, "simplified"))
                if traditional and traditional != simplified:
                    forms.append((traditional, "traditional"))
                for word, form in forms:
                    if not word:
                        continue
                    aligned = len(word) == len(syllables)
                    for position, character in enumerate(word):
                        words_by_character.setdefault(character, set()).add(word)
                        dictionary_entries_by_character.setdefault(character, {})[entry_key] = {
                            "entry_id": entry.get("entry_id"),
                            "simplified": entry.get("simplified", ""),
                            "traditional": entry.get("traditional", ""),
                            "pinyin": entry.get("pinyin", ""),
                            "syllables": syllables,
                            "definitions": entry.get("definitions", []),
                            "source": entry.get("source", "CC-CEDICT"),
                            "source_url": entry.get("source_url"),
                            "source_release": entry.get("source_release"),
                            "license": entry.get("license", "CC BY-SA 4.0"),
                            "license_url": entry.get("license_url"),
                        }
                        if len(word) == 1:
                            gloss = {
                                "entry_id": entry.get("entry_id"),
                                "form": form,
                                "pinyin": entry.get("pinyin", ""),
                                "syllables": syllables,
                                "definitions": entry.get("definitions", []),
                                "source": entry.get("source", "CC-CEDICT"),
                                "source_url": entry.get("source_url"),
                                "source_release": entry.get("source_release"),
                                "license": entry.get("license", "CC BY-SA 4.0"),
                                "license_url": entry.get("license_url"),
                            }
                            gloss_key = (entry_key, form, gloss["pinyin"])
                            single_character_glosses_by_character.setdefault(character, {})[gloss_key] = gloss
                        reading = {
                            "word": word,
                            "form": form,
                            "position": position,
                            "syllable": syllables[position] if aligned else None,
                            "pinyin": entry.get("pinyin", ""),
                            "alignment_status": "aligned_by_character_position" if aligned else "unresolved_length_mismatch",
                            "entry_id": entry.get("entry_id"),
                            "source": entry.get("source", "CC-CEDICT"),
                            "source_url": entry.get("source_url"),
                            "source_release": entry.get("source_release"),
                            "license": entry.get("license", "CC BY-SA 4.0"),
                            "license_url": entry.get("license_url"),
                        }
                        key = (reading["word"], reading["form"], position, entry_key, reading["pinyin"])
                        word_readings_by_character.setdefault(character, {})[key] = reading
    zhss_by_character: dict[str, list[dict]] = {}
    for entry in zhss_entries:
        zhss_by_character.setdefault(entry['character'], []).append(entry)
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output.open("w", encoding="utf-8", newline="\n") as target:
        for character in iter_hanzi(hanzi_path):
            record = character_record(character, registry)
            properties = unihan.get(record["codepoint"], {})
            ids_records = []
            for item in usource_ids.get(record["codepoint"], []):
                if item.get("relation_type"):
                    parsed_structure = {
                        "status": "unparsed",
                        "reason": "related_source_entry",
                        "approximate": False,
                        "tree": None,
                        "component_count": 0,
                        "operator_count": 0,
                    }
                else:
                    parsed_structure = parse_ids(item["ids"])
                ids_records.append({**item, "parsed_structure": parsed_structure})
            meanings = record["meaning_options"]
            active = [item for item in meanings if item.get("status") == "active"]
            imported_meanings = properties.get("kDefinition", [])
            imported_readings = [
                item for prop, values in properties.items()
                if prop in {"kMandarin", "kHanyuPinyin", "kCantonese", "kJapaneseOn",
                            "kJapaneseKun", "kKorean", "kTang"}
                for item in values
            ]
            reading_options = list(record["reading_options"]) + imported_readings
            profile = {
                "profile_version": PROFILE_VERSION,
                "character": character,
                "symbol_id": record["symbol_id"],
                "encoding": record["encoding"],
                "codepoint": record["codepoint"],
                "unicode_name": record["unicode_name"],
                "identity_status": "registered",
                "semantic_status": record["semantic_status"],
                "pronunciation": {
                    "status": "registered_candidates" if reading_options else "unreviewed",
                    "options": reading_options,
                    "source": ["project_registry", "Unicode Unihan 18.0.0"] if imported_readings else
                              ("project_registry" if record["reading_options"] else None),
                },
                "lexical_meanings": {
                    "status": "registered" if meanings or imported_meanings or single_character_glosses_by_character.get(character) else "unreviewed",
                    "options": meanings,
                    "external_glosses": imported_meanings,
                    "dictionary_glosses": sorted(
                        single_character_glosses_by_character.get(character, {}).values(),
                        key=lambda item: (item["form"], item["pinyin"], item.get("entry_id") or ""),
                    ),
                    "evidence": imported_meanings,
                },
                "programming_semantics": {
                    "status": "active" if active else "unassigned",
                    "options": active,
                },
                "zhss": {
                    "standard": "ZHSS",
                    "version": "0.1.0",
                    "status": ("ambiguous" if len(zhss_by_character.get(character, [])) > 1
                               else "draft" if zhss_by_character.get(character) else "unassigned"),
                    "options": zhss_by_character.get(character, []),
                    "semantic_slot": f"ZHSS.CHAR.U+{ord(character):04X}",
                    "requires_explicit_choice": len(zhss_by_character.get(character, [])) > 1,
                },
                "unicode_knowledge": {
                    "status": "registered" if any(prop in properties for prop in VARIANT_PROPERTIES | STRUCTURE_PROPERTIES | REFERENCE_PROPERTIES) or ids_records else "unreviewed",
                    "variant_relations": {prop: properties[prop] for prop in sorted(VARIANT_PROPERTIES) if prop in properties},
                    "normalized_variant_relations": normalize_variant_relations(properties),
                    "structure": {prop: properties[prop] for prop in sorted(STRUCTURE_PROPERTIES) if prop in properties},
                    "normalized_structure": normalize_structure(properties),
                    "reference_data": {
                        prop: properties[prop]
                        for prop in sorted(REFERENCE_PROPERTIES)
                        if prop in properties
                    },
                    "normalized_reference_data": normalize_reference_data(properties),
                    "ideographic_description_sequences": ids_records,
                },
                "composition": {
                    "status": "registered" if words_by_character.get(character) else "unreviewed",
                    "word_entries": sorted(words_by_character.get(character, set())),
                    "dictionary_entries": sorted(
                        dictionary_entries_by_character.get(character, {}).values(),
                        key=lambda item: (item["simplified"], item["pinyin"], item.get("entry_id") or ""),
                    ),
                    "word_readings": sorted(
                        word_readings_by_character.get(character, {}).values(),
                        key=lambda item: (item["word"], item["form"], item["position"], item.get("entry_id") or ""),
                    ),
                    "word_reading_status": (
                        "ambiguous" if len({item["syllable"] for item in word_readings_by_character.get(character, {}).values()
                                            if item["syllable"] is not None}) > 1
                        else "registered_candidates" if word_readings_by_character.get(character)
                        else "unreviewed"
                    ),
                    "requires_context_for_reading": len({
                        item["syllable"] for item in word_readings_by_character.get(character, {}).values()
                        if item["syllable"] is not None
                    }) > 1,
                    "matching": "longest_match",
                },
                "context_rules": [],
                "codegen": record["codegen"],
                "review": {
                    "status": "pending" if not active else "reviewed",
                    "requires_dictionary_evidence": True,
                    "requires_semantic_approval": True,
                },
            }
            target.write(json.dumps(profile, ensure_ascii=False) + "\n")
            count += 1
    return count
