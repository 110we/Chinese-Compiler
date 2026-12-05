"""汉字、关键字、指令与编程入门知识查询。"""
from __future__ import annotations
import json
import unicodedata

import os
from pathlib import Path

_PROFILE_CACHE: dict[str, dict] = {}
_PROFILE_OFFSET_INDEX: dict[str, dict] = {}

def _profile_candidates() -> list[Path]:
    configured = os.environ.get("CHINESE_COMPILER_SEMANTIC_PROFILES")
    candidates = [Path(configured).expanduser()] if configured else []
    candidates.extend([
        Path.cwd() / "build" / "hanzi-library" / "semantic-profiles.jsonl",
        Path.cwd() / "build" / "semantic-profiles.jsonl",
        resolve_data_file("semantics/semantic-profiles.jsonl"),
    ])
    unique = []
    seen = set()
    for path in candidates:
        key = str(path)
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique

def _profile_readings(profile: dict) -> list[str]:
    """只把普通话拼音作为拼音检索；保留词典与语境读音候选。"""
    values = []
    pronunciation = profile.get("pronunciation", {})
    for item in pronunciation.get("options", []):
        if isinstance(item, dict):
            prop = item.get("property")
            if prop == "kHanyuPinyin":
                raw = str(item.get("value", ""))
                _, separator, candidates = raw.partition(":")
                if not separator:
                    continue
                for candidate in candidates.split(","):
                    candidate = candidate.strip()
                    if candidate and candidate not in values:
                        values.append(candidate)
                continue
            if prop and prop != "kMandarin":
                continue
            value = item.get("pinyin") or item.get("value")
        else:
            value = str(item)
        if value and value not in values:
            values.append(value)
    lexical = profile.get("lexical_meanings", {})
    for item in lexical.get("dictionary_glosses", []):
        value = item.get("pinyin") if isinstance(item, dict) else None
        if value and value not in values:
            values.append(value)
    composition = profile.get("composition", {})
    for item in composition.get("word_readings", []):
        value = item.get("syllable") if isinstance(item, dict) else None
        if value and value not in values:
            values.append(value)
    return values

def _load_profile_index(characters: set[str] | None = None, pinyin_query: str | None = None) -> dict[str, dict]:
    """首次建立轻量字节偏移索引，之后只读取命中的逐字 JSONL 记录。"""
    wanted = characters or set()
    for path in _profile_candidates():
        try:
            stat = path.stat()
            cache_key = f"{path.resolve()}:{stat.st_mtime_ns}:{stat.st_size}"
            cached = _PROFILE_CACHE.setdefault(cache_key, {})
            index = _PROFILE_OFFSET_INDEX.get(cache_key)
            if index is None:
                offsets: dict[str, int] = {}
                pinyin_characters: dict[str, set[str]] = {}
                with path.open("rb") as stream:
                    while True:
                        offset = stream.tell()
                        raw = stream.readline()
                        if not raw:
                            break
                        if not raw.strip():
                            continue
                        try:
                            record = json.loads(raw)
                        except (json.JSONDecodeError, UnicodeDecodeError):
                            continue
                        if not isinstance(record, dict):
                            continue
                        character = record.get("character")
                        if not isinstance(character, str) or len(character) != 1:
                            continue
                        offsets[character] = offset
                        for reading in _profile_readings(record):
                            normalized = _normalize_pinyin(reading)
                            if normalized:
                                pinyin_characters.setdefault(normalized, set()).add(character)
                index = {"offsets": offsets, "pinyin": pinyin_characters}
                _PROFILE_OFFSET_INDEX.clear()
                _PROFILE_OFFSET_INDEX[cache_key] = index
            selected = set(wanted)
            if pinyin_query:
                normalized_query = _normalize_pinyin(pinyin_query)
                for reading, matches in index["pinyin"].items():
                    if normalized_query and normalized_query in reading:
                        selected.update(matches)
            missing = selected.difference(cached)
            if missing:
                with path.open("rb") as stream:
                    for character in missing:
                        offset = index["offsets"].get(character)
                        if offset is None:
                            continue
                        stream.seek(offset)
                        raw = stream.readline()
                        try:
                            record = json.loads(raw)
                        except (json.JSONDecodeError, UnicodeDecodeError):
                            continue
                        if isinstance(record, dict):
                            cached[character] = record
            return {character: cached[character] for character in selected if character in cached}
        except OSError:
            continue
    return {}


