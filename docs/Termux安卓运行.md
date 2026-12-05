# Termux（Android）运行指南

本指南提供 Android/Termux 安装路径。Rust 虚拟机直接执行 ZHBC v1 字节码；当前中文源码解析器仍由 Python 前端负责。

## 环境要求

- Android 设备上的 Termux（建议使用 F-Droid 或 Termux 官方 GitHub 发布渠道）。
- 可联网下载软件包、Rust crate 和仓库。
- 建议使用 64 位 Android/ARM64 环境；Cargo 会按当前 Termux 主机架构构建。

## 安装

在 Termux 中执行：

    pkg install -y curl
    curl -L https://raw.githubusercontent.com/110we/Chinese-Compiler/maintenance/editor-ux-optimization/scripts/termux-install.sh -o termux-install.sh
    bash termux-install.sh

脚本会安装 Git、Python、Rust，检出本分支，安装 Python 前端并构建 Rust 虚拟机。脚本不会申请 Android root 权限，也不会修改系统分区。

安装完成后：

    source ~/.bashrc
    zhong 环境
    zhong-rs --help

## 运行中文源码

    cd ~/Chinese-Compiler
    zhong 运行 examples/hello.zhong

此路径使用 Python 前端和当前 Python VM。

## 生成字节码并用 Rust 原生 VM 执行

    cd ~/Chinese-Compiler
    zhong 字节码 examples/hello.zhong -o hello.zhbc.json
    zhong-rs hello.zhbc.json

预期输出：

    你好，世界

此路径的 ZHBC 文件由 Python 编译器生成，执行由 Rust 二进制完成，不需要 Python 参与字节码执行。

## 手动测试

    cd ~/Chinese-Compiler/runtime/rust-vm
    cargo test
    cargo build --release

## 安装数据定位

安装器使用独立 Python 虚拟环境（venv），不会把项目依赖混装进 Termux 的系统 Python。编译器会依次检查源码树、`CHINESE_COMPILER_DATA_DIR` 指定目录、Python 当前安装 scheme、用户安装目录和解释器安装目录，以定位汉字库及语义数据。若使用自定义数据目录，可设置：

    export CHINESE_COMPILER_DATA_DIR="$HOME/.local/share/chinese-native-compiler"

该目录应包含 `hanzi/hanzi.txt` 与 `semantics/registry.json`、`semantics/zhss-core.json` 等数据文件。通常无需手动设置。

## 当前边界

- Rust VM 当前实现 ZHBC v1 指令：常量、变量、列表、索引、算术、一元/逻辑、比较、跳转、函数调用、返回、输出与结束。
- 中文词法/语法分析器由 Python 前端执行；当前支持变量、显示、字符串转义、整数/小数、四则与逻辑运算、比较、列表/索引、条件分支、循环控制、函数与返回值。Rust VM 执行编译后的 ZHBC，不负责解析中文源码。
- Android 设备实测必须在 Termux 中完成；GitHub Linux CI 通过不等于 Android 设备实测通过。
- Rust VM 的 Unicode 变量名校验按 Unicode XID_Start/XID_Continue 规则执行，与 Python 前端标识符规则对齐；组合附加符号也纳入测试。
