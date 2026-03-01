"""Traceability page: FR -> AC -> Ticket coverage matrix."""
import streamlit as st
import pandas as pd
from brs import store, preview as brs_preview
from brs.models import BRSDocument
from brs.traceability import build_traceability_report, get_traceability_matrix

st.title("🔗 Traceability")

conn = st.session_state.get("conn")
doc_id = st.session_state.get("active_doc_id")

if not doc_id:
    st.warning("No document selected. Please go to Home and open a document.")
    st.stop()

doc = store.get_document(conn, doc_id)
if not doc:
    st.error("Document not found.")
    st.stop()

brs = BRSDocument.from_json(doc["brs_json"])


def _render_main() -> None:
    st.subheader(f"Document: {doc['title']}")

    # Build report
    report = build_traceability_report(brs)

    # ── Summary metrics ───────────────────────────────────────────────────────
    total = len(report.rows)
    complete = sum(1 for r in report.rows if r.status == "complete")
    missing_ac = sum(1 for r in report.rows if r.status == "missing_ac")
    missing_ticket = sum(1 for r in report.rows if r.status == "missing_ticket")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total FRs", total)
    col2.metric("Fully Covered", complete, delta=f"{complete}/{total}")
    col3.metric("Missing AC", missing_ac)
    col4.metric("Missing Ticket", missing_ticket)

    if report.complete:
        st.success("✅ Full traceability achieved: every FR has ACs and tickets.")
    else:
        st.warning(f"⚠️ Traceability gaps detected: {len(report.gaps)} gap(s).")

    # ── Matrix table ──────────────────────────────────────────────────────────
    st.subheader("FR → AC → Ticket Matrix")

    matrix = get_traceability_matrix(brs)
    if not matrix:
        st.info("No functional requirements defined yet.")
    else:
        df = pd.DataFrame(matrix)

        # Apply colour coding via styling
        def colour_status(val: str) -> str:
            colours = {
                "complete": "background-color: #d4edda; color: #155724",
                "missing_ac": "background-color: #f8d7da; color: #721c24",
                "missing_ticket": "background-color: #fff3cd; color: #856404",
            }
            return colours.get(val, "")

        styled = df.style.applymap(colour_status, subset=["Status"])
        st.dataframe(styled, use_container_width=True)

        # Download
        csv = df.to_csv(index=False)
        st.download_button(
            "Download Matrix as CSV",
            data=csv,
            file_name=f"{doc['title']}_traceability.csv",
            mime="text/csv",
        )

    # ── Gaps detail ───────────────────────────────────────────────────────────
    if report.gaps:
        with st.expander("Gap Details", expanded=False):
            for gap in report.gaps:
                st.write(f"- {gap}")

    if report.orphan_acs:
        with st.expander(f"Orphan ACs ({len(report.orphan_acs)})", expanded=False):
            st.write("These acceptance criteria are not linked to any FR:")
            for ac_id in report.orphan_acs:
                st.write(f"  - {ac_id}")


# ── Render: main content (left) + optional live preview (right) ───────────────
_show_preview = st.session_state.get("show_preview", True)
if _show_preview:
    col_main, col_preview = st.columns([3, 2])
    with col_main:
        _render_main()
    with col_preview:
        brs_preview.render_brs_preview(brs)
else:
    _render_main()
