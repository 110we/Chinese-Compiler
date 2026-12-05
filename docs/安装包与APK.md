# 跨平台安装包与 Android APK

## 交付目标

同一套中文编译器前端、数据文件和 ZHBC v1 规范，生成不同平台的宿主安装包。

| 目标 | 产物 | 运行方式 |
|---|---|---|
| Linux x86_64 | Debian/Ubuntu `.deb`、通用 Linux `.tar.gz` | 独立 `zhong` 命令，不要求预装 Python |
| Windows x64 | `zhong-windows-setup.exe`、独立 `zhong.exe` | 安装向导或直接运行 |
| Android 独立应用 | `app-debug.apk`（包名 `org.chinesecompiler.app.debug`） | 内置 Python 3.12、编译器、数据文件和中文 VM |
| Android Termux 助手 | `termux-launcher-debug.apk`（包名 `org.chinesecompiler.termux.debug`） | 通过 Termux RUN_COMMAND 接口安装/调用 Termux 中的编译器 |

## Linux

Debian/Ubuntu 安装：

    sudo apt install ./zhong_0.2.0_amd64.deb
    zhong 环境
    zhong 运行 examples/hello.zhong

通用压缩包解压后，将 `zhong` 放入 PATH 即可。当前桌面流水线先构建 Linux x86_64；其他发行版可使用通用压缩包，但仍受目标系统 glibc 版本约束。

## Windows

运行 `zhong-windows-setup.exe`，安装后可从开始菜单打开编译器终端。也可直接运行 `zhong.exe 环境`。

当前安装器为 CI 构建的未签名安装包；Windows SmartScreen 可能显示未知发布者提示。正式公开发行前应配置代码签名证书。

## Android 独立 APK

独立 APK 使用 Chaquopy 内置 Python 运行时，应用首次启动时将编译器数据复制到应用私有目录。它不要求 Termux、root 或用户单独安装 Python。当前界面支持编辑中文源代码、运行程序和生成 ZHBC v1 字节码。

## Android Termux 助手 APK

助手 APK 本身不是 Linux 用户空间，也不包含 Termux。设备必须先安装 Termux，并在 Termux 设置中允许外部应用执行命令。之后可在助手中点击安装/更新、环境检查或运行示例；实际 Python/Rust 编译器仍安装在 Termux 的用户空间中。

该 APK 使用 Termux 官方 RUN_COMMAND 接口，不绕过 Android 沙箱，不需要 root。若 Termux 未安装或未开启外部命令权限，按钮会提示用户。

## 构建和验证

在 GitHub Actions 的 `跨平台安装包构建` 工作流中，分别构建 Linux、Windows 和两种 Android APK。构建产物以 Actions artifacts 保存 30 天。工作流成功只证明对应构建任务完成；仍需在目标 Linux 发行版、Windows 设备和 Android 设备上完成安装与运行验收。

当前 Android CI 输出为 debug 签名 APK，适合测试安装；正式发布版本需要配置受控的 release 签名密钥，不能把 debug 密钥当作正式发行签名。

当前 Android CI 默认输出 Debug APK。若要生成可用于正式安装/升级的 Release APK，需要在 GitHub 仓库的 Actions Secrets 中配置以下四项（密钥文件不要提交到仓库，也不要发到聊天中）：

- `ANDROID_KEYSTORE_BASE64`：Release keystore 文件的 Base64 内容。
- `ANDROID_KEYSTORE_PASSWORD`：keystore 密码。
- `ANDROID_KEY_ALIAS`：签名 key alias。
- `ANDROID_KEY_PASSWORD`：签名 key 密码。

四项齐全时，工作流会额外构建并验证两个 Release APK，保存为 `zhong-android-release-apks` 工件；未配置时只生成 Debug 工件。后续升级必须继续使用同一 keystore 和 alias，否则 Android 会拒绝覆盖安装。
