from pathlib import Path

import streamlit as st

from agent_1_ingestion.crawler import paths
from agent_1_ingestion.workflow import ingest
from config import CORPUS
from database.db_manager import catalog
from shared.permissions import admin
from ui import guide


def render(actor: str) -> None:
    admin(actor)
    st.title("Choose a file for AI to read")
    st.write(
        "These files came with your assignment. Choose one to see how AI describes it. You can edit the draft before anyone can search it."
    )
    sources = [p.relative_to(CORPUS.resolve()).as_posix() for p in paths()]
    states = {Path(r["path"]).as_posix(): r["status"] for r in catalog(actor)}
    sources.sort(key=lambda path: path in states)
    batch = st.toggle("Process several files", help="For a first demo, leave this off.")
    mode = (
        st.radio(
            "Choose a group", ["Folder or engagement", "All files"], horizontal=True
        )
        if batch
        else "Single"
    )
    if not batch:
        if not sources:
            st.warning("No source files found. Check SIA_PACK_DIR.")
            return

        def describe(path):
            state = states.get(path, "new")
            return f"{Path(path).name}  /  {state}"

        source = st.selectbox(
            f"Choose from {len(sources)} files and code folders",
            sources,
            format_func=describe,
        )
        st.caption(source)
        if states.get(source) == "approved":
            st.info(
                "Already published. You can search for this now. Choose a file marked new to try extraction."
            )
            guide.button("Search published files", guide.SEARCH)
    elif mode == "Folder or engagement":
        source = st.text_input(
            "Enter a folder, repository URL or engagement reference",
            help="An engagement reference groups work for one customer project.",
        ).strip()
    else:
        source = ""
        st.warning(
            f"This checks all {len(sources)} sources. New and changed files use Groq quota. Missing files may be withdrawn."
        )
    with st.expander("Advanced options"):
        force = st.checkbox(
            "Replace existing drafts and withdraw selected publications for fresh review",
            key=f"force-{mode}-{source}",
        )
    if st.button(
        "Prepare drafts" if batch else "Prepare draft",
        type="primary",
        disabled=not source and mode != "All files",
    ):
        with st.spinner(
            "Checking files and asking Groq to describe new or changed content..."
        ):
            results = ingest(actor, source, force)
        errors = [
            f"{r['path']} - {r['error']}" for r in results if r["status"] == "error"
        ]
        pending = {r["id"] for r in catalog(actor, "pending")}
        drafts = [r["id"] for r in results if r.get("id") in pending]
        if drafts:
            guide.go(
                guide.REVIEW,
                chosen_draft=drafts[0],
                scan_errors=errors,
                notice=f"Ready for review ({len(drafts)}). Check the suggestions below.",
            )
            st.rerun()
        for error in errors:
            st.error(error)
        if not errors:
            st.info(
                "No drafts waiting from this selection. Open the catalog to check file status."
            )
            guide.button("Open catalog", "Catalog")
