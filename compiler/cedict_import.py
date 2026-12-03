"""CC-CEDICT 导入、查询与最长匹配分词；保留读音/义项候选和来源。"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

SOURCE_NAME = "CC-CEDICT"
SOURCE_URL = "https://www.mdbg.net/chinese/dictionary?page=cc-cedict"
SOURCE_LICENSE = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
_ENTRY = re.compile(r"^(\\S+)\\s+(\\S+)\\s+\\[([^\\]]+)\\]\\s+/(.*)/\\s*$")


class LexiconError(ValueError):
    """词库格式错误、缺失或查询存在歧义。"""


def _parse_line(line: str, line_number: int, release: str | None = None) -> dict | None:
    match = _ENTRY.match(line.strip())
    if not match:
        return None
    traditional, simplified, pinyin, glosses = match.groups()
    definitions = [item.strip() for item in glosses.split("/") if item.strip()]
    if not definitions:
        return None
    syllables = pinyin.split()
    identity = "\\0".join((traditional, simplified, pinyin, *definitions))
    entry_id = "CEDICT_" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20].upper()
    return {
        "entry_id": entry_id,
        "traditional": traditional,
        "simplified": simplified,
        "pinyin": pinyin,
        "syllables": syllables,
        "definitions": definitions,
        "source": SOURCE_NAME,
        "source_url": SOURCE_URL,
        "license": SOURCE_LICENSE,
        "license_url": LICENSE_URL,
        "source_release": release,
        "source_line": line_number,
    }


def import_cedict(source: Path, output: Path) -> dict:
    """导入 CC-CEDICT 文本文件，去重后流式输出 JSONL。"""
    if not source.is_file():
        raise LexiconError(f"找不到 CC-CEDICT 文件：{source}")
    output.parent.mkdir(parents=True, exist_ok=True)
    release = None
    count = duplicates = malformed = 0
    seen: set[str] = set()
    with source.open("r", encoding="utf-8-sig") as stream, output.open(
        "w", encoding="utf-8", newline="\\n"
    ) as target:
        for line_number, raw in enumerate(stream, 1):
            line = raw.strip()
            if line.startswith("#! date="):
                release = line.partition("=")[2].strip()
                continue
            if not line or line.startswith("#"):
                continue
            record = _parse_line(line, line_number, release)
            if record is None:
                malformed += 1
                continue
            if record["entry_id"] in seen:
                duplicates += 1
                continue
            seen.add(record["entry_id"])
            target.write(json.dumps(record, ensure_ascii=False) + "\\n")
            count += 1
    if count == 0:
        output.unlink(missing_ok=True)
        raise LexiconError("没有解析到有效词条；请确认输入为 CC-CEDICT UTF-8 文本格式")
    return {
        "source": SOURCE_NAME,
        "source_release": release,
        "entries": count,
        "duplicates": duplicates,
        "malformed_lines": malformed,
        "output": str(output),
        "license": SOURCE_LICENSE,
        "license_url": LICENSE_URL,
    }


def load_lexicon(path: Path) -> tuple[dict, dict]:
    """构建简体/繁体双索引；同词的多音、多义候选全部保留。"""
    if not path.is_file():
        raise LexiconError(f"找不到词库文件：{path}")
    index: dict[str, list[dict]] = {}
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError as exc:
                raise LexiconError(f"词库第 {line_number} 行 JSON 无效：{exc}") from exc
            if not isinstance(entry, dict) or not entry.get("simplified") or not entry.get("traditional"):
                raise LexiconError(f"词库第 {line_number} 行缺少简体或繁体词形")
            for word in {entry["simplified"], entry["traditional"]}:
                index.setdefault(word, []).append(entry)
    trie: dict = {}
    for word, candidates in index.items():
        node = trie
        for character in word:
            node = node.setdefault(character, {})
        node[""] = candidates
    return index, trie


def lookup_word(word: str, lexicon_path: Path) -> dict:
    if not word:
        raise LexiconError("查询词不能为空")
    index, _ = load_lexicon(lexicon_path)
    candidates = index.get(word, [])
    if not candidates:
        return {"word": word, "status": "not_found", "candidates": []}
    readings = sorted({item["pinyin"] for item in candidates})
    return {
        "word": word,
        "status": "ambiguous" if len(readings) > 1 else "found",
        "requires_explicit_choice": len(readings) > 1,
        "readings": readings,
        "candidates": candidates,
    }


def select_word_entry(word: str, choice: str, lexicon_path: Path) -> dict:
    result = lookup_word(word, lexicon_path)
    matches = [
        item for item in result["candidates"]
        if choice == item["entry_id"] or choice == item["pinyin"]
    ]
    if len(matches) != 1:
        choices = "、".join(sorted({item["pinyin"] for item in result["candidates"]}))
        raise LexiconError(f"词语“{word}”无法唯一匹配“{choice}”；可选读音：{choices or '无'}")
    return matches[0]


def segment_text(text: str, lexicon_path: Path) -> list[dict]:
    """按最长词匹配分词；未命中时保留单字符，不丢失任何输入文字。"""
    if not isinstance(text, str):
        raise LexiconError("分词输入必须是文本")
    _, trie = load_lexicon(lexicon_path)
    output: list[dict] = []
    cursor = 0
    while cursor < len(text):
        node = trie
        scan = cursor
        best = None
        while scan < len(text) and text[scan] in node:
            node = node[text[scan]]
            scan += 1
            if "" in node:
                best = (scan, node[""])
        if best is None:
            output.append({"text": text[cursor], "kind": "unmatched_character", "candidates": []})
            cursor += 1
            continue
        end, candidates = best
        word = text[cursor:end]
        readings = sorted({item["pinyin"] for item in candidates})
        output.append({
            "text": word,
            "kind": "word",
            "status": "ambiguous" if len(readings) > 1 else "matched",
            "requires_explicit_choice": len(readings) > 1,
            "readings": readings,
            "candidates": candidates,
        })
        cursor = end
    return output
