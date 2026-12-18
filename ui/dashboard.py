from collections import Counter
from pathlib import Path

import streamlit as st

from agent_1_ingestion.relationship_detector import catalog_links, change_link
from database.db_manager import catalog, withdraw
from shared.models import Link


def render(actor: str) -> None:
    st.title("File catalog")
    st.write(
        "Track files you have processed. Approved files are searchable by people with access."
    )
    rows = catalog(actor)
    counts = Counter(row["status"] for row in rows)
    for col, key in zip(st.columns(3), ["pending", "approved", "rejected"]):
        col.metric(key.title(), counts[key], border=True)
    if rows:
        st.dataframe(
            [
                {
                    "File": Path(row["path"]).name,
                    "Status": row["status"],
                    "Revision": row["revision"],
                    "Location": row["path"],
                }
                for row in rows
            ],
            hide_index=True,
        )
    else:
        st.info("Open Choose a file to create your first draft.")
    approved = {row["id"]: row for row in rows if row["status"] == "approved"}
    if approved:
        if len(approved) > 1:
            connections(actor, approved)
        with st.expander("Withdraw a publication"):
            chosen = st.selectbox(
                "Published source",
                list(approved),
                format_func=lambda k: approved[k]["path"],
            )
            st.caption(
                "Withdrawal immediately removes the result and its links. Force a fresh submission to review it again."
            )
            if st.button("Withdraw from search"):
                withdraw(actor, chosen, approved[chosen]["revision"])
                st.rerun()


def connections(actor, approved):
    st.subheader("Connect related files")
    st.caption(
        "Check each proposed connection before saving. Salespeople only see links to files they can access."
    )
    saved, proposed = catalog_links(actor)
    revisions = {k: v["revision"] for k, v in approved.items()}
    if not saved and not proposed:
        st.info("No connections found among published files.")
    for edge in sorted(proposed) + sorted(saved):
        source, relation, target = edge
        if source not in approved or target not in approved:
            continue
        add = edge in proposed
        with st.container(border=True):
            st.badge(
                "Suggested from a reference or shared engagement" if add else "Saved",
                color="orange" if add else "green",
            )
            st.text(
                f"{Path(approved[source]['path']).name} {relation.replace('_', ' ').lower()} {Path(approved[target]['path']).name}"
            )
            if st.button(
                "Save link" if add else "Remove link",
                key=str((edge, revisions[source], revisions[target], add)),
            ):
                change_link(
                    actor,
                    Link(source=source, relation=relation, target=target),
                    revisions,
                    add=add,
                )
                st.rerun()
