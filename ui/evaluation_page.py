"""Manager-only report. Reference answers stay inside evaluation."""

import json
from pathlib import Path

import streamlit as st

from config import DB, MODEL, PACK
from database.db_manager import catalog, connect
from evaluation.ingestion_evaluation import ids, normalized
from evaluation.report import generate, snapshot_id
from shared.permissions import admin

LABELS = {
    "industry": "Customer's industry",
    "persona": "Who the file is for",
    "asset_purpose": "What the file is for",
    "solution_area": "What solution it covers",
}


def percent(value):
    return "Not measured" if value is None else f"{value:.1%}"


def _example():
    """Show one real comparison from the current catalog to the manager."""
    gold = PACK / "gold"
    _, mapping = ids(gold)
    with connect() as con:
        files = {
            key: path
            for key, path in con.execute("SELECT id,path FROM assets ORDER BY path")
            if mapping.get(key)
        }
        if not files:
            return
        key = st.selectbox(
            "Choose a file to compare",
            list(files),
            format_func=lambda k: Path(files[k]).name,
        )
        row = con.execute("SELECT draft FROM assets WHERE id=?", (key,)).fetchone()
    if not row:
        return
    draft = json.loads(row[0])["business_context"]
    truth = json.loads(
        (gold / "metadata" / f"{mapping[key]}.json").read_text(encoding="utf8")
    )["business_context"]
    for field, label in LABELS.items():
        same = normalized(draft[field]) == normalized(truth[field])
        st.write(f"**{label}** - " + ("Same words" if same else "Different words"))
        for col, heading, value in zip(
            st.columns(2),
            ["AI suggested", "Assignment expected"],
            [draft[field], truth[field]],
        ):
            col.caption(heading)
            col.text(
                (", ".join(value) if isinstance(value, list) else value) or "Blank"
            )


def render(actor: str) -> None:
    admin(actor)
    st.title("Check the AI's work")
    st.write(
        "Compare the AI's answers with the assignment answer key. Your files stay unchanged."
    )
    approved = len(catalog(actor, "approved"))
    with st.container(border=True):
        mode = st.radio(
            "What would you like to check?",
            ["File details only", "Also test one search", "Also test all searches"],
            horizontal=True,
        )
        local = mode == "File details only"
        limit = 1 if mode == "Also test one search" else None
        if local:
            st.caption("Checks saved drafts on this computer. Uses no Groq requests.")
        else:
            st.warning(
                "Sends one sample question to Groq."
                if limit
                else "Sends all sample questions to Groq. Usually 25 requests."
            )
            if not approved:
                st.info("Publish a file before testing search.")
        if st.button(
            "Run evaluation", type="primary", disabled=not approved and not local
        ):
            with st.spinner("Checking answers..."):
                generate(limit=limit, ingestion_only=local)
        st.caption(
            "Running a check replaces the report below, including any previous search results."
        )
    path = DB.with_suffix(".evaluation.json")
    if not path.exists():
        st.info(
            "Choose File details only and click Run evaluation to see your first report."
        )
        return
    data = json.loads(path.read_text(encoding="utf8"))
    if data.get("snapshot") != snapshot_id() or data.get("query_model") not in (
        None,
        MODEL,
    ):
        st.warning(
            "The saved report may be out of date. Click Run evaluation to update it."
        )
        return
    metrics = data["ingestion"]
    count = metrics["drafts"]
    st.subheader("Did the AI describe the files correctly?")
    st.caption(
        f"Checked {count} of {data['expected']} assignment files. We compare the original drafts before your edits."
    )
    if count:
        with st.container(border=True):
            for field, label in LABELS.items():
                value = metrics["accuracy"].get(field)
                if value is not None:
                    hits = round(value * count)
                    st.progress(
                        float(value),
                        text=f"{label} - {hits} of {count} matched exactly",
                    )
            st.write(
                "An extra or missing word counts as a difference. A description can still be useful."
            )
        with st.expander("Show me what the AI wrote beside the expected answer"):
            _example()
    else:
        st.info("Choose a file and prepare a draft first. Then run this check again.")
    if data.get("retrieval"):
        _search(data)
    else:
        st.caption(
            "Search was skipped. Choose Also test one search above to try a sample question."
        )
    with st.expander("Detailed scores for file descriptions and links"):
        for field, value in metrics.get("word_f1", {}).items():
            st.text(f"{LABELS.get(field, field)} word overlap (F1)  {percent(value)}")
        for col, label, key in zip(
            st.columns(3),
            ["Fields edited", "Link precision", "Link recall"],
            ["edit_rate", "lineage_precision", "lineage_recall"],
        ):
            col.metric(label, percent(metrics.get(key)), border=True)
        st.caption(
            "Fields edited counts changes to the four details above. Precision measures how many saved links were correct. Recall measures how many expected links you saved across the entire assignment."
        )
        st.caption("Report saved " + data.get("evaluated_at", "at an unknown time"))


