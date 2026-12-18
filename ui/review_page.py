from pathlib import Path

import streamlit as st

from agent_1_ingestion.human_review import editable
from agent_1_ingestion.relationship_detector import suggest
from agent_1_ingestion.workflow import decide
from database.db_manager import catalog, get
from shared.permissions import users
from ui import guide


def render(actor: str) -> None:
    st.title("Review before publishing")
    rows = catalog(actor)
    queue = {r["id"]: r for r in rows if r["status"] == "pending"}
    if not queue:
        st.info("All caught up. Prepare a new draft or search published files.")
        guide.button("Choose another file", guide.ADD)
        if any(r["status"] == "approved" for r in rows):
            guide.button("Search published files", guide.SEARCH)
        return
    selected = st.session_state.pop("chosen_draft", None)
    if selected in queue:
        st.session_state.review_selection = selected
    key = (
        next(iter(queue))
        if len(queue) == 1
        else st.selectbox(
            "Draft to review",
            list(queue),
            key="review_selection",
            format_func=lambda k: Path(queue[k]["path"]).name,
        )
    )
    row = get(actor, key)
    draft = row["draft"]
    prefix = f"{key}-{row['revision']}"
    proposals = suggest(draft)
    form = editable(draft)
    common = form["common"]
    context = form["business_context"]
    st.caption(
        f"{Path(row['path']).name} / {draft.get('extraction_model', 'Earlier draft')}"
    )
    st.subheader(common["title"] or common["file_name"])
    st.write(
        "Check the summary, correct any mistakes and choose who can find this file."
    )
    with st.container(border=True):
        for col, field, label in zip(
            st.columns(3),
            ("industry", "solution_area", "persona"),
            ("Industry", "Solution", "Audience"),
        ):
            col.caption(label)
            col.text(context.get(field) or "Unknown")
        for field in (
            "asset_purpose",
            "customer",
            "business_problem",
            "outcomes",
            "technology",
        ):
            if context.get(field):
                st.caption(field.replace("_", " ").title())
                st.text(context[field])
    with st.expander("Check the original text"):
        for name, text in draft["evidence"].items():
            st.caption(name)
            st.text(text)
    with st.expander("File details and evidence scores"):
        st.caption(
            "Coverage measures matching words. It cannot establish that the suggested meaning is correct."
        )
        for block in ("common", "business_context", "asset_specific"):
            for field, value in draft[block].items():
                signal = draft["signals"].get(field, {})
                score = signal.get("confidence")
                support = f"{score:.0%}" if score is not None else "Unverified"
                if isinstance(value, list):
                    value = ", ".join(map(str, value))
                if field not in ("allowed_groups", "access_level"):
                    st.text(
                        f"{field.replace('_', ' ').title()} : {value if value != '' else '-'}"
                    )
                    st.caption(f"{support} / {signal.get('source', '')}")
    if any(sig.get("conflict") for sig in draft["signals"].values()):
        st.warning("Check the proposed purpose against the source type.")
    common["access_level"] = st.selectbox(
        "Who can access this file?",
        ["", "public", "internal", "client_confidential"],
        format_func={
            "": "Choose an access level",
            "public": "Public - cleared for sharing",
            "internal": "Internal - employees only",
            "client_confidential": "Confidential - managers and selected groups",
        }.__getitem__,
        key=prefix + "-access",
    )
    common["allowed_groups"] = []
    if common["access_level"] == "client_confidential":
        common["allowed_groups"] = st.multiselect(
            "Additional groups",
            sorted(
                {
                    g
                    for u in users().values()
                    for g in u["groups"].split(";")
                    if g and g != "content-admins"
                }
            ),
            key=prefix + "-groups",
        )
        st.caption("Leave empty for managers only.")
    if not common["access_level"]:
        st.caption("Select an access level to enable approval.")
    with st.form(prefix, enter_to_submit=False):
        with st.expander("Edit suggested details", expanded=not bool(common["title"])):
            st.caption(
                "Edits are saved on approval. Switching files discards unsaved changes."
            )
            for block in ("common", "business_context", "asset_specific"):
                for field, value in form[block].items():
                    if field in {
                        "access_level",
                        "allowed_groups",
                        "asset_id",
                        "asset_type",
                        "location",
                        "file_name",
                    }:
                        continue
                    label = field.replace("_", " ").title()
                    widget = f"{prefix}-{block}-{field}"
                    if field == "status":
                        value = st.selectbox(
                            "Lifecycle", ["current", "superseded"], key=widget
                        )
                    elif isinstance(value, str):
                        editor = st.text_area if len(value) > 65 else st.text_input
                        value = editor(label, value, key=widget)
                    elif isinstance(value, bool):
                        value = st.checkbox(label, value, key=widget)
                    elif isinstance(value, int):
                        value = st.number_input(
                            label, min_value=0, value=value, key=widget
                        )
                    elif isinstance(value, list):
                        lines = st.text_area(
                            label + " (one per line)",
                            "\n".join(map(str, value)),
                            key=widget,
                        )
                        value = [
                            line.strip() for line in lines.splitlines() if line.strip()
                        ]
                        if field == "ocr_pages" and all(v.isdecimal() for v in value):
                            value = list(map(int, value))
                    form[block][field] = value
        files = {r["id"]: Path(r["path"]).name for r in rows}
        links = []
        undecided = False
        if proposals:
            st.subheader("Which files belong together?")
            st.write(
                "Confirm each suggestion. A saved link helps salespeople find related work they can access."
            )
        for link in proposals:
            relation = link["relation"].replace("_", " ").lower()
            label = f"{files[link['source']]} {relation} {files[link['target']]}"
            answer = st.radio(
                label,
                ["Save link", "Skip link"],
                index=None,
                horizontal=True,
                key=f"{prefix}-{link['source']}-{link['target']}",
            )
            if answer == "Save link":
                links.append(link)
            elif answer is None:
                undecided = True
        st.caption("Publishing makes this file searchable for the people you selected.")
        approve = st.form_submit_button(
            "Approve and publish", type="primary", disabled=not common["access_level"]
        )
        reject = st.form_submit_button("Reject draft")
    if approve or reject:
        if approve and not common["access_level"]:
            st.warning("Choose who can access this file above.")
            return
        if approve and undecided:
            st.warning("Choose Save link or Skip link for each connection.")
            return
        if approve and any(
            not isinstance(v, int) for v in form["asset_specific"].get("ocr_pages", [])
        ):
            st.warning("Enter one number per OCR page.")
            return
        form.update(action="approve" if approve else "reject", links=links)
        decide(actor, key, row["revision"], form)
        if approve:
            guide.go(
                guide.SEARCH,
                notice=f"Published {files[key]}. Saved links: {len(links)}. Try the suggested search below.",
                published_title=common["title"],
            )
        else:
            guide.go(
                guide.REVIEW,
                notice=f"Rejected {files[key]}. It is excluded from search.",
            )
        st.rerun()
