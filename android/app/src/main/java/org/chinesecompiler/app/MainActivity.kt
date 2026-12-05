package org.chinesecompiler.app

import android.app.Activity
import android.os.Bundle
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONObject
import java.io.File

class MainActivity : Activity() {
    private lateinit var sourceEditor: EditText
    private lateinit var outputView: TextView
    private lateinit var python: Python

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        try {
            prepareRuntime()
            buildInterface()
        } catch (error: Exception) {
            setContentView(TextView(this).apply {
                text = "中文编译器启动失败：\n${error.message}"
                textSize = 16f
                setPadding(24, 24, 24, 24)
            })
        }
    }

    private fun prepareRuntime() {
        val dataDirectory = File(filesDir, "compiler-data")
        val marker = File(dataDirectory, ".assets-installed")
        if (!marker.isFile || marker.readText() != BuildConfig.VERSION_NAME) {
            dataDirectory.deleteRecursively()
            dataDirectory.mkdirs()
            assets.list("").orEmpty().forEach { name ->
                copyAssetTree(name, File(dataDirectory, name))
            }
            marker.writeText(BuildConfig.VERSION_NAME)
        }
        if (!Python.isStarted()) {
            Python.start(AndroidPlatform(this))
        }
        python = Python.getInstance()
        val environment = python.getModule("os").get("environ")
            ?: throw IllegalStateException("Python 环境变量接口不可用")
        environment.callAttr(
            "__setitem__", "CHINESE_COMPILER_DATA_DIR", dataDirectory.absolutePath
        )
    }

    private fun copyAssetTree(assetPath: String, destination: File) {
        val children = assets.list(assetPath).orEmpty()
        if (children.isEmpty()) {
            destination.parentFile?.mkdirs()
            assets.open(assetPath).use { input ->
                destination.outputStream().use { output -> input.copyTo(output) }
            }
        } else {
            destination.mkdirs()
            children.forEach { child ->
                copyAssetTree("$assetPath/$child", File(destination, child))
            }
        }
    }

    private fun buildInterface() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(18, 18, 18, 18)
        }
        val title = TextView(this).apply {
            text = "中文原生编译器"
            textSize = 22f
        }
        sourceEditor = EditText(this).apply {
            textSize = 16f
            typeface = android.graphics.Typeface.MONOSPACE
            minLines = 8
            gravity = android.view.Gravity.TOP
            setText("变量 名称 = \"中文编译器\"\n显示(\"你好，世界\")\n")
            hint = "在这里编写中文程序"
        }
        val buttons = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
        }
        val runButton = Button(this).apply {
            text = "运行程序"
            setOnClickListener { executeProgram() }
        }
        val bytecodeButton = Button(this).apply {
            text = "生成 ZHBC"
            setOnClickListener { compileBytecode() }
        }
        buttons.addView(runButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        buttons.addView(bytecodeButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        outputView = TextView(this).apply {
            textSize = 14f
            typeface = android.graphics.Typeface.MONOSPACE
            setTextIsSelectable(true)
            text = "运行结果将显示在这里。"
        }
        val outputScroll = ScrollView(this).apply {
            addView(outputView)
        }
        root.addView(title)
        root.addView(sourceEditor, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))
        root.addView(buttons)
        root.addView(TextView(this).apply {
            text = "输出"
            textSize = 18f
        })
        root.addView(outputScroll, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))
        setContentView(root)
    }

    private fun executeProgram() {
        try {
            val response = python.getModule("compiler.android_api")
                .callAttr("execute_source", sourceEditor.text.toString()).toString()
            val result = JSONObject(response)
            outputView.text = if (result.optBoolean("ok")) {
                result.optString("output")
            } else {
                "编译/运行错误：\n${result.optString("error")}"
            }
        } catch (error: Exception) {
            outputView.text = "运行失败：\n${error.message}"
        }
    }

    private fun compileBytecode() {
        try {
            val response = python.getModule("compiler.android_api")
                .callAttr("compile_to_bytecode", sourceEditor.text.toString()).toString()
            val result = JSONObject(response)
            outputView.text = if (result.optBoolean("ok")) {
                JSONObject(result.getString("bytecode")).toString(2)
            } else {
                "编译错误：\n${result.optString("error")}"
            }
        } catch (error: Exception) {
            outputView.text = "生成字节码失败：\n${error.message}"
        }
    }
}
