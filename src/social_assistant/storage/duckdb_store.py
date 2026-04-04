from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from social_assistant.storage.sqlite_store import SQLiteSessionStore


class _DuckCursorAdapter:
    def __init__(self, cursor: Any) -> None:
        self._cursor = cursor
        desc = getattr(cursor, "description", None) or []
        self._columns = [str(col[0]) for col in desc]

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        if isinstance(row, dict):
            return row
        if hasattr(row, "keys"):
            return {str(k): row[k] for k in row.keys()}
        if self._columns:
            return {self._columns[i]: row[i] for i in range(min(len(self._columns), len(row)))}
        return {}

    def fetchone(self) -> dict[str, Any] | None:
        row = self._cursor.fetchone()
        if row is None:
            return None
        return self._row_to_dict(row)

    def fetchall(self) -> list[dict[str, Any]]:
        rows = self._cursor.fetchall()
        return [self._row_to_dict(row) for row in rows]


class _DuckConnAdapter:
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def __enter__(self) -> _DuckConnAdapter:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        try:
            if exc_type is None:
                self._conn.commit()
        except Exception:
            pass
        self._conn.close()

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] | None = None) -> _DuckCursorAdapter:
        cur = self._conn.execute(sql, params or [])
        return _DuckCursorAdapter(cur)

    def commit(self) -> None:
        self._conn.commit()


