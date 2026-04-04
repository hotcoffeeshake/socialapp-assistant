from __future__ import annotations

import os
from pathlib import Path
import sqlite3
from typing import Any

from social_assistant.storage.sqlite_store import SQLiteSessionStore


def _sqlite_has_table(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (table,),
    ).fetchone()
    return row is not None


def _sqlite_table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {
        str(row[1])
        for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    }


def _duckdb_table_count(db_path: Path, table: str) -> int:
    import duckdb

    con = duckdb.connect(str(db_path))
    try:
        row = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        return int(row[0]) if row else 0
    except Exception:
        return 0
    finally:
        con.close()


def _repair_stale_ready_status_sqlite(*, sqlite_path: Path) -> None:
    if not sqlite_path.exists():
        return
    conn = sqlite3.connect(str(sqlite_path))
    try:
        if not _sqlite_has_table(conn, "profile_dossiers"):
            return
        cols = _sqlite_table_columns(conn, "profile_dossiers")
        if "status" not in cols or "opener_text" not in cols:
            return
        conn.execute(
            """
            UPDATE profile_dossiers
            SET status='ready'
            WHERE LOWER(COALESCE(status, '')) <> 'ready'
              AND LENGTH(TRIM(COALESCE(opener_text, ''))) > 0
            """
        )
        conn.commit()
    finally:
        conn.close()


def _repair_stale_ready_status_duckdb(*, duckdb_path: Path) -> None:
    if not duckdb_path.exists():
        return
    import duckdb

    con = duckdb.connect(str(duckdb_path))
    try:
        con.execute(
            """
            UPDATE profile_dossiers
            SET status='ready'
            WHERE LOWER(COALESCE(status, '')) <> 'ready'
              AND LENGTH(TRIM(COALESCE(opener_text, ''))) > 0
            """
        )
    except Exception:
        # Ignore if table/column not present yet.
        pass
    finally:
        con.close()


