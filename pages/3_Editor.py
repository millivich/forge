"""BRS Editor: section-by-section form editing with gate status."""
from __future__ import annotations

import streamlit as st
from brs import store, preview as brs_preview
from brs.models import (
    BRSDocument, ProblemStatement, Scope, Stakeholder,
    FunctionalRequirement, BusinessRule, EdgeCase,
    NonFunctional, AcceptanceCriterion, OpenQuestion, PatchOp,
)
from brs.gates import (
    gate_problem, gate_scope, gate_stakeholders,
    gate_functional_requirements, gate_acceptance_criteria, gate_open_questions,
)
from brs.patch import apply_patch, validate_patch, preview_patch

st.title("📝 BRS Editor")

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

# Compute gate status for sidebar
gates = {
    "Problem": gate_problem(brs),
    "Scope": gate_scope(brs),
    "Stakeholders": gate_stakeholders(brs),
    "Functional Reqs": gate_functional_requirements(brs),
    "Acceptance Criteria": gate_acceptance_criteria(brs),
    "Open Questions": gate_open_questions(brs),
}

# ── Sidebar: section navigation + gate status ─────────────────────────────────
with st.sidebar:
    st.subheader("Section Gates")
    for name, result in gates.items():
        icon = "✅" if result.passed else ("⚠️" if result.score >= 0.5 else "❌")
        st.write(f"{icon} {name} ({result.score:.0%})")

    st.divider()
    section = st.radio(
        "Navigate to section:",
        ["Problem", "Scope", "Stakeholders", "Functional Requirements",
         "Business Rules", "Edge Cases", "Non-Functional", "Acceptance Criteria", "Open Questions",
         "Pending Patches"],
        label_visibility="collapsed",
    )


def _save(updated: BRSDocument) -> None:
    store.update_brs_json(conn, doc_id, updated)
    st.success("Saved.")
    st.rerun()