@dataclass(slots=True)
class DuckDBSessionStore(SQLiteSessionStore):
    db_path: Path

    def _connect(self) -> _DuckConnAdapter:  # type: ignore[override]
        import duckdb

        conn = duckdb.connect(str(self.db_path))
        return _DuckConnAdapter(conn)

    def _init_schema(self) -> None:  # type: ignore[override]
        with self._connect() as conn:
            conn.execute("CREATE SEQUENCE IF NOT EXISTS contacts_id_seq START 1")
            conn.execute("CREATE SEQUENCE IF NOT EXISTS conversation_turns_id_seq START 1")
            conn.execute("CREATE SEQUENCE IF NOT EXISTS feedback_events_id_seq START 1")
            conn.execute("CREATE SEQUENCE IF NOT EXISTS approved_reply_edits_id_seq START 1")
            conn.execute("CREATE SEQUENCE IF NOT EXISTS profile_dossiers_id_seq START 1")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS contacts (
                    id BIGINT PRIMARY KEY DEFAULT nextval('contacts_id_seq'),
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
                    id BIGINT PRIMARY KEY DEFAULT nextval('conversation_turns_id_seq'),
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
                    rag_top_score DOUBLE NOT NULL DEFAULT 0,
                    rag_sources TEXT,
                    approval_status TEXT NOT NULL DEFAULT 'pending',
                    approved_reply TEXT,
                    approved_at TEXT,
                    approved INTEGER NOT NULL,
                    sent INTEGER NOT NULL,
                    timestamp TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback_events (
                    id BIGINT PRIMARY KEY DEFAULT nextval('feedback_events_id_seq'),
                    contact_key TEXT NOT NULL,
                    feedback TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    turn_id BIGINT,
                    rating INTEGER,
                    user_score INTEGER,
                    auto_score INTEGER,
                    effect_score DOUBLE,
                    note TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS approved_reply_edits (
                    id BIGINT PRIMARY KEY DEFAULT nextval('approved_reply_edits_id_seq'),
                    contact_key TEXT NOT NULL,
                    ai_draft TEXT NOT NULL,
                    final_reply TEXT NOT NULL,
                    approved_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS profile_dossiers (
                    id BIGINT PRIMARY KEY DEFAULT nextval('profile_dossiers_id_seq'),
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
                    analysis_llm_used INTEGER NOT NULL DEFAULT 0,
                    analysis_thinking_used INTEGER NOT NULL DEFAULT 0,
                    analysis_rag_used INTEGER NOT NULL DEFAULT 0,
                    analysis_rag_hit_count INTEGER NOT NULL DEFAULT 0,
                    analysis_rag_top_score DOUBLE NOT NULL DEFAULT 0,
                    analysis_rag_sources TEXT,
                    icebreaker_generation_source TEXT,
                    icebreaker_llm_used INTEGER NOT NULL DEFAULT 0,
                    icebreaker_thinking_used INTEGER NOT NULL DEFAULT 0,
                    icebreaker_rag_used INTEGER NOT NULL DEFAULT 0,
                    icebreaker_rag_hit_count INTEGER NOT NULL DEFAULT 0,
                    icebreaker_rag_top_score DOUBLE NOT NULL DEFAULT 0,
                    icebreaker_rag_sources TEXT,
                    updated_at TEXT NOT NULL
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

    def _ensure_turn_columns(self, conn: _DuckConnAdapter) -> None:  # type: ignore[override]
        existing_cols = {
            str(row["name"])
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
                "ALTER TABLE conversation_turns ADD COLUMN rag_used INTEGER",
            ),
            (
                "rag_hit_count",
                "ALTER TABLE conversation_turns ADD COLUMN rag_hit_count INTEGER",
            ),
            (
                "rag_top_score",
                "ALTER TABLE conversation_turns ADD COLUMN rag_top_score DOUBLE",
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
            if col_name in existing_cols:
                continue
            try:
                conn.execute(sql)
            except Exception as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise

    def _ensure_profile_dossier_columns(self, conn: _DuckConnAdapter) -> None:  # type: ignore[override]
        existing_cols = {
            str(row["name"])
            for row in conn.execute("PRAGMA table_info(profile_dossiers)").fetchall()
        }
        migrations = [
            ("status", "ALTER TABLE profile_dossiers ADD COLUMN status TEXT NOT NULL DEFAULT 'building'"),
            ("icebreaker_json", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_json TEXT"),
            ("opener_text", "ALTER TABLE profile_dossiers ADD COLUMN opener_text TEXT"),
            ("opener_reason", "ALTER TABLE profile_dossiers ADD COLUMN opener_reason TEXT"),
            # 结构化画像字段（v2 新增）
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
            ("analysis_rag_top_score", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_top_score DOUBLE"),
            ("analysis_rag_sources", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_sources TEXT"),
            ("icebreaker_generation_source", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_generation_source TEXT"),
            ("icebreaker_llm_used", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_llm_used INTEGER"),
            ("icebreaker_thinking_used", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_thinking_used INTEGER"),
            ("icebreaker_rag_used", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_used INTEGER"),
            ("icebreaker_rag_hit_count", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_hit_count INTEGER"),
            ("icebreaker_rag_top_score", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_top_score DOUBLE"),
            ("icebreaker_rag_sources", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_sources TEXT"),
        ]
        for col_name, sql in migrations:
            if col_name in existing_cols:
                continue
            try:
                conn.execute(sql)
            except Exception as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise

    def _ensure_feedback_columns(self, conn: _DuckConnAdapter) -> None:
        existing_cols = {
            str(row["name"])
            for row in conn.execute("PRAGMA table_info(feedback_events)").fetchall()
        }
        migrations = [
            ("turn_id", "ALTER TABLE feedback_events ADD COLUMN turn_id BIGINT"),
            ("rating", "ALTER TABLE feedback_events ADD COLUMN rating INTEGER"),
            ("user_score", "ALTER TABLE feedback_events ADD COLUMN user_score INTEGER"),
            ("auto_score", "ALTER TABLE feedback_events ADD COLUMN auto_score INTEGER"),
            ("effect_score", "ALTER TABLE feedback_events ADD COLUMN effect_score DOUBLE"),
            ("note", "ALTER TABLE feedback_events ADD COLUMN note TEXT"),
        ]
        for col_name, sql in migrations:
            if col_name in existing_cols:
                continue
            try:
                conn.execute(sql)
            except Exception as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise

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
        timestamp: Any = None,
    ) -> None:
        """记录用户对某条回复的主观评分，写入 feedback_events 表。"""
        from datetime import UTC, datetime as _dt
        ts = (timestamp or _dt.now(UTC)).isoformat()
        feedback_text = feedback or (f"rating:{rating}" + (f" note:{note}" if note else ""))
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

    # ── Profile Dossier 方法（DuckDB 覆盖，使用 DuckDB 连接适配器）──────────────────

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
        if str(opener_text or "").strip():
            return "ready"
        if str(analysis_text or "").strip():
            return "ready"
        if str(icebreaker_json or "").strip():
            return "ready"
        return "building"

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
        personality_tags: list[str] | None = None,
        interest_tags: list[str] | None = None,
        comm_style: str | None = None,
        risk_notes: str | None = None,
        suggested_strategy: str | None = None,
        analysis_meta: dict[str, Any] | None = None,
        icebreaker_meta: dict[str, Any] | None = None,
    ) -> None:
        import json as _json
        from datetime import UTC, datetime as _dt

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
                _json.dumps([str(x) for x in sources if str(x).strip()], ensure_ascii=False),
            )

        now = _dt.now(UTC).isoformat()
        status_value = (status or "").strip() or None
        icebreaker_json = _json.dumps(icebreaker_items, ensure_ascii=False) if icebreaker_items is not None else None
        personality_json = _json.dumps(personality_tags, ensure_ascii=False) if personality_tags is not None else None
        interest_json = _json.dumps(interest_tags, ensure_ascii=False) if interest_tags is not None else None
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
            # 确保结构化字段列存在
            existing = {str(r["name"]) for r in conn.execute("PRAGMA table_info(profile_dossiers)").fetchall()}
            for col, ddl in [
                ("personality_tags", "ALTER TABLE profile_dossiers ADD COLUMN personality_tags TEXT"),
                ("interest_tags",    "ALTER TABLE profile_dossiers ADD COLUMN interest_tags TEXT"),
                ("comm_style",       "ALTER TABLE profile_dossiers ADD COLUMN comm_style TEXT"),
                ("risk_notes",       "ALTER TABLE profile_dossiers ADD COLUMN risk_notes TEXT"),
                ("suggested_strategy","ALTER TABLE profile_dossiers ADD COLUMN suggested_strategy TEXT"),
                ("analysis_generation_source", "ALTER TABLE profile_dossiers ADD COLUMN analysis_generation_source TEXT"),
                ("analysis_llm_used", "ALTER TABLE profile_dossiers ADD COLUMN analysis_llm_used INTEGER"),
                ("analysis_thinking_used", "ALTER TABLE profile_dossiers ADD COLUMN analysis_thinking_used INTEGER"),
                ("analysis_rag_used", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_used INTEGER"),
                ("analysis_rag_hit_count", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_hit_count INTEGER"),
                ("analysis_rag_top_score", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_top_score DOUBLE"),
                ("analysis_rag_sources", "ALTER TABLE profile_dossiers ADD COLUMN analysis_rag_sources TEXT"),
                ("icebreaker_generation_source", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_generation_source TEXT"),
                ("icebreaker_llm_used", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_llm_used INTEGER"),
                ("icebreaker_thinking_used", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_thinking_used INTEGER"),
                ("icebreaker_rag_used", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_used INTEGER"),
                ("icebreaker_rag_hit_count", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_hit_count INTEGER"),
                ("icebreaker_rag_top_score", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_top_score DOUBLE"),
                ("icebreaker_rag_sources", "ALTER TABLE profile_dossiers ADD COLUMN icebreaker_rag_sources TEXT"),
            ]:
                if col not in existing:
                    try:
                        conn.execute(ddl)
                    except Exception as exc:
                        if "duplicate column name" not in str(exc).lower():
                            raise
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
                    contact_key, display_name, source_text, analysis_text,
                    icebreaker_json, opener_text, opener_reason, status_value,
                    personality_json, interest_json, comm_style, risk_notes,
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

    def get_profile_dossier(self, *, contact_key: str) -> "dict[str, Any] | None":
        import json as _json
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
                loaded = _json.loads(raw_icebreakers)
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
                v = _json.loads(raw)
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
                "rag_sources": _load_json_list(str(row["analysis_rag_sources"] or "")),
            },
            "icebreaker_audit": {
                "generation_source": str(row["icebreaker_generation_source"] or ""),
                "llm_used": bool(row["icebreaker_llm_used"]),
                "thinking_used": bool(row["icebreaker_thinking_used"]),
                "rag_used": bool(row["icebreaker_rag_used"]),
                "rag_hit_count": int(row["icebreaker_rag_hit_count"] or 0),
                "rag_top_score": float(row["icebreaker_rag_top_score"] or 0.0),
                "rag_sources": _load_json_list(str(row["icebreaker_rag_sources"] or "")),
            },
        }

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
