import streamlit as st

from agent_2_discovery.workflow import search


def render(actor: str) -> None:
    st.title("Find material for a customer meeting")
    st.write(
        "Describe the customer and their problem. We search approved files you can access and show the original passages behind each match."
    )
    key = f"question-{actor}"
    if title := st.session_state.pop("published_title", None):
        st.session_state[key] = f"What do we have about {title}?"
    with st.form("search-" + actor):
        query = st.text_input(
            "What are you preparing for?",
            placeholder="For example, how can a car maker predict breakdowns using sensors?",
            key=key,
        )
        submit = st.form_submit_button("Search catalog", type="primary")
    if not submit:
        st.caption("You can use your own words. You do not need a filename.")
        return
    if not query.strip():
        st.warning("Enter a question to start searching.")
        return
    with st.spinner("Understanding your question and ranking permitted files..."):
        result = search(actor, query)
    with st.expander("How did the AI understand my question?"):
        for field, value in result["filters"].items():
            if value:
                st.text(f"{field.replace('_', ' ').title()}: {value}")
        st.caption(
            "Search combines keywords, meaning and file details. Access rules apply before ranking."
        )
    if result["no_match"]:
        st.warning(
            "No suitable file is available to you. We recorded the missing request. Try a broader topic."
        )
        if result["partial"]:
            st.subheader("Possible alternatives")
    else:
        st.subheader(f"Matching files ({len(result['results'])})")
    for card in result["results"] + result["partial"]:
        with st.container(border=True):
            st.caption(
                " / ".join(
                    str(card[k]).replace("_", " ").upper()
                    for k in ("kind", "access", "status")
                )
            )
            st.subheader(card["title"])
            if card["access"] == "internal":
                st.caption("Use for internal preparation only.")
            if card.get("problem"):
                st.write("**Customer need**")
                st.text(card["problem"])
            for field, label in (("solution", "Topic"), ("audience", "Audience")):
                if card.get(field):
                    st.text(f"{label}: {card[field]}")
            st.write("**Why this matched**")
            reasons = [r for r in card["why"] if not r.startswith("cosine ")]
            st.text(" / ".join(reasons) or "Similar meaning to your question")
            if card["kind"] == "repo":
                with st.expander("See the original repository excerpt"):
                    st.text(card["evidence"])
            else:
                st.write("**From the original file**")
                st.text(card["evidence"])
            if card["related"]:
                st.write("**Related files you can access**")
                for link in card["related"]:
                    first, second = (
                        (card["title"], link["title"])
                        if link["outgoing"]
                        else (link["title"], card["title"])
                    )
                    st.text(
                        f"{first} {link['relation'].replace('_', ' ').lower()} {second}"
                    )
            with st.expander("File location and ranking details"):
                st.text(card["location"])
                if card["similarity"] is not None:
                    st.caption(
                        f"Similarity {card['similarity']:.3f} measures closeness in meaning. It is not a confidence percentage."
                    )
