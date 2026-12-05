package org.chinesecompiler.termux

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.os.Bundle
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 24, 24, 24)
        }
        root.addView(TextView(this).apply {
            text = "中文编译器 · Termux 助手"
            textSize = 22f
        })
        root.addView(TextView(this).apply {
            text = "此工具需要先安装 Termux，并在 Termux 设置中允许外部应用执行命令。"
            textSize = 15f
            setPadding(0, 16, 0, 20)
        })
        addAction(root, "安装 / 更新编译器") {
            launchTermux(
                "set -e; pkg install -y curl; " +
                    "curl -fsSL 'https://raw.githubusercontent.com/110we/Chinese-Compiler/maintenance/legacy-compiler/scripts/termux-install.sh' " +
                    "-o \"\$TMPDIR/zhong-install.sh\"; " +
                    "bash \"\$TMPDIR/zhong-install.sh\"; exec bash"
            )
        }
        addAction(root, "打开编译器环境检查") {
            launchTermux("\"\$HOME/.local/bin/zhong\" 环境; exec bash")
        }
        addAction(root, "运行 Hello 示例") {
            launchTermux(
                "cd \"\$HOME/Chinese-Compiler\" && " +
                    "\"\$HOME/.local/bin/zhong\" 运行 examples/hello.zhong; exec bash"
            )
        }
        setContentView(root)
    }

    private fun addAction(root: LinearLayout, label: String, action: () -> Unit) {
        val button = Button(this).apply {
            text = label
            setOnClickListener { action() }
        }
        root.addView(button, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ))
    }

    private fun launchTermux(script: String) {
        val intent = Intent("com.termux.RUN_COMMAND").apply {
            setPackage("com.termux")
            putExtra(
                "com.termux.RUN_COMMAND_PATH",
                "/data/data/com.termux/files/usr/bin/bash"
            )
            putStringArrayListExtra(
                "com.termux.RUN_COMMAND_ARGUMENTS",
                arrayListOf("-lc", script)
            )
            putExtra(
                "com.termux.RUN_COMMAND_WORKDIR",
                "/data/data/com.termux/files/home"
            )
            putExtra("com.termux.RUN_COMMAND_BACKGROUND", false)
        }
        try {
            startActivity(intent)
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(
                this,
                "未检测到 Termux，或尚未允许外部应用执行命令。",
                Toast.LENGTH_LONG
            ).show()
        } catch (_: SecurityException) {
            Toast.makeText(
                this,
                "Termux 拒绝了外部命令。请在 Termux 设置中启用允许外部应用。",
                Toast.LENGTH_LONG
            ).show()
        }
    }
}
