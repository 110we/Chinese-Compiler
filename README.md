# 中文原生编程语言

本项目旨在建立一套以汉字为原生字符基础的编程语言：汉字既可以独立承担语言角色，也可以组合成完整语句，并最终编译为可执行目标。

## 当前阶段

1. **汉字字符库**：`data/hanzi/hanzi.txt`，每行一个 Unicode 统一汉字。
2. **字符解析**：编译器可逐字读取字符，提取码位、Unicode 名称和通用类别。
3. **语言语法**：支持变量赋值、显示语句、字符串、数字、空值、变量引用、算术与逻辑运算、比较、条件分支、循环控制（跳出/继续）、函数与返回值、同类型列表/嵌套列表、索引读取与元素修改。
4. **统一字节码**：Python 前端生成平台无关的 ZHBC v1；Python VM 与 Rust VM 可执行同一格式，并支持空值与中文布尔值显示。
5. **双运行模式**：Rust VM 支持原生模式与 OCI 容器模式。
6. **AST 身份系统（ZHAST）**：每个语法树节点具有可重复生成的路径 ID 和稳定节点类型 ID；类型检查结果随 AST 节点记录。
7. **逐字字符编译清单**：为 Unicode 18.0 字库中的 101,997 个汉字生成唯一内部编号、码点、读音/语义状态和代码生成绑定记录；未定义语义不会被伪造为可执行指令。

## 快速开始（Python 前端）

需要 Python 3.10 或更高版本。当前中文源码前端仍使用 Python 标准库。

```bash
python -m pip install .
zhong 环境
zhong 字节码 examples/hello.zhong -o build/hello.zhbc.json
```

## 汉字身份编码库（HZID）

HZID 1.0.0 为汉字库中的每个字符提供可逆、稳定的身份编码。编码只由 Unicode 码点决定，不做繁简转换或 Unicode 规范化；它不是语义 ID，也不是 CPU/VM 指令。

```bash
zhong 编码库 编码 中
zhong 编码库 解码 HZ_4E2D
zhong 编码库 生成 -o build/hzid-map.jsonl
zhong 编码库 校验
```

编码规范见 [data/encoding/hzid-spec.json](data/encoding/hzid-spec.json)。编码库和 ZHSS 语义库、ZHBC 执行指令彼此独立。

## 逐字字符编译

为字库中的每个汉字生成一条 JSONL 编译清单记录：

```bash
zhong 字符库 生成 -o build/hanzi-manifest.jsonl
zhong 字符库 查询 行
zhong 字符库 查询 龘
```

每个字符都有稳定编号（例如 `HZ_4E00`）和 Unicode 码点。多音字保留多个读音候选。字符身份编号不是机器指令；只有明确登记并审核的语义才会绑定 ZHBC opcode。详细规则见 [docs/逐字语义与字符编译.md](docs/逐字语义与字符编译.md)。ZHSS 0.1.0 首批单字语义定义见 [docs/ZHSS中文原生语义标准.md](docs/ZHSS中文原生语义标准.md)，可用 `zhong 语义库 查询 加` 或 `zhong 语义库 查询 行` 查询。

生成全部汉字的结构化语义档案：

```bash
zhong 语义库 建档 -o build/semantic-profiles.jsonl
# 可选：先下载 Unicode Unihan 18.0.0，再指定 ZIP 或解压目录
zhong 语义库 建档 --unihan data/external/Unihan.zip -o build/semantic-profiles.jsonl
```

该命令为字库中的每个汉字输出一条档案。可选导入 Unicode Unihan 18.0.0 的英文释义、多语种读音、繁简/异体关系（`kTraditionalVariant`、`kSimplifiedVariant`、`kZVariant`、`kCompatibilityVariant`）以及部首笔画属性（`kRSUnicode`、`kTotalStrokes`、`kIICore`），并保留来源、版本和属性名。额外支持仓颉码、四角号码、注音/声符、频率、教育等级、拼音频率及数字用法参考字段。这些资料只描述字符知识，不会自动成为项目编程语义或机器指令。

## 中文词库与多音多义处理

项目支持导入 CC-CEDICT 社区词典，保留简体/繁体词形、拼音、全部英文义项、来源版本与许可证信息。词库独立于项目自定义编程语义：词典释义不会自动变成语言关键字或机器指令。