def _profile_chinese_meanings(profile: dict) -> list[str]:
    """只接受明确标注为中文的词义；Unihan/CC-CEDICT 英文释义另栏展示。"""
    meanings = []
    lexical = profile.get("lexical_meanings", {})
    for item in lexical.get("options", []):
        if not isinstance(item, dict):
            continue
        language = str(item.get("language", "")).lower()
        if language not in {"zh", "zh-cn", "zh-hans", "中文"}:
            continue
        value = item.get("meaning") or item.get("value")
        if value:
            meanings.append(str(value))
    return list(dict.fromkeys(meanings))

def _profile_external_meanings(profile: dict) -> list[dict]:
    lexical = profile.get("lexical_meanings", {})
    return [item for item in lexical.get("external_glosses", []) if isinstance(item, dict)]

def _profile_dictionary_glosses(profile: dict) -> list[dict]:
    lexical = profile.get("lexical_meanings", {})
    return [item for item in lexical.get("dictionary_glosses", []) if isinstance(item, dict)]


def _merge_profile_learning(learning: dict, profiles: dict[str, dict]) -> dict:
    merged = {"characters": dict(learning.get("characters", {}))}
    for character, profile in profiles.items():
        current = dict(merged["characters"].get(character, {}))
        readings = _profile_readings(profile)
        meanings = _profile_chinese_meanings(profile)
        if readings:
            current["pinyin"] = list(dict.fromkeys(list(current.get("pinyin", [])) + readings))
        if meanings:
            current["meaning"] = "；".join(dict.fromkeys(
                ([current["meaning"]] if current.get("meaning") else []) + meanings
            ))
        if current:
            current["sources"] = {
                "pronunciation": profile.get("pronunciation", {}).get("source"),
                "lexical_meanings": profile.get("lexical_meanings", {}).get("external_glosses", []),
            }
            merged["characters"][character] = current
    return merged
from .chinese_compiler import load_registry
from .paths import resolve_data_file
from .zhss import load_zhss_registry

def _normalize_pinyin(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.strip().lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn" and not c.isspace())

def _load_learning_data() -> dict:
    path = resolve_data_file("semantics/hanzi-learning-core.json")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"characters": {}}

def _zhss_by_character() -> dict[str, list[dict]]:
    grouped = {}
    for entry in load_zhss_registry().get("entries", []):
        grouped.setdefault(entry["character"], []).append(entry)
    return grouped

def _word_pinyin(word: str, learning: dict) -> str:
    return " ".join("/".join(learning.get("characters", {}).get(c, {}).get("pinyin", [])) or "待补充" for c in word)


def _dictionary_word_entries(word: str, profiles: dict[str, dict]) -> list[dict]:
    """从逐字档案聚合命中的 CC-CEDICT 词条，保留多音、多义候选。"""
    entries = {}
    for character in word:
        profile = profiles.get(character, {})
        for item in profile.get("composition", {}).get("dictionary_entries", []):
            if word not in {item.get("simplified"), item.get("traditional")}:
                continue
            key = item.get("entry_id") or json.dumps(
                [item.get("simplified"), item.get("traditional"), item.get("pinyin"), item.get("definitions", [])],
                ensure_ascii=False, sort_keys=True,
            )
            entries[key] = item
    return list(entries.values())

def _dictionary_word_entry(word: str, entries: list[dict]) -> dict:
    readings = list(dict.fromkeys(item.get("pinyin", "") for item in entries if item.get("pinyin")))
    meanings = list(dict.fromkeys(
        meaning for item in entries for meaning in item.get("definitions", []) if meaning
    ))
    return {
        "word": word,
        "kind": "词典词条",
        "pinyin": "；".join(readings) if readings else "词语读音待补充",
        "character_meaning": "该词的中文常用释义资料尚未收录；下方为外部词典参考释义。",
        "meaning": "该词的中文常用释义资料尚未收录；下方为外部词典参考释义。",
        "dictionary_meanings": meanings,
        "programming_language": "中文原生编程语言（ZHONG）",
        "programming_semantics": "普通词典词条，不是编程指令",
        "programming_meaning": "该词目前没有被登记为 ZHONG 编程指令。",
        "how_to_write": "普通词语不能直接作为指令；请使用查询结果中标记为 active 的编译器关键字。",
        "example": "",
        "dictionary_entries": entries,
        "dictionary_sources": list(dict.fromkeys(item.get("source", "CC-CEDICT") for item in entries)),
        "status": "词典资料",
    }

