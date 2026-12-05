package org.chinesecompiler.app

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.Editable
import android.text.InputType
import android.text.Spannable
import android.text.TextWatcher
import android.text.style.ForegroundColorSpan
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONObject
import java.io.File
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

private class CodeEditor(activity: Activity) : EditText(activity) {
    private val gutterBackgroundPaint = Paint().apply {
        color = Color.rgb(35, 39, 48)
    }
    private val gutterTextPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(145, 155, 170)
        textSize = 12f * resources.displayMetrics.scaledDensity
        typeface = Typeface.MONOSPACE
        textAlign = Paint.Align.RIGHT
    }
    private val currentLinePaint = Paint().apply {
        color = Color.argb(35, 120, 160, 220)
    }
    private val dividerPaint = Paint().apply {
        color = Color.rgb(65, 72, 84)
        strokeWidth = resources.displayMetrics.density
    }
    private val gutterWidth = (52 * resources.displayMetrics.density).toInt()

    init {
        setTextColor(Color.rgb(225, 230, 238))
        setHintTextColor(Color.rgb(125, 135, 150))
        setLinkTextColor(Color.rgb(115, 180, 245))
        textSize = 15f
        typeface = Typeface.MONOSPACE
        gravity = Gravity.TOP or Gravity.START
        setPadding(gutterWidth + 12, 12, 16, 16)
        setBackgroundColor(Color.rgb(24, 27, 33))
        inputType = InputType.TYPE_CLASS_TEXT or
            InputType.TYPE_TEXT_FLAG_MULTI_LINE or
            InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        imeOptions = EditorInfo.IME_FLAG_NO_EXTRACT_UI
        isSingleLine = false
        setHorizontallyScrolling(true)
        includeFontPadding = false
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val layout = layout ?: return
        val firstLine = layout.getLineForVertical(scrollY.coerceAtLeast(0))
        val lastLine = layout.getLineForVertical((scrollY + height).coerceAtLeast(0))
        val currentLine = layout.getLineForOffset(selectionStart.coerceAtLeast(0))
        val currentTop = layout.getLineTop(currentLine)
        val currentBottom = layout.getLineBottom(currentLine)
        canvas.drawRect(
            gutterWidth.toFloat(), currentTop.toFloat(),
            width.toFloat(), currentBottom.toFloat(), currentLinePaint
        )
        canvas.drawRect(
            0f, scrollY.toFloat(), gutterWidth.toFloat(),
            (scrollY + height).toFloat(), gutterPaint
        )
        canvas.drawLine(
            gutterWidth.toFloat(), scrollY.toFloat(),
            gutterWidth.toFloat(), (scrollY + height).toFloat(), dividerPaint
        )
        for (line in firstLine..lastLine) {
            val baseline = layout.getLineBaseline(line).toFloat()
            canvas.drawText(
                (line + 1).toString(),
                gutterWidth - 10f * resources.displayMetrics.density,
                baseline,
                gutterTextPaint
            )
        }
    }
}

