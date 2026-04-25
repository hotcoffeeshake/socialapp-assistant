package com.example.social_assistant.ime

import android.content.Context
import android.graphics.Color
import android.text.InputType
import android.view.Gravity
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView

class KeyboardView(context: Context) : LinearLayout(context) {
    private val topBar: TextView
    private val recentChipsRow: LinearLayout
    val cardHost: LinearLayout
    private val toolBar: LinearLayout

    var onCardTap: ((String) -> Unit)? = null
    var onRefresh: (() -> Unit)? = null
    var onPolish: ((String) -> Unit)? = null
    var onProfileSwitch: ((String) -> Unit)? = null
    var onKeyboardSwitch: (() -> Unit)? = null

    init {
        orientation = VERTICAL
        setBackgroundColor(Color.parseColor("#1A1A1A"))

        val topContainer = LinearLayout(context).apply {
            orientation = HORIZONTAL
            setPadding(24, 16, 24, 16)
            gravity = Gravity.CENTER_VERTICAL
        }
        topBar = TextView(context).apply {
            text = "未选择档案"
            setTextColor(Color.WHITE)
            textSize = 14f
        }
        topContainer.addView(
            topBar,
            LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
                rightMargin = 24
            },
        )
        recentChipsRow = LinearLayout(context).apply { orientation = HORIZONTAL }
        topContainer.addView(recentChipsRow, LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f))
        // 右上角：切到系统其他键盘（豆包/搜狗）打字
        val switchBtn = TextView(context).apply {
            text = "⌨️ 切键盘"
            setTextColor(Color.parseColor("#FF9FC4"))
            setBackgroundColor(Color.parseColor("#2A2A2A"))
            setPadding(20, 10, 20, 10)
            textSize = 13f
            isClickable = true
            setOnClickListener { onKeyboardSwitch?.invoke() }
        }
        topContainer.addView(
            switchBtn,
            LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT),
        )
        addView(topContainer, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))

        cardHost = LinearLayout(context).apply {
            orientation = VERTICAL
            setPadding(12, 8, 12, 8)
        }
        addView(cardHost, LayoutParams(LayoutParams.MATCH_PARENT, 540))

        toolBar = LinearLayout(context).apply {
            orientation = HORIZONTAL
            setPadding(12, 12, 12, 12)
            setBackgroundColor(Color.parseColor("#101010"))
            gravity = Gravity.CENTER_VERTICAL
        }
        toolBar.addView(
            TextView(context).apply {
                text = "🔄 换一批"
                setTextColor(Color.WHITE)
                setPadding(16, 8, 16, 8)
                isClickable = true
                setOnClickListener { onRefresh?.invoke() }
            },
        )
        val intentEdit = EditText(context).apply {
            hint = "告诉 AI 我想说啥..."
            setTextColor(Color.WHITE)
            setHintTextColor(Color.parseColor("#888888"))
            setBackgroundColor(Color.parseColor("#222222"))
            setPadding(16, 8, 16, 8)
            textSize = 14f
            inputType = InputType.TYPE_CLASS_TEXT
            isSingleLine = true
        }
        val polishBtn = TextView(context).apply {
            text = "帮润色"
            setTextColor(Color.parseColor("#FF9FC4"))
            setPadding(16, 8, 16, 8)
            isClickable = true
            setOnClickListener {
                val intent = intentEdit.text.toString().trim()
                if (intent.isNotEmpty()) {
                    onPolish?.invoke(intent)
                }
            }
        }
        toolBar.addView(intentEdit, LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f))
        toolBar.addView(polishBtn)
        addView(toolBar, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
    }

    fun setTopBarText(text: String) {
        topBar.text = text
    }

    fun setRecentProfiles(items: List<Pair<String, String>>) {
        recentChipsRow.removeAllViews()
        for ((id, name) in items) {
            val chip = TextView(context).apply {
                text = name
                setTextColor(Color.WHITE)
                setBackgroundColor(Color.parseColor("#333333"))
                setPadding(16, 6, 16, 6)
                textSize = 12f
                isClickable = true
                setOnClickListener { onProfileSwitch?.invoke(id) }
            }
            val lp = LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
                rightMargin = 12
            }
            recentChipsRow.addView(chip, lp)
        }
    }

    fun setEmpty(msg: String) {
        cardHost.removeAllViews()
        cardHost.addView(
            TextView(context).apply {
                text = msg
                setTextColor(Color.parseColor("#AAAAAA"))
                gravity = Gravity.CENTER
                setPadding(24, 96, 24, 96)
            },
            LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT),
        )
    }

    fun setLoading() {
        cardHost.removeAllViews()
        cardHost.addView(
            TextView(context).apply {
                text = "AI 思考中..."
                setTextColor(Color.parseColor("#BBBBBB"))
                gravity = Gravity.CENTER
                setPadding(24, 96, 24, 96)
            },
            LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT),
        )
    }

    fun setCardsClickable(cards: List<Pair<String, String>>) {
        cardHost.removeAllViews()
        for ((strategy, content) in cards) {
            val card = LinearLayout(context).apply {
                orientation = VERTICAL
                setBackgroundColor(Color.parseColor("#2A2A2A"))
                setPadding(20, 16, 20, 16)
                isClickable = true
                setOnClickListener { onCardTap?.invoke(content) }
            }
            card.addView(
                TextView(context).apply {
                    text = "[$strategy]"
                    setTextColor(Color.parseColor("#FF9FC4"))
                    textSize = 12f
                },
            )
            card.addView(
                TextView(context).apply {
                    text = content
                    setTextColor(Color.WHITE)
                    textSize = 16f
                    setPadding(0, 8, 0, 0)
                },
            )
            val lp = LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply {
                topMargin = 8
                bottomMargin = 8
            }
            cardHost.addView(card, lp)
        }
    }
}
