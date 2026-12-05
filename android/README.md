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

## 导入完整汉字查询资料

在应用的“查询侧栏”中点击“导入汉字资料（JSONL）”，选择由 `zhong 字符库 构建` 生成的 `semantic-profiles.jsonl`。应用会在后台校验 JSONL 记录与字符标识，并复制到私有数据目录；之后普通话拼音、外部英文参考释义和组合词查询会优先使用该档案；英文词典释义会与中文常用字义分开展示。导入文件限制为 512 MB、最多 150,000 条记录。普通词典释义不会被提升为 ZHONG 可执行指令。

`Android APK 构建验证` 工作流会在维护分支构建两个 Debug APK，并检查包名、签名和文件完整性。

`跨平台安装包构建` 工作流默认生成 Debug APK。若 GitHub Actions Secrets 配齐 `ANDROID_KEYSTORE_BASE64`、`ANDROID_KEYSTORE_PASSWORD`、`ANDROID_KEY_ALIAS`、`ANDROID_KEY_PASSWORD`，还会额外构建并验证签名后的 Release APK。keystore 必须由项目所有者保管并备份；同一应用后续升级必须沿用相同签名密钥。
