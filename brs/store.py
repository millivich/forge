"""CRUD operations for all database tables."""
from __future__ import annotations

import json
import uuid
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import sqlite3

from .models import BRSDocument

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


# ── Documents ────────────────────────────────────────────────────────────────

def create_document(conn: sqlite3.Connection, title: str, owner: str = "") -> str:
    doc = BRSDocument.empty(title=title, owner=owner)
    doc_id = _new_id()
    now = _now()
    conn.execute(
        "INSERT INTO brs_documents (id, title, owner, status, brs_json, created_at, updated_at) "
        "VALUES (?, ?, ?, 'draft', ?, ?, ?)",
        (doc_id, title, owner, doc.to_json(), now, now),
    )
    conn.commit()
    return doc_id


def get_document(conn: sqlite3.Connection, doc_id: str) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM brs_documents WHERE id = ?", (doc_id,)
    ).fetchone()
    return dict(row) if row else None


def list_documents(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, title, owner, status, updated_at FROM brs_documents ORDER BY updated_at DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def update_brs_json(conn: sqlite3.Connection, doc_id: str, brs: BRSDocument) -> None:
    conn.execute(
        "UPDATE brs_documents SET brs_json = ?, updated_at = ? WHERE id = ?",
        (brs.to_json(), _now(), doc_id),
    )
    conn.commit()


def update_document_status(conn: sqlite3.Connection, doc_id: str, status: str) -> None:
    conn.execute(
        "UPDATE brs_documents SET status = ?, updated_at = ? WHERE id = ?",
        (status, _now(), doc_id),
    )
    conn.commit()


def delete_document(conn: sqlite3.Connection, doc_id: str) -> None:
    conn.execute("DELETE FROM brs_documents WHERE id = ?", (doc_id,))
    conn.commit()


def load_brs(conn: sqlite3.Connection, doc_id: str) -> Optional[BRSDocument]:
    row = get_document(conn, doc_id)
    if not row:
        return None
    return BRSDocument.from_json(row["brs_json"])


# ── Messages ─────────────────────────────────────────────────────────────────

def append_message(
    conn: sqlite3.Connection,
    doc_id: str,
    role: str,
    content: str,
    section_key: str = "",
) -> str:
    msg_id = _new_id()
    conn.execute(
        "INSERT INTO messages (id, document_id, role, section_key, content, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (msg_id, doc_id, role, section_key, content, _now()),
    )
    conn.commit()
    return msg_id


def list_messages(conn: sqlite3.Connection, doc_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM messages WHERE document_id = ? ORDER BY created_at",
        (doc_id,),
    ).fetchall()
    return [dict(r) for r in rows]


# ── Review Runs ───────────────────────────────────────────────────────────────

def create_review_run(conn: sqlite3.Connection, doc_id: str, iteration: int = 1) -> str:
    run_id = _new_id()
    conn.execute(
        "INSERT INTO review_runs (id, document_id, started_at, status, iteration) "
        "VALUES (?, ?, ?, 'running', ?)",
        (run_id, doc_id, _now(), iteration),
    )
    conn.commit()
    return run_id


def complete_review_run(conn: sqlite3.Connection, run_id: str, status: str = "completed") -> None:
    conn.execute(
        "UPDATE review_runs SET completed_at = ?, status = ? WHERE id = ?",
        (_now(), status, run_id),
    )
    conn.commit()


def get_latest_review_run(conn: sqlite3.Connection, doc_id: str) -> Optional[Dict[str, Any]]:
    row = conn.execute(
        "SELECT * FROM review_runs WHERE document_id = ? ORDER BY started_at DESC LIMIT 1",
        (doc_id,),
    ).fetchone()
    return dict(row) if row else None


def count_review_iterations(conn: sqlite3.Connection, doc_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) as cnt FROM review_runs WHERE document_id = ?",
        (doc_id,),
    ).fetchone()
    return row["cnt"] if row else 0


# ── Agent Results ─────────────────────────────────────────────────────────────

def save_agent_result(
    conn: sqlite3.Connection,
    run_id: str,
    agent_key: str,
    passed: bool,
    score: float,
    output: dict,
) -> str:
    result_id = _new_id()
    conn.execute(
        "INSERT INTO agent_results (id, review_run_id, agent_key, passed, score, output_json, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (result_id, run_id, agent_key, int(passed), score, json.dumps(output), _now()),
    )
    conn.commit()
    return result_id


