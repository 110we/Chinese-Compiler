# Android 构建

本目录包含两个独立 APK 模块：

- `:app`：独立中文编译器应用，Chaquopy 内嵌 Python 3.12，运行 Python VM。
- `:termux-launcher`：Termux 助手，通过 Termux RUN_COMMAND 接口调用 Termux 用户空间中的安装脚本和命令。

## 构建

要求 JDK 17、Android SDK、Gradle 8.9。仓库根目录执行：

    cd android
    gradle :app:assembleDebug :termux-launcher:assembleDebug

APK 输出：

- `app/build/outputs/apk/debug/app-debug.apk`
- `termux-launcher/build/outputs/apk/debug/termux-launcher-debug.apk`

独立应用在 Gradle 构建时从仓库复制 `compiler/` Python 源码，并把 `data/` 加入 APK assets。应用首次启动时将数据复制到私有目录，再设置 `CHINESE_COMPILER_DATA_DIR`。

Termux 助手不会静默安装 Termux。必须先安装 Termux，并在其设置中启用允许外部应用执行命令。