def _syntax_for(word: str, token: str | None) -> str:
    patterns = {"变量":"变量 名称 = 表达式","显示":"显示(表达式)","打印":"打印(表达式)","若":"若 (条件) { 语句 }","如果":"如果 (条件) { 语句 }","否则":"否则 { 语句 }","循环":"循环 (条件) { 语句 }","函数":"函数 函数名(参数) { 语句 }","返回":"返回 表达式","真":"变量 开关 = 真","假":"变量 开关 = 假","且":"条件一 且 条件二","或":"条件一 或 条件二","非":"非 条件","跳出":"跳出","继续":"继续"}
    return patterns.get(word, {"VAR":"变量 名称 = 表达式","SHOW":"显示(表达式)","IF":"若 (条件) { 语句 }","ELSE":"否则 { 语句 }","WHILE":"循环 (条件) { 语句 }","FUNCTION":"函数 函数名(参数) { 语句 }","RETURN":"返回 表达式"}.get(token or "", "请结合示例与当前语法规范使用。"))

def _entry(word: str, definition: dict, kind: str, learning: dict) -> dict:
    token = definition.get("token")
    meaning = definition.get("meaning", definition.get("description", ""))
    examples = {"变量":'变量 名字 = "小明"',"显示":'显示("你好")',"打印":'打印("你好")',"若":'若 (分数 >= 60) { 显示("及格") }',"如果":'如果 (分数 >= 60) { 打印("及格") }',"否则":'否则 { 显示("再试一次") }',"循环":'循环 (计数 < 3) { 显示(计数) }',"函数":'函数 打招呼(名字) { 显示(名字) }',"返回":"返回 结果","+":"变量 总数 = 2 + 3","-":"变量 差 = 5 - 2","*":"变量 积 = 2 * 3","/":"变量 商 = 6 / 2","%":"变量 余数 = 7 % 3","==":'若 (分数 == 100) { 显示("满分") }'}
    friendly = {"VAR":"创建一个名字，用来保存数据。","SHOW":"把文字或计算结果显示给人看。","IF":"检查条件；条件成立才执行代码块。","ELSE":"前面的条件不成立时执行这里。","WHILE":"条件成立时重复执行代码块。","FUNCTION":"把一段操作打包成可调用的函数。","RETURN":"结束当前函数，并把结果交回去。","TRUE":"表示成立。","FALSE":"表示不成立。","NOT":"把真假反过来。","AND":"两个条件都成立，结果才成立。","OR":"至少一个条件成立，结果就成立。","NULL":"表示暂时没有数据。"}
    parts=[{"character":c,"pinyin":learning.get("characters",{}).get(c,{}).get("pinyin",[]),"meaning":learning.get("characters",{}).get(c,{}).get("meaning","常用字义资料待补充。")} for c in word if ord(c)>127]
    char_meaning="；".join(f'{p["character"]}：{p["meaning"]}' for p in parts)
    prog_meaning=meaning or friendly.get(token,"用于表达式计算。")
    return {"word":word,"kind":kind,"pinyin":_word_pinyin(word,learning),"character_breakdown":parts,"character_meaning":char_meaning,"token":token or "运算符","meaning":prog_meaning,"programming_language":"中文原生编程语言（ZHONG）","programming_semantics":token or "运算符","programming_meaning":prog_meaning,"how_to_write":_syntax_for(word,token),"child_explanation":friendly.get(token,prog_meaning),"example":examples.get(word,""),"difficulty":"入门" if token in {"SHOW","VAR","TRUE","FALSE"} else "基础","status":definition.get("status","active"),"source":definition.get("source","内置语义注册表"),"readings":[]}

