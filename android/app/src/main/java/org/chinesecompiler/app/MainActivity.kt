package org.chinesecompiler.app

import android.app.Activity
import android.content.res.Configuration
import android.content.Intent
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
import android.widget.HorizontalScrollView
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
    private val errorLinePaint = Paint().apply {
        color = Color.argb(55, 220, 70, 70)
    }
    var errorLine: Int? = null
        set(value) { field = value; invalidate() }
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
        errorLine?.let { number ->
            val target = number - 1
            if (target in 0 until layout.lineCount) {
                canvas.drawRect(gutterWidth.toFloat(), layout.getLineTop(target).toFloat(), width.toFloat(), layout.getLineBottom(target).toFloat(), errorLinePaint)
            }
        }
        canvas.drawRect(
            0f, scrollY.toFloat(), gutterWidth.toFloat(),
            (scrollY + height).toFloat(), gutterBackgroundPaint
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
    private lateinit var lookupPanel: LinearLayout
    private lateinit var lookupQueryInput: EditText
    private lateinit var lookupResultsView: TextView
    private lateinit var editorFileTitle: TextView
    private lateinit var python: Python
    private lateinit var compilerDataDirectory: File
    private var openedDocumentUri: android.net.Uri? = null
    private val editHistory = mutableListOf<String>()
    private var historyIndex = -1
    private var restoringHistory = false
    private var editorAssistInProgress = false
    private var currentProjectFile: File? = null
    private lateinit var outputScrollView: ScrollView
    private var terminalExpanded = true
    private val openDocumentRequestCode = 4201
    private val saveDocumentRequestCode = 4202
    private val semanticProfileRequestCode = 4107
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
        compilerDataDirectory = dataDirectory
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
        val semanticProfiles = File(dataDirectory, "semantics/semantic-profiles.jsonl")
        if (semanticProfiles.isFile) {
            environment.callAttr(
                "__setitem__", "CHINESE_COMPILER_SEMANTIC_PROFILES", semanticProfiles.absolutePath
            )
        }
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
        val density = resources.displayMetrics.density
        fun dp(value: Int) = (value * density).toInt()
        fun label(value: String, size: Float = 12f, color: Int = Color.rgb(190, 200, 215)) =
            TextView(this).apply {
                text = value
                textSize = size
                setTextColor(color)
            }
        fun panel(background: Int = Color.rgb(25, 29, 36), pad: Int = 12) =
            LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(pad), dp(pad), dp(pad), dp(pad))
                setBackgroundColor(background)
            }

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(10), dp(8), dp(10), dp(8))
            setBackgroundColor(Color.rgb(13, 16, 21))
        }

        // Harness 顶栏：品牌、工作区状态与常用动作。
        val topBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(8), dp(5), dp(8), dp(9))
            setBackgroundColor(Color.rgb(19, 23, 30))
        }
        val brand = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        brand.addView(label("中文编译器", 17f, Color.rgb(240, 243, 248)).apply {
            typeface = Typeface.DEFAULT_BOLD
        })
        brand.addView(label("ZHONG  /  WORKSPACE", 9f, Color.rgb(125, 145, 170)))
        topBar.addView(brand, LinearLayout.LayoutParams(dp(150), ViewGroup.LayoutParams.WRAP_CONTENT))
        topBar.addView(smallButton("项目") { showProjectFilesDialog() })
        topBar.addView(smallButton("保存") { saveProjectDocument() })
        topBar.addView(smallButton("导入") { openSourceDocument() })
        topBar.addView(smallButton("导出") { exportSourceDocument() })
        topBar.addView(smallButton("设置") { showEditorSettings() })
        topBar.addView(smallButton("撤销") { moveHistory(-1) })
        topBar.addView(smallButton("重做") { moveHistory(1) })
        topBar.addView(smallButton("查找") { showFindReplaceDialog() })
        topBar.addView(smallButton("查询库") { toggleInstructionSidebar() })
        topBar.addView(smallButton("示例") { sourceEditor.setText(controlFlowSample) })
        root.addView(HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            addView(topBar)
        })

        statusView = label("● 就绪    UTF-8    中文语法", 10f, Color.rgb(135, 155, 180)).apply {
            setPadding(dp(7), dp(8), dp(7), dp(8))
        }
        root.addView(statusView)

        // 主工作区：导航栏 / 编辑器 / 查询面板。
        val workspace = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setBackgroundColor(Color.rgb(17, 20, 26))
        }
        val navigation = panel(Color.rgb(20, 24, 31), 5)
        navigation.gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL
        listOf("⌂" to "工作区", "▤" to "文件", "⌕" to "查询", "⚙" to "设置").forEach { (icon, caption) ->
            val item = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setPadding(dp(3), dp(9), dp(3), dp(9))
            }
            item.addView(label(icon, 20f, Color.rgb(155, 180, 210)))
            item.addView(label(caption, 8f, Color.rgb(125, 140, 160)))
            navigation.addView(item, LinearLayout.LayoutParams(dp(54), ViewGroup.LayoutParams.WRAP_CONTENT))
            item.setOnClickListener {
                if (caption == "查询") toggleInstructionSidebar()
                else if (caption == "文件") showProjectFilesDialog()
                else if (caption == "设置") showEditorSettings()
                else if (caption == "工作区") {
                    sourceEditor.visibility = View.VISIBLE
                    lookupPanel.visibility = View.GONE
                } else {
                    statusView.text = if (caption == "文件") "当前版本：单文件编辑模式；项目文件管理仍在完善中。"
                        else "设置面板尚未接入，当前运行配置保持不变。"
                }
            }
        }
        workspace.addView(navigation, LinearLayout.LayoutParams(dp(58), ViewGroup.LayoutParams.MATCH_PARENT))

        val editorColumn = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(8), dp(7), dp(8), dp(7))
        }
        val editorHeader = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(5), dp(4), dp(5), dp(8))
        }
        editorHeader.addView(label("●  ${currentProjectFile?.name ?: "main.zhong"}", 12f, Color.rgb(225, 232, 242)).apply {
            typeface = Typeface.DEFAULT_BOLD
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        editorHeader.addView(label("ZHONG", 9f, Color.rgb(115, 155, 205)))
        editorColumn.addView(editorHeader)
        editorFileTitle = editorHeader.getChildAt(0) as TextView

        val editorPreferences = getSharedPreferences("zhong-editor", MODE_PRIVATE)
        val projectDirectory = projectFilesDirectory()
        val requestedFile = editorPreferences.getString("active_file", "main.zhong") ?: "main.zhong"
        val initialFile = File(projectDirectory, requestedFile).canonicalFile
        require(initialFile.parentFile == projectDirectory.canonicalFile) { "项目文件路径无效" }
        if (!initialFile.exists()) initialFile.writeText(editorPreferences.getString("draft", controlFlowSample) ?: controlFlowSample, Charsets.UTF_8)
        currentProjectFile = initialFile
        editorFileTitle.text = "● ${initialFile.name}"
        val restoredDraft = editorPreferences.getString("draft", initialFile.readText(Charsets.UTF_8)) ?: controlFlowSample
        sourceEditor = CodeEditor(this).apply {
            setText(restoredDraft)
            textSize = editorPreferences.getInt("font_size", 15).toFloat()
            hint = "在这里编写中文程序…"
        }
        editHistory.clear()
        editHistory.add(restoredDraft)
        historyIndex = 0
        sourceEditor.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {
                if (!editorAssistInProgress && before == 0 && count == 1 && s != null) {
                    val typed = s.getOrNull(start)
                    val closing = when (typed) { '(' -> ')'; '[' -> ']'; '{' -> '}'; else -> null }
                    if (closing != null) {
                        editorAssistInProgress = true
                        sourceEditor.text.insert(start + 1, closing.toString())
                        sourceEditor.setSelection(start + 1)
                        editorAssistInProgress = false
                    } else if (typed == '\n') {
                        val textBefore = s.toString()
                        val lineStart = textBefore.lastIndexOf('\n', (start - 1).coerceAtLeast(0)) + 1
                        val prefix = textBefore.substring(lineStart, start)
                        val indent = prefix.takeWhile { it == ' ' || it == '\t' }
                        val opensBlock = prefix.trimEnd().endsWith("{")
                        val closingBraceFollows = opensBlock && s.getOrNull(start + 1) == '}'
                        val extra = if (opensBlock) "    " else ""
                        if (indent.isNotEmpty() || extra.isNotEmpty()) {
                            val insertion = if (closingBraceFollows) indent + extra + "\n" + indent else indent + extra
                            editorAssistInProgress = true
                            sourceEditor.text.insert(start + 1, insertion)
                            sourceEditor.setSelection(start + 1 + indent.length + extra.length)
                            editorAssistInProgress = false
                        }
                    }
                }
                val current = s?.toString().orEmpty()
                editorPreferences.edit().putString("draft", current).apply()
                if (!restoringHistory && (editHistory.isEmpty() || editHistory.getOrNull(historyIndex) != current)) {
                    while (editHistory.lastIndex > historyIndex) editHistory.removeAt(editHistory.lastIndex)
                    editHistory.add(current)
                    if (editHistory.size > 100) editHistory.removeAt(0)
                    historyIndex = editHistory.lastIndex
                }
                statusView.text = "● 自动保存    ${s?.lines()?.size ?: 1} 行    ${s?.length ?: 0} 字符"
                applySyntaxHighlighting()
            }
            override fun afterTextChanged(s: Editable?) = Unit
        })
        editorColumn.addView(sourceEditor, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))
        workspace.addView(editorColumn, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f))

        lookupPanel = buildInstructionSidebar().apply { visibility = View.GONE }
        workspace.addView(lookupPanel, LinearLayout.LayoutParams(
            dp(290), ViewGroup.LayoutParams.MATCH_PARENT
        ).apply { leftMargin = dp(6) })
        root.addView(workspace, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ).apply { bottomMargin = dp(8) })

        // 操作栏与底部终端区域。
        val actionRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(2), dp(2), dp(2), dp(5))
        }
        runButton = actionButton("▶ 运行") { executeProgram() }
        bytecodeButton = actionButton("生成 ZHBC") { compileBytecode() }
        actionRow.addView(runButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { rightMargin = dp(5) })
        actionRow.addView(bytecodeButton, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { leftMargin = dp(5) })
        root.addView(actionRow)

        val terminalHeader = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(5), dp(7), dp(5), dp(6))
        }
        terminalHeader.addView(label("终端 / 运行输出", 12f, Color.rgb(220, 228, 238)).apply {
            typeface = Typeface.DEFAULT_BOLD
        }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        terminalHeader.addView(smallButton("折叠") {
            terminalExpanded = !terminalExpanded
            outputScrollView.visibility = if (terminalExpanded) View.VISIBLE else View.GONE
            statusView.text = if (terminalExpanded) "终端已展开" else "终端已折叠"
        })
        terminalHeader.addView(smallButton("清空") { outputView.text = "运行结果将显示在这里。" })
        root.addView(terminalHeader)

        outputView = TextView(this).apply {
            textSize = 12f
            typeface = Typeface.MONOSPACE
            setTextColor(Color.rgb(190, 205, 220))
            setTextIsSelectable(true)
            text = "运行结果将显示在这里。"
            setPadding(dp(12), dp(9), dp(12), dp(9))
            setBackgroundColor(Color.rgb(20, 24, 31))
        }
        outputScrollView = ScrollView(this).apply {
            isFillViewport = true
            addView(outputView)
        }
        root.addView(outputScrollView, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 0.34f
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
            Regex("#[^\n]*") to Color.rgb(125, 140, 155),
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

    private fun toggleInstructionSidebar() {
        val opening = lookupPanel.visibility != View.VISIBLE
        lookupPanel.visibility = if (opening) View.VISIBLE else View.GONE
        val isLandscape = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
        if (!isLandscape) {
            sourceEditor.visibility = if (opening) View.GONE else View.VISIBLE
            lookupPanel.layoutParams = (lookupPanel.layoutParams as ViewGroup.MarginLayoutParams).apply {
                width = ViewGroup.LayoutParams.MATCH_PARENT
                leftMargin = 0
            }
        } else {
            sourceEditor.visibility = View.VISIBLE
            lookupPanel.layoutParams = lookupPanel.layoutParams.apply {
                width = (300 * resources.displayMetrics.density).toInt()
            }
        }
        if (opening) lookupQueryInput.requestFocus()
    }

    private fun buildInstructionSidebar(): LinearLayout {
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(12, 12, 12, 12)
            setBackgroundColor(Color.rgb(29, 34, 43))
        }
        panel.addView(TextView(this).apply {
            text = "汉字与指令查询"
            textSize = 16f
            typeface = Typeface.DEFAULT_BOLD
            setTextColor(Color.rgb(230, 236, 245))
        })
        panel.addView(TextView(this).apply {
            text = "搜索汉字、词语、拼音或运算符"
            textSize = 11f
            setTextColor(Color.rgb(150, 165, 185))
            setPadding(0, 4, 0, 10)
        })
        lookupQueryInput = EditText(this).apply {
            hint = "例如：显示、行、xíng、+"
            setSingleLine(true)
            imeOptions = EditorInfo.IME_ACTION_SEARCH
            setTextColor(Color.rgb(230, 236, 245))
            setHintTextColor(Color.rgb(125, 140, 160))
            setOnEditorActionListener { _, actionId, _ ->
                if (actionId == EditorInfo.IME_ACTION_SEARCH || actionId == EditorInfo.IME_ACTION_DONE) {
                    performInstructionSearch(text.toString())
                    true
                } else false
            }
        }
        panel.addView(lookupQueryInput, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ))
        panel.addView(smallButton("搜索") {
            performInstructionSearch(lookupQueryInput.text.toString())
        }, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ))
        panel.addView(smallButton("导入汉字资料（JSONL）") {
            openSemanticProfilePicker()
        }, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ))
        lookupResultsView = TextView(this).apply {
            text = "输入汉字或指令开始查询。"
            textSize = 13f
            setTextColor(Color.rgb(205, 215, 228))
            typeface = Typeface.MONOSPACE
            setTextIsSelectable(true)
            setPadding(2, 12, 2, 12)
        }
        val resultsScroll = ScrollView(this).apply {
            isFillViewport = true
            addView(lookupResultsView)
        }
        panel.addView(resultsScroll, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f
        ))
        return panel
    }


    private fun openSemanticProfilePicker() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
        }
        startActivityForResult(intent, semanticProfileRequestCode)
    }

    @Deprecated("Deprecated in Android API; retained for compatibility with the minimum SDK")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != RESULT_OK) return
        val uri = data?.data ?: return
        if (requestCode == openDocumentRequestCode || requestCode == saveDocumentRequestCode) {
            try {
                if (requestCode == openDocumentRequestCode) {
                    val content = contentResolver.openInputStream(uri)?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }
                        ?: throw IllegalStateException("无法读取所选文件")
                    openedDocumentUri = uri
                    sourceEditor.setText(content)
                    statusView.text = "已打开文件：${uri.lastPathSegment ?: "main.zhong"}"
                } else {
                    contentResolver.openOutputStream(uri, "wt")?.bufferedWriter(Charsets.UTF_8)?.use {
                        it.write(sourceEditor.text.toString())
                    } ?: throw IllegalStateException("无法写入所选文件")
                    openedDocumentUri = uri
                    statusView.text = "已保存：${uri.lastPathSegment ?: "main.zhong"}"
                }
            } catch (error: Exception) {
                statusView.text = "文件操作失败：${error.message ?: error.javaClass.simpleName}"
            }
            return
        }
        if (requestCode != semanticProfileRequestCode) return
        statusView.text = "正在导入汉字资料…"
        worker.execute {
            val result = runCatching {
                val semanticsDirectory = File(compilerDataDirectory, "semantics").apply { mkdirs() }
                val temporary = File(semanticsDirectory, "semantic-profiles.importing")
                var totalBytes = 0L
                contentResolver.openInputStream(uri)?.use { input ->
                    temporary.outputStream().use { output ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            val count = input.read(buffer)
                            if (count < 0) break
                            totalBytes += count
                            require(totalBytes <= 512L * 1024L * 1024L) { "汉字资料文件超过 512 MB 限制" }
                            output.write(buffer, 0, count)
                        }
                    }
                } ?: error("无法读取所选文件")
                var records = 0
                val seenCharacters = HashSet<String>()
                temporary.bufferedReader(Charsets.UTF_8).useLines { lines ->
                    lines.forEach { line ->
                        if (line.isBlank()) return@forEach
                        require(line.length <= 4 * 1024 * 1024) { "第 ${records + 1} 条档案超过 4 MB" }
                        val item = JSONObject(line)
                        require(item.optInt("profile_version", -1) == 1) {
                            "第 ${records + 1} 条档案版本不受支持"
                        }
                        val character = item.optString("character")
                        require(character.isNotEmpty() && character.codePointCount(0, character.length) == 1) {
                            "第 ${records + 1} 条档案缺少单个字符标识"
                        }
                        val codePoint = character.codePointAt(0)
                        require(Character.UnicodeScript.of(codePoint) == Character.UnicodeScript.HAN) {
                            "第 ${records + 1} 条记录不是汉字"
                        }
                        require(seenCharacters.add(character)) {
                            "汉字资料中存在重复字符：$character"
                        }
                        val expectedCodePoint = "U+" + codePoint.toString(16).uppercase().padStart(4, '0')
                        require(item.optString("codepoint") == expectedCodePoint) {
                            "第 ${records + 1} 条档案的码点与字符不一致"
                        }
                        require(item.optJSONObject("pronunciation") != null &&
                            item.optJSONObject("lexical_meanings") != null &&
                            item.optJSONObject("composition") != null) {
                            "第 ${records + 1} 条档案缺少必要字段"
                        }
                        records += 1
                        require(records <= 150000) { "档案条目数量超出限制" }
                    }
                }
                require(records > 0) { "文件中没有有效汉字档案" }
                val destination = File(semanticsDirectory, "semantic-profiles.jsonl")
                val backup = File(semanticsDirectory, "semantic-profiles.previous")
                if (backup.exists()) backup.delete()
                val hadPrevious = destination.exists()
                if (hadPrevious && !destination.renameTo(backup)) {
                    error("无法备份旧汉字资料")
                }
                if (!temporary.renameTo(destination)) {
                    if (hadPrevious) backup.renameTo(destination)
                    error("无法安装新的汉字资料文件")
                }
                if (backup.exists()) backup.delete()
                val environment = python.getModule("os").get("environ")
                    ?: error("Python 环境变量接口不可用")
                environment.callAttr(
                    "__setitem__", "CHINESE_COMPILER_SEMANTIC_PROFILES", destination.absolutePath
                )
                "导入完成：$records 条汉字档案"
            }.getOrElse { error ->
                "导入失败：${error.message ?: error.javaClass.simpleName}"
            }
            mainHandler.post {
                statusView.text = result
                lookupResultsView.text = result
            }
        }
    }

    private fun performInstructionSearch(rawQuery: String) {
        val query = rawQuery.trim()
        if (query.isEmpty()) {
            lookupResultsView.text = "请输入要查询的汉字、词语、拼音或运算符。"
            return
        }
        lookupResultsView.text = "正在查询“$query”…"
        statusView.text = "正在查询指令库…"
        worker.execute {
            val result = try {
                python.getModule("compiler.instruction_library")
                    .callAttr("search_instruction_json", query).toString()
            } catch (error: Exception) {
                ""
            }
            mainHandler.post {
                val display = try {
                    val entries = org.json.JSONArray(result)
                    if (entries.length() == 0) {
                        "没有查到“$query”。\n可以尝试输入单个汉字、关键字、拼音或运算符。"
                    } else {
                        (0 until entries.length()).joinToString("\n\n──────────\n\n") { index ->
                            val item = entries.getJSONObject(index)
                            buildString {
                                append(item.optString("word"))
                                append("  ·  ")
                                append(item.optString("kind"))
                                append("\n拼音：")
                                append(item.optString("pinyin", "拼音资料待补充"))
                                append("\n汉字本身的含义：")
                                append(item.optString("character_meaning", item.optString("meaning")))
                                append("\n所属编程语言：")
                                append(item.optString("programming_language", "中文原生编程语言（ZHONG）"))
                                append("\n编程语义状态：")
                                append(item.optString("programming_semantics", item.optString("token")))
                                append("\n编程语言中的意思：")
                                append(item.optString("programming_meaning", item.optString("meaning")))
                                val dictionaryReadings = item.optJSONArray("dictionary_readings")
                                if (dictionaryReadings != null && dictionaryReadings.length() > 0) {
                                    append("\n词典读音：")
                                    append((0 until dictionaryReadings.length()).joinToString("；") { dictionaryReadings.optString(it) })
                                }
                                val dictionaryMeanings = item.optJSONArray("dictionary_meanings")
                                if (dictionaryMeanings != null && dictionaryMeanings.length() > 0) {
                                    append("\n词典参考释义：")
                                    append((0 until dictionaryMeanings.length()).joinToString("；") { dictionaryMeanings.optString(it) })
                                }
                                val externalMeanings = item.optJSONArray("external_meanings")
                                if (externalMeanings != null && externalMeanings.length() > 0) {
                                    append("\n外部参考释义（Unihan，英文）：")
                                    for (meaningIndex in 0 until minOf(externalMeanings.length(), 8)) {
                                        val gloss = externalMeanings.getJSONObject(meaningIndex)
                                        append("\n  ")
                                        append(gloss.optString("value"))
                                        append(" · ")
                                        append(gloss.optString("source", "外部资料"))
                                        append(" ")
                                        append(gloss.optString("version"))
                                    }
                                }
                                val dictionaryEntries = item.optJSONArray("dictionary_entries")
                                if (dictionaryEntries != null && dictionaryEntries.length() > 0) {
                                    append("\n相关词典词条：")
                                    for (entryIndex in 0 until minOf(dictionaryEntries.length(), 8)) {
                                        val entry = dictionaryEntries.getJSONObject(entryIndex)
                                        append("\n  ")
                                        append(entry.optString("simplified", entry.optString("traditional")))
                                        append("（")
                                        append(entry.optString("pinyin", "读音待补充"))
                                        append("）：")
                                        val definitions = entry.optJSONArray("definitions")
                                        if (definitions != null) {
                                            append((0 until minOf(definitions.length(), 3)).joinToString("；") { definitions.optString(it) })
                                        }
                                        val source = entry.optString("source")
                                        val release = entry.optString("source_release")
                                        val license = entry.optString("license")
                                        if (source.isNotBlank() || release.isNotBlank() || license.isNotBlank()) {
                                            append(" [")
                                            append(listOf(source, release, license).filter { it.isNotBlank() }.joinToString(" · "))
                                            append("]")
                                        }
                                    }
                                }
                                val dictionarySources = item.optJSONArray("dictionary_sources")
                                if (dictionarySources != null && dictionarySources.length() > 0) {
                                    append("\n词典来源：")
                                    append((0 until dictionarySources.length()).joinToString("、") { dictionarySources.optString(it) })
                                }
                                append("\n写法：")
                                append(item.optString("how_to_write", "请查看语法说明。"))
                                append("\n词条状态：")
                                append(item.optString("status"))
                                append("\n解释：")
                                append(item.optString("child_explanation"))
                                val parts = item.optJSONArray("character_breakdown")
                                if (parts != null && parts.length() > 0) {
                                    append("\n逐字拆解：")
                                    for (partIndex in 0 until parts.length()) {
                                        val part = parts.getJSONObject(partIndex)
                                        append("\n  ")
                                        append(part.optString("character"))
                                        append("（")
                                        val pinyins = part.optJSONArray("pinyin")
                                        append(if (pinyins != null) (0 until pinyins.length()).joinToString("、") { pinyins.optString(it) } else "拼音待补充")
                                        append("）：")
                                        append(part.optString("meaning"))
                                    }
                                }
                                val options = item.optJSONArray("programming_options")
                                if (options != null && options.length() > 0) {
                                    append("\n编程语义候选：")
                                    for (optionIndex in 0 until options.length()) {
                                        val option = options.getJSONObject(optionIndex)
                                        append("\n  ")
                                        append(option.optString("label"))
                                        append("：")
                                        append(option.optString("meaning"))
                                        append("（")
                                        append(option.optString("status"))
                                        append("）")
                                    }
                                }
                                if (item.has("codepoint")) {
                                    append("\n字符码位：")
                                    append(item.optString("codepoint"))
                                    append("  ")
                                    append(item.optString("unicode_name"))
                                }
                                val example = item.optString("example")
                                if (example.isNotBlank()) {
                                    append("\n示例：\n")
                                    append(example)
                                }
                            }
                        }
                    }
                } catch (_: Exception) {
                    "查询结果解析失败，请检查语义库。"
                }
                lookupResultsView.text = display
                statusView.text = "指令查询完成"
            }
        }
    }

    private fun moveHistory(direction: Int) {
        val target = historyIndex + direction
        if (target !in editHistory.indices) {
            statusView.text = if (direction < 0) "没有可撤销的编辑" else "没有可重做的编辑"
            return
        }
        historyIndex = target
        restoringHistory = true
        sourceEditor.setText(editHistory[historyIndex])
        sourceEditor.setSelection(sourceEditor.text.length)
        restoringHistory = false
        statusView.text = if (direction < 0) "已撤销" else "已重做"
    }

    private fun showFindReplaceDialog() {
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 12, 24, 4)
        }
        val findInput = EditText(this).apply {
            hint = "查找内容"
            setSingleLine(true)
            setTextColor(Color.WHITE)
        }
        val replaceInput = EditText(this).apply {
            hint = "替换为（可留空）"
            setSingleLine(true)
            setTextColor(Color.WHITE)
        }
        container.addView(findInput)
        container.addView(replaceInput)
        val dialog = AlertDialog.Builder(this)
            .setTitle("查找与替换")
            .setView(container)
            .setNegativeButton("关闭", null)
            .setNeutralButton("查找下一个", null)
            .setPositiveButton("全部替换", null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener {
                val query = findInput.text.toString()
                if (query.isBlank()) {
                    findInput.error = "请输入查找内容"
                    return@setOnClickListener
                }
                val text = sourceEditor.text.toString()
                val start = (sourceEditor.selectionEnd.coerceAtLeast(0)).coerceAtMost(text.length)
                var index = text.indexOf(query, start, ignoreCase = false)
                if (index < 0) index = text.indexOf(query)
                if (index >= 0) {
                    sourceEditor.requestFocus()
                    sourceEditor.setSelection(index, index + query.length)
                    statusView.text = "找到匹配项：位置 ${index + 1}"
                } else {
                    statusView.text = "没有找到“${query}”"
                }
            }
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val query = findInput.text.toString()
                if (query.isBlank()) {
                    findInput.error = "请输入查找内容"
                    return@setOnClickListener
                }
                val before = sourceEditor.text.toString()
                val after = before.replace(query, replaceInput.text.toString())
                val count = (before.length - before.replace(query, "").length) / query.length
                sourceEditor.setText(after)
                statusView.text = "已替换 ${count} 处"
            }
        }
        dialog.show()
    }

    private fun projectFilesDirectory(): File =
        File(filesDir, "projects/default").apply { mkdirs() }

    private fun saveProjectDocument(): Boolean {
        val target = currentProjectFile ?: File(projectFilesDirectory(), "main.zhong")
        return try {
            target.writeText(sourceEditor.text.toString(), Charsets.UTF_8)
            currentProjectFile = target
            getSharedPreferences("zhong-editor", MODE_PRIVATE).edit()
                .putString("draft", sourceEditor.text.toString())
                .putString("active_file", target.name).apply()
            statusView.text = "已保存项目文件：${target.name}"
            true
        } catch (error: Exception) {
            statusView.text = "保存失败：${error.message ?: error.javaClass.simpleName}"
            false
        }
    }

    private fun showProjectFilesDialog() {
        val directory = projectFilesDirectory()
        val files = directory.listFiles()?.filter { it.isFile && it.extension == "zhong" }?.sortedBy { it.name }.orEmpty()
        val labels = files.map { if (it == currentProjectFile) "● ${it.name}" else it.name }.toMutableList()
        labels.add("＋ 新建源文件")
        AlertDialog.Builder(this)
            .setTitle("项目文件 · default")
            .setItems(labels.toTypedArray()) { _, which ->
                if (which == files.size) {
                    val input = EditText(this).apply {
                        hint = "文件名（无需扩展名）"
                        setSingleLine(true)
                        setText("新文件")
                    }
                    AlertDialog.Builder(this).setTitle("新建中文源文件").setView(input)
                        .setNegativeButton("取消", null)
                        .setPositiveButton("创建") { _, _ ->
                            val name = input.text.toString().trim()
                            if (!name.matches(Regex("[\\p{L}\\p{N}_-]{1,48}"))) {
                                statusView.text = "文件名无效：仅允许字母、汉字、数字、下划线和连字符"
                                return@setPositiveButton
                            }
                            val created = File(directory, "${name}.zhong")
                            if (created.exists()) {
                                statusView.text = "文件已存在：${created.name}"
                            } else {
                                if (currentProjectFile?.exists() == true && !saveProjectDocument()) {
                                    statusView.text = "当前文件保存失败，已取消新建"
                                    return@setPositiveButton
                                }
                                created.writeText("", Charsets.UTF_8)
                                currentProjectFile = created
                                editorFileTitle.text = "● ${created.name}"
                                getSharedPreferences("zhong-editor", MODE_PRIVATE).edit()
                                    .putString("active_file", created.name)
                                    .putString("draft", "")
                                    .apply()
                                sourceEditor.setText("")
                                statusView.text = "已创建：${created.name}"
                            }
                        }.show()
                } else {
                    val selected = files[which]
                    if (currentProjectFile?.exists() == true && !saveProjectDocument()) {
                        statusView.text = "当前文件保存失败，已取消切换"
                        return@setItems
                    }
                    runCatching { selected.readText(Charsets.UTF_8) }
                        .onSuccess { content ->
                            currentProjectFile = selected
                            editorFileTitle.text = "● ${selected.name}"
                            getSharedPreferences("zhong-editor", MODE_PRIVATE).edit().putString("active_file", selected.name).putString("draft", content).apply()
                            sourceEditor.setText(content)
                            statusView.text = "已打开项目文件：${selected.name}"
                        }
                        .onFailure { statusView.text = "打开失败：${it.message}" }
                }
            }
            .setNeutralButton("删除当前文件") { _, _ ->
                val selected = currentProjectFile
                if (selected != null && selected.exists()) {
                    if (selected.delete()) {
                        currentProjectFile = null
                        editorFileTitle.text = "● main.zhong"
                        getSharedPreferences("zhong-editor", MODE_PRIVATE).edit().remove("active_file").apply()
                        sourceEditor.setText("")
                        statusView.text = "当前文件已删除"
                    } else statusView.text = "删除失败"
                }
            }
            .setNegativeButton("关闭", null)
            .show()
    }

    private fun showEditorSettings() {
        val prefs = getSharedPreferences("zhong-editor", MODE_PRIVATE)
        val choices = arrayOf("编辑器字号：14", "编辑器字号：15（默认）", "编辑器字号：16", "编辑器字号：18")
        val current = prefs.getInt("font_size", 15)
        val selectedIndex = listOf(14, 15, 16, 18).indexOf(current)
        val selected = if (selectedIndex < 0) 1 else selectedIndex
        AlertDialog.Builder(this)
            .setTitle("工作台设置")
            .setSingleChoiceItems(choices, selected) { dialog, which ->
                val size = listOf(14, 15, 16, 18)[which]
                prefs.edit().putInt("font_size", size).apply()
                sourceEditor.textSize = size.toFloat()
                dialog.dismiss()
                statusView.text = "编辑器字号已调整为 ${size}"
            }
            .setNegativeButton("关闭", null)
            .show()
    }

    private fun openSourceDocument() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "text/*"
        }
        startActivityForResult(intent, openDocumentRequestCode)
    }

    private fun exportSourceDocument() {
        val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "text/plain"
            putExtra(Intent.EXTRA_TITLE, "main.zhong")
        }
        startActivityForResult(intent, saveDocumentRequestCode)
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
                val errorLine = Regex("(?:第\\s*(\\d+)\\s*行|line\\s+(\\d+))", RegexOption.IGNORE_CASE)
                    .find(resultText)?.let { match -> (match.groupValues[1].ifBlank { match.groupValues[2] }).toIntOrNull() }
                sourceEditor.errorLine = errorLine
                if (errorLine != null) {
                    val lines = sourceEditor.text.toString().split("\n")
                    if (errorLine in 1..lines.size) {
                        var offset = 0
                        repeat(errorLine - 1) { offset += lines[it].length + 1 }
                        sourceEditor.requestFocus()
                        sourceEditor.setSelection(offset, (offset + lines[errorLine - 1].length).coerceAtMost(sourceEditor.text.length))
                    }
                }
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

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        buildInterface()
    }

    override fun onDestroy() {
        worker.shutdownNow()
        super.onDestroy()
    }
}
