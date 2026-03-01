"""FR -> AC -> Ticket traceability coverage checks."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List

from .models import BRSDocument, DevOpsTicket

logger = logging.getLogger(__name__)


@dataclass
class TraceabilityRow:
    fr_id: str
    fr_title: str
    ac_ids: List[str] = field(default_factory=list)
    ticket_ids: List[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if not self.ac_ids:
            return "missing_ac"
        if not self.ticket_ids:
            return "missing_ticket"
        return "complete"


@dataclass
class TraceabilityReport:
    complete: bool
    rows: List[TraceabilityRow] = field(default_factory=list)
    orphan_acs: List[str] = field(default_factory=list)   # ACs with no FR
    gaps: List[str] = field(default_factory=list)


def build_traceability_report(
    brs: BRSDocument,
    tickets: List[DevOpsTicket] | None = None,
) -> TraceabilityReport:
    """
    Build a traceability report mapping FR -> AC -> Ticket.
    tickets is optional; if omitted, ticket_ids will be empty for all FRs.
    """
    if tickets is None:
        tickets = []

    fr_ids = {fr.id for fr in brs.functional_requirements}
    ac_by_fr: Dict[str, List[str]] = {fr_id: [] for fr_id in fr_ids}
    orphan_acs: List[str] = []

    for ac in brs.acceptance_criteria:
        if ac.fr_id in ac_by_fr:
            ac_by_fr[ac.fr_id].append(ac.id)
        else:
            orphan_acs.append(ac.id)

    # Build FR -> ticket mapping from DevOpsTickets
    ticket_by_fr: Dict[str, List[str]] = {fr_id: [] for fr_id in fr_ids}
    for i, ticket in enumerate(tickets):
        ticket_ref = ticket.title[:30] if ticket.title else f"ticket-{i}"
        for fr_id in ticket.linked_fr_ids:
            if fr_id in ticket_by_fr:
                ticket_by_fr[fr_id].append(ticket_ref)

    rows: List[TraceabilityRow] = []
    gaps: List[str] = []

    for fr in brs.functional_requirements:
        row = TraceabilityRow(
            fr_id=fr.id,
            fr_title=fr.title,
            ac_ids=ac_by_fr.get(fr.id, []),
            ticket_ids=ticket_by_fr.get(fr.id, []),
        )
        rows.append(row)
        if row.status == "missing_ac":
            gaps.append(f"{fr.id} has no acceptance criteria")
        elif row.status == "missing_ticket":
            gaps.append(f"{fr.id} has no linked ticket")

    if orphan_acs:
        gaps.append(f"ACs with no FR: {', '.join(orphan_acs)}")

    return TraceabilityReport(
        complete=(len(gaps) == 0),
        rows=rows,
        orphan_acs=orphan_acs,
        gaps=gaps,
    )


def get_traceability_matrix(
    brs: BRSDocument,
    tickets: List[DevOpsTicket] | None = None,
) -> List[Dict]:
    """
    Returns list of dicts suitable for st.dataframe display.
    Each row: {FR ID, FR Title, ACs, Tickets, Status}
    """
    report = build_traceability_report(brs, tickets)
    return [
        {
            "FR ID": r.fr_id,
            "FR Title": r.fr_title,
            "ACs": ", ".join(r.ac_ids) if r.ac_ids else "—",
            "Tickets": ", ".join(r.ticket_ids) if r.ticket_ids else "—",
            "Status": r.status,
        }
        for r in report.rows
    ]
