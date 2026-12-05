"""Small JSON API used by the standalone Android host application."""
from __future__ import annotations

import io
import json
from typing import Any

from .chinese_compiler import compile_source
from .vm import bytecode_json, run_source


def execute_source(source: str) -> str:
    """Run Chinese source and return a JSON result suitable for the Android UI."""
    try:
        if not isinstance(source, str):
            raise TypeError("源代码必须是字符串")
        output = io.StringIO()
        run_source(source, output=output)
        result: dict[str, Any] = {"ok": True, "output": output.getvalue()}
    except Exception as exc:
        result = {"ok": False, "error": str(exc)}
    return json.dumps(result, ensure_ascii=False)


def compile_to_python(source: str) -> str:
    """Compile source to the legacy Python backend, returning a JSON result."""
    try:
        result: dict[str, Any] = {"ok": True, "code": compile_source(source)}
    except Exception as exc:
        result = {"ok": False, "error": str(exc)}
    return json.dumps(result, ensure_ascii=False)


def compile_to_bytecode(source: str) -> str:
    """Compile source to portable ZHBC v1 JSON."""
    try:
        result: dict[str, Any] = {"ok": True, "bytecode": bytecode_json(source)}
    except Exception as exc:
        result = {"ok": False, "error": str(exc)}
    return json.dumps(result, ensure_ascii=False)
