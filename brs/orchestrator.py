"""Deterministic pipeline orchestrator: runs fixed agent sequence, enforces limits."""
from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .agent_runner import AgentRunner, AgentFailedError
from .config import Config
from .models import BRSDocument
from . import store

logger = logging.getLogger(__name__)

# Fixed pipeline order
AGENT_PIPELINE = [
    "requirements_structurer",
    "ambiguity_hunter",
    "edge_case_engineer",
    "acceptance_criteria_engineer",
    "devops_ticket_decomposer",
]

# Only these agents may produce clarifying_questions surfaced to the user
QUESTION_AGENTS = {"ambiguity_hunter", "acceptance_criteria_engineer"}


@dataclass
class ReviewResult:
    run_id: str
    status: str  # completed, failed
    agent_summaries: Dict[str, str] = field(default_factory=dict)
    total_issues: int = 0
    total_questions: int = 0
    total_patches: int = 0
    failed_agents: List[str] = field(default_factory=list)
    error_message: str = ""


class Orchestrator:
    def __init__(
        self,
        conn: sqlite3.Connection,
        runner: AgentRunner,
        config: Config,
    ):
        self.conn = conn
        self.runner = runner
        self.config = config

    def run_review(
        self,
        doc_id: str,
        narrative: str = "",
        user_answers: Optional[Dict[str, str]] = None,
    ) -> ReviewResult:
        """
        Execute the full fixed agent pipeline for a document.
        Returns a ReviewResult summarising what was produced.
        """
        if user_answers is None:
            user_answers = {}

        # Determine iteration number
        iteration = store.count_review_iterations(self.conn, doc_id) + 1
        run_id = store.create_review_run(self.conn, doc_id, iteration)

        brs = store.load_brs(self.conn, doc_id)
        if brs is None:
            store.complete_review_run(self.conn, run_id, "failed")
            return ReviewResult(run_id=run_id, status="failed", error_message="Document not found")

        prior_summaries: List[str] = []
        failed_agents: List[str] = []
        agent_summaries: Dict[str, str] = {}
        total_issues = 0
        total_questions = 0
        total_patches = 0

        # Build answered-questions context string
        answered_context = ""
        if user_answers:
            lines = ["## Previously Answered Questions"]
            for q, a in user_answers.items():
                lines.append(f"- Q: {q}\n  A: {a}")
            answered_context = "\n".join(lines)

        for agent_key in AGENT_PIPELINE:
            context: Dict[str, Any] = {
                "brs_json": brs.to_json(),
                "narrative": narrative,
                "prior_summaries": "\n\n".join(prior_summaries),
            }
            if answered_context:
                context["prior_summaries"] += f"\n\n{answered_context}"

            try:
                output = self.runner.run_agent(agent_key, context)
            except AgentFailedError as exc:
                logger.error("Agent '%s' failed: %s", agent_key, exc)
                failed_agents.append(agent_key)
                # Save a minimal failure result
                store.save_agent_result(
                    self.conn, run_id, agent_key,
                    passed=False, score=0.0,
                    output={"error": str(exc), "passed": False, "score": 0.0,
                            "issues": [], "clarifying_questions": [], "patches": [], "summary": "Agent failed"},
                )
                # Continue pipeline; readiness will be blocked by failed required agent
                prior_summaries.append(f"[{agent_key}] FAILED: {str(exc)[:200]}")
                continue

            # Persist agent result
            store.save_agent_result(
                self.conn, run_id, agent_key,
                passed=output.get("passed", False),
                score=output.get("score", 0.0),
                output=output,
            )

            # Collect issues
            issues = output.get("issues", [])
            issues = issues[: self.config.review.max_issues_per_agent]
            if issues:
                store.save_issues(self.conn, run_id, doc_id, issues)
                total_issues += len(issues)

            # Collect questions (only from allowed agents)
            questions = output.get("clarifying_questions", [])
            if agent_key in QUESTION_AGENTS and questions:
                questions = questions[: self.config.review.max_questions_per_batch]
                store.save_questions(self.conn, doc_id, run_id, questions)
                total_questions += len(questions)

            # Collect patches (store for user review; do NOT auto-apply)
            patches = output.get("patches", [])
            patches = patches[: self.config.review.max_patches_per_agent]
            if patches:
                store.save_patches(self.conn, run_id, doc_id, patches)
                total_patches += len(patches)

            summary = output.get("summary", "")
            agent_summaries[agent_key] = summary
            if summary:
                prior_summaries.append(f"[{agent_key}] {summary}")

        # If iteration limit exceeded, convert remaining blocker issues to open questions
        if iteration >= self.config.review.max_review_iterations:
            self._escalate_blockers_to_questions(doc_id, run_id)

        store.complete_review_run(self.conn, run_id, "completed" if not failed_agents else "partial")

        return ReviewResult(
            run_id=run_id,
            status="completed" if not failed_agents else "partial",
            agent_summaries=agent_summaries,
            total_issues=total_issues,
            total_questions=total_questions,
            total_patches=total_patches,
            failed_agents=failed_agents,
        )

    def _escalate_blockers_to_questions(self, doc_id: str, run_id: str) -> None:
        """Convert remaining open blocker issues into open questions when iteration limit is reached."""
        open_issues = store.list_open_issues(self.conn, doc_id)
        blockers = [i for i in open_issues if i.get("severity") == "blocker"]
        for issue in blockers:
            store.save_questions(
                self.conn, doc_id, run_id,
                [{
                    "question": f"[Escalated blocker] {issue['message']}. {issue.get('suggested_fix', '')}",
                    "severity": "blocker",
                    "section_key": issue.get("section_key", ""),
                }],
            )
