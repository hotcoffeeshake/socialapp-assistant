from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re


@dataclass(slots=True)
class ApprovedEditSample:
    ai_draft: str
    final_reply: str


@dataclass(slots=True)
class LearningGuideService:
    guide_dir: Path

    def __post_init__(self) -> None:
        self.guide_dir.mkdir(parents=True, exist_ok=True)

    def guide_path(self, profile_id: str) -> Path:
        safe = re.sub(r"[^a-zA-Z0-9_\u4e00-\u9fff-]", "_", profile_id).strip("_")
        safe = safe or "unknown_profile"
        return self.guide_dir / f"{safe}.md"

    def read_text(self, profile_id: str) -> str | None:
        path = self.guide_path(profile_id)
        if not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    def apply_learning(self, profile_id: str, samples: list[ApprovedEditSample]) -> Path:
        path = self.guide_path(profile_id)
        lines = [
            "# Profile Reply Guide",
            f"Profile: {profile_id}",
            "",
            "# Rules",
        ]

        if not samples:
            lines.extend(
                [
                    "- 暂无审核样本，保持简洁自然，避免强推。",
                    "",
                    "# Recent Approved Edits",
                    "- No approved edits yet.",
                ]
            )
            path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
            return path

        avg_len = int(sum(len(s.final_reply) for s in samples) / len(samples))
        question_ratio = sum(1 for s in samples if "?" in s.final_reply or "？" in s.final_reply) / len(samples)
        playful_ratio = sum(1 for s in samples if any(k in s.final_reply for k in ["哈哈", "hh", "😄", "有点意思"])) / len(samples)

        tone = "平衡" 
        if question_ratio > 0.6:
            tone = "提问驱动"
        if playful_ratio > 0.4:
            tone = "轻松幽默"

        lines.extend(
            [
                f"- 常用语气: {tone}",
                f"- 平均长度: 约{avg_len}字",
                "- 优先参考最近审核通过且修改过的回复风格",
                "- 避免脱离当前话题和长段输出",
                "",
                "# Recent Approved Edits",
            ]
        )

        for sample in samples[:20]:
            lines.extend(
                [
                    f"- AI draft: {sample.ai_draft}",
                    f"  Final approved: {sample.final_reply}",
                ]
            )

        path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
        return path
