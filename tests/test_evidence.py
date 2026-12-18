"""Regression checks for missing citations and incomplete results."""

from agent_1_ingestion.evidence import outcome_section, support


def test_results_across_pages():
    results = (
        "23% fewer roadside breakdowns in the 40,000-vehicle pilot fleet "
        "EUR 14M annual warranty cost avoided (projected at full rollout) "
        "Average fault detection lead time of 21 days before failure"
    )
    evidence = {
        "Page 1": "Case Study: Predictive Maintenance Results Outcome",
        "Page 2": f"Global Centre • Customer stories Page 2 {results} Technologies Kafka",
    }
    assert outcome_section(evidence) == (results, ["Page 2"])
    assert support("Predictive Maintenance", evidence)["source"] == "Page 1"
    assert support("Unverified prediction", evidence)["confidence"] is None


def test_slide_location_and_qualifiers():
    sources = {
        "Notes 1": "Audience: CIO, Head of Operations",
        "Slide 6": "Outcomes • 13% faster delivery (projected at rollout)",
        "Slide 8": "Technology: FastAPI, React",
    }
    assert outcome_section(sources) == (
        "13% faster delivery (projected at rollout)",
        ["Slide 6"],
    )
    assert support("CIO, Head of Operations", sources)["source"] == "Notes 1"
    assert support("FastAPI, Unknown", sources)["confidence"] == 0.5
    assert support("13% faster delivery achieved", sources)["confidence"] is None


def test_long_outputs_validate():
    from agent_1_ingestion.schemas import Extraction

    long_text = "A long result with context. " * 12
    values = dict.fromkeys(Extraction.model_fields, "")
    values["outcomes"] = long_text
    assert Extraction.model_validate(values).outcomes == long_text


def test_excerpt_budget_redistributes_short_sections():
    from agent_1_ingestion.metadata_generator import excerpts, EXCERPT_BUDGET

    for labels in [("Page 1", "Page 2"), ("Notes 1", "Slide 1")]:
        data = {labels[0]: "Intro", labels[1]: "x" * 5000}
        result = excerpts({"evidence": data})
        assert result[labels[0]] == "Intro"
        assert sum(map(len, result.values())) == EXCERPT_BUDGET


def test_repository_documentation_has_room():
    from agent_1_ingestion.metadata_generator import excerpts

    data = {"main.rs": "x" * 5000, "README.md": "y" * 5000}
    result = excerpts({"evidence": data})
    assert len(result["README.md"]) > len(result["main.rs"])


def test_visible_excerpt_contains_late_match():
    from agent_2_discovery.asset_cards import best_excerpt

    evidence = {"Page 1": "intro " * 150 + "warehouse logistics"}
    _, text = best_excerpt(evidence, {"warehouse", "logistics"})
    assert "warehouse logistics" in text
    assert text in evidence["Page 1"]


def test_readable_excerpt_with_code_specific_search():
    from agent_2_discovery.asset_cards import best_excerpt

    evidence = {
        "service.rs": "cargo tracking parse_event",
        "guide.md": "cargo tracking",
    }
    assert best_excerpt(evidence, {"cargo", "tracking"})[0] == "guide.md"
    assert best_excerpt(evidence, {"parse_event"})[0] == "service.rs"
