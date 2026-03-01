"""Home page: list documents, create new, open existing."""
import streamlit as st
from brs import store

st.title("📄 Documents")

conn = st.session_state.get("conn")
if conn is None:
    st.error("Database not initialised. Please restart the app.")
    st.stop()

# ── Create new document ───────────────────────────────────────────────────────
with st.expander("+ Create New Document", expanded=False):
    with st.form("new_doc_form"):
        title = st.text_input("Document Title *", placeholder="e.g. Customer Portal Login Feature")
        owner = st.text_input("Owner", placeholder="e.g. Jane Smith")
        submitted = st.form_submit_button("Create")
        if submitted:
            if not title.strip():
                st.error("Title is required.")
            else:
                doc_id = store.create_document(conn, title.strip(), owner.strip())
                st.session_state.active_doc_id = doc_id
                st.success(f"Document '{title}' created.")
                st.rerun()

# ── Document list ─────────────────────────────────────────────────────────────
docs = store.list_documents(conn)

if not docs:
    st.info("No documents yet. Create one above to get started.")
else:
    st.subheader("Your Documents")

    STATUS_EMOJI = {"draft": "✏️", "in_review": "🔍", "ready": "✅"}

    for doc in docs:
        col_title, col_status, col_updated, col_open, col_delete = st.columns([4, 1.5, 2, 1, 1])

        with col_title:
            st.write(f"**{doc['title']}**")
            if doc.get("owner"):
                st.caption(f"Owner: {doc['owner']}")

        with col_status:
            emoji = STATUS_EMOJI.get(doc["status"], "❓")
            st.write(f"{emoji} {doc['status']}")

        with col_updated:
            updated = doc.get("updated_at", "")[:16].replace("T", " ")
            st.caption(updated)

        with col_open:
            if st.button("Open", key=f"open_{doc['id']}"):
                st.session_state.active_doc_id = doc["id"]
                st.success(f"Opened: {doc['title']}")
                st.rerun()

        with col_delete:
            if st.button("Delete", key=f"del_{doc['id']}", type="secondary"):
                store.delete_document(conn, doc["id"])
                if st.session_state.active_doc_id == doc["id"]:
                    st.session_state.active_doc_id = None
                st.rerun()

# Show currently active document
if st.session_state.get("active_doc_id"):
    st.divider()
    active = store.get_document(conn, st.session_state.active_doc_id)
    if active:
        st.success(f"Active document: **{active['title']}** — navigate using the sidebar to edit or review.")
