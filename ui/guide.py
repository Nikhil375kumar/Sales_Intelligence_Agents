"""Navigation shared by the guided demo screens."""

import streamlit as st

HOME = "Start here"
ADD = "1. Choose a file"
REVIEW = "2. Check and publish"
SEARCH = "3. Find material"
STEPS = (ADD, REVIEW, SEARCH)


def go(page, **values):
    st.session_state.update(page=page, **values)


def button(label, page, *, primary=False, **values):
    st.button(
        label,
        on_click=go,
        args=(page,),
        kwargs=values,
        type="primary" if primary else "secondary",
    )


def start(pending: int, published: int):
    st.caption("SALES INTELLIGENCE   /   QUICK TOUR")
    st.title("Help sales teams find past work")
    st.write(
        "Imagine a customer wants to prevent equipment failures. How can a salesperson find a useful presentation without knowing its filename?"
    )
    for col, step, role, description in zip(
        st.columns(3),
        STEPS,
        ("Agent 1", "Content manager", "Agent 2"),
        (
            "Choose a document or code folder. AI reads it and suggests a title, topic and audience.",
            "Check the suggestions against the source. Decide who can see the file and publish it.",
            "Ask a question in everyday language. See matching files and the passages that explain each match.",
        ),
    ):
        with col.container(border=True):
            st.badge(role, color="blue" if step != REVIEW else "orange")
            st.subheader(step)
            st.write(description)
    with st.container(border=True):
        st.subheader("Try it yourself")
        st.write(f"Published files: {published}    /    Waiting for review: {pending}")
        if pending:
            button("Continue reviewing", REVIEW, primary=True)
        else:
            button("Start with one file", ADD, primary=True)
        if published:
            button("Search already published files", SEARCH)
    st.caption(
        "You are the Content Manager in this demo. Open Demo roles in the sidebar to see what a salesperson can access."
    )


def progress(page):
    i = STEPS.index(page)
    labels = [f"**:green[{name}]**" if name == page else name for name in STEPS]
    st.markdown("   /   ".join(labels))
    st.caption(
        (
            "AGENT 1   /   Prepare a draft",
            "YOUR TURN   /   Verify the draft",
            "AGENT 2   /   Search published files",
        )[i]
    )
