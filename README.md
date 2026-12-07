# 中文原生编程语言

本项目旨在建立一套以汉字为原生字符基础的编程语言：汉字既可以独立承担语言角色，也可以组合成完整语句，并最终编译为可执行目标。

## 当前阶段

1. **汉字字符库**：`data/hanzi/hanzi.txt`，每行一个 Unicode 统一汉字。
2. **字符解析**：编译器可逐字读取字符，提取码位、Unicode 名称和通用类别。
3. **语言语法**：首版支持变量赋值、显示语句、字符串、数字、变量引用和加法。
4. **编译后端**：首版生成 Python 源码，作为可验证的中间落地后端；暂不声称已生成原生机器码。

## 快速开始

需要 Python 3.10 或更高版本。

```bash
python compiler/chinese_compiler.py examples/hello.zhong -o build/hello.py
python build/hello.py
```

解析整个汉字库并生成逐字 Unicode 分析记录：

```bash
python compiler/chinese_compiler.py --analyze data/hanzi/hanzi.txt -o build/hanzi-analysis.jsonl
```

## 示例

```text
变量 名称 = "世界"
显示("你好，" + 名称)
```

## 测试与安装

```bash
# 运行单元测试
python -m unittest discover -s tests -v

# 可选：以可编辑模式安装 CLI（提供 zhongc 命令）
pip install -e .
```

## 许可证

本项目采用 MIT 许可证，详见 [LICENSE](LICENSE)。

## 署名

- 项目发起人：王林
- AI 协作与技术设计：ChatGPT（OpenAI）

署名仅用于项目说明与贡献记录，不代表 OpenAI 对本项目的官方认证或背书。

## 发行版

- 最新正式发行版：[`v1.0.0`](https://github.com/110we/Chinese-Compiler/releases/tag/v1.0.0)（含完整发行包与 `SHA256SUMS.txt` 校验清单）。
