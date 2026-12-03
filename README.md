# 中文原生编程语言

本项目旨在建立一套以汉字为原生字符基础的编程语言：汉字既可以独立承担语言角色，也可以组合成完整语句，并最终编译为可执行目标。

## 当前阶段

1. **汉字字符库**：`data/hanzi/hanzi.txt`，每行一个 Unicode 统一汉字。
2. **字符解析**：编译器可逐字读取字符，提取码位、Unicode 名称和通用类别。
3. **语言语法**：首版支持变量赋值、显示语句、字符串、数字、变量引用和加法。
4. **执行引擎**：Python 前端生成平台无关的 ZHBC v1 字节码；提供 Python VM 和 Rust 原生 VM 两种执行器。Rust VM 已开始移植，Android/Termux 设备验证仍待完成。

## Python 快速开始

需要 Python 3.10 或更高版本。当前前端仅依赖 Python 标准库。

```bash
python -m pip install .
zhong 环境
zhong 运行 examples/hello.zhong
zhong 字节码 examples/hello.zhong -o build/hello.zhbc.json
zhong 运行字节码 build/hello.zhbc.json
zhong 编译 examples/hello.zhong -o build/hello.py
```

## Android / Termux（Rust 原生虚拟机）

Termux 安装脚本和完整步骤见 [docs/Termux安卓运行.md](docs/Termux安卓运行.md)。

```bash
pkg install -y curl
curl -L https://raw.githubusercontent.com/110we/Chinesecompiler/feature/rust-vm-termux/scripts/termux-install.sh -o termux-install.sh
bash termux-install.sh
source ~/.bashrc
cd ~/Chinesecompiler
zhong 字节码 examples/hello.zhong -o hello.zhbc.json
zhong-rs hello.zhbc.json
```

Rust VM 原生执行 ZHBC 字节码，不需要 Python 参与执行；但目前中文源文件的词法/语法解析和字节码生成仍由 Python 前端完成。Termux 设备兼容性必须以实际设备测试为准。

## 开发测试

```bash
cargo test --manifest-path runtime/rust-vm/Cargo.toml
cargo build --release --manifest-path runtime/rust-vm/Cargo.toml
```

跨平台运行环境设计见 [docs/跨平台运行环境.md](docs/跨平台运行环境.md)，字节码规范见 [docs/字节码与虚拟机.md](docs/字节码与虚拟机.md)。当前 CI 覆盖 Windows、Linux、macOS；Rust VM 另有独立 CI。Android、iOS、WebAssembly 与嵌入式平台仍需专门适配和设备验证。

## 示例

```text
变量 名称 = "世界"
显示("你好，" + 名称)
```

## 署名

- 项目发起人：王林
- AI 协作与技术设计：ChatGPT（OpenAI）

署名仅用于项目说明与贡献记录，不代表 OpenAI 对本项目的官方认证或背书。
