from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
import sqlite3
from typing import Iterator
from contextlib import contextmanager
from typing import Any

from social_assistant.core.learning import ApprovedEditSample
from social_assistant.core.models import ConversationTurn


@dataclass(slots=True)
class SQLiteSessionStore:
    db_path: Path

    def __post_init__(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a sqlite connection and always close it on exit.

        sqlite3.Connection context manager commits/rolls back but does not close.
        This wrapper prevents connection leaks under high-frequency API polling/tests.
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS contacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contact_key TEXT UNIQUE NOT NULL,
                    contact_name TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS conversation_turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contact_key TEXT NOT NULL,
                    incoming_text TEXT NOT NULL,
                    suggested_reply TEXT NOT NULL,
                    suggestion_items_json TEXT,
                    strategy_tag TEXT NOT NULL DEFAULT '',
                    generation_source TEXT NOT NULL DEFAULT 'rule',
                    llm_fallback_used INTEGER NOT NULL DEFAULT 0,
                    llm_error TEXT,
                    rag_used INTEGER NOT NULL DEFAULT 0,
                    rag_hit_count INTEGER NOT NULL DEFAULT 0,
                    rag_top_score REAL NOT NULL DEFAULT 0,
                    rag_sources TEXT,
                    approval_status TEXT NOT NULL DEFAULT 'pending',
                    approved_reply TEXT,
                    approved_at TEXT,
                    approved INTEGER NOT NULL,
                    sent INTEGER NOT NULL,
                    timestamp TEXT NOT NULL,
                    FOREIGN KEY(contact_key) REFERENCES contacts(contact_key)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contact_key TEXT NOT NULL,
                    feedback TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    turn_id INTEGER,
                    rating INTEGER,
                    user_score INTEGER,
                    auto_score INTEGER,
                    effect_score REAL,
                    note TEXT,
                    FOREIGN KEY(contact_key) REFERENCES contacts(contact_key)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS approved_reply_edits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contact_key TEXT NOT NULL,
                    ai_draft TEXT NOT NULL,
                    final_reply TEXT NOT NULL,
                    approved_at TEXT NOT NULL,
                    FOREIGN KEY(contact_key) REFERENCES contacts(contact_key)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS profile_dossiers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contact_key TEXT UNIQUE NOT NULL,
                    display_name TEXT,
                    source_text TEXT,
                    analysis_text TEXT,
                    icebreaker_json TEXT,
                    opener_text TEXT,
                    opener_reason TEXT,
                    status TEXT NOT NULL DEFAULT 'building',
                    personality_tags TEXT,
                    interest_tags TEXT,
                    comm_style TEXT,
                    risk_notes TEXT,
                    suggested_strategy TEXT,
                    analysis_generation_source TEXT,
                    analysis_llm_used INTEGER,
                    analysis_thinking_used INTEGER,
                    analysis_rag_used INTEGER,
                    analysis_rag_hit_count INTEGER,
                    analysis_rag_top_score REAL,
                    analysis_rag_sources TEXT,
                    icebreaker_generation_source TEXT,
                    icebreaker_llm_used INTEGER,
                    icebreaker_thinking_used INTEGER,
                    icebreaker_rag_used INTEGER,
                    icebreaker_rag_hit_count INTEGER,
                    icebreaker_rag_top_score REAL,
                    icebreaker_rag_sources TEXT,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(contact_key) REFERENCES contacts(contact_key)
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_turns_contact_time
                ON conversation_turns(contact_key, timestamp)
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_approved_edits_contact_time
                ON approved_reply_edits(contact_key, approved_at)
                """
            )
            self._ensure_turn_columns(conn)
            self._ensure_profile_dossier_columns(conn)
            self._ensure_feedback_columns(conn)
            conn.commit()

    def _ensure_turn_columns(self, conn: sqlite3.Connection) -> None:
        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(conversation_turns)").fetchall()
        }
        migrations = [
            (
                "suggestion_items_json",
                "ALTER TABLE conversation_turns ADD COLUMN suggestion_items_json TEXT",
            ),
            (
                "strategy_tag",
                "ALTER TABLE conversation_turns ADD COLUMN strategy_tag TEXT NOT NULL DEFAULT ''",
            ),
            (
                "generation_source",
                "ALTER TABLE conversation_turns ADD COLUMN generation_source TEXT NOT NULL DEFAULT 'rule'",
            ),
            (
                "llm_fallback_used",
                "ALTER TABLE conversation_turns ADD COLUMN llm_fallback_used INTEGER NOT NULL DEFAULT 0",
            ),
            (
                "llm_error",
                "ALTER TABLE conversation_turns ADD COLUMN llm_error TEXT",
            ),
            (
                "rag_used",
                "ALTER TABLE conversation_turns ADD COLUMN rag_used INTEGER NOT NULL DEFAULT 0",
            ),
            (
                "rag_hit_count",
                "ALTER TABLE conversation_turns ADD COLUMN rag_hit_count INTEGER NOT NULL DEFAULT 0",
            ),
            (
                "rag_top_score",
                "ALTER TABLE conversation_turns ADD COLUMN rag_top_score REAL NOT NULL DEFAULT 0",
            ),
            (
                "rag_sources",
                "ALTER TABLE conversation_turns ADD COLUMN rag_sources TEXT",
            ),
            (
                "approval_status",
                "ALTER TABLE conversation_turns ADD COLUMN approval_status TEXT NOT NULL DEFAULT 'pending'",
            ),
            (
                "approved_reply",
                "ALTER TABLE conversation_turns ADD COLUMN approved_reply TEXT",
            ),
            (
                "approved_at",
                "ALTER TABLE conversation_turns ADD COLUMN approved_at TEXT",
            ),
        ]
        for col_name, sql in migrations:
            if col_name not in existing_cols:
                try:
                    conn.execute(sql)
                except sqlite3.OperationalError as exc:
                    if "duplicate column name" not in str(exc).lower():
                        raise

    def _ensure_profile_dossier_columns(self, conn: sqlite3.Connection) -> None:
        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(profile_dossiers)").fetchall()
        }
        if "status" not in existing_cols:
            try:
                conn.execute(
                    "ALTER TABLE profile_dossiers ADD COLUMN status TEXT NOT NULL DEFAULT 'building'"
                )
            except sqlite3.OperationalError as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
        if "icebreaker_json" not in existing_cols:
            try:
                conn.execute(
                    "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_json TEXT"
                )
            except sqlite3.OperationalError as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
        if "opener_text" not in existing_cols:
            try:
                conn.execute(
                    "ALTER TABLE profile_dossiers ADD COLUMN opener_text TEXT"
                )
            except sqlite3.OperationalError as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
        if "opener_reason" not in existing_cols:
            try:
                conn.execute(
                    "ALTER TABLE profile_dossiers ADD COLUMN opener_reason TEXT"
                )
            except sqlite3.OperationalError as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
        # 结构化画像字段（v2 新增）
        structured_cols = [
            ("personality_tags", "ALTER TABLE profile_dossiers ADD COLUMN personality_tags TEXT"),
            ("interest_tags",    "ALTER TABLE profile_dossiers ADD COLUMN interest_tags TEXT"),
            ("comm_style",       "ALTER TABLE profile_dossiers ADD COLUMN comm_style TEXT"),
            ("risk_notes",       "ALTER TABLE profile_dossiers ADD COLUMN risk_notes TEXT"),
            ("suggested_strategy", "ALTER TABLE profile_dossiers ADD COLUMN suggested_strategy TEXT"),
            ("analysis_generation_source", "ALTER TABLE profile_dossiers ADD COLUMN analysis_generation_source TEXT"),
            ("analysis_llm_used", "ALTER TABLE profile_dossiers ADD COLUMN analysis_llm_used INTEGER"),
            ("analysis_thinking_used", "ALTER TABLE profile_dossiers ADD COLUMN analysis_thinking_used INTEGER"),
            ("analysis_rag_used", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_used INTEGER"),
            ("analysis_rag_hit_count", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_hit_count INTEGER"),
            ("analysis_rag_top_score", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_top_score REAL"),
            ("analysis_rag_sources", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_sources TEXT"),
            ("icebreaker_generation_source", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_generation_source TEXT"),
            ("icebreaker_llm_used", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_llm_used INTEGER"),
            ("icebreaker_thinking_used", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_thinking_used INTEGER"),
            ("icebreaker_rag_used", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_used INTEGER"),
            ("icebreaker_rag_hit_count", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_hit_count INTEGER"),
            ("icebreaker_rag_top_score", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_top_score REAL"),
            ("icebreaker_rag_sources", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_sources TEXT"),
        ]
        for col_name, sql in structured_cols:
            if col_name not in existing_cols:
                try:
                    conn.execute(sql)
                except sqlite3.OperationalError as exc:
                    if "duplicate column name" not in str(exc).lower():
                        raise

    def _ensure_feedback_columns(self, conn: sqlite3.Connection) -> None:
        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(feedback_events)").fetchall()
        }
        migrations = [
            ("turn_id", "ALTER TABLE feedback_events ADD COLUMN turn_id INTEGER"),
            ("rating", "ALTER TABLE feedback_events ADD COLUMN rating INTEGER"),
            ("user_score", "ALTER TABLE feedback_events ADD COLUMN user_score INTEGER"),
            ("auto_score", "ALTER TABLE feedback_events ADD COLUMN auto_score INTEGER"),
            ("effect_score", "ALTER TABLE feedback_events ADD COLUMN effect_score REAL"),
            ("note", "ALTER TABLE feedback_events ADD COLUMN note TEXT"),
        ]
        for col_name, sql in migrations:
            if col_name not in existing_cols:
                try:
                    conn.execute(sql)
                except sqlite3.OperationalError as exc:
                    if "duplicate column name" not in str(exc).lower():
                        raise

    def upsert_contact(self, contact_key: str, contact_name: str | None) -> None:
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO contacts(contact_key, contact_name, created_at, updated_at)
                VALUES(?, ?, ?, ?)
                ON CONFLICT(contact_key) DO UPDATE SET
                    contact_name=COALESCE(excluded.contact_name, contacts.contact_name),
                    updated_at=excluded.updated_at
                """,
                (contact_key, contact_name, now, now),
            )
            conn.commit()

    @staticmethod
    def _parse_json_list(value: object) -> list[str]:
        if isinstance(value, list):
            return [str(x) for x in value if str(x).strip()]
        text = str(value or "").strip()
        if not text:
            return []
        try:
            payload = json.loads(text)
        except Exception:
            return [text]
        if not isinstance(payload, list):
            return []
        return [str(x) for x in payload if str(x).strip()]

    @staticmethod
    def _normalize_suggestion_items(value: object) -> list[dict[str, str]]:
        if isinstance(value, list):
            raw = value
        else:
            text = str(value or "").strip()
            if not text:
                return []
            try:
                payload = json.loads(text)
            except Exception:
                return []
            if isinstance(payload, dict):
                raw = payload.get("suggestion_items") or payload.get("suggestions") or []
            elif isinstance(payload, list):
                raw = payload
            else:
                raw = []
        out: list[dict[str, str]] = []
        for row in raw:
            if isinstance(row, str):
                reply = row.strip()
                reason = ""
            elif isinstance(row, dict):
                reply = str(row.get("reply") or row.get("text") or row.get("draft") or "").strip()
                reason = str(row.get("reason") or "").strip()
            else:
                continue
            if not reply or any(x.get("reply") == reply for x in out):
                continue
            out.append({"reply": reply, "reason": reason})
            if len(out) >= 12:
                break
        return out

    def append_turn(self, turn: ConversationTurn) -> None:
        self.upsert_contact(turn.contact_key, None)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO conversation_turns(
                    contact_key,
                    incoming_text,
                    suggested_reply,
                    suggestion_items_json,
                    strategy_tag,
                    generation_source,
                    llm_fallback_used,
                    llm_error,
                    rag_used,
                    rag_hit_count,
                    rag_top_score,
                    rag_sources,
                    approval_status,
                    approved,
                    sent,
                    timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    turn.contact_key,
                    turn.incoming_text,
                    turn.suggested_reply,
                    json.dumps(turn.suggestion_items or [], ensure_ascii=False),
                    turn.strategy_tag,
                    turn.generation_source,
                    int(turn.llm_fallback_used),
                    turn.llm_error,
                    int(turn.rag_used),
                    int(turn.rag_hit_count),
                    float(turn.rag_top_score),
                    json.dumps(turn.rag_sources or [], ensure_ascii=False),
                    "pending",
                    int(turn.approved),
                    int(turn.sent),
                    turn.timestamp.isoformat(),
                ),
            )
            conn.commit()

    def recent_history(self, contact_key: str, limit: int = 20) -> list[ConversationTurn]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    contact_key,
                    incoming_text,
                    suggested_reply,
                    suggestion_items_json,
                    strategy_tag,
                    generation_source,
                    llm_fallback_used,
                    llm_error,
                    rag_used,
                    rag_hit_count,
                    rag_top_score,
                    rag_sources,
                    approved,
                    sent,
                    timestamp
                FROM conversation_turns
                WHERE contact_key = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (contact_key, limit),
            ).fetchall()
        items = [self._row_to_turn(row) for row in rows]
        items.reverse()
        return items

    def mark_feedback(
        self,
        *,
        turn_id: int | None = None,
        contact_key: str,
        rating: int | None = None,
        user_score: int | None = None,
        auto_score: int | None = None,
        effect_score: float | None = None,
        note: str | None = None,
        feedback: str | None = None,
        timestamp: datetime | None = None,
    ) -> None:
        ts = (timestamp or datetime.now(UTC)).isoformat()
        # 兼容旧接口（feedback 字符串）和新接口（rating + note）
        feedback_text = feedback or f"rating:{rating}" + (f" note:{note}" if note else "")
        self.upsert_contact(contact_key, None)
        # 确保 feedback 扩展列存在（懒迁移）
        with self._connect() as conn:
            self._ensure_feedback_columns(conn)
            conn.execute(
                """
                INSERT INTO feedback_events(
                    contact_key, feedback, timestamp, turn_id, rating,
                    user_score, auto_score, effect_score, note
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    contact_key,
                    feedback_text,
                    ts,
                    turn_id,
                    rating,
                    user_score,
                    auto_score,
                    effect_score,
                    note,
                ),
            )
            conn.commit()

    def record_approved_edit(
        self,
        *,
        contact_key: str,
        ai_draft: str,
        final_reply: str,
        approved_at: datetime | None = None,
    ) -> None:
        ts = (approved_at or datetime.now(UTC)).isoformat()
        self.upsert_contact(contact_key, None)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO approved_reply_edits(contact_key, ai_draft, final_reply, approved_at)
                VALUES (?, ?, ?, ?)
                """,
                (contact_key, ai_draft, final_reply, ts),
            )
            conn.commit()

    def recent_approved_edits(self, contact_key: str, limit: int = 20) -> list[ApprovedEditSample]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT ai_draft, final_reply
                FROM approved_reply_edits
                WHERE contact_key = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (contact_key, limit),
            ).fetchall()
        return [
            ApprovedEditSample(ai_draft=row["ai_draft"], final_reply=row["final_reply"])
            for row in rows
        ]

    def latest_suggested_reply(self, contact_key: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT suggested_reply
                FROM conversation_turns
                WHERE contact_key = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (contact_key,),
            ).fetchone()
        if row is None:
            return None
        return str(row["suggested_reply"])

    def latest_incoming_text(self, contact_key: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT incoming_text
                FROM conversation_turns
                WHERE contact_key = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (contact_key,),
            ).fetchone()
        if row is None:
            return None
        return str(row["incoming_text"] or "")

    def list_pending_approvals(
        self,
        *,
        contact_key: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        where = "WHERE approval_status='pending'"
        params: tuple[Any, ...] = ()
        if contact_key:
            where += " AND contact_key = ?"
            params = (contact_key,)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT id, contact_key, incoming_text, suggested_reply, timestamp, strategy_tag, generation_source
                     , suggestion_items_json, rag_used, rag_hit_count, rag_top_score, rag_sources
                FROM conversation_turns
                {where}
                ORDER BY id DESC
                LIMIT ?
                """,
                (*params, limit),
            ).fetchall()
        return [
            {
                "turn_id": row["id"],
                "profile_id": row["contact_key"],
                "incoming_text": row["incoming_text"],
                "suggested_reply": row["suggested_reply"],
                "suggestion_items": self._normalize_suggestion_items(row["suggestion_items_json"]),
                "drafts": [
                    str(x.get("reply") or "").strip()
                    for x in self._normalize_suggestion_items(row["suggestion_items_json"])
                    if str(x.get("reply") or "").strip()
                ],
                "strategy_tag": row["strategy_tag"],
                "generation_source": row["generation_source"],
                "rag_used": bool(row["rag_used"]),
                "rag_hit_count": int(row["rag_hit_count"] or 0),
                "rag_top_score": float(row["rag_top_score"] or 0.0),
                "rag_sources": self._parse_json_list(row["rag_sources"]),
                "created_at": row["timestamp"],
            }
            for row in rows
        ]

    def approve_latest_pending_turn(
        self,
        *,
        contact_key: str,
        final_reply: str,
        ai_draft_override: str | None = None,
        approved_at: datetime | None = None,
    ) -> tuple[int | None, str]:
        ts = (approved_at or datetime.now(UTC)).isoformat()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, suggested_reply
                FROM conversation_turns
                WHERE contact_key = ? AND approval_status='pending'
                ORDER BY id DESC
                LIMIT 1
                """,
                (contact_key,),
            ).fetchone()
            if row is not None:
                ai_draft = ai_draft_override or str(row["suggested_reply"])
                conn.execute(
                    """
                    UPDATE conversation_turns
                    SET approval_status='approved',
                        approved_reply=?,
                        approved_at=?
                    WHERE id=?
                    """,
                    (final_reply, ts, row["id"]),
                )
                conn.commit()
                return int(row["id"]), ai_draft
        if ai_draft_override:
            return None, ai_draft_override
        raise ValueError("no pending draft found for this profile; provide --ai-draft to approve manually")

    def approve_turn_by_id(
        self,
        *,
        turn_id: int,
        contact_key: str,
        final_reply: str,
        ai_draft_override: str | None = None,
        approved_at: datetime | None = None,
    ) -> tuple[int, str]:
        ts = (approved_at or datetime.now(UTC)).isoformat()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, contact_key, suggested_reply, approval_status
                FROM conversation_turns
                WHERE id = ?
                LIMIT 1
                """,
                (turn_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"turn_id not found: {turn_id}")
            row_contact = str(row["contact_key"])
            if row_contact != contact_key:
                raise ValueError("turn_id does not belong to this profile")
            status = str(row["approval_status"] or "pending")
            if status != "pending":
                raise ValueError(f"turn_id is not pending (status={status})")
            ai_draft = ai_draft_override or str(row["suggested_reply"])
            conn.execute(
                """
                UPDATE conversation_turns
                SET approval_status='approved',
                    approved_reply=?,
                    approved_at=?
                WHERE id=?
                """,
                (final_reply, ts, turn_id),
            )
            conn.commit()
            return turn_id, ai_draft

    def reject_turn_by_id(
        self,
        *,
        turn_id: int,
        contact_key: str,
    ) -> int:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, contact_key, approval_status
                FROM conversation_turns
                WHERE id = ?
                LIMIT 1
                """,
                (turn_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"turn_id not found: {turn_id}")
            row_contact = str(row["contact_key"])
            if row_contact != contact_key:
                raise ValueError("turn_id does not belong to this profile")
            status = str(row["approval_status"] or "pending")
            if status != "pending":
                raise ValueError(f"turn_id is not pending (status={status})")
            conn.execute(
                """
                UPDATE conversation_turns
                SET approval_status='rejected'
                WHERE id=?
                """,
                (turn_id,),
            )
            conn.commit()
            return turn_id

    def cleanup_stale_pending_turns(
        self,
        *,
        contact_key: str | None = None,
    ) -> int:
        """
        保留每个 profile 最新 1 条 pending，其他 pending 标记为 rejected。
        返回被清理（改为 rejected）的条数。
        """
        where = "approval_status='pending'"
        params: tuple[Any, ...] = ()
        if contact_key:
            where += " AND contact_key = ?"
            params = (contact_key,)
        with self._connect() as conn:
            before = int(
                conn.execute(
                    f"SELECT COUNT(*) AS c FROM conversation_turns WHERE {where}",
                    params,
                ).fetchone()["c"]
            )
            conn.execute(
                f"""
                UPDATE conversation_turns
                SET approval_status='rejected'
                WHERE id IN (
                    SELECT id
                    FROM (
                        SELECT id,
                               ROW_NUMBER() OVER (
                                   PARTITION BY contact_key
                                   ORDER BY id DESC
                               ) AS rn
                        FROM conversation_turns
                        WHERE {where}
                    ) x
                    WHERE x.rn > 1
                )
                """,
                params,
            )
            after = int(
                conn.execute(
                    f"SELECT COUNT(*) AS c FROM conversation_turns WHERE {where}",
                    params,
                ).fetchone()["c"]
            )
            conn.commit()
        return max(0, before - after)

    def report(self, *, contact_key: str | None = None) -> dict[str, Any]:
        where = ""
        params: tuple[Any, ...] = ()
        if contact_key:
            where = "WHERE contact_key = ?"
            params = (contact_key,)

        with self._connect() as conn:
            turn_total = conn.execute(
                f"SELECT COUNT(*) AS c FROM conversation_turns {where}",
                params,
            ).fetchone()["c"]
            llm_total = conn.execute(
                f"SELECT COUNT(*) AS c FROM conversation_turns {where} AND generation_source='llm'"
                if where
                else "SELECT COUNT(*) AS c FROM conversation_turns WHERE generation_source='llm'",
                params,
            ).fetchone()["c"]
            rag_total = conn.execute(
                f"SELECT COUNT(*) AS c FROM conversation_turns {where} AND rag_used=1"
                if where
                else "SELECT COUNT(*) AS c FROM conversation_turns WHERE rag_used=1",
                params,
            ).fetchone()["c"]
            fallback_total = conn.execute(
                f"SELECT COUNT(*) AS c FROM conversation_turns {where} AND llm_fallback_used=1"
                if where
                else "SELECT COUNT(*) AS c FROM conversation_turns WHERE llm_fallback_used=1",
                params,
            ).fetchone()["c"]

            strategy_rows = conn.execute(
                f"""
                SELECT strategy_tag, COUNT(*) AS c
                FROM conversation_turns
                {where}
                GROUP BY strategy_tag
                ORDER BY c DESC, strategy_tag ASC
                """,
                params,
            ).fetchall()

            feedback_rows = conn.execute(
                f"""
                SELECT feedback, COUNT(*) AS c
                FROM feedback_events
                {where}
                GROUP BY feedback
                ORDER BY c DESC, feedback ASC
                """,
                params,
            ).fetchall()

        strategy_counts = {row["strategy_tag"] or "(empty)": row["c"] for row in strategy_rows}
        feedback_counts = {row["feedback"]: row["c"] for row in feedback_rows}
        llm_ratio = (float(llm_total) / float(turn_total)) if turn_total else 0.0
        rag_ratio = (float(rag_total) / float(turn_total)) if turn_total else 0.0
        return {
            "scope": contact_key or "ALL",
            "turn_total": int(turn_total),
            "llm_total": int(llm_total),
            "llm_ratio": round(llm_ratio, 4),
            "rag_used_total": int(rag_total),
            "rag_used_ratio": round(rag_ratio, 4),
            "llm_fallback_total": int(fallback_total),
            "strategy_counts": strategy_counts,
            "feedback_counts": feedback_counts,
        }

    def approval_status_counts(self, *, contact_key: str | None = None) -> dict[str, int]:
        where = ""
        params: tuple[Any, ...] = ()
        if contact_key:
            where = "WHERE contact_key = ?"
            params = (contact_key,)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT approval_status, COUNT(*) AS c
                FROM conversation_turns
                {where}
                GROUP BY approval_status
                """,
                params,
            ).fetchall()
        result = {"pending": 0, "approved": 0, "rejected": 0}
        for row in rows:
            key = str(row["approval_status"] or "pending")
            result[key] = int(row["c"])
        return result

    def list_contacts(self, *, limit: int = 100, ready_only: bool = False) -> list[dict[str, str]]:
        with self._connect() as conn:
            if ready_only:
                rows = conn.execute(
                    """
                    SELECT c.contact_key, c.contact_name
                    FROM contacts c
                    JOIN profile_dossiers d ON d.contact_key = c.contact_key
                    WHERE LOWER(COALESCE(d.status, ''))='ready'
                       OR LENGTH(TRIM(COALESCE(d.opener_text, ''))) > 0
                    ORDER BY d.updated_at DESC, c.id DESC
                    LIMIT ?
                    """,
                    (max(1, int(limit)),),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT contact_key, contact_name
                    FROM contacts
                    ORDER BY updated_at DESC, id DESC
                    LIMIT ?
                    """,
                    (max(1, int(limit)),),
                ).fetchall()
        return [
            {
                "profile_id": str(row["contact_key"]),
                "display_name": str(row["contact_name"] or row["contact_key"]),
            }
            for row in rows
        ]

    @staticmethod
    def _effective_dossier_status(
        *,
        status: str | None,
        opener_text: str | None,
        analysis_text: str | None = None,
        icebreaker_json: str | None = None,
    ) -> str:
        raw = str(status or "").strip().lower()
        if raw == "ready":
            return "ready"
        # Backward-compat: historical rows may have complete analysis/icebreakers but stale status='building'.
        if str(opener_text or "").strip():
            return "ready"
        if str(analysis_text or "").strip():
            return "ready"
        if str(icebreaker_json or "").strip():
            # Backward-compat: historical rows may have opener_text but stale status='building'.
            return "ready"
        return "building"

    def get_turn_by_id(self, turn_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, contact_key, incoming_text, suggested_reply, strategy_tag, generation_source,
                       suggestion_items_json, rag_used, rag_hit_count, rag_top_score, rag_sources,
                       approval_status, timestamp
                FROM conversation_turns
                WHERE id=?
                LIMIT 1
                """,
                (turn_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "turn_id": int(row["id"]),
            "profile_id": str(row["contact_key"]),
            "incoming_text": str(row["incoming_text"] or ""),
            "suggested_reply": str(row["suggested_reply"] or ""),
            "suggestion_items": self._normalize_suggestion_items(row["suggestion_items_json"]),
            "drafts": [
                str(x.get("reply") or "").strip()
                for x in self._normalize_suggestion_items(row["suggestion_items_json"])
                if str(x.get("reply") or "").strip()
            ],
            "strategy_tag": str(row["strategy_tag"] or ""),
            "generation_source": str(row["generation_source"] or "rule"),
            "rag_used": bool(row["rag_used"]),
            "rag_hit_count": int(row["rag_hit_count"] or 0),
            "rag_top_score": float(row["rag_top_score"] or 0.0),
            "rag_sources": self._parse_json_list(row["rag_sources"]),
            "approval_status": str(row["approval_status"] or "pending"),
            "timestamp": str(row["timestamp"] or ""),
        }

    def list_recent_turn_dicts(self, *, contact_key: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, contact_key, incoming_text, suggested_reply, strategy_tag, generation_source,
                       suggestion_items_json, rag_used, rag_hit_count, rag_top_score, rag_sources,
                       approval_status, approved_reply, timestamp
                FROM conversation_turns
                WHERE contact_key=?
                ORDER BY id DESC
                LIMIT ?
                """,
                (contact_key, max(1, int(limit))),
            ).fetchall()
        return [
            {
                "turn_id": int(row["id"]),
                "profile_id": str(row["contact_key"]),
                "incoming_text": str(row["incoming_text"] or ""),
                "suggested_reply": str(row["suggested_reply"] or ""),
                "suggestion_items": self._normalize_suggestion_items(row["suggestion_items_json"]),
                "drafts": [
                    str(x.get("reply") or "").strip()
                    for x in self._normalize_suggestion_items(row["suggestion_items_json"])
                    if str(x.get("reply") or "").strip()
                ],
                "strategy_tag": str(row["strategy_tag"] or ""),
                "generation_source": str(row["generation_source"] or "rule"),
                "rag_used": bool(row["rag_used"]),
                "rag_hit_count": int(row["rag_hit_count"] or 0),
                "rag_top_score": float(row["rag_top_score"] or 0.0),
                "rag_sources": self._parse_json_list(row["rag_sources"]),
                "approval_status": str(row["approval_status"] or "pending"),
                "approved_reply": str(row["approved_reply"] or ""),
                "timestamp": str(row["timestamp"] or ""),
            }
            for row in rows
        ]

    def upsert_profile_dossier(
        self,
        *,
        contact_key: str,
        display_name: str | None,
        source_text: str | None,
        analysis_text: str | None,
        icebreaker_items: list[dict[str, str]] | None = None,
        opener_text: str | None = None,
        opener_reason: str | None = None,
        status: str | None = None,
        # 结构化画像字段（v2 新增）
        personality_tags: list[str] | None = None,
        interest_tags: list[str] | None = None,
        comm_style: str | None = None,
        risk_notes: str | None = None,
        suggested_strategy: str | None = None,
        analysis_meta: dict[str, Any] | None = None,
        icebreaker_meta: dict[str, Any] | None = None,
    ) -> None:
        def _meta_values(meta: dict[str, Any] | None) -> tuple[str | None, int | None, int | None, int | None, int | None, float | None, str | None]:
            if meta is None:
                return (None, None, None, None, None, None, None)
            raw_sources = meta.get("rag_sources") if isinstance(meta, dict) else None
            sources = raw_sources if isinstance(raw_sources, list) else []
            return (
                str(meta.get("generation_source") or "").strip() or None,
                1 if bool(meta.get("llm_used")) else 0,
                1 if bool(meta.get("thinking_used")) else 0,
                1 if bool(meta.get("rag_used")) else 0,
                int(meta.get("rag_hit_count") or 0),
                float(meta.get("rag_top_score") or 0.0),
                json.dumps([str(x) for x in sources if str(x).strip()], ensure_ascii=False),
            )

        now = datetime.now(UTC).isoformat()
        status_value = (status or "").strip() or None
        icebreaker_json = json.dumps(icebreaker_items, ensure_ascii=False) if icebreaker_items is not None else None
        personality_json = json.dumps(personality_tags, ensure_ascii=False) if personality_tags is not None else None
        interest_json = json.dumps(interest_tags, ensure_ascii=False) if interest_tags is not None else None
        (
            analysis_generation_source,
            analysis_llm_used,
            analysis_thinking_used,
            analysis_rag_used,
            analysis_rag_hit_count,
            analysis_rag_top_score,
            analysis_rag_sources,
        ) = _meta_values(analysis_meta)
        (
            icebreaker_generation_source,
            icebreaker_llm_used,
            icebreaker_thinking_used,
            icebreaker_rag_used,
            icebreaker_rag_hit_count,
            icebreaker_rag_top_score,
            icebreaker_rag_sources,
        ) = _meta_values(icebreaker_meta)
        self.upsert_contact(contact_key=contact_key, contact_name=display_name or contact_key)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO profile_dossiers(
                    contact_key, display_name, source_text, analysis_text,
                    icebreaker_json, opener_text, opener_reason, status,
                    personality_tags, interest_tags, comm_style, risk_notes, suggested_strategy,
                    analysis_generation_source, analysis_llm_used, analysis_thinking_used,
                    analysis_rag_used, analysis_rag_hit_count, analysis_rag_top_score, analysis_rag_sources,
                    icebreaker_generation_source, icebreaker_llm_used, icebreaker_thinking_used,
                    icebreaker_rag_used, icebreaker_rag_hit_count, icebreaker_rag_top_score, icebreaker_rag_sources,
                    updated_at
                )
                VALUES(
                    ?, ?, ?, ?, ?, ?, ?, COALESCE(?, 'building'),
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?,
                    ?
                )
                ON CONFLICT(contact_key) DO UPDATE SET
                    display_name=COALESCE(excluded.display_name, profile_dossiers.display_name),
                    source_text=COALESCE(excluded.source_text, profile_dossiers.source_text),
                    analysis_text=COALESCE(excluded.analysis_text, profile_dossiers.analysis_text),
                    icebreaker_json=COALESCE(excluded.icebreaker_json, profile_dossiers.icebreaker_json),
                    opener_text=COALESCE(excluded.opener_text, profile_dossiers.opener_text),
                    opener_reason=COALESCE(excluded.opener_reason, profile_dossiers.opener_reason),
                    status=COALESCE(excluded.status, profile_dossiers.status),
                    personality_tags=COALESCE(excluded.personality_tags, profile_dossiers.personality_tags),
                    interest_tags=COALESCE(excluded.interest_tags, profile_dossiers.interest_tags),
                    comm_style=COALESCE(excluded.comm_style, profile_dossiers.comm_style),
                    risk_notes=COALESCE(excluded.risk_notes, profile_dossiers.risk_notes),
                    suggested_strategy=COALESCE(excluded.suggested_strategy, profile_dossiers.suggested_strategy),
                    analysis_generation_source=COALESCE(excluded.analysis_generation_source, profile_dossiers.analysis_generation_source),
                    analysis_llm_used=COALESCE(excluded.analysis_llm_used, profile_dossiers.analysis_llm_used),
                    analysis_thinking_used=COALESCE(excluded.analysis_thinking_used, profile_dossiers.analysis_thinking_used),
                    analysis_rag_used=COALESCE(excluded.analysis_rag_used, profile_dossiers.analysis_rag_used),
                    analysis_rag_hit_count=COALESCE(excluded.analysis_rag_hit_count, profile_dossiers.analysis_rag_hit_count),
                    analysis_rag_top_score=COALESCE(excluded.analysis_rag_top_score, profile_dossiers.analysis_rag_top_score),
                    analysis_rag_sources=COALESCE(excluded.analysis_rag_sources, profile_dossiers.analysis_rag_sources),
                    icebreaker_generation_source=COALESCE(excluded.icebreaker_generation_source, profile_dossiers.icebreaker_generation_source),
                    icebreaker_llm_used=COALESCE(excluded.icebreaker_llm_used, profile_dossiers.icebreaker_llm_used),
                    icebreaker_thinking_used=COALESCE(excluded.icebreaker_thinking_used, profile_dossiers.icebreaker_thinking_used),
                    icebreaker_rag_used=COALESCE(excluded.icebreaker_rag_used, profile_dossiers.icebreaker_rag_used),
                    icebreaker_rag_hit_count=COALESCE(excluded.icebreaker_rag_hit_count, profile_dossiers.icebreaker_rag_hit_count),
                    icebreaker_rag_top_score=COALESCE(excluded.icebreaker_rag_top_score, profile_dossiers.icebreaker_rag_top_score),
                    icebreaker_rag_sources=COALESCE(excluded.icebreaker_rag_sources, profile_dossiers.icebreaker_rag_sources),
                    updated_at=excluded.updated_at
                """,
                (
                    contact_key,
                    display_name,
                    source_text,
                    analysis_text,
                    icebreaker_json,
                    opener_text,
                    opener_reason,
                    status_value,
                    personality_json,
                    interest_json,
                    comm_style,
                    risk_notes,
                    suggested_strategy,
                    analysis_generation_source,
                    analysis_llm_used,
                    analysis_thinking_used,
                    analysis_rag_used,
                    analysis_rag_hit_count,
                    analysis_rag_top_score,
                    analysis_rag_sources,
                    icebreaker_generation_source,
                    icebreaker_llm_used,
                    icebreaker_thinking_used,
                    icebreaker_rag_used,
                    icebreaker_rag_hit_count,
                    icebreaker_rag_top_score,
                    icebreaker_rag_sources,
                    now,
                ),
            )
            conn.commit()

    def get_profile_dossier(self, *, contact_key: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT contact_key, display_name, source_text, analysis_text,
                       icebreaker_json, opener_text, opener_reason, status, updated_at,
                       personality_tags, interest_tags, comm_style, risk_notes, suggested_strategy,
                       analysis_generation_source, analysis_llm_used, analysis_thinking_used,
                       analysis_rag_used, analysis_rag_hit_count, analysis_rag_top_score, analysis_rag_sources,
                       icebreaker_generation_source, icebreaker_llm_used, icebreaker_thinking_used,
                       icebreaker_rag_used, icebreaker_rag_hit_count, icebreaker_rag_top_score, icebreaker_rag_sources
                FROM profile_dossiers
                WHERE contact_key=?
                LIMIT 1
                """,
                (contact_key,),
            ).fetchone()
        if row is None:
            return None
        raw_icebreakers = str(row["icebreaker_json"] or "").strip()
        icebreakers: list[dict[str, str]] = []
        if raw_icebreakers:
            try:
                loaded = json.loads(raw_icebreakers)
                if isinstance(loaded, list):
                    for item in loaded:
                        if not isinstance(item, dict):
                            continue
                        draft = str(item.get("draft") or "").strip()
                        reason = str(item.get("reason") or "").strip()
                        if draft:
                            icebreakers.append({"draft": draft, "reason": reason})
            except Exception:
                icebreakers = []

        def _load_json_list(raw: str) -> list[str]:
            try:
                v = json.loads(raw)
                return v if isinstance(v, list) else []
            except Exception:
                return []

        return {
            "profile_id": str(row["contact_key"]),
            "display_name": str(row["display_name"] or row["contact_key"]),
            "source_text": str(row["source_text"] or ""),
            "analysis_text": str(row["analysis_text"] or ""),
            "icebreakers": icebreakers,
            "opener_text": str(row["opener_text"] or ""),
            "opener_reason": str(row["opener_reason"] or ""),
            "status": self._effective_dossier_status(
                status=str(row["status"] or ""),
                opener_text=str(row["opener_text"] or ""),
                analysis_text=str(row["analysis_text"] or ""),
                icebreaker_json=str(row["icebreaker_json"] or ""),
            ),
            "updated_at": str(row["updated_at"] or ""),
            # 结构化画像字段
            "personality_tags": _load_json_list(str(row["personality_tags"] or "")),
            "interest_tags": _load_json_list(str(row["interest_tags"] or "")),
            "comm_style": str(row["comm_style"] or ""),
            "risk_notes": str(row["risk_notes"] or ""),
            "suggested_strategy": str(row["suggested_strategy"] or ""),
            "analysis_audit": {
                "generation_source": str(row["analysis_generation_source"] or ""),
                "llm_used": bool(row["analysis_llm_used"]),
                "thinking_used": bool(row["analysis_thinking_used"]),
                "rag_used": bool(row["analysis_rag_used"]),
                "rag_hit_count": int(row["analysis_rag_hit_count"] or 0),
                "rag_top_score": float(row["analysis_rag_top_score"] or 0.0),
                "rag_sources": self._parse_json_list(row["analysis_rag_sources"]),
            },
            "icebreaker_audit": {
                "generation_source": str(row["icebreaker_generation_source"] or ""),
                "llm_used": bool(row["icebreaker_llm_used"]),
                "thinking_used": bool(row["icebreaker_thinking_used"]),
                "rag_used": bool(row["icebreaker_rag_used"]),
                "rag_hit_count": int(row["icebreaker_rag_hit_count"] or 0),
                "rag_top_score": float(row["icebreaker_rag_top_score"] or 0.0),
                "rag_sources": self._parse_json_list(row["icebreaker_rag_sources"]),
            },
        }

    def list_profile_dossiers(self, *, limit: int = 200) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT contact_key, display_name, analysis_text, status, opener_text, updated_at
                FROM profile_dossiers
                ORDER BY updated_at DESC, id DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            ).fetchall()
        return [
            {
                "profile_id": str(row["contact_key"]),
                "display_name": str(row["display_name"] or row["contact_key"]),
                "analysis_preview": str(row["analysis_text"] or "")[:180],
                "status": self._effective_dossier_status(
                    status=str(row["status"] or ""),
                    opener_text=str(row["opener_text"] or ""),
                    analysis_text=str(row["analysis_text"] or ""),
                ),
                "updated_at": str(row["updated_at"] or ""),
            }
            for row in rows
        ]

    def is_profile_ready(self, *, contact_key: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT status, opener_text, analysis_text, icebreaker_json FROM profile_dossiers WHERE contact_key=? LIMIT 1",
                (contact_key,),
            ).fetchone()
        if row is None:
            return False
        status = self._effective_dossier_status(
            status=str(row["status"] or ""),
            opener_text=str(row["opener_text"] or ""),
            analysis_text=str(row["analysis_text"] or ""),
            icebreaker_json=str(row["icebreaker_json"] or ""),
        )
        return status == "ready"

    def rename_contact_key(self, *, old_key: str, new_key: str) -> None:
        old_key = old_key.strip()
        new_key = new_key.strip()
        if not old_key or not new_key:
            raise ValueError("old_key/new_key cannot be empty")
        if old_key == new_key:
            return
        with self._connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM contacts WHERE contact_key=? LIMIT 1",
                (old_key,),
            ).fetchone()
            if exists is None:
                raise ValueError("old profile not found")
            conflict = conn.execute(
                "SELECT 1 FROM contacts WHERE contact_key=? LIMIT 1",
                (new_key,),
            ).fetchone()
            if conflict is not None:
                raise ValueError("new profile id already exists")
            now = datetime.now(UTC).isoformat()
            conn.execute("UPDATE contacts SET contact_key=?, updated_at=? WHERE contact_key=?", (new_key, now, old_key))
            conn.execute("UPDATE conversation_turns SET contact_key=? WHERE contact_key=?", (new_key, old_key))
            conn.execute("UPDATE feedback_events SET contact_key=? WHERE contact_key=?", (new_key, old_key))
            conn.execute("UPDATE approved_reply_edits SET contact_key=? WHERE contact_key=?", (new_key, old_key))
            conn.execute("UPDATE profile_dossiers SET contact_key=? WHERE contact_key=?", (new_key, old_key))
            conn.commit()

    def delete_contact_key(self, *, contact_key: str) -> bool:
        key = contact_key.strip()
        if not key:
            raise ValueError("contact_key cannot be empty")
        with self._connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM contacts WHERE contact_key=? LIMIT 1",
                (key,),
            ).fetchone()
            if exists is None:
                return False
            conn.execute("DELETE FROM conversation_turns WHERE contact_key=?", (key,))
            conn.execute("DELETE FROM feedback_events WHERE contact_key=?", (key,))
            conn.execute("DELETE FROM approved_reply_edits WHERE contact_key=?", (key,))
            conn.execute("DELETE FROM profile_dossiers WHERE contact_key=?", (key,))
            conn.execute("DELETE FROM contacts WHERE contact_key=?", (key,))
            conn.commit()
            return True

    def _row_to_turn(self, row: sqlite3.Row) -> ConversationTurn:
        return ConversationTurn(
            contact_key=row["contact_key"],
            incoming_text=row["incoming_text"],
            suggested_reply=row["suggested_reply"],
            suggestion_items=self._normalize_suggestion_items(row["suggestion_items_json"]),
            strategy_tag=row["strategy_tag"],
            generation_source=row["generation_source"],
            llm_fallback_used=bool(row["llm_fallback_used"]),
            llm_error=row["llm_error"],
            approved=bool(row["approved"]),
            sent=bool(row["sent"]),
            timestamp=datetime.fromisoformat(row["timestamp"]),
            rag_used=bool(row["rag_used"]),
            rag_hit_count=int(row["rag_hit_count"] or 0),
            rag_top_score=float(row["rag_top_score"] or 0.0),
            rag_sources=self._parse_json_list(row["rag_sources"]),
        )