def _search(data):
    st.subheader("Did search find the right files?")
    run = data["retrieval"].get("full")
    if run:
        m = run["summary"]
        with st.container(border=True):
            st.write(
                f"**{m['completed']} of {run['scheduled']} sample questions completed** using the app's usual search."
            )
            if m["recall5"] is not None:
                st.write(
                    f"On average, the first five results included {percent(m['recall5'])} of the expected files. Unpublished files cannot appear."
                )
            if m.get("available_recall5") is not None:
                st.write(
                    f"Counting only expected files published and accessible to the test user, the first five found {percent(m['available_recall5'])} on average."
                )
                st.caption(
                    "Questions with no available expected file are excluded from this second score."
                )
            if m["leaks"]:
                st.error(f"Access violations detected: {m['leaks']}")
            elif m["completed"]:
                st.write("No access violations detected in completed searches.")
            if m["unverified"]:
                st.warning(
                    f"Access could not be verified for {m['unverified']} results."
                )
            if m["failures"]:
                st.warning(
                    "Some questions failed. Open the comparison below for details."
                )
        checked = [row for row in run["queries"] if "available_count" in row]
        if checked:
            with st.expander("Where did search miss files?"):
                st.caption(
                    "Each row follows one question. Unavailable includes unpublished or restricted files. The remaining columns show where available files dropped out."
                )
                st.dataframe(
                    [
                        {
                            "Question": row["query_id"],
                            "Expected": row["expected_count"],
                            "Unavailable": row["expected_count"]
                            - row["available_count"],
                            "Format filter": row["losses"].get("filtered", 0),
                            "Outside shortlist": row["losses"].get("candidates", 0),
                            "Relevance filter": row["losses"].get("relevant", 0),
                            "Grouping or rank": row["outside_top"],
                            "Found in top 5": row["hits"],
                        }
                        for row in checked
                    ],
                    hide_index=True,
                )
    with st.expander("Compare search methods and response times"):
        _methods(data)


def _methods(data):
    st.caption(f"Model / {data.get('query_model') or 'Unrecorded'}")
    rows = []
    for name, run in data["retrieval"].items():
        m = run["summary"]
        rows.append(
            {
                "Method": name,
                "Completed": f"{m['completed']} / {run['scheduled']}",
                "Ranking (nDCG@5)": percent(m["ndcg5"]),
                "Recall@5": percent(m["recall5"]),
                "Available recall@5": percent(m.get("available_recall5")),
                "Access violations": m["leaks"],
                "Unverified": m["unverified"],
                "Mean seconds": round(m["seconds"], 2)
                if m["seconds"] is not None
                else None,
            }
        )
        if m["failures"]:
            st.error(
                f"{name} has failed queries. Results cover completed searches only."
            )
    st.dataframe(rows, hide_index=True)
    st.caption(
        "Recall checks how many expected files appeared in the first five. Ranking rewards putting the most relevant files first. Full is the app's default method. No sample means the test could not measure that metric."
    )
