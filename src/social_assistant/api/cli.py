from __future__ import annotations

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path

from social_assistant.adapters.screen_android import (
    ADBScreenSource,
    AndroidScreenAdapter,
    FileScreenSource,
    PaddleOCRService,
)
from social_assistant.core.approval import ApprovalGate
from social_assistant.core.learning import LearningGuideService
from social_assistant.core.llm import LLMClient, LLMConfig
from social_assistant.core.orchestrator import ReplyOrchestrator
from social_assistant.core.strategy import StrategyEngine, StrategyRouter
from social_assistant.storage.store_factory import create_session_store


def parse_roi(raw: str | None) -> tuple[int, int, int, int] | None:
    if raw is None:
        return None
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise SystemExit("--roi must be in format x,y,w,h")
    try:
        x, y, w, h = (int(part) for part in parts)
    except ValueError as exc:
        raise SystemExit("--roi values must be integers") from exc
    if w <= 0 or h <= 0:
        raise SystemExit("--roi width and height must be positive")
    return x, y, w, h


def parse_point(raw: str | None, arg_name: str) -> tuple[int, int] | None:
    if raw is None:
        return None
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 2:
        raise SystemExit(f"{arg_name} must be in format x,y")
    try:
        x, y = (int(part) for part in parts)
    except ValueError as exc:
        raise SystemExit(f"{arg_name} values must be integers") from exc
    return x, y


