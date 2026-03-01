"""Draft page: enter initial narrative and generate BRS skeleton."""
import streamlit as st
from brs import store, preview as brs_preview
from brs.models import BRSDocument
from brs.agent_runner import AgentRunner, AgentFailedError
from brs.patch import apply_patches, PatchError
from brs.models import PatchOp

st.title("✍️ Draft")

conn = st.session_state.get("conn")
cfg = st.session_state.get("cfg")
doc_id = st.session_state.get("active_doc_id")

if not doc_id:
    st.warning("No document selected. Please go to Home and open or create a document.")
    st.stop()

doc = store.get_document(conn, doc_id)
if not doc:
    st.error("Document not found.")
    st.stop()

brs = BRSDocument.from_json(doc["brs_json"])


def _render_main() -> None:
    global brs

    st.subheader(f"Document: {doc['title']}")
    st.markdown(
        "Enter your requirements narrative below. This can be rough notes, a brief, or a first draft. "
        "The AI will help structure it into a formal BRS."
    )

    # ── Narrative input ───────────────────────────────────────────────────────
    narrative = st.text_area(
        "Requirements Narrative *",
        height=300,
        placeholder=(
            "Describe the system, feature, or process you need. "
            "Include who uses it, what they need to do, and why. "
            "Don't worry about structure — just write what you know."
        ),
    )

    col1, col2 = st.columns([2, 1])
    with col1:
        generate = st.button("Generate Structure", type="primary", disabled=not narrative.strip())
    with col2:
        skip = st.button("Skip — Go to Editor", type="secondary")

    if skip:
        st.switch_page("pages/3_Editor.py")

    if generate and narrative.strip():
        with st.spinner("Analysing narrative and generating BRS structure..."):
            try:
                runner = AgentRunner(cfg)
                context = {
                    "brs_json": brs.to_json(),
                    "narrative": narrative.strip(),
                    "prior_summaries": "",
                }
                output = runner.run_agent("requirements_structurer", context)
            except AgentFailedError as exc:
                st.error(f"The Requirements Structurer agent failed: {exc}")
                st.stop()

        # Show summary
        summary = output.get("summary", "")
        if summary:
            st.info(f"**Agent summary:** {summary}")

        # Show issues
        issues = output.get("issues", [])
        if issues:
            with st.expander(f"Issues found ({len(issues)})", expanded=False):
                for issue in issues:
                    badge = {"blocker": "🔴", "major": "🟡", "minor": "🟢"}.get(issue.get("severity", "minor"), "⚪")
                    st.write(f"{badge} **{issue.get('severity', '').upper()}** — {issue.get('message', '')}")
                    if issue.get("suggested_fix"):
                        st.caption(f"Fix: {issue['suggested_fix']}")

        # Apply patches to produce structured BRS
        patches_raw = output.get("patches", [])
        if patches_raw:
            brs_dict = brs.model_dump()
            patch_ops = []
            for p in patches_raw:
                try:
                    patch_ops.append(PatchOp(**p))
                except Exception:
                    pass

            updated_dict, errors = apply_patches(brs_dict, patch_ops)

            if errors:
                st.warning(f"Some patches could not be applied: {'; '.join(errors)}")

            try:
                updated_brs = BRSDocument.model_validate(updated_dict)
                store.update_brs_json(conn, doc_id, updated_brs)
                store.append_message(conn, doc_id, "system", f"Narrative submitted and structure generated.\n\n{narrative.strip()[:500]}")
                brs = updated_brs
                st.success("BRS structure generated and saved!")

                # Show preview
                with st.expander("Preview generated structure", expanded=True):
                    st.json(updated_brs.model_dump(), expanded=False)

                st.button("Proceed to Editor", on_click=lambda: st.switch_page("pages/3_Editor.py"))
            except Exception as exc:
                st.error(f"Could not save updated structure: {exc}")
        else:
            st.warning("The agent returned no patches. Try adding more detail to your narrative.")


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