def _render_section() -> None:
    """Render the currently selected section's edit form."""

    # ── Problem Statement ─────────────────────────────────────────────────────
    if section == "Problem":
        st.subheader("Problem Statement")
        gate_r = gate_problem(brs)
        if not gate_r.passed:
            st.error(" | ".join(gate_r.failures))
        with st.form("problem_form"):
            stmt = st.text_area("Problem Statement *", value=brs.problem.statement, height=120)
            impact = st.text_area("Impact", value=brs.problem.impact, height=80)
            metrics_raw = st.text_area(
                "Success Metrics (one per line)",
                value="\n".join(brs.problem.success_metrics),
                height=100,
            )
            if st.form_submit_button("Save Problem"):
                metrics = [m.strip() for m in metrics_raw.splitlines() if m.strip()]
                brs.problem = ProblemStatement(statement=stmt, impact=impact, success_metrics=metrics)
                _save(brs)

    # ── Scope ─────────────────────────────────────────────────────────────────
    elif section == "Scope":
        st.subheader("Scope")
        gate_r = gate_scope(brs)
        if not gate_r.passed:
            st.error(" | ".join(gate_r.failures))
        with st.form("scope_form"):
            in_scope = st.text_area("In Scope (one item per line)", value="\n".join(brs.scope.in_scope), height=100)
            out_scope = st.text_area("Out of Scope (one item per line)", value="\n".join(brs.scope.out_of_scope), height=80)
            assumptions = st.text_area("Assumptions (one per line)", value="\n".join(brs.scope.assumptions), height=80)
            if st.form_submit_button("Save Scope"):
                brs.scope = Scope(
                    in_scope=[x.strip() for x in in_scope.splitlines() if x.strip()],
                    out_of_scope=[x.strip() for x in out_scope.splitlines() if x.strip()],
                    assumptions=[x.strip() for x in assumptions.splitlines() if x.strip()],
                )
                _save(brs)

    # ── Stakeholders ──────────────────────────────────────────────────────────
    elif section == "Stakeholders":
        st.subheader("Stakeholders")
        gate_r = gate_stakeholders(brs)
        if not gate_r.passed:
            st.warning(" | ".join(gate_r.failures))

        for i, s in enumerate(brs.stakeholders):
            with st.expander(f"{s.role} — {s.name}", expanded=False):
                with st.form(f"stakeholder_form_{i}"):
                    role = st.text_input("Role", value=s.role)
                    name = st.text_input("Name", value=s.name)
                    resp = st.text_area("Responsibilities (one per line)", value="\n".join(s.responsibilities))
                    c1, c2 = st.columns(2)
                    with c1:
                        if st.form_submit_button("Save"):
                            brs.stakeholders[i] = Stakeholder(
                                role=role, name=name,
                                responsibilities=[r.strip() for r in resp.splitlines() if r.strip()],
                            )
                            _save(brs)
                    with c2:
                        if st.form_submit_button("Remove", type="secondary"):
                            brs.stakeholders.pop(i)
                            _save(brs)

        st.divider()
        st.subheader("Add Stakeholder")
        with st.form("add_stakeholder_form"):
            new_role = st.text_input("Role *")
            new_name = st.text_input("Name")
            new_resp = st.text_area("Responsibilities (one per line)")
            if st.form_submit_button("Add"):
                if new_role.strip():
                    brs.stakeholders.append(Stakeholder(
                        role=new_role.strip(), name=new_name.strip(),
                        responsibilities=[r.strip() for r in new_resp.splitlines() if r.strip()],
                    ))
                    _save(brs)
                else:
                    st.error("Role is required.")

    # ── Functional Requirements ───────────────────────────────────────────────
    elif section == "Functional Requirements":
        st.subheader("Functional Requirements")
        gate_r = gate_functional_requirements(brs)
        if not gate_r.passed:
            for f in gate_r.failures:
                st.warning(f)

        for i, fr in enumerate(brs.functional_requirements):
            with st.expander(f"{fr.id}: {fr.title}", expanded=False):
                with st.form(f"fr_form_{i}"):
                    fr_id = st.text_input("ID", value=fr.id)
                    fr_title = st.text_input("Title *", value=fr.title)
                    fr_desc = st.text_area("Description", value=fr.description, height=100)
                    fr_trigger = st.text_input("Trigger", value=fr.trigger)
                    fr_inputs = st.text_area("Inputs (one per line)", value="\n".join(fr.inputs))
                    fr_outputs = st.text_area("Outputs (one per line)", value="\n".join(fr.outputs))
                    fr_priority = st.selectbox("Priority", ["high", "medium", "low"], index=["high", "medium", "low"].index(fr.priority) if fr.priority in ["high", "medium", "low"] else 1)
                    fr_freq = st.text_input("Frequency", value=fr.frequency)
                    c1, c2 = st.columns(2)
                    with c1:
                        if st.form_submit_button("Save"):
                            brs.functional_requirements[i] = FunctionalRequirement(
                                id=fr_id, title=fr_title, description=fr_desc,
                                trigger=fr_trigger,
                                inputs=[x.strip() for x in fr_inputs.splitlines() if x.strip()],
                                outputs=[x.strip() for x in fr_outputs.splitlines() if x.strip()],
                                priority=fr_priority, frequency=fr_freq,
                            )
                            _save(brs)
                    with c2:
                        if st.form_submit_button("Remove", type="secondary"):
                            brs.functional_requirements.pop(i)
                            _save(brs)

        st.divider()
        st.subheader("Add Functional Requirement")
        with st.form("add_fr_form"):
            next_num = len(brs.functional_requirements) + 1
            nfr_id = st.text_input("ID", value=f"FR-{next_num:03d}")
            nfr_title = st.text_input("Title *")
            nfr_desc = st.text_area("Description", height=80)
            nfr_trigger = st.text_input("Trigger")
            nfr_priority = st.selectbox("Priority", ["high", "medium", "low"], index=1)
            if st.form_submit_button("Add"):
                if nfr_title.strip():
                    brs.functional_requirements.append(FunctionalRequirement(
                        id=nfr_id.strip(), title=nfr_title.strip(), description=nfr_desc,
                        trigger=nfr_trigger, priority=nfr_priority,
                    ))
                    _save(brs)

    # ── Business Rules ────────────────────────────────────────────────────────
    elif section == "Business Rules":
        st.subheader("Business Rules")
        for i, br in enumerate(brs.business_rules):
            with st.expander(f"{br.id}: {br.rule[:60]}...", expanded=False):
                with st.form(f"br_form_{i}"):
                    br_id = st.text_input("ID", value=br.id)
                    br_rule = st.text_area("Rule *", value=br.rule)
                    br_rat = st.text_input("Rationale", value=br.rationale)
                    c1, c2 = st.columns(2)
                    with c1:
                        if st.form_submit_button("Save"):
                            brs.business_rules[i] = BusinessRule(id=br_id, rule=br_rule, rationale=br_rat)
                            _save(brs)
                    with c2:
                        if st.form_submit_button("Remove", type="secondary"):
                            brs.business_rules.pop(i)
                            _save(brs)
        st.divider()
        with st.form("add_br_form"):
            next_num = len(brs.business_rules) + 1
            new_br_id = st.text_input("ID", value=f"BR-{next_num:03d}")
            new_br_rule = st.text_area("Rule *", height=80)
            new_br_rat = st.text_input("Rationale")
            if st.form_submit_button("Add Business Rule"):
                if new_br_rule.strip():
                    brs.business_rules.append(BusinessRule(id=new_br_id, rule=new_br_rule, rationale=new_br_rat))
                    _save(brs)

    # ── Edge Cases ────────────────────────────────────────────────────────────
    elif section == "Edge Cases":
        st.subheader("Edge Cases")
        for i, ec in enumerate(brs.edge_cases):
            with st.expander(f"{ec.id}: {ec.scenario[:60]}", expanded=False):
                with st.form(f"ec_form_{i}"):
                    ec_id = st.text_input("ID", value=ec.id)
                    ec_sc = st.text_area("Scenario", value=ec.scenario)
                    ec_beh = st.text_area("Expected Behavior", value=ec.expected_behavior)
                    c1, c2 = st.columns(2)
                    with c1:
                        if st.form_submit_button("Save"):
                            brs.edge_cases[i] = EdgeCase(id=ec_id, scenario=ec_sc, expected_behavior=ec_beh)
                            _save(brs)
                    with c2:
                        if st.form_submit_button("Remove", type="secondary"):
                            brs.edge_cases.pop(i)
                            _save(brs)
        st.divider()
        with st.form("add_ec_form"):
            next_num = len(brs.edge_cases) + 1
            new_ec_id = st.text_input("ID", value=f"EC-{next_num:03d}")
            new_ec_sc = st.text_area("Scenario *", height=80)
            new_ec_beh = st.text_area("Expected Behavior *", height=80)
            if st.form_submit_button("Add Edge Case"):
                if new_ec_sc.strip() and new_ec_beh.strip():
                    brs.edge_cases.append(EdgeCase(id=new_ec_id, scenario=new_ec_sc, expected_behavior=new_ec_beh))
                    _save(brs)

    # ── Non-Functional ────────────────────────────────────────────────────────
    elif section == "Non-Functional":
        st.subheader("Non-Functional Requirements")
        with st.form("nfr_form"):
            security = st.text_area("Security (one per line)", value="\n".join(brs.non_functional.security), height=80)
            performance = st.text_area("Performance (one per line)", value="\n".join(brs.non_functional.performance), height=80)
            audit = st.text_area("Audit / Logging (one per line)", value="\n".join(brs.non_functional.audit), height=80)
            usability = st.text_area("Usability (one per line)", value="\n".join(brs.non_functional.usability), height=80)
            if st.form_submit_button("Save Non-Functional Requirements"):
                brs.non_functional = NonFunctional(
                    security=[x.strip() for x in security.splitlines() if x.strip()],
                    performance=[x.strip() for x in performance.splitlines() if x.strip()],
                    audit=[x.strip() for x in audit.splitlines() if x.strip()],
                    usability=[x.strip() for x in usability.splitlines() if x.strip()],
                )
                _save(brs)

    # ── Acceptance Criteria ───────────────────────────────────────────────────
    elif section == "Acceptance Criteria":
        st.subheader("Acceptance Criteria")
        gate_r = gate_acceptance_criteria(brs)
        if not gate_r.passed:
            for f in gate_r.failures:
                st.warning(f)

        for i, ac in enumerate(brs.acceptance_criteria):
            with st.expander(f"{ac.id} (FR: {ac.fr_id})", expanded=False):
                with st.form(f"ac_form_{i}"):
                    ac_id = st.text_input("ID", value=ac.id)
                    ac_fr = st.text_input("FR ID", value=ac.fr_id)
                    ac_crit = st.text_area("Criterion (Given/When/Then)", value=ac.criterion, height=100)
                    ac_method = st.text_input("Test Method", value=ac.test_method)
                    c1, c2 = st.columns(2)
                    with c1:
                        if st.form_submit_button("Save"):
                            brs.acceptance_criteria[i] = AcceptanceCriterion(
                                id=ac_id, fr_id=ac_fr, criterion=ac_crit, test_method=ac_method,
                            )
                            _save(brs)
                    with c2:
                        if st.form_submit_button("Remove", type="secondary"):
                            brs.acceptance_criteria.pop(i)
                            _save(brs)
        st.divider()
        with st.form("add_ac_form"):
            next_num = len(brs.acceptance_criteria) + 1
            new_ac_id = st.text_input("ID", value=f"AC-{next_num:03d}")
            new_ac_fr = st.selectbox("Linked FR", [fr.id for fr in brs.functional_requirements] or [""])
            new_ac_crit = st.text_area("Criterion (Given/When/Then) *", height=100)
            new_ac_method = st.selectbox("Test Method", ["manual", "automated", "exploratory"])
            if st.form_submit_button("Add Acceptance Criterion"):
                if new_ac_crit.strip():
                    brs.acceptance_criteria.append(AcceptanceCriterion(
                        id=new_ac_id, fr_id=new_ac_fr, criterion=new_ac_crit, test_method=new_ac_method,
                    ))
                    _save(brs)

    # ── Open Questions ────────────────────────────────────────────────────────
    elif section == "Open Questions":
        st.subheader("Open Questions")
        gate_r = gate_open_questions(brs)
        if not gate_r.passed:
            st.warning(" | ".join(gate_r.failures))

        open_q = [q for q in brs.open_questions if q.status == "open"]
        answered_q = [q for q in brs.open_questions if q.status != "open"]

        if not open_q:
            st.success("No open questions. All resolved!")

        for i, q in enumerate(brs.open_questions):
            if q.status != "open":
                continue
            with st.expander(f"[{q.severity.upper()}] {q.question[:80]}", expanded=True):
                st.write(q.question)
                if q.owner:
                    st.caption(f"Owner: {q.owner}")
                with st.form(f"oq_form_{i}"):
                    answer = st.text_area("Your answer:", key=f"oq_answer_{i}", height=80)
                    idkyet = st.checkbox("I don't know yet", key=f"oq_idk_{i}")
                    c1, c2, c3 = st.columns(3)
                    with c1:
                        if st.form_submit_button("Submit Answer"):
                            ans = "I don't know yet" if idkyet else answer.strip()
                            brs.open_questions[i].status = "answered"
                            brs.open_questions[i].answer = ans
                            _save(brs)
                    with c2:
                        if st.form_submit_button("Dismiss", type="secondary"):
                            brs.open_questions[i].status = "dismissed"
                            _save(brs)

        if answered_q:
            with st.expander(f"Answered/Dismissed ({len(answered_q)})", expanded=False):
                for q in answered_q:
                    st.write(f"**{q.status.upper()}** — {q.question}")
                    if q.answer:
                        st.caption(f"Answer: {q.answer}")

    # ── Pending Patches ───────────────────────────────────────────────────────
    elif section == "Pending Patches":
        st.subheader("Pending AI-Proposed Patches")
        pending = store.list_pending_patches(conn, doc_id)

        if not pending:
            st.info("No pending patches. Run a review to get AI suggestions.")
        else:
            st.write(f"{len(pending)} patch(es) awaiting your review.")
            brs_dict = brs.model_dump()

            for patch_row in pending:
                patch_data = patch_row["patch"]
                try:
                    patch_op = PatchOp(**patch_data)
                    patch_preview = preview_patch(brs_dict, patch_op)
                except Exception as exc:
                    st.error(f"Could not preview patch: {exc}")
                    continue

                with st.expander(
                    f"`{patch_op.op}` → `{patch_op.path}`",
                    expanded=True,
                ):
                    col_before, col_after = st.columns(2)
                    with col_before:
                        st.caption("Before")
                        st.code(str(patch_preview["before"]), language="json")
                    with col_after:
                        st.caption("After")
                        if patch_preview["valid"]:
                            st.code(str(patch_preview["after"]), language="json")
                        else:
                            st.error(f"Invalid patch: {patch_preview['error']}")

                    c1, c2 = st.columns(2)
                    with c1:
                        if st.button("Accept", key=f"accept_{patch_row['id']}", type="primary"):
                            if patch_preview["valid"]:
                                try:
                                    updated_dict = apply_patch(brs_dict, patch_op)
                                    updated_brs = BRSDocument.model_validate(updated_dict)
                                    store.update_brs_json(conn, doc_id, updated_brs)
                                    store.mark_patch_applied(conn, patch_row["id"])
                                    brs_dict = updated_dict
                                    st.success("Patch applied.")
                                    st.rerun()
                                except Exception as exc:
                                    st.error(f"Failed to apply patch: {exc}")
                            else:
                                st.error("Cannot apply invalid patch.")
                    with c2:
                        if st.button("Reject", key=f"reject_{patch_row['id']}", type="secondary"):
                            store.mark_patch_rejected(conn, patch_row["id"])
                            st.rerun()

            # Apply all safe
            if st.button("Apply All Valid Patches", type="primary"):
                applied = 0
                current_dict = brs.model_dump()
                for patch_row in pending:
                    patch_data = patch_row["patch"]
                    try:
                        patch_op = PatchOp(**patch_data)
                        patch_preview = preview_patch(current_dict, patch_op)
                        if patch_preview["valid"]:
                            current_dict = apply_patch(current_dict, patch_op)
                            store.mark_patch_applied(conn, patch_row["id"])
                            applied += 1
                    except Exception:
                        pass
                if applied:
                    updated_brs = BRSDocument.model_validate(current_dict)
                    store.update_brs_json(conn, doc_id, updated_brs)
                    st.success(f"Applied {applied} patch(es).")
                    st.rerun()


# ── Render: editor (left) + optional live preview (right) ─────────────────────
_show_preview = st.session_state.get("show_preview", True)
if _show_preview:
    col_main, col_preview = st.columns([3, 2])
    with col_main:
        _render_section()
    with col_preview:
        brs_preview.render_brs_preview(brs)
else:
    _render_section()
