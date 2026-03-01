"""BRS Review Tool — Streamlit entry point."""
import streamlit as st

st.set_page_config(
    page_title="BRS Review Tool",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)

from brs.config import load_config
from brs.database import get_connection, create_tables


@st.cache_resource
def _init():
    cfg = load_config()
    conn = get_connection(cfg.database_path)
    create_tables(conn)
    return cfg, conn


cfg, conn = _init()

# Store in session state for access by all pages
if "cfg" not in st.session_state:
    st.session_state.cfg = cfg
if "conn" not in st.session_state:
    st.session_state.conn = conn
if "active_doc_id" not in st.session_state:
    st.session_state.active_doc_id = None
if "show_preview" not in st.session_state:
    st.session_state.show_preview = True

st.title("📋 BRS Review Tool")
st.markdown(
    """
Welcome to the **Business Requirements Specification Review Tool**.

Use the sidebar to navigate:
- **Home** — create or open a BRS document
- **Draft** — enter your initial requirement narrative
- **Editor** — review and edit BRS sections
- **Review** — run the AI review pipeline
- **Traceability** — view FR → AC → Ticket coverage
- **Export** — download your BRS and DevOps ticket pack
"""
)

if st.session_state.active_doc_id:
    from brs import store
    doc = store.get_document(st.session_state.conn, st.session_state.active_doc_id)
    if doc:
        st.info(f"Active document: **{doc['title']}** (status: {doc['status']})")

with st.sidebar:
    st.divider()
    st.session_state.show_preview = st.toggle(
        "Show Preview",
        value=st.session_state.show_preview,
        help="Show a live preview of the BRS document alongside the editor.",
    )
