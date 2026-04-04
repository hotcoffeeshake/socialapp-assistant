"""
对话状态机：判断当前对话处于哪个阶段，供策略路由使用。

状态定义：
  open       — 刚开始，尚未建立互动（0~2 轮）
  small_talk — 轻松闲聊阶段，互动正常进行
  advance    — 关系推进阶段，有明显升温信号
  stall      — 对话停滞/冷场，需要破局

状态转移逻辑基于：
  1. 对话轮数
  2. 对方最近消息的长度和情感倾向
  3. 审批通过率（学习历史）
  4. 连续拒绝重生次数（stall 信号）
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class ConvState(str, Enum):
    OPEN = "open"
    SMALL_TALK = "small_talk"
    ADVANCE = "advance"
    STALL = "stall"


# ---------------------------------------------------------------------------
# 信号检测
# ---------------------------------------------------------------------------

_ADVANCE_KEYWORDS = [
    "见面", "约", "出来", "喝咖啡", "吃饭", "周末", "有空", "电话", "微信",
    "想你", "好喜欢", "好帅", "好可爱", "哈哈哈", "笑死", "有意思", "聊得来",
    "真的假的", "你好坏", "讨厌你", "哼", "嗯嗯", "好啊", "可以啊",
]

_STALL_KEYWORDS = [
    "哦", "嗯", "好的", "知道了", "随便", "都行", "无所谓", "没事", "算了",
    "不想聊", "忙", "睡了", "拜拜", "再见",
]

_QUESTION_RE = re.compile(r"[?？]")


def _detect_advance_signals(messages: list[str]) -> int:
    """返回最近消息中 advance 关键词命中数。"""
    recent = " ".join(messages[-5:])
    return sum(1 for kw in _ADVANCE_KEYWORDS if kw in recent)


def _detect_stall_signals(messages: list[str]) -> int:
    """返回最近消息中 stall 关键词命中数。"""
    recent = " ".join(messages[-3:])
    return sum(1 for kw in _STALL_KEYWORDS if kw in recent)


def _avg_other_msg_len(turns: list[dict]) -> float:
    """计算对方（incoming）消息的平均长度。"""
    lengths = [len(str(t.get("incoming_text") or "")) for t in turns if t.get("incoming_text")]
    if not lengths:
        return 0.0
    return sum(lengths) / len(lengths)


# ---------------------------------------------------------------------------
# 状态机
# ---------------------------------------------------------------------------

@dataclass
class ConversationStateMachine:
    """
    无状态判断器：每次调用 infer() 根据当前快照推断状态，不持久化。
    这样设计避免引入额外存储，且每次都基于最新数据判断。
    """

    def infer(
        self,
        *,
        turns: list[dict],
        visible_messages: list[str],
        approval_rate: float = 0.5,
        consecutive_rejects: int = 0,
    ) -> ConvState:
        """
        推断当前对话状态。

        :param turns:               最近的对话轮次记录（来自 DB）
        :param visible_messages:    当前屏幕可见消息列表
        :param approval_rate:       该 profile 的历史审批通过率（0~1）
        :param consecutive_rejects: 连续拒绝重生次数（stall 信号）
        :return: ConvState
        """
        n_turns = len(turns)

        # --- 阶段 1: open（轮数极少）---
        if n_turns < 3:
            return ConvState.OPEN

        # --- stall 信号：连续拒绝 or 对方回复极短且无问号 ---
        if consecutive_rejects >= 3:
            return ConvState.STALL

        stall_hits = _detect_stall_signals(visible_messages)
        avg_len = _avg_other_msg_len(turns[-5:])
        if stall_hits >= 2 and avg_len < 8:
            return ConvState.STALL

        # --- advance 信号：关键词 + 对方消息变长 ---
        advance_hits = _detect_advance_signals(visible_messages)
        if advance_hits >= 2 or (advance_hits >= 1 and avg_len > 20):
            return ConvState.ADVANCE

        # --- 审批率低且轮数多 → stall ---
        if n_turns >= 10 and approval_rate < 0.25:
            return ConvState.STALL

        return ConvState.SMALL_TALK

    def state_to_hint(self, state: ConvState) -> str:
        """返回给 LLM 的状态提示文字。"""
        hints = {
            ConvState.OPEN: "对话刚开始，目标是建立初步互动，保持轻松友好，避免过于直接。",
            ConvState.SMALL_TALK: "对话进展正常，保持话题流动，适当展示个性，寻找共鸣点。",
            ConvState.ADVANCE: "对方有升温信号，可以适当推进关系，引导见面或加深了解。",
            ConvState.STALL: "对话出现停滞，需要用新话题或有趣问题重新激活对话，避免继续追问。",
        }
        return hints.get(state, "")


# 全局单例（无状态，可直接复用）
state_machine = ConversationStateMachine()
