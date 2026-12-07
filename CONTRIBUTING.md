# 贡献指南

## 开发原则

- 语言规范、字符身份（HZID）、语义身份（ZHSS）、语法节点身份（ZHAST）和执行指令（ZHBC）必须分层，不得混用。
- 新增语法必须连通词法分析、解析、AST、类型/语义检查、字节码生成、Python VM、Rust VM（若涉及执行）和测试。
- 不得把候选语义、未审核语义或占位符描述成已实现功能。
- 多音、多义存在歧义时必须保留候选并要求显式选择，不得静默猜测。

## 本地验证

```bash
python -m unittest discover -s tests -v
python -m pip install .
zhong 环境
zhong 运行 examples/hello.zhong
zhong 字节码 examples/hello.zhong -o build/hello.zhbc.json
zhong 运行字节码 build/hello.zhbc.json
cargo test --manifest-path runtime/rust-vm/Cargo.toml
cargo build --release --manifest-path runtime/rust-vm/Cargo.toml
```

## 提交要求

- 提交前检查 `git diff --check`、测试结果、文档和 CI。
- 不提交生成目录（build、dist、target、缓存）或密钥。
- 语义和字节码变更必须同步更新规范与兼容性测试。