先从 [MDBG / CC-CEDICT](https://www.mdbg.net/chinese/dictionary?lang=en&page=cc-cedict) 下载 UTF-8 文本文件并解压，再执行：

```bash
zhong 词库 导入 cedict_1_0_ts_utf-8_mdbg.txt -o build/cedict.jsonl
zhong 词库 查询 行 --词库 build/cedict.jsonl
zhong 词库 查询 行 --词库 build/cedict.jsonl --选择 xing2
zhong 词库 分词 "你好中国" --词库 build/cedict.jsonl
zhong 语义库 建档 --词库 build/cedict.jsonl -o build/semantic-profiles.jsonl
```

分词采用最长词匹配；多音词保留全部候选，不能唯一确定时要求显式选择；词库未覆盖的字符仍原样保留，不会丢弃。CC-CEDICT 数据采用 CC BY-SA 4.0，派生词库需保留署名并遵守相同方式共享要求，详见 `data/semantics/CC-CEDICT-DATA-LICENSE.md`。

## 原生模式

无需容器引擎，直接使用 Rust VM：

```bash
cargo build --release --manifest-path runtime/rust-vm/Cargo.toml
runtime/rust-vm/target/release/zhong-vm --native build/hello.zhbc.json
```

Termux 安装流程见 [docs/Termux安卓运行.md](docs/Termux安卓运行.md)。安装数据查找支持源码树、Python 安装 scheme、用户安装目录和 `CHINESE_COMPILER_DATA_DIR` 环境变量。

## 容器模式

需要本机 Docker 或 Podman：

```bash
docker build -f runtime/container/Dockerfile -t zhong-vm:local .
zhong-rs --container build/hello.zhbc.json
```

容器模式使用禁网、只读根文件系统、非 root 用户、移除 capabilities、no-new-privileges，以及内存/CPU/PID 限制。具体安全能力依赖宿主内核和 OCI 引擎，容器不等同于虚拟机。详细说明见 [docs/双模式运行架构.md](docs/双模式运行架构.md)。

## AST 身份与静态类型检查

每次解析都会为 AST 节点生成确定性的路径 ID（例如 `ZHAST_0001_0001`），并为节点类别分配稳定类型 ID（例如 `ZHAST.EXPR.ADD`、`ZHAST.EXPR.NULL`）。路径 ID 对相同语法树结构可重复；修改前置语句可能改变后续路径 ID，因此它不是跨源代码版本的永久实体 ID。

当前基础静态类型包括 `integer`、`decimal`、`string`、`boolean`、`null` 与 `list[T]`（列表元素保持同一类型，允许嵌套列表）。加法要求两侧同为数字或同为字符串；减、乘、除、取模和一元负号只接受数字；逻辑运算只接受布尔值；空值仅支持同类型相等/不等比较。列表使用方括号字面量，例如 `变量 数组 = [1, 2, 3]`；通过 `数组[0]` 读取、`数组[1] = 5` 修改元素。索引必须为整数，越界会产生运行时错误；负索引从列表末尾计数。运行时显示布尔值为 `真` / `假`，空值为 `空`，Python VM 与 Rust VM 使用一致的显示约定。类型检查在 Python 源码生成和 ZHBC 生成前执行。规范见 [data/ast/zhast-spec.json](data/ast/zhast-spec.json)。

## 开发测试

```bash
cargo test --manifest-path runtime/rust-vm/Cargo.toml
cargo build --release --manifest-path runtime/rust-vm/Cargo.toml
```

跨平台运行环境见 [docs/跨平台运行环境.md](docs/跨平台运行环境.md)，ZHBC 规范见 [docs/字节码与虚拟机.md](docs/字节码与虚拟机.md)。

## 示例

```text
变量 名称 = "世界"
显示("你好，" + 名称)
```

## 署名

- 项目发起人：COXVBN
- AI 协作与技术设计：ChatGPT（OpenAI）

署名仅用于项目说明与贡献记录，不代表 OpenAI 对本项目的官方认证或背书。

## 控制流与函数示例

~~~text
函数 加一(x) {
返回 x + 1
}
变量 n = 0
循环 (n < 3) {
显示(加一(n))
n = n + 1
}
若 (n == 3) {
显示("完成")
} 否则 {
显示("未完成")
}
~~~

条件语句、循环和函数代码块使用 `{}`。条件必须为布尔值；函数必须保证所有可达执行路径都返回值；条件分支只有在两侧都保证返回时才算完整返回。Python 后端与 ZHBC 虚拟机均支持上述结构。

## 自然中文语句

除了兼容原有的 0.2 语法，也支持有限、明确的自然中文写法：

```text
整数 计数 为 0
如果 计数 等于 0 {
    打印("你好，中文编译器！")
} 否则 {
    打印("程序出错了")
}
当 计数 小于 3 {
    打印 计数
    计数 加 1
}
```

比较词支持等于、不等于、小于、小于等于、大于和大于等于；独立更新语句支持加、减。类型声明会检查可识别的字面量类型，其他表达式继续由编译器静态推导。它是明确语法规则，不会把任意自然语言猜成代码。

## 可安装语法包

可以安装额外的中文关键字别名包，保留同一套 AST、类型检查和虚拟机语义。内置自然中文别名包支持 `打印`、`如果`、`否则`、`当` 等关键字。

```bash
zhong 语法包 列出
zhong 语法包 安装 ./my-syntax.json
zhong 语法包 卸载 my-syntax
```

语法包是受限 JSON 声明，不会执行第三方代码。内置自然中文包支持明确的类型声明、条件比较词、加减更新和省略部分括号；自定义完整语法产生式、任意自然语言理解和新的 VM 指令仍属于后续扩展。详见 [可安装语法包说明](docs/可安装语法包.md)。

## 汉字指令查询库

编辑器内提供「指令查询」入口，初学者可以搜索汉字、词语和运算符，查看通俗解释、内部指令类型、示例代码与学习难度。桌面端也可使用：

```bash
zhong 查询库 查询 显示
zhong 查询库 查询 循环
zhong 查询库 查询 加
zhong 查询库 全部
```

查询库会同步当前安装的语法包。尚未定义为编程指令的单字会明确标注，不会凭空编造含义。详见 [汉字指令查询库](docs/汉字指令查询库.md)。
