"""Live BRS preview panel — renders the current spec as formatted Markdown."""
from __future__ import annotations

import streamlit as st

from .models import BRSDocument
from .export import export_markdown
from .gates import (
    gate_problem,
    gate_scope,
    gate_stakeholders,
    gate_functional_requirements,
    gate_acceptance_criteria,
    gate_open_questions,
)


def render_brs_preview(brs: BRSDocument) -> None:
    """Render a live scrollable preview of the BRS document.

    Displays a compact gate-status bar across the top, then the full
    BRS rendered as Markdown inside a scrollable container.  Call this
    inside a Streamlit column or container — it does not create its own
    layout wrapper.
    """
    st.markdown("#### \U0001f4c4 Live Preview")

    # Gate-status bar — one caption per section
    gate_checks = {
        "Problem": gate_problem(brs),
        "Scope": gate_scope(brs),
        "Stakeholders": gate_stakeholders(brs),
        "FRs": gate_functional_requirements(brs),
        "AC": gate_acceptance_criteria(brs),
        "Questions": gate_open_questions(brs),
    }
    gate_cols = st.columns(len(gate_checks))
    for col, (name, result) in zip(gate_cols, gate_checks.items()):
        if result.passed:
            icon = "\u2705"
        elif result.score >= 0.5:
            icon = "\u26a0\ufe0f"
        else:
            icon = "\u274c"
        col.caption(f"{icon} {name}")

    st.divider()

    # Full document render in a scrollable container
    md = export_markdown(brs)
    with st.container(height=600):
        st.markdown(md)
