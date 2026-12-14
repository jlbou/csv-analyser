import hashlib
import os
import uuid

import streamlit as st
from ui import render_analysis, render_delete_page
from utils.handoff import HANDOFF_ENV_VAR, HandoffStore
from utils.loader import CSVLoadError, load_csv
from utils.usage import log_event

st.set_page_config(page_title="CSV Analyzer", layout="wide")


@st.cache_data(show_spinner="Reading file...")
def cached_load(source):
    """Cache by file content: interacting with the page no longer re-reads the CSV."""
    return load_csv(source)


def log_once(kind, key, **shape):
    """Count an event once per browser session (Streamlit reruns the script on every click)."""
    session = st.session_state.setdefault("usage_session", uuid.uuid4().hex[:12])
    logged = st.session_state.setdefault("usage_logged", set())
    if (kind, key) not in logged:
        logged.add((kind, key))
        log_event(kind, session, **shape)


@st.cache_resource
def _handoff_for(root):
    return HandoffStore(root) if root else None


def handoff_store():
    """The folder the upload bridge leaves files in (None when running without it)."""
    return _handoff_for(os.environ.get(HANDOFF_ENV_VAR))


def analyse_upload(content, file_name):
    """Load an uploaded file (from this page or the landing page) and show its analysis."""
    data_key = hashlib.sha256(content).hexdigest()
    try:
        loaded = cached_load(content)
    except CSVLoadError as e:
        log_once("upload_error", data_key, size_bytes=len(content))
        st.error(str(e))
        return
    log_once("upload", data_key, rows=loaded.df.shape[0], columns=loaded.df.shape[1], size_bytes=len(content))

    separator = "tab" if loaded.separator == "\t" else f"'{loaded.separator}'"
    st.success(f"File loaded. Detected separator: {separator}, encoding: {loaded.encoding}.")
    render_analysis(loaded.df, key_prefix="user", file_name=file_name, data_key=data_key)


if "delete" in st.query_params:  # opened from a share link's delete address
    render_delete_page(st.query_params.get("delete", ""), st.query_params.get("key", ""))
    st.stop()

# Sent here by the landing page's drop zone. The id stays in the address on purpose: it
# works once, so reloading the page explains that the file is gone instead of silently
# showing the demo. Reruns of this session (clicks) don't try to take it again.
file_id = st.query_params.get("file")
if file_id and st.session_state.get("dropped_id") != file_id:
    st.session_state["dropped_id"] = file_id
    store = handoff_store()
    dropped = store.take(file_id) if store else None
    if dropped:
        st.session_state["dropped"] = dropped
    else:
        st.session_state.pop("dropped", None)
        st.session_state["dropped_missing"] = True

st.title("CSV Analyzer") # Title
log_once("visit", "page")

if "dropped" in st.session_state:
    dropped = st.session_state["dropped"]
    st.header(dropped.name)
    st.caption("Analyzed in memory. The copy that waited for this page has been deleted. "
               "[Privacy](https://csv.jlbou.dev/privacy)")
    if st.button("Analyze another file"):
        del st.session_state["dropped"]
        st.query_params.clear()
        st.rerun()
    analyse_upload(dropped.content, dropped.name)
    st.stop()

if st.session_state.pop("dropped_missing", False):
    st.warning("This file is no longer here. A file dropped on the home page can be opened only "
               "once, and reloading the page counts as opening it again; unopened files are deleted "
               "after 5 minutes. "
               "[Drop it again on the home page](/) or upload it below, in “Try it yourself”.")

demo, user = st.tabs(["Demonstration", "Try it yourself"])

with demo: # DEMO
    try:
        loaded = cached_load("data/clients_purchases.csv")
    except CSVLoadError as e:
        st.error(str(e))
    else:
        render_analysis(loaded.df, key_prefix="demo", file_name="clients_purchases.csv",
                        data_key="demo:clients_purchases.csv")

with user: # USER
    st.header("Try it yourself")

    st.text("Upload any CSV with a header row. Separator, encoding and column types are detected automatically.")
    st.caption("Files are analyzed in memory and never stored. Only anonymous counts (rows, columns, size) "
               "are kept. [Privacy](https://csv.jlbou.dev/privacy)")

    uploaded_file = st.file_uploader("Upload your CSV file here (.csv, .tsv, .txt or .csv.gz).",
                                     type=["csv", "tsv", "txt", "gz"])
    if uploaded_file is not None:
        analyse_upload(uploaded_file.getvalue(), uploaded_file.name)
