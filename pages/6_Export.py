"""Export page: download BRS as Markdown, DOCX, and DevOps ticket pack."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from brs import store, preview as brs_preview
from brs.models import BRSDocument
from brs.gates import check_global_readiness
from brs.export import export_markdown, export_docx, export_tickets_json, export_tickets_csv

st.title("📤 Export")

conn = st.session_state.get("conn")
cfg = st.session_state.get("cfg")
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

    # ── Readiness gate ────────────────────────────────────────────────────────
    open_issues = store.list_open_issues(conn, doc_id)
    readiness = check_global_readiness(brs, open_issues)

    if readiness.passed:
        st.success("✅ Document is **Ready** — all quality gates passed. Exports are available below.")
    else:
        st.error(f"❌ Document is **not ready** ({readiness.score:.0%} quality score). Resolve the items below before exporting.")
        for failure in readiness.failures:
            st.write(f"  - {failure}")
        st.divider()
        st.subheader("Export Anyway (Preview)")
        st.caption("You can still export a draft for review, but the document is not marked as Ready.")

    # ── Export controls ───────────────────────────────────────────────────────
    st.subheader("Available Exports")

    col1, col2 = st.columns(2)

    # Markdown
    with col1:
        st.markdown("**BRS Document (Markdown)**")
        st.caption("Human-readable version of the full BRS.")
        if st.button("Generate Markdown", type="primary"):
            md_content = export_markdown(brs)
            exports_path = Path(cfg.exports_path)
            safe_title = "".join(c if c.isalnum() or c in "_-" else "_" for c in doc["title"])
            filepath = exports_path / f"{safe_title}_brs.md"
            filepath.write_text(md_content, encoding="utf-8")
            store.record_export(conn, doc_id, "markdown", str(filepath))
            st.download_button(
                "Download BRS.md",
                data=md_content.encode("utf-8"),
                file_name=f"{safe_title}_brs.md",
                mime="text/markdown",
            )

    # DOCX
    with col2:
        st.markdown("**BRS Document (DOCX)**")
        st.caption("Microsoft Word version of the BRS.")
        if st.button("Generate DOCX", type="primary"):
            exports_path = Path(cfg.exports_path)
            safe_title = "".join(c if c.isalnum() or c in "_-" else "_" for c in doc["title"])
            filepath = exports_path / f"{safe_title}_brs.docx"
            try:
                export_docx(brs, filepath)
                store.record_export(conn, doc_id, "docx", str(filepath))
                docx_bytes = filepath.read_bytes()
                st.download_button(
                    "Download BRS.docx",
                    data=docx_bytes,
                    file_name=filepath.name,
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            except ImportError as exc:
                st.error(f"python-docx not installed: {exc}")

    col3, col4 = st.columns(2)

    # Tickets JSON
    with col3:
        st.markdown("**DevOps Ticket Pack (JSON)**")
        st.caption("Full ticket pack for import or review.")
        if st.button("Generate Tickets JSON", type="primary"):
            exports_path = Path(cfg.exports_path)
            safe_title = "".join(c if c.isalnum() or c in "_-" else "_" for c in doc["title"])
            filepath = exports_path / f"{safe_title}_tickets.json"
            export_tickets_json(brs, filepath)
            store.record_export(conn, doc_id, "tickets_json", str(filepath))
            json_content = filepath.read_text(encoding="utf-8")
            st.download_button(
                "Download tickets.json",
                data=json_content.encode("utf-8"),
                file_name=filepath.name,
                mime="application/json",
            )

    # Tickets CSV
    with col4:
        st.markdown("**DevOps Ticket Pack (CSV)**")
        st.caption("Azure DevOps Work Item import format.")
        if st.button("Generate Tickets CSV", type="primary"):
            exports_path = Path(cfg.exports_path)
            safe_title = "".join(c if c.isalnum() or c in "_-" else "_" for c in doc["title"])
            filepath = exports_path / f"{safe_title}_tickets.csv"
            export_tickets_csv(brs, filepath)
            store.record_export(conn, doc_id, "tickets_csv", str(filepath))
            csv_content = filepath.read_text(encoding="utf-8")
            st.download_button(
                "Download tickets.csv",
                data=csv_content.encode("utf-8"),
                file_name=filepath.name,
                mime="text/csv",
            )

    # ── Export history ────────────────────────────────────────────────────────
    exports = store.list_exports(conn, doc_id)
    if exports:
        st.divider()
        with st.expander(f"Export History ({len(exports)})", expanded=False):
            for exp in exports:
                st.write(f"- **{exp['export_type']}** | {exp['created_at'][:16].replace('T', ' ')} | `{exp['filepath']}`")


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
