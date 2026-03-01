"""Shared test fixtures."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from brs.database import create_tables
from brs.models import (
    BRSDocument, BRSMeta, ProblemStatement, Scope,
    Stakeholder, FunctionalRequirement, AcceptanceCriterion,
    EdgeCase, BusinessRule, NonFunctional, OpenQuestion,
)
from brs.config import Config, ReviewConfig, GatesConfig, AmbiguityConfig, ExportConfig


@pytest.fixture
def db_conn():
    """In-memory SQLite connection with schema initialised."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    create_tables(conn)
    yield conn
    conn.close()


@pytest.fixture
def app_config(tmp_path):
    """Minimal AppConfig for tests (no real API key needed)."""
    return Config(
        anthropic_api_key="test-key",
        llm_model="claude-sonnet-4-6",
        database_path=str(tmp_path / "test.db"),
        exports_path=str(tmp_path / "exports"),
        skills_path="./skills",
        log_level="ERROR",
        review=ReviewConfig(max_questions_per_batch=3, max_issues_per_agent=12, max_patches_per_agent=10, max_review_iterations=2),
        gates=GatesConfig(min_functional_requirements=3, min_success_metrics=1, min_ac_per_fr=1),
        ambiguity=AmbiguityConfig(),
        export=ExportConfig(),
    )


@pytest.fixture
def minimal_brs():
    """Minimal valid BRS document for testing."""
    now = datetime.now(timezone.utc).isoformat()
    return BRSDocument(
        meta=BRSMeta(title="Test BRS", owner="Tester", status="draft", created_at=now, updated_at=now),
        problem=ProblemStatement(
            statement="Users cannot reset their passwords without admin help.",
            impact="Support burden and user friction.",
            success_metrics=["Password reset completed in under 2 minutes", "Zero admin interventions"],
        ),
        scope=Scope(
            in_scope=["Self-service password reset via email"],
            out_of_scope=["SSO integration"],
            assumptions=["Users have registered email addresses"],
        ),
        stakeholders=[
            Stakeholder(role="End User", name="", responsibilities=["Initiates password reset"]),
            Stakeholder(role="System Admin", name="", responsibilities=["Monitors audit logs"]),
        ],
        functional_requirements=[
            FunctionalRequirement(
                id="FR-001", title="Request Password Reset",
                description="User requests a password reset link via their email.",
                trigger="User clicks 'Forgot Password'",
                inputs=["Registered email address"],
                outputs=["Reset email sent"],
                priority="high",
            ),
            FunctionalRequirement(
                id="FR-002", title="Reset Password via Link",
                description="User clicks the reset link and sets a new password.",
                trigger="User clicks the reset link in email",
                inputs=["Reset token", "New password"],
                outputs=["Password updated", "Session invalidated"],
                priority="high",
            ),
            FunctionalRequirement(
                id="FR-003", title="Expire Reset Links",
                description="Reset links expire after 1 hour.",
                trigger="User accesses expired link",
                inputs=["Reset token"],
                outputs=["Error message displayed"],
                priority="medium",
            ),
        ],
        acceptance_criteria=[
            AcceptanceCriterion(
                id="AC-001", fr_id="FR-001",
                criterion="Given I am on the login page, When I click Forgot Password and enter my email, Then a reset email is sent within 60 seconds",
                test_method="manual",
            ),
            AcceptanceCriterion(
                id="AC-002", fr_id="FR-002",
                criterion="Given I have a valid reset link, When I enter a new password meeting complexity rules, Then my password is updated and I am redirected to login",
                test_method="automated",
            ),
            AcceptanceCriterion(
                id="AC-003", fr_id="FR-003",
                criterion="Given a reset link older than 1 hour, When I click it, Then I see an expiry message and am prompted to request a new link",
                test_method="automated",
            ),
        ],
    )


@pytest.fixture
def complete_brs(minimal_brs):
    """BRS with all sections populated for gate testing."""
    minimal_brs.edge_cases = [
        EdgeCase(id="EC-001", scenario="User enters unregistered email", expected_behavior="Show generic success message (do not confirm or deny registration)"),
    ]
    minimal_brs.business_rules = [
        BusinessRule(id="BR-001", rule="New password must be at least 12 characters and not match the previous 5 passwords.", rationale="Security policy"),
    ]
    minimal_brs.non_functional = NonFunctional(
        security=["Reset tokens must be cryptographically random (256-bit)"],
        performance=["Reset email delivered within 60 seconds"],
        audit=["All reset requests logged with timestamp and IP"],
    )
    return minimal_brs


MOCK_AGENT_OUTPUT = {
    "passed": True,
    "score": 0.85,
    "issues": [
        {"severity": "minor", "section_key": "functional_requirements", "message": "FR-001 missing frequency field", "suggested_fix": "Add frequency: on-demand"}
    ],
    "clarifying_questions": [],
    "patches": [
        {"op": "set", "path": "meta.status", "value": "in_review"}
    ],
    "summary": "Requirements look well-structured. Minor gaps identified.",
}
