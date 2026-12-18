"""Launch both agents in one local Streamlit workspace."""

import subprocess
import sys
from pathlib import Path

from config import MODEL, groq_api_key
from shared.llm import GroqError


def launch() -> None:
    try:
        groq_api_key()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    raise SystemExit(
        subprocess.call(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(Path(__file__).resolve()),
                "--server.address=127.0.0.1",
                "--browser.gatherUsageStats=false",
            ],
        )
    )


def workspace() -> None:
    import streamlit as st

    from database.db_manager import catalog, initialize
    from shared.permissions import groups, users
    from ui import (
        dashboard,
        discovery_page,
        evaluation_page,
        guide,
        ingestion_page,
        review_page,
    )

    st.set_page_config(page_title="Sales Intelligence", layout="wide")
    initialize()
    directory = users()
    managers = [k for k in directory if "content-admins" in groups(k)]
    with st.sidebar:
        st.title("Sales Intelligence")
        with st.expander("Demo roles"):
            st.write(
                "These fictional employees have different permissions. The manager publishes files. Salespeople can only search what they are allowed to see."
            )
            actor = st.selectbox(
                "View as",
                managers + [k for k in directory if k not in managers],
                format_func=lambda k: directory[k]["name"],
            )
        manager = "content-admins" in groups(actor)
        st.caption(
            f"{directory[actor]['name']} / {directory[actor]['role']}"
            if not manager
            else "Content Manager"
        )
        if st.session_state.get("active_actor") != actor:
            st.session_state.active_actor = actor
            guide.go(guide.HOME if manager else guide.SEARCH)
            for item in ("chosen_draft", "published_title", "notice", "scan_errors"):
                st.session_state.pop(item, None)
        pages = {guide.SEARCH: discovery_page}
        if manager:
            pages.update(
                {
                    guide.ADD: ingestion_page,
                    guide.REVIEW: review_page,
                    "Catalog": dashboard,
                    "Evaluation": evaluation_page,
                }
            )
            rows = catalog(actor)
            pending = sum(r["status"] == "pending" for r in rows)
            published = sum(r["status"] == "approved" for r in rows)
            st.caption(f"{pending} awaiting review / {published} published")
            for name in (guide.HOME, *guide.STEPS):
                st.button(
                    name,
                    key="nav-" + name,
                    width="stretch",
                    type="primary" if name == st.session_state.page else "tertiary",
                    on_click=guide.go,
                    args=(name,),
                )
            with st.expander("Manager tools"):
                guide.button("View file catalog", "Catalog")
                guide.button("View evaluation", "Evaluation")
        else:
            st.write(
                "You can search approved material. Switch back to Content Manager to add files."
            )
        st.divider()
        st.caption(
            "Groq receives file excerpts and search questions. Use permitted demo data only."
        )
        st.caption(f"Model / {MODEL}")
    section = st.session_state.page if manager else guide.SEARCH
    if section == guide.HOME:
        guide.start(pending, published)
        return
    if manager and section in guide.STEPS:
        guide.progress(section)
    if message := st.session_state.pop("notice", None):
        st.success(message)
    for error in st.session_state.pop("scan_errors", []):
        st.error(error)
    if manager and section == guide.SEARCH and not published:
        st.title("Your search library is empty")
        st.write("Publish a file before trying a search.")
        guide.button(
            "Review a draft" if pending else "Choose a file",
            guide.REVIEW if pending else guide.ADD,
            primary=True,
        )
        return
    try:
        pages[section].render(actor)
    except GroqError as exc:
        st.error(str(exc))
    except Exception as exc:  # noqa: BLE001 - sanitize failures for sales users
        st.error(
            str(exc)
            if manager
            else "Search failed. Ask the manager to check the Groq connection and catalog."
        )


if __name__ == "__main__":
    from streamlit.runtime.scriptrunner import get_script_run_ctx

    if get_script_run_ctx(suppress_warning=True) is None:
        launch()
    else:
        workspace()
