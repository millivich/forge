"""Quality gate functions for each BRS section and global readiness."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List

from .models import BRSDocument

logger = logging.getLogger(__name__)


@dataclass
class GateResult:
    passed: bool
    score: float  # 0.0 – 1.0
    failures: List[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        if self.passed:
            return "Pass"
        return "Fail" if self.score < 0.5 else "Warn"


def _score(checks_passed: int, total: int) -> float:
    if total == 0:
        return 1.0
    return round(checks_passed / total, 2)


# ── Section gates ─────────────────────────────────────────────────────────────

def gate_problem(brs: BRSDocument) -> GateResult:
    failures: List[str] = []
    checks = 3
    passed = 0

    if brs.problem.statement.strip():
        passed += 1
    else:
        failures.append("Problem statement is empty")

    if brs.problem.impact.strip():
        passed += 1
    else:
        failures.append("Impact is not described")

    if len(brs.problem.success_metrics) >= 1:
        passed += 1
    else:
        failures.append("At least one measurable success metric is required")

    ok = passed == checks
    return GateResult(passed=ok, score=_score(passed, checks), failures=failures)


def gate_scope(brs: BRSDocument) -> GateResult:
    failures: List[str] = []
    checks = 2
    passed = 0

    if brs.scope.in_scope:
        passed += 1
    else:
        failures.append("In-scope items are empty")

    if brs.scope.assumptions or brs.scope.out_of_scope:
        passed += 1
    else:
        failures.append("At least one assumption or out-of-scope item is required")

    ok = passed == checks
    return GateResult(passed=ok, score=_score(passed, checks), failures=failures)


def gate_stakeholders(brs: BRSDocument) -> GateResult:
    if not brs.stakeholders:
        return GateResult(passed=False, score=0.0, failures=["At least one stakeholder must be defined"])
    missing_role = [s for s in brs.stakeholders if not s.role.strip()]
    if missing_role:
        return GateResult(passed=False, score=0.5, failures=["Some stakeholders are missing a role"])
    return GateResult(passed=True, score=1.0)


def gate_functional_requirements(brs: BRSDocument, min_count: int = 3) -> GateResult:
    failures: List[str] = []
    frs = brs.functional_requirements

    if len(frs) < min_count:
        failures.append(f"At least {min_count} functional requirements are required (found {len(frs)})")

    missing_trigger = [fr.id for fr in frs if not fr.trigger.strip()]
    if missing_trigger:
        failures.append(f"FRs missing trigger: {', '.join(missing_trigger)}")

    missing_inputs = [fr.id for fr in frs if not fr.inputs]
    if missing_inputs:
        failures.append(f"FRs missing inputs: {', '.join(missing_inputs)}")

    missing_outputs = [fr.id for fr in frs if not fr.outputs]
    if missing_outputs:
        failures.append(f"FRs missing outputs: {', '.join(missing_outputs)}")

    missing_priority = [fr.id for fr in frs if not fr.priority.strip()]
    if missing_priority:
        failures.append(f"FRs missing priority: {', '.join(missing_priority)}")

    checks = 5
    passed = checks - len([f for f in failures])
    passed = max(0, passed)
    ok = len(failures) == 0 and len(frs) >= min_count
    return GateResult(passed=ok, score=_score(passed, checks), failures=failures)


def gate_acceptance_criteria(brs: BRSDocument, min_ac_per_fr: int = 1) -> GateResult:
    failures: List[str] = []
    frs = brs.functional_requirements
    acs = brs.acceptance_criteria

    if not frs:
        return GateResult(passed=False, score=0.0, failures=["No functional requirements to check against"])

    fr_ids = {fr.id for fr in frs}
    ac_by_fr: Dict[str, List] = {fr_id: [] for fr_id in fr_ids}
    orphan_acs = []

    for ac in acs:
        if ac.fr_id in ac_by_fr:
            ac_by_fr[ac.fr_id].append(ac)
        else:
            orphan_acs.append(ac.id)

    uncovered = [fr_id for fr_id, ac_list in ac_by_fr.items() if len(ac_list) < min_ac_per_fr]
    if uncovered:
        failures.append(f"FRs with fewer than {min_ac_per_fr} acceptance criterion: {', '.join(uncovered)}")

    if orphan_acs:
        failures.append(f"ACs with no matching FR: {', '.join(orphan_acs)}")

    # Check each criterion has meaningful content
    empty_criteria = [ac.id for ac in acs if not ac.criterion.strip()]
    if empty_criteria:
        failures.append(f"ACs with empty criterion: {', '.join(empty_criteria)}")

    checks = 3
    passed = checks - min(checks, len(failures))
    ok = len(failures) == 0
    return GateResult(passed=ok, score=_score(passed, checks), failures=failures)


def gate_open_questions(brs: BRSDocument) -> GateResult:
    open_q = [q for q in brs.open_questions if q.status == "open"]
    if open_q:
        return GateResult(
            passed=False,
            score=0.0,
            failures=[f"{len(open_q)} open question(s) must be resolved before marking Ready"],
        )
    return GateResult(passed=True, score=1.0)


# ── Global readiness gate ──────────────────────────────────────────────────────

@dataclass
class GlobalGateResult:
    passed: bool
    score: float
    section_results: Dict[str, GateResult] = field(default_factory=dict)
    failures: List[str] = field(default_factory=list)


def check_global_readiness(
    brs: BRSDocument,
    open_issues: List[Dict[str, Any]],
    min_fr: int = 3,
    min_ac_per_fr: int = 1,
) -> GlobalGateResult:
    """
    Global readiness gate.
    All section gates must pass, no blocker issues, open questions empty,
    and basic traceability must hold (every FR has at least one AC).
    """
    section_gates = {
        "problem": gate_problem(brs),
        "scope": gate_scope(brs),
        "stakeholders": gate_stakeholders(brs),
        "functional_requirements": gate_functional_requirements(brs, min_fr),
        "acceptance_criteria": gate_acceptance_criteria(brs, min_ac_per_fr),
        "open_questions": gate_open_questions(brs),
    }

    failures: List[str] = []

    for section, result in section_gates.items():
        if not result.passed:
            for f in result.failures:
                failures.append(f"[{section}] {f}")

    # Check for open blocker issues
    blockers = [i for i in open_issues if i.get("severity") == "blocker" and i.get("status") == "open"]
    if blockers:
        failures.append(f"{len(blockers)} blocker issue(s) remain open")

    all_passed = len(failures) == 0
    scores = [r.score for r in section_gates.values()]
    avg_score = round(sum(scores) / len(scores), 2) if scores else 0.0

    return GlobalGateResult(
        passed=all_passed,
        score=avg_score,
        section_results=section_gates,
        failures=failures,
    )
