"""Export engine: BRS -> Markdown, DOCX, and DevOps ticket pack (JSON + CSV)."""
from __future__ import annotations

import csv
import io
import json
import logging
from pathlib import Path
from typing import List, Optional

from .models import BRSDocument, DevOpsTicket

logger = logging.getLogger(__name__)


# ── Markdown export ───────────────────────────────────────────────────────────

def export_markdown(brs: BRSDocument) -> str:
    """Render BRS document as formatted Markdown string."""
    lines: List[str] = []

    def h(level: int, text: str) -> None:
        lines.append(f"{'#' * level} {text}\n")

    def sep() -> None:
        lines.append("---\n")

    def para(text: str) -> None:
        if text:
            lines.append(f"{text}\n")

    def ul(items: List[str], indent: int = 0) -> None:
        prefix = "  " * indent
        for item in items:
            lines.append(f"{prefix}- {item}")
        if items:
            lines.append("")

    h(1, f"Business Requirements Specification: {brs.meta.title}")
    lines.append(f"**Owner:** {brs.meta.owner or 'N/A'}  ")
    lines.append(f"**Status:** {brs.meta.status}  ")
    lines.append(f"**Created:** {brs.meta.created_at[:10] if brs.meta.created_at else 'N/A'}  ")
    lines.append(f"**Updated:** {brs.meta.updated_at[:10] if brs.meta.updated_at else 'N/A'}  ")
    lines.append("")
    sep()

    # Problem Statement
    h(2, "Problem Statement")
    para(brs.problem.statement or "_Not yet defined._")
    if brs.problem.impact:
        h(3, "Impact")
        para(brs.problem.impact)
    if brs.problem.success_metrics:
        h(3, "Success Metrics")
        ul(brs.problem.success_metrics)
    sep()

    # Scope
    h(2, "Scope")
    if brs.scope.in_scope:
        h(3, "In Scope")
        ul(brs.scope.in_scope)
    if brs.scope.out_of_scope:
        h(3, "Out of Scope")
        ul(brs.scope.out_of_scope)
    if brs.scope.assumptions:
        h(3, "Assumptions")
        ul(brs.scope.assumptions)
    sep()

    # Stakeholders
    if brs.stakeholders:
        h(2, "Stakeholders")
        for s in brs.stakeholders:
            h(3, f"{s.role}{' — ' + s.name if s.name else ''}")
            if s.responsibilities:
                ul(s.responsibilities)
        sep()

    # Functional Requirements
    h(2, "Functional Requirements")
    if not brs.functional_requirements:
        para("_No functional requirements defined yet._")
    for fr in brs.functional_requirements:
        h(3, f"{fr.id}: {fr.title}")
        lines.append(f"**Priority:** {fr.priority}  ")
        if fr.frequency:
            lines.append(f"**Frequency:** {fr.frequency}  ")
        lines.append("")
        if fr.description:
            para(fr.description)
        if fr.trigger:
            lines.append(f"**Trigger:** {fr.trigger}  ")
            lines.append("")
        if fr.inputs:
            h(4, "Inputs")
            ul(fr.inputs)
        if fr.outputs:
            h(4, "Outputs")
            ul(fr.outputs)
        if fr.validations:
            h(4, "Validations")
            ul(fr.validations)
    sep()

    # Business Rules
    if brs.business_rules:
        h(2, "Business Rules")
        for br in brs.business_rules:
            h(3, f"{br.id}")
            para(br.rule)
            if br.rationale:
                para(f"_Rationale: {br.rationale}_")
        sep()

    # Edge Cases
    if brs.edge_cases:
        h(2, "Edge Cases")
        for ec in brs.edge_cases:
            h(3, f"{ec.id}: {ec.scenario}")
            para(f"**Expected Behavior:** {ec.expected_behavior}")
        sep()

    # Non-Functional Requirements
    nfr = brs.non_functional
    if any([nfr.security, nfr.audit, nfr.performance, nfr.usability]):
        h(2, "Non-Functional Requirements")
        if nfr.security:
            h(3, "Security")
            ul(nfr.security)
        if nfr.performance:
            h(3, "Performance")
            ul(nfr.performance)
        if nfr.audit:
            h(3, "Audit")
            ul(nfr.audit)
        if nfr.usability:
            h(3, "Usability")
            ul(nfr.usability)
        sep()

    # Acceptance Criteria
    h(2, "Acceptance Criteria")
    if not brs.acceptance_criteria:
        para("_No acceptance criteria defined yet._")
    else:
        # Group by FR
        by_fr: dict = {}
        for ac in brs.acceptance_criteria:
            by_fr.setdefault(ac.fr_id, []).append(ac)
        for fr_id, acs in sorted(by_fr.items()):
            h(3, fr_id)
            for ac in acs:
                lines.append(f"**{ac.id}**")
                para(ac.criterion)
                if ac.test_method:
                    para(f"_Test method: {ac.test_method}_")
    sep()

    # Open Questions
    open_q = [q for q in brs.open_questions if q.status == "open"]
    if open_q:
        h(2, "Open Questions")
        for q in open_q:
            lines.append(f"- [{q.severity.upper()}] {q.question}")
            if q.owner:
                lines.append(f"  _(Owner: {q.owner})_")
        lines.append("")
        sep()

    return "\n".join(lines)


# ── DOCX export ───────────────────────────────────────────────────────────────

