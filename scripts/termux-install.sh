#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

REPO_URL="https://github.com/110we/Chinese-Compiler.git"
BRANCH="maintenance/editor-ux-optimization"
INSTALL_DIR="${HOME}/Chinese-Compiler"
BIN_DIR="${HOME}/.local/bin"
VENV_DIR="${INSTALL_DIR}/.venv"
VENV_PYTHON="${VENV_DIR}/bin/python"
VENV_ZHONG="${VENV_DIR}/bin/zhong"
RUST_VM="${INSTALL_DIR}/runtime/rust-vm/target/release/zhong-vm"
BUILD_DIR="${INSTALL_DIR}/build"

echo "[1/6] 安装 Termux 依赖"
pkg update -y
pkg install -y git python rust

echo "[2/6] 获取开发分支"
if [ -d "${INSTALL_DIR}/.git" ]; then
  git -C "${INSTALL_DIR}" fetch origin "${BRANCH}"
  git -C "${INSTALL_DIR}" checkout "${BRANCH}"
  git -C "${INSTALL_DIR}" pull --ff-only origin "${BRANCH}"
else
  git clone --branch "${BRANCH}" --depth 1 "${REPO_URL}" "${INSTALL_DIR}"
fi

echo "[3/6] 创建隔离运行环境并安装前端"
python -m venv "${VENV_DIR}"
"${VENV_PYTHON}" -m pip install --no-deps "${INSTALL_DIR}"

echo "[4/6] 从仓库目录之外验证已安装前端和数据文件"
mkdir -p "${BIN_DIR}" "${BUILD_DIR}"
cat > "${BIN_DIR}/zhong" <<'WRAPPER'
#!/data/data/com.termux/files/usr/bin/bash
exec "${HOME}/Chinese-Compiler/.venv/bin/zhong" "$@"
WRAPPER
chmod +x "${BIN_DIR}/zhong"
export PATH="${BIN_DIR}:${PATH}"
cd "${HOME}"
"${VENV_PYTHON}" -m compiler.cli 环境
zhong 环境
zhong 运行 "${INSTALL_DIR}/examples/hello.zhong"

echo "[5/6] 构建 Rust 原生虚拟机"
cargo test --manifest-path "${INSTALL_DIR}/runtime/rust-vm/Cargo.toml"
cargo build --release --manifest-path "${INSTALL_DIR}/runtime/rust-vm/Cargo.toml"

echo "[6/6] 安装并验证 Rust 命令"
cat > "${BIN_DIR}/zhong-rs" <<'WRAPPER'
#!/data/data/com.termux/files/usr/bin/bash
exec "${HOME}/Chinese-Compiler/runtime/rust-vm/target/release/zhong-vm" "$@"
WRAPPER
chmod +x "${BIN_DIR}/zhong-rs"

"${VENV_PYTHON}" -m compiler.cli 字节码 "${INSTALL_DIR}/examples/hello.zhong" -o "${BUILD_DIR}/hello.zhbc.json"
zhong 运行字节码 "${BUILD_DIR}/hello.zhbc.json"
"${RUST_VM}" "${BUILD_DIR}/hello.zhbc.json"

touch "${HOME}/.bashrc"
if ! grep -qF '.local/bin' "${HOME}/.bashrc"; then
  printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "${HOME}/.bashrc"
fi

echo
echo "安装与构建完成。执行：source ~/.bashrc"
echo "Python VM：zhong 运行 ${INSTALL_DIR}/examples/hello.zhong"
echo "Rust VM：zhong-rs ${BUILD_DIR}/hello.zhbc.json"
echo "生成字节码：zhong 字节码 ${INSTALL_DIR}/examples/hello.zhong -o ${BUILD_DIR}/hello.zhbc.json"
