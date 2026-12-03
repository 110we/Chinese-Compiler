# 原生机器码编译器

本目录是全新编译器核心，与旧 Python 编译器、ZHBC 字节码和 Rust VM 解耦。

## 第一目标

- 目标平台：Linux AArch64（ARM64）
- 文件格式：ELF64，little-endian
- 输出：可由 Linux 内核直接加载的原生可执行文件
- 首版运行时：直接使用 Linux AArch64 syscall，不依赖 libc
- 实现约束：机器指令由本项目编码；不调用 LLVM、GNU assembler、外部 linker 或虚拟机生成最终机器码

## 分层

1. `isa/aarch64`：寄存器定义、指令编码、指令校验
2. `object/elf64`：ELF64 header、program header、section 与装载布局
3. `backend`：指令选择、寄存器分配、调用约定
4. `frontend`：中文词法、语法、语义分析
5. `ir`：与目标架构无关的中间表示
6. `runtime/linux_aarch64`：最小 syscall 启动与输出支持

## 首个验收程序

```zhong
显示("Hello, 中文编译器")
```

验收标准：编译器自行生成 AArch64 ELF64 文件；在真实 AArch64 Linux 环境中可执行并正确输出。非 AArch64 主机上的交叉构建只能证明产物生成，不能代替目标设备运行验收。

## 其他组件隔离

编辑器不属于编译器核心。编辑器相关源码和资源应独立放在 `editor/`，编译器不得依赖编辑器才能构建或运行。

## 兼容资产

旧项目中的汉字身份码、语义注册表和语言规范可以作为可选数据资产逐步迁移；旧 ZHBC 与 VM 不作为新编译器的执行后端。
