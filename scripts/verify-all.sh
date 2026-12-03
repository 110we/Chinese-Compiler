#!/usr/bin/env bash
# Full repository verification: Python frontend, all data libraries, ZHBC and Rust VM.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONUTF8=1

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || PYTHON=python
echo "== Runtime environment =="
"$PYTHON" -m compiler.cli 环境

echo "== Parse all JSON/JSONL source registries and schemas =="
"$PYTHON" - <<'PY'
import json
from pathlib import Path
for path in sorted(Path("data").rglob("*.json")):
    with path.open(encoding="utf-8") as stream:
        json.load(stream)
    print("JSON OK:", path)
PY

echo "== Python regression suite =="
"$PYTHON" -m unittest discover -s tests -v

mkdir -p build
echo "== Compile and execute example with Python VM =="
"$PYTHON" -m compiler.cli 编译 examples/hello.zhong -o build/hello.py
"$PYTHON" build/hello.py
"$PYTHON" -m compiler.cli 运行 examples/hello.zhong
"$PYTHON" -m compiler.cli 字节码 examples/hello.zhong -o build/hello.zhbc.json
"$PYTHON" -m compiler.cli 运行字节码 build/hello.zhbc.json

echo "== Build and validate complete character / encoding / semantic libraries =="
"$PYTHON" -m compiler.cli 字符库 生成 -o build/hanzi-manifest.jsonl
"$PYTHON" -m compiler.cli 编码库 校验 --预期数量 101997
"$PYTHON" -m compiler.cli 编码库 生成 -o build/hzid-map.jsonl
"$PYTHON" -m compiler.cli 语义库 建档 -o build/semantic-profiles.jsonl
"$PYTHON" - <<'PY'
import json
from pathlib import Path
expected = 101997
for name in ("hanzi-manifest.jsonl", "hzid-map.jsonl", "semantic-profiles.jsonl"):
    path = Path("build") / name
    count = sum(1 for line in path.open(encoding="utf-8") if line.strip())
    assert count == expected, f"{name}: expected {expected}, got {count}"
    for line in path.open(encoding="utf-8"):
        json.loads(line)
    print(f"{name}: {count} records OK")
PY

if command -v cargo >/dev/null 2>&1; then
  echo "== Rust VM tests and release build =="
  cargo test --manifest-path runtime/rust-vm/Cargo.toml
  cargo build --release --manifest-path runtime/rust-vm/Cargo.toml
  echo "== Cross-runtime ZHBC smoke test =="
  runtime/rust-vm/target/release/zhong-vm build/hello.zhbc.json
else
  echo "cargo not found: Rust VM build skipped (Python VM and library checks completed)."
fi

echo "ALL AVAILABLE CHECKS PASSED"
