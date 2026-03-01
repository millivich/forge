"""Tests for traceability coverage checks."""
from __future__ import annotations

import pytest

from brs.models import AcceptanceCriterion, DevOpsTicket
from brs.traceability import build_traceability_report, get_traceability_matrix


class TestBuildTraceabilityReport:
    def test_complete_traceability(self, minimal_brs):
        tickets = [
            DevOpsTicket(title="Implement FR-001", linked_fr_ids=["FR-001"]),
            DevOpsTicket(title="Implement FR-002", linked_fr_ids=["FR-002"]),
            DevOpsTicket(title="Implement FR-003", linked_fr_ids=["FR-003"]),
        ]
        report = build_traceability_report(minimal_brs, tickets)
        # Without tickets in BRS JSON, ticket_ids will be populated from the passed tickets
        assert report.complete is True
        assert report.gaps == []
        assert report.orphan_acs == []

    def test_fr_without_ac(self, minimal_brs):
        # Remove ACs for FR-002
        minimal_brs.acceptance_criteria = [
            ac for ac in minimal_brs.acceptance_criteria if ac.fr_id != "FR-002"
        ]
        report = build_traceability_report(minimal_brs)
        assert report.complete is False
        assert any("FR-002" in g for g in report.gaps)

    def test_orphan_ac_detected(self, minimal_brs):
        minimal_brs.acceptance_criteria.append(
            AcceptanceCriterion(id="AC-999", fr_id="FR-NONE", criterion="Orphan criterion")
        )
        report = build_traceability_report(minimal_brs)
        assert "AC-999" in report.orphan_acs
        assert not report.complete

    def test_no_tickets_means_missing_ticket(self, minimal_brs):
        report = build_traceability_report(minimal_brs, tickets=[])
        # All FRs have ACs but no tickets
        missing_ticket_rows = [r for r in report.rows if r.status == "missing_ticket"]
        assert len(missing_ticket_rows) == len(minimal_brs.functional_requirements)

    def test_row_count_matches_frs(self, minimal_brs):
        report = build_traceability_report(minimal_brs)
        assert len(report.rows) == len(minimal_brs.functional_requirements)

    def test_empty_brs_is_complete(self):
        from brs.models import BRSDocument, BRSMeta
        empty = BRSDocument(meta=BRSMeta(title="Empty"))
        report = build_traceability_report(empty)
        assert report.complete is True
        assert report.rows == []

    def test_ticket_links_correctly(self, minimal_brs):
        tickets = [
            DevOpsTicket(title="Ticket for FR-001", linked_fr_ids=["FR-001"]),
        ]
        report = build_traceability_report(minimal_brs, tickets)
        fr001_row = next(r for r in report.rows if r.fr_id == "FR-001")
        assert fr001_row.ticket_ids  # should have ticket reference
        assert fr001_row.status != "missing_ticket"

        fr002_row = next(r for r in report.rows if r.fr_id == "FR-002")
        assert not fr002_row.ticket_ids


class TestGetTraceabilityMatrix:
    def test_returns_correct_columns(self, minimal_brs):
        matrix = get_traceability_matrix(minimal_brs)
        assert len(matrix) == len(minimal_brs.functional_requirements)
        required_keys = {"FR ID", "FR Title", "ACs", "Tickets", "Status"}
        for row in matrix:
            assert required_keys == set(row.keys())

    def test_status_values_are_valid(self, minimal_brs):
        matrix = get_traceability_matrix(minimal_brs)
        valid_statuses = {"complete", "missing_ac", "missing_ticket"}
        for row in matrix:
            assert row["Status"] in valid_statuses

    def test_missing_ac_shown_as_dash(self, minimal_brs):
        minimal_brs.acceptance_criteria = []
        matrix = get_traceability_matrix(minimal_brs)
        for row in matrix:
            assert row["ACs"] == "—"