def _single_character_entry(character: str, definition: dict | None = None, learning: dict | None = None, zhss: dict | None = None, profile: dict | None = None) -> dict:
    definition=definition or {}; learning=learning or {"characters":{}}; zhss=zhss or {}
    info=learning.get("characters",{}).get(character,{})
    profile=profile or {}
    pinyin=info.get("pinyin",[]) or [x.get("pinyin","") for x in definition.get("reading_options",[])]
    options=zhss.get(character,[])
    programming=[{"semantic_id":x.get("semantic_id"),"category":x.get("category"),"label":x.get("label_zh"),"meaning":x.get("definition"),"status":x.get("status"),"selection_policy":x.get("selection_policy"),"token":x.get("codegen",{}).get("opcode") if isinstance(x.get("codegen"),dict) else None} for x in options]
    active=[x for x in programming if x["status"]=="active"]
    status="active" if active else ("候选/草稿，尚不可作为已启用指令" if programming else "未登记")
    prog_meaning="；".join(x["meaning"] for x in (active or programming)) if programming else "这个字目前没有登记项目编程语义。"
    lexical=info.get("meaning","常用字义资料尚未收录；外部词典释义会单独列出，不作为中文本义。")
    external_meanings=_profile_external_meanings(profile)
    dictionary_glosses=_profile_dictionary_glosses(profile)
    dictionary_meanings=list(dict.fromkeys(
        meaning for item in dictionary_glosses for meaning in item.get("definitions",[]) if meaning
    ))
    dictionary_readings=list(dict.fromkeys(
        item.get("pinyin","") for item in dictionary_glosses if item.get("pinyin")
    ))
    return {"word":character,"kind":"单字","pinyin":"、".join(pinyin) if pinyin else "拼音资料待补充","character_meaning":lexical,"meaning":lexical,"programming_language":"中文原生编程语言（ZHONG）","programming_semantics":status,"programming_meaning":prog_meaning,"programming_options":programming,"how_to_write":"单字本身目前不能直接作为指令使用。只有项目语义状态为 active 且解析器已支持时，才能按对应语法编写。","child_explanation":"汉字的普通含义与编程语言定义是两回事；项目语义只有经过审核并接入编译器后才可执行。","readings":pinyin,"example":"","difficulty":"字库资料","status":definition.get("status","未登记"),"source":"汉字学习资料 + 导入语义档案 + ZHSS 项目语义注册表", "dictionary_sources":list(dict.fromkeys(item.get("source", "外部字典") for item in profile.get("lexical_meanings",{}).get("external_glosses",[]) + profile.get("lexical_meanings",{}).get("dictionary_glosses",[]) if isinstance(item, dict))), "dictionary_entries":profile.get("composition",{}).get("dictionary_entries",[]),"dictionary_glosses":dictionary_glosses,"dictionary_meanings":dictionary_meanings,"dictionary_readings":dictionary_readings,"external_meanings":external_meanings,"codepoint":f"U+{ord(character):04X}","unicode_name":unicodedata.name(character,"Unicode 名称暂未收录")}

def search_instruction(query: str) -> list[dict]:
    query=query.strip()
    if not query: return []
    normalized=_normalize_pinyin(query); registry=load_registry(); has_hanzi=any(ord(character)>127 for character in query); profiles=_load_profile_index(set(query) if has_hanzi else None, None if has_hanzi else normalized); learning=_merge_profile_learning(_load_learning_data(),profiles); zhss=_zhss_by_character()
    results=[]; seen=set()
    def add(item):
        key=(item["word"],item["kind"])
        if key not in seen: seen.add(key); results.append(item)
    for word,definition in registry.get("keywords",{}).items():
        item=_entry(word,definition,"关键字/指令",learning)
        dictionary_entries=_dictionary_word_entries(word,profiles)
        if dictionary_entries:
            item["dictionary_entries"]=dictionary_entries
            item["dictionary_readings"]=list(dict.fromkeys(x.get("pinyin","") for x in dictionary_entries if x.get("pinyin")))
            item["dictionary_meanings"]=list(dict.fromkeys(m for x in dictionary_entries for m in x.get("definitions",[]) if m))
        searchable=" ".join((word,str(item["token"]),str(item["meaning"]),item["pinyin"],item["character_meaning"],item["how_to_write"],item["example"]))
        if query==word or (len(query)>1 and (query in searchable or word in query)) or query==item["token"] or (normalized and normalized in _normalize_pinyin(item["pinyin"])): add(item)
    for word,definition in registry.get("operators",{}).items():
        item=_entry(word,definition,"运算符",learning)
        if query==word or query in str(item["meaning"]): add(item)
    dictionary_entries=_dictionary_word_entries(query,profiles) if len(query)>1 else []
    if dictionary_entries:
        add(_dictionary_word_entry(query,dictionary_entries))
    single=registry.get("single_characters",{})
    for char in sorted(set(single)|set(zhss)|set(learning.get("characters",{}))):
        item=_single_character_entry(char,single.get(char),learning,zhss,profiles.get(char))
        if query==char or char in query or (normalized and normalized in _normalize_pinyin(item["pinyin"])): add(item)
    if len(query)==1 and (0x3400<=ord(query)<=0x4DBF or 0x4E00<=ord(query)<=0x9FFF or 0xF900<=ord(query)<=0xFAFF or 0x20000<=ord(query)<=0x2FA1F) and not any(x["word"]==query for x in results):
        add(_single_character_entry(query,learning=learning,zhss=zhss,profile=profiles.get(query)))
    return results

def list_instructions() -> list[dict]:
    registry=load_registry(); words=set(registry.get("keywords",{})) | set(registry.get("operators",{})); characters={character for word in words for character in word if ord(character)>127}; profiles=_load_profile_index(characters); learning=_merge_profile_learning(_load_learning_data(),profiles)
    return [_entry(w,d,"关键字/指令",learning) for w,d in registry.get("keywords",{}).items()]+[_entry(w,d,"运算符",learning) for w,d in registry.get("operators",{}).items()]

def search_instruction_json(query: str) -> str:
    return json.dumps(search_instruction(query),ensure_ascii=False)
