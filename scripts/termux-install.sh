#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
REPO_URL="https://github.com/110we/Chinesecompiler.git"
BRANCH="feature/hanzi-semantic-compiler"
INSTALL_DIR="${HOME}/Chinesecompiler"

echo "[1/5] 安装依赖"
pkg update -y
pkg install -y git python rust

echo "[2/5] 获取中文编译器"
if [ -d "${INSTALL_DIR}/.git" ]; then
  git -C "${INSTALL_DIR}" fetch origin "${BRANCH}"
  git -C "${INSTALL_DIR}" checkout "${BRANCH}"
  git -C "${INSTALL_DIR}" pull --ff-only origin "${BRANCH}"
else
  git clone --branch "${BRANCH}" --depth 1 "${REPO_URL}" "${INSTALL_DIR}"
fi

echo "[3/5] 安装中文编译器前端"
python -m pip install --user "${INSTALL_DIR}"

echo "[4/5] 构建 Rust 原生虚拟机"
cd "${INSTALL_DIR}/runtime/rust-vm"
cargo build --release

echo "[5/5] 安装命令包装器"
mkdir -p "${HOME}/.local/bin"
cat > "${HOME}/.local/bin/zhong-rs" <<'WRAPPER'
#!/data/data/com.termux/files/usr/bin/bash
exec "${HOME}/Chinesecompiler/runtime/rust-vm/target/release/zhong-vm" "$@"
WRAPPER
chmod +x "${HOME}/.local/bin/zhong-rs"
touch "${HOME}/.bashrc"
if ! grep -q 'HOME/.local/bin' "${HOME}/.bashrc"; then
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> "${HOME}/.bashrc"
fi

echo
echo "安装完成。执行 source ~/.bashrc"
echo "测试：zhong 环境"
echo "生成：zhong 字节码 ${INSTALL_DIR}/examples/hello.zhong -o ${INSTALL_DIR}/hello.zhbc.json"
echo "Rust 运行：zhong-rs ${INSTALL_DIR}/hello.zhbc.json"\necho "提示：若命令未找到，执行 source ~/.bashrc"