def _maybe_migrate_sqlite_to_duckdb(*, duckdb_path: Path, sqlite_path: Path) -> bool:
    if not sqlite_path.exists() or not duckdb_path.exists():
        return False

    # only migrate into a fresh duckdb store
    if (
        _duckdb_table_count(duckdb_path, "contacts") > 0
        or _duckdb_table_count(duckdb_path, "profile_dossiers") > 0
        or _duckdb_table_count(duckdb_path, "conversation_turns") > 0
    ):
        return False

    src = sqlite3.connect(str(sqlite_path))
    src.row_factory = sqlite3.Row
    try:
        if not _sqlite_has_table(src, "contacts"):
            return False
        contact_count = int(src.execute("SELECT COUNT(*) FROM contacts").fetchone()[0])
        if contact_count == 0:
            return False

        import duckdb

        dst = duckdb.connect(str(duckdb_path))
        try:
            # contacts
            for row in src.execute(
                "SELECT contact_key, contact_name, created_at, updated_at FROM contacts ORDER BY id ASC"
            ).fetchall():
                dst.execute(
                    """
                    INSERT INTO contacts(contact_key, contact_name, created_at, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    [
                        str(row["contact_key"] or ""),
                        str(row["contact_name"] or row["contact_key"] or ""),
                        str(row["created_at"] or ""),
                        str(row["updated_at"] or ""),
                    ],
                )

            # profile_dossiers (column-safe)
            if _sqlite_has_table(src, "profile_dossiers"):
                cols = _sqlite_table_columns(src, "profile_dossiers")
                select_cols = ["contact_key", "display_name", "source_text", "analysis_text"]
                select_cols.append("icebreaker_json" if "icebreaker_json" in cols else "NULL AS icebreaker_json")
                select_cols.append("opener_text" if "opener_text" in cols else "NULL AS opener_text")
                select_cols.append("opener_reason" if "opener_reason" in cols else "NULL AS opener_reason")
                select_cols.append("status" if "status" in cols else "'building' AS status")
                select_cols.append("updated_at")
                query = f"SELECT {', '.join(select_cols)} FROM profile_dossiers ORDER BY id ASC"
                for row in src.execute(query).fetchall():
                    dst.execute(
                        """
                        INSERT INTO profile_dossiers(
                            contact_key, display_name, source_text, analysis_text,
                            icebreaker_json, opener_text, opener_reason, status, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            str(row["contact_key"] or ""),
                            str(row["display_name"] or row["contact_key"] or ""),
                            str(row["source_text"] or ""),
                            str(row["analysis_text"] or ""),
                            str(row["icebreaker_json"] or ""),
                            str(row["opener_text"] or ""),
                            str(row["opener_reason"] or ""),
                            str(row["status"] or "building"),
                            str(row["updated_at"] or ""),
                        ],
                    )

            # conversation_turns (column-safe)
            if _sqlite_has_table(src, "conversation_turns"):
                cols = _sqlite_table_columns(src, "conversation_turns")
                select_cols = [
                    "contact_key",
                    "incoming_text",
                    "suggested_reply",
                    "suggestion_items_json" if "suggestion_items_json" in cols else "NULL AS suggestion_items_json",
                    "strategy_tag" if "strategy_tag" in cols else "'' AS strategy_tag",
                    "generation_source" if "generation_source" in cols else "'rule' AS generation_source",
                    "llm_fallback_used" if "llm_fallback_used" in cols else "0 AS llm_fallback_used",
                    "llm_error" if "llm_error" in cols else "NULL AS llm_error",
                    "approval_status" if "approval_status" in cols else "'pending' AS approval_status",
                    "approved_reply" if "approved_reply" in cols else "NULL AS approved_reply",
                    "approved_at" if "approved_at" in cols else "NULL AS approved_at",
                    "approved",
                    "sent",
                    "timestamp",
                ]
                query = f"SELECT {', '.join(select_cols)} FROM conversation_turns ORDER BY id ASC"
                for row in src.execute(query).fetchall():
                    dst.execute(
                        """
                        INSERT INTO conversation_turns(
                            contact_key, incoming_text, suggested_reply, suggestion_items_json, strategy_tag, generation_source,
                            llm_fallback_used, llm_error, approval_status, approved_reply, approved_at,
                            approved, sent, timestamp
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            str(row["contact_key"] or ""),
                            str(row["incoming_text"] or ""),
                            str(row["suggested_reply"] or ""),
                            str(row["suggestion_items_json"] or ""),
                            str(row["strategy_tag"] or ""),
                            str(row["generation_source"] or "rule"),
                            int(row["llm_fallback_used"] or 0),
                            str(row["llm_error"] or ""),
                            str(row["approval_status"] or "pending"),
                            str(row["approved_reply"] or ""),
                            str(row["approved_at"] or ""),
                            int(row["approved"] or 0),
                            int(row["sent"] or 0),
                            str(row["timestamp"] or ""),
                        ],
                    )

            # approved edits
            if _sqlite_has_table(src, "approved_reply_edits"):
                for row in src.execute(
                    "SELECT contact_key, ai_draft, final_reply, approved_at FROM approved_reply_edits ORDER BY id ASC"
                ).fetchall():
                    dst.execute(
                        """
                        INSERT INTO approved_reply_edits(contact_key, ai_draft, final_reply, approved_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        [
                            str(row["contact_key"] or ""),
                            str(row["ai_draft"] or ""),
                            str(row["final_reply"] or ""),
                            str(row["approved_at"] or ""),
                        ],
                    )

            # feedback
            if _sqlite_has_table(src, "feedback_events"):
                for row in src.execute(
                    "SELECT contact_key, feedback, timestamp FROM feedback_events ORDER BY id ASC"
                ).fetchall():
                    dst.execute(
                        """
                        INSERT INTO feedback_events(contact_key, feedback, timestamp)
                        VALUES (?, ?, ?)
                        """,
                        [
                            str(row["contact_key"] or ""),
                            str(row["feedback"] or ""),
                            str(row["timestamp"] or ""),
                        ],
                    )
            return True
        finally:
            dst.close()
    finally:
        src.close()


def create_session_store(
    *,
    db_path: Path | None = None,
    backend: str | None = None,
):
    selected = str(backend or os.getenv("SOCIAL_STORAGE_BACKEND") or "auto").strip().lower()

    if selected in {"duckdb", "auto"}:
        try:
            from social_assistant.storage.duckdb_store import DuckDBSessionStore
        except Exception as exc:
            if selected == "duckdb":
                raise RuntimeError(
                    "duckdb backend requested but package is unavailable. "
                    "Install with: python3 -m pip install duckdb"
                ) from exc
        else:
            path = db_path or Path(os.getenv("SOCIAL_DB_PATH", "data/social_assistant.duckdb"))
            store = DuckDBSessionStore(db_path=path)
            legacy_sqlite = Path(
                os.getenv("SOCIAL_LEGACY_SQLITE_PATH", str(path.parent / "social_assistant.db"))
            )
            _maybe_migrate_sqlite_to_duckdb(duckdb_path=path, sqlite_path=legacy_sqlite)
            _repair_stale_ready_status_duckdb(duckdb_path=path)
            return store

    path = db_path or Path(os.getenv("SOCIAL_DB_PATH", "data/social_assistant.db"))
    _repair_stale_ready_status_sqlite(sqlite_path=path)
    return SQLiteSessionStore(db_path=path)
