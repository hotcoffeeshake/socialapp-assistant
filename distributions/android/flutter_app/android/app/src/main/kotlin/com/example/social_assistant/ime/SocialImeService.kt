package com.example.social_assistant.ime

import android.content.Context
import android.inputmethodservice.InputMethodService
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import kotlin.concurrent.thread
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

class SocialImeService : InputMethodService() {
    private var view: KeyboardView? = null
    private val store by lazy { LocalStore(this) }
    private val clip by lazy { ClipboardDetector(this) }
    private var lastProfileId: String? = null
    private var lastContext: String? = null
    private var lastCards: List<Candidate> = emptyList()

    override fun onCreateInputView(): View {
        val v = KeyboardView(this)
        v.onCardTap = { text -> insertAndRecord(text) }
        v.onRefresh = { regenerate() }
        v.onPolish = { intent -> polish(intent) }
        v.onProfileSwitch = { id ->
            store.setCurrentProfileId(id)
            store.pushRecentProfile(id)
            refreshOnOpen()
        }
        v.onKeyboardSwitch = {
            (getSystemService(Context.INPUT_METHOD_SERVICE) as? InputMethodManager)
                ?.showInputMethodPicker()
        }
        view = v
        return v
    }

    override fun onStartInputView(info: EditorInfo?, restarting: Boolean) {
        super.onStartInputView(info, restarting)
        refreshOnOpen()
    }

    private fun refreshOnOpen() {
        val v = view ?: return
        val pid = store.currentProfileId()
        if (pid == null) {
            v.setTopBarText("未选择档案")
            v.setRecentProfiles(emptyList())
            v.setEmpty("请在 App 里选择聊天对象")
            return
        }
        val meta = store.profileMeta(pid)
        if (lastProfileId != pid) {
            lastProfileId = pid
            lastContext = null
            lastCards = emptyList()
        }
        v.setTopBarText("当前：${meta?.displayName ?: pid}")
        val recents = store.recentProfileIds()
            .filter { it != pid }
            .mapNotNull { rid -> store.profileMeta(rid)?.let { rid to it.displayName } }
        v.setRecentProfiles(recents)

        val newCtx = clip.consumeNew()
        if (newCtx == null) {
            if (lastCards.isNotEmpty()) {
                v.setCardsClickable(lastCards.map { it.strategy to it.text })
                return
            }
            // 没有剪贴板内容、也没有上一轮候选时，
            // 如果还没聊过（messages 为空），就把建档时生成的 3 条破冰话术作为初始候选。
            val history = store.recentMessages(pid, limit = 1)
            val icebreakers = meta?.icebreakers.orEmpty()
            if (history.isEmpty() && icebreakers.isNotEmpty()) {
                val cards = icebreakers.map {
                    val label = it.style.ifBlank { "破冰" }
                    Candidate(strategy = label, text = it.draft)
                }
                lastCards = cards
                v.setCardsClickable(cards.map { it.strategy to it.text })
            } else {
                v.setEmpty("复制对方消息后切回键盘即可")
            }
            return
        }
        lastContext = newCtx
        generate(pid, newCtx, recordIncoming = true)
    }

    private fun regenerate() {
        val pid = store.currentProfileId() ?: return
        val ctx = lastContext ?: return
        generate(pid, ctx, recordIncoming = false)
    }

    private fun generate(pid: String, newCtx: String, recordIncoming: Boolean) {
        val v = view ?: return
        val settings = store.settings()
        if (settings.url.isBlank()) {
            v.setEmpty("请先在 App 设置里配置 LLM URL")
            return
        }

        v.setLoading()
        val meta = store.profileMeta(pid)
        val dossier = store.dossier(pid)
        val selfProfile = store.selfProfile()
        val history = store.recentMessages(pid, limit = 20)
        val messages = PromptBuilder.build(meta, dossier, history, newCtx, selfProfile)

        thread {
            val res = LlmClient(settings.url, settings.apiKey, settings.model).generate(messages)
            view?.post {
                when (res) {
                    is LlmResult.Ok -> {
                        lastCards = res.cards
                        view?.setCardsClickable(res.cards.map { it.strategy to it.text })
                        if (recordIncoming) {
                            store.appendMessage(
                                pid,
                                MessageEntry(
                                    ts = nowIso(),
                                    from = "them",
                                    text = newCtx,
                                    source = "clipboard",
                                ),
                            )
                        }
                    }

                    is LlmResult.Err -> {
                        if (lastCards.isNotEmpty()) {
                            view?.setCardsClickable(lastCards.map { it.strategy to it.text })
                        } else {
                            view?.setEmpty("生成失败：${res.reason}")
                        }
                    }
                }
            }
        }
    }

    private fun polish(intent: String) {
        val pid = store.currentProfileId() ?: return
        val v = view ?: return
        val settings = store.settings()
        if (settings.url.isBlank()) {
            v.setEmpty("请先在 App 设置里配置 LLM URL")
            return
        }

        v.setLoading()
        val meta = store.profileMeta(pid)
        val dossier = store.dossier(pid)
        val selfProfile = store.selfProfile()
        val history = store.recentMessages(pid, limit = 20)
        val messages = PromptBuilder.buildPolish(meta, dossier, history, intent, selfProfile)
        thread {
            val res = LlmClient(settings.url, settings.apiKey, settings.model).generate(messages)
            view?.post {
                when (res) {
                    is LlmResult.Ok -> {
                        lastCards = res.cards
                        view?.setCardsClickable(res.cards.map { it.strategy to it.text })
                    }

                    is LlmResult.Err -> view?.setEmpty("润色失败：${res.reason}")
                }
            }
        }
    }

    private fun insertAndRecord(text: String) {
        currentInputConnection?.commitText(text, 1)
        val pid = store.currentProfileId() ?: return
        store.appendMessage(
            pid,
            MessageEntry(
                ts = nowIso(),
                from = "me",
                text = text,
                source = "keyboard_insert",
            ),
        )
    }

    private fun nowIso(): String {
        val fmt = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US)
        fmt.timeZone = TimeZone.getTimeZone("UTC")
        return fmt.format(Date())
    }
}
