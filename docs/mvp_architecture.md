# MVP Architecture (Screen-First)

## Scope
- Main flow: screen reading + OCR + suggested replies + manual approval.
- Optional: auto-send for controlled experiments only.
- Screenshot upload is restricted to profile analysis and post-mortem review.

## Modules
1. Input
- Android mirror/window capture.
- OCR text extraction.
- Contact and message block parsing.

2. Processing
- Conversation state machine (`open`, `small_talk`, `advance`, `stall`).
- Strategy selection (prompt templates + historical outcomes).
- LLM candidate generation and ranking.

3. Output
- Default mode: fill draft only, human sends.
- Experiment mode: auto-send after policy checks.

4. Memory
- Contact-level timeline: profile hints, chat summaries, outcomes.
- Review artifacts: failed segments and rewritten alternatives.

5. Evaluation
- KPI: response rate, latency, session depth, progression success.
- Experiment design: per-strategy A/B and bandit updates.

## Platform Adapters
- `screen_adapter`: shared adapter for Tinder/Soul/Bumble via OCR and UI anchors.
- `web_session_adapter`: optional for web-capable platforms; avoid relying on cookie-json as core login path.

## Safety Defaults
- Manual approval enabled.
- Sensitive-topic content checks before send.
- Full audit logs and emergency stop for auto-send mode.
