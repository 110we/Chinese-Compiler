# 中文原生编程语言

本项目旨在建立一套以汉字为原生字符基础的编程语言：汉字既可以独立承担语言角色，也可以组合成完整语句，并最终编译为可执行目标。

## 当前阶段

1. **汉字字符库**：`data/hanzi/hanzi.txt`，每行一个 Unicode 统一汉字。
2. **字符解析**：编译器可逐字读取字符，提取码位、Unicode 名称和通用类别。
3. **语言语法**：首版支持变量赋值、显示语句、字符串、数字、变量引用和加法。
4. **编译后端**：首版生成 Python 源码，作为可验证的中间落地后端；暂不声称已生成原生机器码。

## 快速开始

需要 Python 3.10 或更高版本。当前运行环境仅依赖 Python 标准库。中文程序可由内置栈式虚拟机直接执行；Python 后端暂时保留用于生成兼容代码。

安装命令行入口：

```bash
python -m pip install .
zhong 环境
zhong 运行 examples/hello.zhong
zhong 字节码 examples/hello.zhong -o build/hello.json
zhong 编译 examples/hello.zhong -o build/hello.py
```

不安装也可直接运行：

```bash
python -m compiler.cli 环境
python -m compiler.cli 运行 examples/hello.zhong
```

跨平台运行环境设计与支持边界见 [docs/跨平台运行环境.md](docs/跨平台运行环境.md)。当前 CI 覆盖 Windows、Linux、macOS；Android、iOS、WebAssembly 与嵌入式平台仍需专门适配和设备验证。虚拟机字节码设计见 `compiler/bytecode.py` 与 `compiler/vm.py`。

解析整个汉字库并生成逐字 Unicode 分析记录：

```bash
python compiler/chinese_compiler.py --analyze data/hanzi/hanzi.txt -o build/hanzi-analysis.jsonl
```

## 示例

```text
变量 名称 = "世界"
显示("你好，" + 名称)
```

## 署名

- 项目发起人：王林
- AI 协作与技术设计：ChatGPT（OpenAI）

署名仅用于项目说明与贡献记录，不代表 OpenAI 对本项目的官方认证或背书。
