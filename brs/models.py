"""Pydantic models for the BRS JSON document structure."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class BRSMeta(BaseModel):
    title: str
    owner: str = ""
    status: str = "draft"  # draft, in_review, ready
    created_at: str = ""
    updated_at: str = ""


class ProblemStatement(BaseModel):
    statement: str = ""
    impact: str = ""
    success_metrics: List[str] = Field(default_factory=list)


class Scope(BaseModel):
    in_scope: List[str] = Field(default_factory=list)
    out_of_scope: List[str] = Field(default_factory=list)
    assumptions: List[str] = Field(default_factory=list)


class Stakeholder(BaseModel):
    role: str
    name: str = ""
    responsibilities: List[str] = Field(default_factory=list)


class FunctionalRequirement(BaseModel):
    id: str  # e.g. FR-001
    title: str
    description: str = ""
    trigger: str = ""
    inputs: List[str] = Field(default_factory=list)
    outputs: List[str] = Field(default_factory=list)
    validations: List[str] = Field(default_factory=list)
    priority: str = "medium"  # high, medium, low
    frequency: str = ""


class BusinessRule(BaseModel):
    id: str  # e.g. BR-001
    rule: str
    rationale: str = ""


class Validation(BaseModel):
    id: str
    rule: str
    severity: str = "error"  # error, warning
    applies_to: List[str] = Field(default_factory=list)


class EdgeCase(BaseModel):
    id: str
    scenario: str
    expected_behavior: str


class NonFunctional(BaseModel):
    security: List[str] = Field(default_factory=list)
    audit: List[str] = Field(default_factory=list)
    performance: List[str] = Field(default_factory=list)
    usability: List[str] = Field(default_factory=list)


class AcceptanceCriterion(BaseModel):
    id: str  # e.g. AC-001
    fr_id: str
    criterion: str  # Given/When/Then format preferred
    test_method: str = ""


class OpenQuestion(BaseModel):
    id: str
    question: str
    severity: str = "major"  # blocker, major, minor
    owner: str = ""
    status: str = "open"  # open, answered, dismissed
    answer: Optional[str] = None


class BRSDocument(BaseModel):
    meta: BRSMeta
    problem: ProblemStatement = Field(default_factory=ProblemStatement)
    scope: Scope = Field(default_factory=Scope)
    stakeholders: List[Stakeholder] = Field(default_factory=list)
    functional_requirements: List[FunctionalRequirement] = Field(default_factory=list)
    business_rules: List[BusinessRule] = Field(default_factory=list)
    validations: List[Validation] = Field(default_factory=list)
    edge_cases: List[EdgeCase] = Field(default_factory=list)
    non_functional: NonFunctional = Field(default_factory=NonFunctional)
    acceptance_criteria: List[AcceptanceCriterion] = Field(default_factory=list)
    open_questions: List[OpenQuestion] = Field(default_factory=list)

    def to_json(self) -> str:
        return self.model_dump_json(indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> "BRSDocument":
        return cls.model_validate_json(json_str)

    @classmethod
    def empty(cls, title: str, owner: str = "") -> "BRSDocument":
        """Create a minimal empty BRS document."""
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        return cls(meta=BRSMeta(title=title, owner=owner, created_at=now, updated_at=now))


# ----- Agent output models -----

class AgentIssue(BaseModel):
    severity: str  # blocker, major, minor
    section_key: str = ""
    message: str
    suggested_fix: str = ""


class AgentQuestion(BaseModel):
    question: str
    severity: str = "major"
    section_key: str = ""


class PatchOp(BaseModel):
    op: str  # set, append, remove, upsert_list_item
    path: str  # dot-notation path e.g. "problem.statement"
    value: Optional[Any] = None
    key: Optional[str] = None       # for upsert_list_item: unique key field
    selector: Optional[Dict[str, Any]] = None  # for remove: match condition


class AgentOutput(BaseModel):
    passed: bool
    score: float = Field(ge=0.0, le=1.0)
    issues: List[AgentIssue] = Field(default_factory=list)
    clarifying_questions: List[AgentQuestion] = Field(default_factory=list)
    patches: List[PatchOp] = Field(default_factory=list)
    summary: str = ""


class DevOpsTicket(BaseModel):
    title: str
    type: str = "User Story"  # Epic, Feature, User Story, Task
    description: str = ""
    acceptance_criteria: List[str] = Field(default_factory=list)
    linked_fr_ids: List[str] = Field(default_factory=list)
    dependencies: List[str] = Field(default_factory=list)
    definition_of_done: str = ""
    test_notes: str = ""
    priority: str = "medium"
    estimate: str = ""