def export_docx(brs: BRSDocument, filepath: Path) -> Path:
    """Render BRS document as DOCX file and write to filepath."""
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        raise ImportError("python-docx is required for DOCX export. Run: pip install python-docx")

    doc = Document()

    # Title
    title_para = doc.add_heading(f"BRS: {brs.meta.title}", 0)

    # Meta table
    meta_table = doc.add_table(rows=3, cols=2)
    meta_table.style = "Table Grid"
    meta_data = [
        ("Owner", brs.meta.owner or "N/A"),
        ("Status", brs.meta.status),
        ("Updated", brs.meta.updated_at[:10] if brs.meta.updated_at else "N/A"),
    ]
    for i, (label, value) in enumerate(meta_data):
        meta_table.rows[i].cells[0].text = label
        meta_table.rows[i].cells[1].text = value
    doc.add_paragraph()

    # Problem
    doc.add_heading("Problem Statement", 1)
    doc.add_paragraph(brs.problem.statement or "Not yet defined.")
    if brs.problem.impact:
        doc.add_heading("Impact", 2)
        doc.add_paragraph(brs.problem.impact)
    if brs.problem.success_metrics:
        doc.add_heading("Success Metrics", 2)
        for m in brs.problem.success_metrics:
            doc.add_paragraph(m, style="List Bullet")

    # Scope
    doc.add_heading("Scope", 1)
    if brs.scope.in_scope:
        doc.add_heading("In Scope", 2)
        for item in brs.scope.in_scope:
            doc.add_paragraph(item, style="List Bullet")
    if brs.scope.out_of_scope:
        doc.add_heading("Out of Scope", 2)
        for item in brs.scope.out_of_scope:
            doc.add_paragraph(item, style="List Bullet")
    if brs.scope.assumptions:
        doc.add_heading("Assumptions", 2)
        for item in brs.scope.assumptions:
            doc.add_paragraph(item, style="List Bullet")

    # Functional Requirements
    doc.add_heading("Functional Requirements", 1)
    for fr in brs.functional_requirements:
        doc.add_heading(f"{fr.id}: {fr.title}", 2)
        doc.add_paragraph(f"Priority: {fr.priority} | Frequency: {fr.frequency or 'N/A'}")
        if fr.description:
            doc.add_paragraph(fr.description)
        if fr.trigger:
            doc.add_paragraph(f"Trigger: {fr.trigger}")
        if fr.inputs:
            doc.add_heading("Inputs", 3)
            for inp in fr.inputs:
                doc.add_paragraph(inp, style="List Bullet")
        if fr.outputs:
            doc.add_heading("Outputs", 3)
            for out in fr.outputs:
                doc.add_paragraph(out, style="List Bullet")

    # Acceptance Criteria
    doc.add_heading("Acceptance Criteria", 1)
    for ac in brs.acceptance_criteria:
        doc.add_heading(f"{ac.id} (FR: {ac.fr_id})", 2)
        doc.add_paragraph(ac.criterion)
        if ac.test_method:
            doc.add_paragraph(f"Test method: {ac.test_method}")

    # Open Questions
    open_q = [q for q in brs.open_questions if q.status == "open"]
    if open_q:
        doc.add_heading("Open Questions", 1)
        for q in open_q:
            doc.add_paragraph(f"[{q.severity.upper()}] {q.question}", style="List Bullet")

    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(filepath))
    return filepath


# ── DevOps ticket exports ──────────────────────────────────────────────────────

def _extract_tickets_from_brs(brs: BRSDocument) -> List[dict]:
    """
    Extract devops_tickets from BRS JSON if the DevOps Ticket Decomposer has run.
    Falls back to synthesising basic tickets from FRs + ACs.
    """
    brs_dict = brs.model_dump()
    if "devops_tickets" in brs_dict and brs_dict["devops_tickets"]:
        return brs_dict["devops_tickets"]

    # Synthesise minimal tickets from FRs
    tickets = []
    ac_by_fr: dict = {}
    for ac in brs.acceptance_criteria:
        ac_by_fr.setdefault(ac.fr_id, []).append(ac.criterion)

    for fr in brs.functional_requirements:
        tickets.append({
            "title": f"Implement {fr.title}",
            "type": "User Story",
            "description": fr.description or fr.title,
            "acceptance_criteria": ac_by_fr.get(fr.id, []),
            "linked_fr_ids": [fr.id],
            "dependencies": [],
            "definition_of_done": "Code reviewed, tests passing, acceptance criteria verified",
            "test_notes": "; ".join(ac_by_fr.get(fr.id, [])),
            "priority": fr.priority,
            "estimate": "",
        })
    return tickets


def export_tickets_json(brs: BRSDocument, filepath: Path) -> Path:
    """Export DevOps ticket pack as JSON file."""
    tickets = _extract_tickets_from_brs(brs)
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    filepath.write_text(json.dumps(tickets, indent=2, ensure_ascii=False), encoding="utf-8")
    return filepath


def export_tickets_csv(brs: BRSDocument, filepath: Path) -> Path:
    """Export DevOps ticket pack as CSV (Azure DevOps Work Item import format)."""
    tickets = _extract_tickets_from_brs(brs)
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "Title", "Work Item Type", "Description", "Acceptance Criteria",
        "Linked FRs", "Dependencies", "Definition of Done", "Test Notes",
        "Priority", "Estimate",
    ]

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for t in tickets:
            writer.writerow({
                "Title": t.get("title", ""),
                "Work Item Type": t.get("type", "User Story"),
                "Description": t.get("description", ""),
                "Acceptance Criteria": " | ".join(t.get("acceptance_criteria", [])),
                "Linked FRs": ", ".join(t.get("linked_fr_ids", [])),
                "Dependencies": ", ".join(t.get("dependencies", [])),
                "Definition of Done": t.get("definition_of_done", ""),
                "Test Notes": t.get("test_notes", ""),
                "Priority": t.get("priority", "medium"),
                "Estimate": t.get("estimate", ""),
            })

    return filepath