class MainActivity : Activity() {
    private lateinit var sourceEditor: CodeEditor
    private lateinit var outputView: TextView
    private lateinit var statusView: TextView
    private lateinit var runButton: Button
    private lateinit var bytecodeButton: Button
    private lateinit var python: Python
    private val mainHandler = Handler(Looper.getMainLooper())
    private val worker: ExecutorService = Executors.newSingleThreadExecutor()
    private val controlFlowSample = """变量 计数 = 0
若 (计数 == 0) {
    显示("你好，中文编译器！")
} 否则 {
    显示("程序出错了")
}
循环 (计数 < 3) {
    显示(计数)
    计数 = 计数 + 1
}
"""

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
            setPadding(14, 12, 14, 12)
            setBackgroundColor(Color.rgb(17, 20, 26))
        }
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val titleBlock = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        titleBlock.addView(TextView(this).apply {
            text = "中文原生编译器"
            textSize = 20f
            setTextColor(Color.rgb(238, 242, 248))
            typeface = Typeface.DEFAULT_BOLD
        })
        titleBlock.addView(TextView(this).apply {
            text = "ZHONG  •  SOURCE EDITOR"
            textSize = 10f
            setTextColor(Color.rgb(130, 145, 165))
        })
        header.addView(titleBlock, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        val libraryButton = smallButton("指令查询") { showInstructionLookup() }
        header.addView(libraryButton)
        val sampleButton = smallButton("载入示例") { sourceEditor.setText(controlFlowSample) }
        header.addView(sampleButton)
        root.addView(header)

        statusView = TextView(this).apply {
            text = "就绪  ·  UTF-8  ·  中文语法"
            textSize = 11f
            setTextColor(Color.rgb(145, 160, 180))
            setPadding(2, 10, 2, 8)
        }
        root.addView(statusView)

        sourceEditor = CodeEditor(this).apply {
            setText(controlFlowSample)
            hint = "在这里编写中文程序…"
        }
        sourceEditor.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {
                statusView.text = "编辑中  ·  ${s?.lines()?.size ?: 1} 行  ·  ${s?.length ?: 0} 字符"
                applySyntaxHighlighting()
            }
            override fun afterTextChanged(s: Editable?) = Unit
        })
        root.addView(sourceEditor, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1.0f
        ).apply { bottomMargin = 10 })

        val actionRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        runButton = actionButton("▶ 运行") { executeProgram() }
        bytecodeButton = actionButton("生成 ZHBC") { compileBytecode() }
        actionRow.addView(runButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { rightMargin = 6 })
        actionRow.addView(bytecodeButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { leftMargin = 6 })
        root.addView(actionRow)

        val outputHeader = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(2, 12, 2, 6)
        }
        outputHeader.addView(TextView(this).apply {
            text = "运行输出"
            textSize = 14f
            typeface = Typeface.DEFAULT_BOLD
            setTextColor(Color.rgb(220, 228, 238))
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        outputHeader.addView(smallButton("清空") {
            outputView.text = "运行结果将显示在这里。"
        })
        root.addView(outputHeader)

        outputView = TextView(this).apply {
            textSize = 13f
            typeface = Typeface.MONOSPACE
            setTextColor(Color.rgb(190, 205, 220))
            setTextIsSelectable(true)
            text = "运行结果将显示在这里。"
            setPadding(12, 10, 12, 10)
            setBackgroundColor(Color.rgb(24, 27, 33))
        }
        val outputScroll = ScrollView(this).apply {
            isFillViewport = true
            addView(outputView)
        }
        root.addView(outputScroll, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 0.75f
        ))
        setContentView(root)
        applySyntaxHighlighting()
    }

    private fun smallButton(label: String, action: () -> Unit): Button =
        Button(this).apply {
            text = label
            textSize = 11f
            isAllCaps = false
            setOnClickListener { action() }
        }

    private fun actionButton(label: String, action: () -> Unit): Button =
        Button(this).apply {
            text = label
            textSize = 13f
            isAllCaps = false
            minHeight = (44 * resources.displayMetrics.density).toInt()
            setOnClickListener { action() }
        }

    private fun applySyntaxHighlighting() {
        val editable = sourceEditor.text ?: return
        val cursor = sourceEditor.selectionStart
        val spans = editable.getSpans(0, editable.length, ForegroundColorSpan::class.java)
        spans.forEach { editable.removeSpan(it) }
        val source = editable.toString()
        val patterns = listOf(
            Regex("变量|显示|若|否则|循环|函数|返回|真|假|空|跳出|继续|且|或|非") to Color.rgb(105, 175, 245),
            Regex("\"(?:\\\\.|[^\"\\\\])*\"|'(?:\\\\.|[^'\\\\])*'") to Color.rgb(145, 195, 145),
            Regex("\\b\\d+(?:\\.\\d+)?\\b") to Color.rgb(220, 175, 115),
            Regex("#[^\\n]*") to Color.rgb(125, 140, 155),
            Regex("==|!=|<=|>=|[+*/%=<>-]") to Color.rgb(205, 155, 225)
        )
        patterns.forEach { (pattern, color) ->
            pattern.findAll(source).forEach { match ->
                editable.setSpan(
                    ForegroundColorSpan(color), match.range.first, match.range.last + 1,
                    Spannable.SPAN_EXCLUSIVE_EXCLUSIVE
                )
            }
        }
        if (cursor >= 0 && cursor <= editable.length) {
            sourceEditor.setSelection(cursor)
        }
        sourceEditor.invalidate()
    }

    private fun showInstructionLookup() {
        val queryInput = EditText(this).apply {
            hint = "输入汉字或指令，例如：显示、循环、加"
            singleLine = true
        }
        AlertDialog.Builder(this)
            .setTitle("汉字指令查询库")
            .setMessage("查询每个字或指令的编程含义、简单解释和示例。")
            .setView(queryInput)
            .setPositiveButton("查询") { _, _ ->
                val query = queryInput.text.toString().trim()
                if (query.isEmpty()) return@setPositiveButton
                statusView.text = "正在查询指令库…"
                worker.execute {
                    val result = try {
                        python.getModule("compiler.instruction_library")
                            .callAttr("search_instruction_json", query).toString()
                    } catch (error: Exception) {
                        "查询失败：${error.message ?: error.javaClass.simpleName}"
                    }
                    mainHandler.post {
                        val display = try {
                            val entries = org.json.JSONArray(result)
                            if (entries.length() == 0) {
                                "没有查到“$query”。\n\n提示：可以试试输入“显示”“变量”“循环”或“+”。"
                            } else {
                                (0 until entries.length()).joinToString("\n\n──────────\n\n") { index ->
                                    val item = entries.getJSONObject(index)
                                    buildString {
                                        append(item.optString("word"))
                                        append("  ·  ")
                                        append(item.optString("kind"))
                                        append("\n指令类型：")
                                        append(item.optString("token"))
                                        append("\n意思：")
                                        append(item.optString("meaning"))
                                        append("\n简单解释：")
                                        append(item.optString("child_explanation"))
                                        val example = item.optString("example")
                                        if (example.isNotBlank()) {
                                            append("\n示例：\n")
                                            append(example)
                                        }
                                        append("\n难度：")
                                        append(item.optString("difficulty"))
                                    }
                                }
                            }
                        } catch (_: Exception) {
                            result
                        }
                        AlertDialog.Builder(this)
                            .setTitle("查询结果：$query")
                            .setMessage(display)
                            .setPositiveButton("知道了", null)
                            .show()
                        statusView.text = "指令查询完成"
                    }
                }
            }
            .setNegativeButton("取消", null)
            .show()
    }

    private fun executeProgram() {
        runInBackground("正在编译并运行…") { source ->
            python.getModule("compiler.android_api")
                .callAttr("execute_source", source).toString()
        }
    }

    private fun compileBytecode() {
        runInBackground("正在生成 ZHBC…") { source ->
            python.getModule("compiler.android_api")
                .callAttr("compile_to_bytecode", source).toString()
        }
    }

    private fun runInBackground(label: String, operation: (String) -> String) {
        val source = sourceEditor.text.toString()
        runButton.isEnabled = false
        bytecodeButton.isEnabled = false
        statusView.text = label
        worker.execute {
            val resultText = try {
                val response = JSONObject(operation(source))
                if (response.optBoolean("ok")) {
                    if (response.has("output")) response.optString("output")
                    else JSONObject(response.getString("bytecode")).toString(2)
                } else {
                    "编译/运行错误：\n${response.optString("error")}"
                }
            } catch (error: Exception) {
                "执行失败：\n${error.message ?: error.javaClass.simpleName}"
            }
            mainHandler.post {
                outputView.text = resultText.ifBlank { "执行完成（无输出）。" }
                statusView.text = if (resultText.startsWith("编译/运行错误") || resultText.startsWith("执行失败")) {
                    "执行失败  ·  请检查错误信息"
                } else {
                    "执行完成  ·  ${source.lines().size} 行"
                }
                runButton.isEnabled = true
                bytecodeButton.isEnabled = true
            }
        }
    }

    override fun onDestroy() {
        worker.shutdownNow()
        super.onDestroy()
    }
}
