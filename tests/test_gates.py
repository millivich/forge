"""Tests for quality gate functions."""
from __future__ import annotations

import pytest

from brs.gates import (
    gate_problem, gate_scope, gate_stakeholders,
    gate_functional_requirements, gate_acceptance_criteria,
    gate_open_questions, check_global_readiness,
)
from brs.models import (
    BRSDocument, ProblemStatement, Scope, Stakeholder,
    FunctionalRequirement, AcceptanceCriterion, OpenQuestion,
)


class TestGateProblem:
    def test_passes_with_complete_problem(self, minimal_brs):
        result = gate_problem(minimal_brs)
        assert result.passed is True
        assert result.score == 1.0

    def test_fails_empty_statement(self, minimal_brs):
        minimal_brs.problem.statement = ""
        result = gate_problem(minimal_brs)
        assert result.passed is False
        assert any("statement" in f.lower() for f in result.failures)

    def test_fails_no_success_metrics(self, minimal_brs):
        minimal_brs.problem.success_metrics = []
        result = gate_problem(minimal_brs)
        assert result.passed is False
        assert any("metric" in f.lower() for f in result.failures)

    def test_fails_no_impact(self, minimal_brs):
        minimal_brs.problem.impact = ""
        result = gate_problem(minimal_brs)
        assert result.passed is False
        assert any("impact" in f.lower() for f in result.failures)

    def test_partial_score(self, minimal_brs):
        minimal_brs.problem.statement = ""
        result = gate_problem(minimal_brs)
        assert 0.0 < result.score < 1.0


class TestGateScope:
    def test_passes_complete_scope(self, minimal_brs):
        result = gate_scope(minimal_brs)
        assert result.passed is True

    def test_fails_empty_in_scope(self, minimal_brs):
        minimal_brs.scope.in_scope = []
        result = gate_scope(minimal_brs)
        assert result.passed is False

    def test_passes_with_just_out_of_scope(self, minimal_brs):
        minimal_brs.scope.assumptions = []
        minimal_brs.scope.out_of_scope = ["External SSO"]
        result = gate_scope(minimal_brs)
        assert result.passed is True


class TestGateStakeholders:
    def test_passes_with_stakeholders(self, minimal_brs):
        result = gate_stakeholders(minimal_brs)
        assert result.passed is True

    def test_fails_empty_stakeholders(self, minimal_brs):
        minimal_brs.stakeholders = []
        result = gate_stakeholders(minimal_brs)
        assert result.passed is False

    def test_fails_stakeholder_missing_role(self, minimal_brs):
        minimal_brs.stakeholders[0].role = ""
        result = gate_stakeholders(minimal_brs)
        assert result.passed is False


class TestGateFunctionalRequirements:
    def test_passes_complete_frs(self, minimal_brs):
        result = gate_functional_requirements(minimal_brs)
        assert result.passed is True

    def test_fails_too_few_frs(self, minimal_brs):
        minimal_brs.functional_requirements = minimal_brs.functional_requirements[:1]
        result = gate_functional_requirements(minimal_brs, min_count=3)
        assert result.passed is False
        assert any("3" in f for f in result.failures)

    def test_fails_missing_trigger(self, minimal_brs):
        minimal_brs.functional_requirements[0].trigger = ""
        result = gate_functional_requirements(minimal_brs)
        assert result.passed is False
        assert any("trigger" in f.lower() for f in result.failures)

    def test_fails_missing_inputs(self, minimal_brs):
        for fr in minimal_brs.functional_requirements:
            fr.inputs = []
        result = gate_functional_requirements(minimal_brs)
        assert result.passed is False

    def test_fails_missing_outputs(self, minimal_brs):
        for fr in minimal_brs.functional_requirements:
            fr.outputs = []
        result = gate_functional_requirements(minimal_brs)
        assert result.passed is False


class TestGateAcceptanceCriteria:
    def test_passes_all_frs_covered(self, minimal_brs):
        result = gate_acceptance_criteria(minimal_brs)
        assert result.passed is True

    def test_fails_fr_without_ac(self, minimal_brs):
        # Remove all ACs for FR-002
        minimal_brs.acceptance_criteria = [
            ac for ac in minimal_brs.acceptance_criteria if ac.fr_id != "FR-002"
        ]
        result = gate_acceptance_criteria(minimal_brs)
        assert result.passed is False
        assert any("FR-002" in f for f in result.failures)

    def test_fails_orphan_ac(self, minimal_brs):
        from brs.models import AcceptanceCriterion
        minimal_brs.acceptance_criteria.append(
            AcceptanceCriterion(id="AC-999", fr_id="FR-999", criterion="Orphan")
        )
        result = gate_acceptance_criteria(minimal_brs)
        assert result.passed is False

    def test_fails_empty_criterion(self, minimal_brs):
        minimal_brs.acceptance_criteria[0].criterion = ""
        result = gate_acceptance_criteria(minimal_brs)
        assert result.passed is False

    def test_fails_no_frs(self, minimal_brs):
        minimal_brs.functional_requirements = []
        result = gate_acceptance_criteria(minimal_brs)
        assert result.passed is False


class TestGateOpenQuestions:
    def test_passes_no_open_questions(self, minimal_brs):
        result = gate_open_questions(minimal_brs)
        assert result.passed is True

    def test_fails_with_open_question(self, minimal_brs):
        minimal_brs.open_questions = [
            OpenQuestion(id="OQ-1", question="What is the SLA?", severity="blocker", status="open")
        ]
        result = gate_open_questions(minimal_brs)
        assert result.passed is False

    def test_passes_all_answered(self, minimal_brs):
        minimal_brs.open_questions = [
            OpenQuestion(id="OQ-1", question="What is the SLA?", severity="blocker", status="answered", answer="24 hours")
        ]
        result = gate_open_questions(minimal_brs)
        assert result.passed is True


class TestGlobalReadiness:
    def test_passes_complete_brs(self, complete_brs):
        result = check_global_readiness(complete_brs, open_issues=[])
        assert result.passed is True

    def test_fails_with_blocker_issue(self, complete_brs):
        issues = [{"severity": "blocker", "status": "open", "message": "Critical gap"}]
        result = check_global_readiness(complete_brs, open_issues=issues)
        assert result.passed is False
        assert any("blocker" in f.lower() for f in result.failures)

    def test_fails_with_open_question(self, complete_brs):
        complete_brs.open_questions = [
            OpenQuestion(id="OQ-1", question="TBD", severity="blocker", status="open")
        ]
        result = check_global_readiness(complete_brs, open_issues=[])
        assert result.passed is False

    def test_score_is_average_of_sections(self, complete_brs):
        result = check_global_readiness(complete_brs, open_issues=[])
        assert 0.0 <= result.score <= 1.0