def load_saved_roi(profile_name: str, config_path: Path) -> tuple[int, int, int, int] | None:
    if not config_path.exists():
        return None
    try:
        payload = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    value = payload.get(profile_name)
    if not isinstance(value, dict):
        return None
    try:
        x = int(value["x"])
        y = int(value["y"])
        w = int(value["w"])
        h = int(value["h"])
    except Exception:
        return None
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        return None
    return x, y, w, h


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Screen-first social reply assistant")
    parser.add_argument("--source", choices=["adb", "file"], default="adb")
    parser.add_argument("--db-path", default=None, help="database path; default follows storage backend")
    parser.add_argument(
        "--storage-backend",
        choices=["auto", "duckdb", "sqlite"],
        default="duckdb",
        help="conversation/profile storage backend",
    )
    parser.add_argument(
        "--strategy-routes",
        default="config/strategy_routes.json",
        help="json config for profile_id -> strategy routing",
    )
    parser.add_argument("--llm-enabled", action="store_true", help="enable llm generation")
    parser.add_argument("--llm-provider", default="openai_compatible", help="llm provider label")
    parser.add_argument("--llm-model", default=None, help="llm model id")
    parser.add_argument("--llm-base-url", default=None, help="llm api base url, e.g. https://api.openai.com/v1")
    parser.add_argument("--llm-api-key", default=None, help="llm api key")
    parser.add_argument("--llm-timeout", type=float, default=30.0, help="llm request timeout seconds")
    parser.add_argument("--profile-name", default=None, help="manual profile/contact name for this run")
    parser.add_argument("--feedback-label", default=None, help="manual feedback label, e.g. 有效/无效/推进成功")
    parser.add_argument("--feedback-only", action="store_true", help="record feedback only and exit")
    parser.add_argument("--approve-reply", default=None, help="human-approved final reply text")
    parser.add_argument("--ai-draft", default=None, help="ai draft paired with --approve-reply")
    parser.add_argument("--approve-only", action="store_true", help="record approved reply edit, apply learning, and exit")
    parser.add_argument("--approval-turn-id", type=int, default=None, help="approve a specific pending turn id")
    parser.add_argument("--approval-queue", action="store_true", help="list pending AI drafts for approval")
    parser.add_argument("--approval-limit", type=int, default=20, help="max pending items to list")
    parser.add_argument("--report", action="store_true", help="print report from sqlite and exit")
    parser.add_argument("--report-profile", default=None, help="profile id/name scope for report")
    parser.add_argument("--roi-config", default="config/roi_profiles.json", help="profile roi config json path")
    parser.add_argument("--adb-serial", default=None, help="adb device serial, optional")
    parser.add_argument("--image", default=None, help="PNG path when --source file")
    parser.add_argument("--ocr-lang", default="ch", help="PaddleOCR language code")
    parser.add_argument("--roi", default=None, help="crop rect: x,y,w,h")
    parser.add_argument("--dump-roi-image", default=None, help="save cropped image to this path")
    parser.add_argument("--show-ocr", action="store_true", help="print OCR extracted text")
    parser.add_argument("--enable-output", action="store_true", help="enable adb fill/send actions")
    parser.add_argument("--output-dry-run", action="store_true", help="print adb actions without executing")
    parser.add_argument("--input-box", default=None, help="tap point for input box: x,y")
    parser.add_argument("--send-button", default=None, help="tap point for send button: x,y")
    parser.add_argument("--approved", action="store_true", help="mark this run as approved")
    parser.add_argument("--auto-send", action="store_true", help="allow auto send if approved")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    db_path = Path(args.db_path) if args.db_path else None
    sessions = create_session_store(db_path=db_path, backend=args.storage_backend)
    guide_service = LearningGuideService(guide_dir=Path("config/learning_guides"))
    if args.report:
        report = sessions.report(contact_key=args.report_profile.strip() if args.report_profile else None)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    if args.approval_queue:
        queue_scope = args.profile_name.strip() if args.profile_name else None
        items = sessions.list_pending_approvals(contact_key=queue_scope, limit=max(1, args.approval_limit))
        print(json.dumps({"scope": queue_scope or "ALL", "pending_count": len(items), "items": items}, ensure_ascii=False, indent=2))
        return

    if not args.profile_name:
        raise SystemExit("--profile-name is required unless --report is used")
    profile_name = args.profile_name.strip()
    if not profile_name:
        raise SystemExit("--profile-name cannot be empty")

    sessions.upsert_contact(contact_key=profile_name, contact_name=profile_name)
    if args.feedback_label:
        sessions.mark_feedback(contact_key=profile_name, feedback=args.feedback_label.strip())
        print({"feedback_recorded": True, "profile_id": profile_name, "label": args.feedback_label.strip()})
    if args.approve_reply is not None:
        final_reply = args.approve_reply.strip()
        if not final_reply:
            raise SystemExit("--approve-reply cannot be empty")
        ai_draft_override = args.ai_draft.strip() if args.ai_draft else None
        try:
            if args.approval_turn_id is not None:
                approved_turn_id, ai_draft = sessions.approve_turn_by_id(
                    turn_id=args.approval_turn_id,
                    contact_key=profile_name,
                    final_reply=final_reply,
                    ai_draft_override=ai_draft_override,
                )
            else:
                approved_turn_id, ai_draft = sessions.approve_latest_pending_turn(
                    contact_key=profile_name,
                    final_reply=final_reply,
                    ai_draft_override=ai_draft_override,
                )
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        sessions.record_approved_edit(
            contact_key=profile_name,
            ai_draft=ai_draft,
            final_reply=final_reply,
        )
        samples = sessions.recent_approved_edits(profile_name, limit=20)
        guide_path = guide_service.apply_learning(profile_name, samples)
        print(
            {
                "approval_recorded": True,
                "profile_id": profile_name,
                "approved_turn_id": approved_turn_id,
                "guide_path": str(guide_path),
                "sample_count": len(samples),
            }
        )
    if args.feedback_only:
        return
    if args.approve_only:
        return

    manual_roi = parse_roi(args.roi)
    saved_roi = load_saved_roi(profile_name, Path(args.roi_config))
    roi = manual_roi or saved_roi
    input_box = parse_point(args.input_box, "--input-box")
    send_button = parse_point(args.send_button, "--send-button")
    if args.source == "adb":
        source = ADBScreenSource(device_serial=args.adb_serial)
    else:
        if not args.image:
            raise SystemExit("--image is required when --source file")
        source = FileScreenSource(image_path=Path(args.image))

    adapter = AndroidScreenAdapter(
        ocr=PaddleOCRService(lang=args.ocr_lang),
        screen_source=source,
        roi=roi,
        debug_roi_output_path=Path(args.dump_roi_image) if args.dump_roi_image else None,
        output_enabled=args.enable_output,
        output_dry_run=args.output_dry_run,
        input_box_tap=input_box,
        send_button_tap=send_button,
    )
    state = adapter.read_state()
    # For reliability, contact identity is manual-only in this phase.
    state = replace(state, contact_name=profile_name, contact_id=profile_name)
    if args.show_ocr:
        print("OCR_TEXT_BEGIN")
        print(state.raw_text)
        print("OCR_TEXT_END")

    contact_key = state.contact_id or "unknown_contact"
    sessions.upsert_contact(contact_key=contact_key, contact_name=state.contact_name)
    router = StrategyRouter.from_json_file(Path(args.strategy_routes))
    llm_config = LLMConfig(
        enabled=args.llm_enabled,
        provider=args.llm_provider,
        model=args.llm_model or os.getenv("LLM_MODEL"),
        base_url=args.llm_base_url or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
        api_key=args.llm_api_key or os.getenv("LLM_API_KEY"),
        timeout_seconds=args.llm_timeout,
    )
    llm_client = LLMClient(config=llm_config)

    orchestrator = ReplyOrchestrator(
        adapter=adapter,
        strategy=StrategyEngine(
            router=router,
            llm_client=llm_client,
            guide_lookup=guide_service.read_text,
        ),
        approvals=ApprovalGate(require_manual_approval=True),
        sessions=sessions,
    )

    result = orchestrator.run_once_from_state(state, approved=args.approved, auto_send=args.auto_send)
    print(result)


if __name__ == "__main__":
    main()
