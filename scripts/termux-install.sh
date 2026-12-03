#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

REPO_URL="https://github.com/110we/Chinesecompiler.git"
BRANCH="feature/hanzi-semantic-compiler"
INSTALL_DIR="${HOME}/Chinesecompiler"
BIN_DIR="${HOME}/.local/bin"
VENV_DIR="${INSTALL_DIR}/.venv"
RUST_VM="${INSTALL_DIR}/runtime/rust-vm/target/release/zhong-vm"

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
"${VENV_DIR}/bin/python" -m pip install --no-deps "${INSTALL_DIR}"

echo "[4/6] 检查前端和语义数据"
mkdir -p "${BIN_DIR}"
cat > "${BIN_DIR}/zhong" <<'WRAPPER'
#!/data/data/com.termux/files/usr/bin/bash
exec "${HOME}/Chinesecompiler/.venv/bin/zhong" "$@"
WRAPPER
chmod +x "${BIN_DIR}/zhong"
export PATH="${BIN_DIR}:${PATH}"
cd "${INSTALL_DIR}"
"${VENV_DIR}/bin/python" -m compiler.cli 环境
zhong 环境
zhong 运行 examples/hello.zhong

echo "[5/6] 构建 Rust 原生虚拟机"
cargo test --manifest-path runtime/rust-vm/Cargo.toml
cargo build --release --manifest-path runtime/rust-vm/Cargo.toml

echo "[6/6] 安装并验证 Rust 命令"
mkdir -p "${BIN_DIR}"
cat > "${BIN_DIR}/zhong-rs" <<'WRAPPER'
#!/data/data/com.termux/files/usr/bin/bash
exec "${HOME}/Chinesecompiler/runtime/rust-vm/target/release/zhong-vm" "$@"
WRAPPER
chmod +x "${BIN_DIR}/zhong-rs"

python -m compiler.cli 字节码 examples/hello.zhong -o build/hello.zhbc.json
zhong 运行字节码 build/hello.zhbc.json
"${RUST_VM}" build/hello.zhbc.json

touch "${HOME}/.bashrc"
if ! grep -qF '.local/bin' "${HOME}/.bashrc"; then
  printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "${HOME}/.bashrc"
fi

echo
echo "安装与构建完成。执行：source ~/.bashrc"
echo "Python VM：zhong 运行 examples/hello.zhong"
echo "Rust VM：zhong-rs build/hello.zhbc.json"
echo "生成字节码：zhong 字节码 examples/hello.zhong -o build/hello.zhbc.json"
