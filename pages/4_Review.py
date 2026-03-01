"""Review page: run the AI agent pipeline, display issues/questions/patches."""
import streamlit as st
from brs import store, preview as brs_preview
from brs.models import BRSDocument
from brs.orchestrator import Orchestrator
from brs.agent_runner import AgentRunner
from brs.gates import check_global_readiness

st.title("🔍 Review")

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
    global brs  # allow mutation (patch apply) to be visible to preview on next rerun

    st.subheader(f"Document: {doc['title']}")

    # ── Run Review ───────────────────────────────────────────────────────────
    st.markdown(
        "Click **Run Review** to execute the full AI agent pipeline. "
        "This will analyse your BRS and return issues, clarifying questions, and proposed patches."
    )

    col1, col2 = st.columns([2, 1])
    with col1:
        run_btn = st.button("▶ Run Review", type="primary")
    with col2:
        iteration_count = store.count_review_iterations(conn, doc_id)
        max_iter = cfg.review.max_review_iterations
        st.caption(f"Review iterations: {iteration_count} / {max_iter}")
        if iteration_count >= max_iter:
            st.warning(f"Max iterations ({max_iter}) reached. Remaining blockers will be converted to open questions.")

    if run_btn:
        if not cfg.anthropic_api_key:
            st.error("ANTHROPIC_API_KEY is not set. Please configure it in your .env file.")
            st.stop()

        progress_bar = st.progress(0, text="Starting review pipeline...")
        status_area = st.empty()

        runner = AgentRunner(cfg)
        orchestrator = Orchestrator(conn, runner, cfg)

        # Collect user answers to pending open questions
        open_qs = store.list_open_questions(conn, doc_id)
        user_answers = {}
        for q in open_qs:
            if q.get("answer"):
                user_answers[q["question"]] = q["answer"]

        with st.spinner("Running agent pipeline..."):
            result = orchestrator.run_review(
                doc_id=doc_id,
                narrative="",
                user_answers=user_answers,
            )

        progress_bar.progress(100, text="Pipeline complete!")

        if result.status == "completed":
            st.success(f"Review complete! {result.total_issues} issue(s), {result.total_questions} question(s), {result.total_patches} patch suggestion(s).")
        elif result.status == "partial":
            st.warning(f"Review completed with errors in: {', '.join(result.failed_agents)}. Other agents ran successfully.")
        else:
            st.error(f"Review failed: {result.error_message}")

        # Agent summaries
        if result.agent_summaries:
            with st.expander("Agent Summaries", expanded=False):
                for agent_key, summary in result.agent_summaries.items():
                    st.write(f"**{agent_key}:** {summary}")

        st.rerun()

    # ── Latest run results ───────────────────────────────────────────────────
    latest_run = store.get_latest_review_run(conn, doc_id)

    if not latest_run:
        st.info("No review has been run yet for this document.")
        return

    run_id = latest_run["id"]
    st.caption(f"Last review: {latest_run['started_at'][:16].replace('T', ' ')} — {latest_run['status']}")

    tab_issues, tab_questions, tab_patches, tab_agents = st.tabs(
        ["Issues", "Open Questions", "Patch Suggestions", "Agent Results"]
    )

    # ── Issues tab ───────────────────────────────────────────────────────────
    with tab_issues:
        open_issues = store.list_issues_for_run(conn, run_id)

        if not open_issues:
            st.success("No issues found in the last review run.")
        else:
            severity_order = {"blocker": 0, "major": 1, "minor": 2}
            sorted_issues = sorted(open_issues, key=lambda i: severity_order.get(i.get("severity", "minor"), 3))

            BADGE = {"blocker": "🔴", "major": "🟡", "minor": "🟢"}

            blockers = [i for i in sorted_issues if i.get("severity") == "blocker"]
            majors = [i for i in sorted_issues if i.get("severity") == "major"]
            minors = [i for i in sorted_issues if i.get("severity") == "minor"]

            for label, issues_group in [("Blockers", blockers), ("Major", majors), ("Minor", minors)]:
                if issues_group:
                    st.subheader(f"{BADGE.get(label.lower().rstrip('s'), '⚪')} {label} ({len(issues_group)})")
                    for issue in issues_group:
                        status = issue.get("status", "open")
                        col_msg, col_action = st.columns([5, 1])
                        with col_msg:
                            st.write(f"**{issue.get('section_key', 'general')}** — {issue.get('message', '')}")
                            if issue.get("suggested_fix"):
                                st.caption(f"Suggestion: {issue['suggested_fix']}")
                        with col_action:
                            if status == "open":
                                if st.button("Resolve", key=f"resolve_{issue['id']}", type="secondary"):
                                    store.resolve_issue(conn, issue["id"])
                                    st.rerun()

    # ── Questions tab ────────────────────────────────────────────────────────
    with tab_questions:
        open_qs = store.list_open_questions(conn, doc_id)
        if not open_qs:
            st.success("No open questions. All clarifications resolved.")
        else:
            st.info(f"{len(open_qs)} question(s) require your input. Answers will be included in the next review run.")
            for q in open_qs:
                badge = {"blocker": "🔴", "major": "🟡", "minor": "🟢"}.get(q.get("severity", "major"), "⚪")
                with st.expander(f"{badge} {q['question'][:100]}", expanded=True):
                    st.write(q["question"])
                    st.caption(f"Section: {q.get('section_key', 'general')} | Severity: {q.get('severity', 'major')}")
                    with st.form(f"q_form_{q['id']}"):
                        answer = st.text_area("Your answer:", height=80)
                        idk = st.checkbox("I don't know yet — flag as open question")
                        c1, c2 = st.columns(2)
                        with c1:
                            if st.form_submit_button("Submit Answer"):
                                ans = "I don't know yet" if idk else answer.strip()
                                store.answer_question(conn, q["id"], ans)
                                # Update open_questions in BRS
                                existing = next((oq for oq in brs.open_questions if oq.question == q["question"]), None)
                                if not existing:
                                    from brs.models import OpenQuestion
                                    brs.open_questions.append(OpenQuestion(
                                        id=q["id"],
                                        question=q["question"],
                                        severity=q.get("severity", "major"),
                                        status="answered" if not idk else "open",
                                        answer=ans,
                                    ))
                                store.update_brs_json(conn, doc_id, brs)
                                st.success("Answer submitted.")
                                st.rerun()
                        with c2:
                            if st.form_submit_button("Dismiss", type="secondary"):
                                store.dismiss_question(conn, q["id"])
                                st.rerun()

    # ── Patches tab ──────────────────────────────────────────────────────────
    with tab_patches:
        pending = store.list_pending_patches(conn, doc_id)
        if not pending:
            st.info("No pending patch suggestions. Run a review to get proposals.")
        else:
            st.info(f"{len(pending)} patch suggestion(s). Review each and accept or reject.")
            st.caption("You can also apply patches from the Editor page under 'Pending Patches'.")
            for patch_row in pending:
                from brs.models import PatchOp
                from brs.patch import preview_patch, apply_patch
                patch_data = patch_row["patch"]
                try:
                    patch_op = PatchOp(**patch_data)
                    brs_dict = brs.model_dump()
                    patch_prev = preview_patch(brs_dict, patch_op)
                except Exception as exc:
                    st.warning(f"Cannot preview patch: {exc}")
                    continue
                with st.expander(f"`{patch_op.op}` on `{patch_op.path}`", expanded=False):
                    col_b, col_a = st.columns(2)
                    with col_b:
                        st.caption("Before")
                        st.code(str(patch_prev["before"])[:500], language="json")
                    with col_a:
                        st.caption("After")
                        if patch_prev["valid"]:
                            st.code(str(patch_prev["after"])[:500], language="json")
                        else:
                            st.error(patch_prev["error"])
                    c1, c2 = st.columns(2)
                    with c1:
                        if st.button("Accept", key=f"rpatch_acc_{patch_row['id']}", type="primary"):
                            if patch_prev["valid"]:
                                updated_dict = apply_patch(brs.model_dump(), patch_op)
                                updated_brs = BRSDocument.model_validate(updated_dict)
                                store.update_brs_json(conn, doc_id, updated_brs)
                                store.mark_patch_applied(conn, patch_row["id"])
                                brs = updated_brs
                                st.success("Applied.")
                                st.rerun()
                    with c2:
                        if st.button("Reject", key=f"rpatch_rej_{patch_row['id']}", type="secondary"):
                            store.mark_patch_rejected(conn, patch_row["id"])
                            st.rerun()

    # ── Agent Results tab ────────────────────────────────────────────────────
    with tab_agents:
        agent_results = store.list_agent_results(conn, run_id)
        if not agent_results:
            st.info("No agent results yet.")
        else:
            import json as _json
            for ar in agent_results:
                score = ar.get("score", 0.0)
                passed = ar.get("passed", 0)
                icon = "✅" if passed else "❌"
                with st.expander(f"{icon} {ar['agent_key']} — score: {score:.0%}", expanded=False):
                    output = _json.loads(ar.get("output_json", "{}"))
                    st.write(f"**Summary:** {output.get('summary', 'No summary')}")
                    if output.get("issues"):
                        st.write(f"Issues: {len(output['issues'])}")
                    if output.get("patches"):
                        st.write(f"Patches: {len(output['patches'])}")

    # ── Global Gate Status ───────────────────────────────────────────────────
    st.divider()
    st.subheader("Global Readiness Gate")
    open_issues_all = store.list_open_issues(conn, doc_id)
    readiness = check_global_readiness(brs, open_issues_all)

    if readiness.passed:
        st.success(f"✅ Document is READY for export! Overall score: {readiness.score:.0%}")
        store.update_document_status(conn, doc_id, "ready")
    else:
        st.error(f"❌ Not ready yet. {len(readiness.failures)} issue(s) to resolve. Score: {readiness.score:.0%}")
        for f in readiness.failures:
            st.write(f"  - {f}")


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