def list_agent_results(conn: sqlite3.Connection, run_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM agent_results WHERE review_run_id = ? ORDER BY created_at",
        (run_id,),
    ).fetchall()
    return [dict(r) for r in rows]


# ── Issues ────────────────────────────────────────────────────────────────────

def save_issues(
    conn: sqlite3.Connection,
    run_id: str,
    doc_id: str,
    issues: List[Dict[str, Any]],
) -> None:
    for issue in issues:
        conn.execute(
            "INSERT INTO issues (id, review_run_id, document_id, severity, section_key, message, suggested_fix) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                _new_id(), run_id, doc_id,
                issue.get("severity", "major"),
                issue.get("section_key", ""),
                issue.get("message", ""),
                issue.get("suggested_fix", ""),
            ),
        )
    conn.commit()


def list_open_issues(conn: sqlite3.Connection, doc_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM issues WHERE document_id = ? AND status = 'open' ORDER BY severity",
        (doc_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def list_issues_for_run(conn: sqlite3.Connection, run_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM issues WHERE review_run_id = ? ORDER BY severity",
        (run_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def resolve_issue(conn: sqlite3.Connection, issue_id: str) -> None:
    conn.execute("UPDATE issues SET status = 'resolved' WHERE id = ?", (issue_id,))
    conn.commit()


def dismiss_issue(conn: sqlite3.Connection, issue_id: str) -> None:
    conn.execute("UPDATE issues SET status = 'dismissed' WHERE id = ?", (issue_id,))
    conn.commit()


# ── Questions ─────────────────────────────────────────────────────────────────

def save_questions(
    conn: sqlite3.Connection,
    doc_id: str,
    run_id: str,
    questions: List[Dict[str, Any]],
) -> None:
    for q in questions:
        conn.execute(
            "INSERT INTO questions (id, document_id, review_run_id, section_key, question, severity, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                _new_id(), doc_id, run_id,
                q.get("section_key", ""),
                q.get("question", ""),
                q.get("severity", "major"),
                _now(),
            ),
        )
    conn.commit()


def list_open_questions(conn: sqlite3.Connection, doc_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM questions WHERE document_id = ? AND status = 'open' ORDER BY severity, created_at",
        (doc_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def answer_question(conn: sqlite3.Connection, question_id: str, answer: str) -> None:
    conn.execute(
        "UPDATE questions SET status = 'answered', answer = ? WHERE id = ?",
        (answer, question_id),
    )
    conn.commit()


def dismiss_question(conn: sqlite3.Connection, question_id: str) -> None:
    conn.execute("UPDATE questions SET status = 'dismissed' WHERE id = ?", (question_id,))
    conn.commit()


# ── Patches ───────────────────────────────────────────────────────────────────

def save_patches(
    conn: sqlite3.Connection,
    run_id: str,
    doc_id: str,
    patches: List[Dict[str, Any]],
) -> None:
    for patch in patches:
        conn.execute(
            "INSERT INTO patches (id, review_run_id, document_id, patch_json, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (_new_id(), run_id, doc_id, json.dumps(patch), _now()),
        )
    conn.commit()


def list_pending_patches(conn: sqlite3.Connection, doc_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM patches WHERE document_id = ? AND applied = 0 ORDER BY created_at",
        (doc_id,),
    ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["patch"] = json.loads(d["patch_json"])
        result.append(d)
    return result


def mark_patch_applied(conn: sqlite3.Connection, patch_id: str) -> None:
    conn.execute(
        "UPDATE patches SET applied = 1, applied_at = ? WHERE id = ?",
        (_now(), patch_id),
    )
    conn.commit()


def mark_patch_rejected(conn: sqlite3.Connection, patch_id: str) -> None:
    # Mark as applied=2 to distinguish from unapplied (0) and applied (1)
    conn.execute(
        "UPDATE patches SET applied = 2, applied_at = ? WHERE id = ?",
        (_now(), patch_id),
    )
    conn.commit()


# ── Exports ───────────────────────────────────────────────────────────────────

def record_export(
    conn: sqlite3.Connection,
    doc_id: str,
    export_type: str,
    filepath: str,
) -> str:
    export_id = _new_id()
    conn.execute(
        "INSERT INTO exports (id, document_id, export_type, filepath, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (export_id, doc_id, export_type, filepath, _now()),
    )
    conn.commit()
    return export_id


def list_exports(conn: sqlite3.Connection, doc_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM exports WHERE document_id = ? ORDER BY created_at DESC",
        (doc_id,),
    ).fetchall()
    return [dict(r) for r in rows]
