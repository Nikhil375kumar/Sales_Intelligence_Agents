from shared.llm import ask
from shared.utils import words

# Explicit format vocabulary validates constraints, independent of the catalog.
FORMATS = {
    "deck": {
        "deck",
        "decks",
        "pptx",
        "slides",
        "presentation",
        "presentations",
        "pitch",
        "pitches",
    },
    "repo": {
        "repo",
        "repos",
        "repository",
        "repositories",
        "code",
        "accelerator",
        "accelerators",
    },
    "pdf": {"document", "documents", "pdf", "pdfs"},
}
from .prompts import SYSTEM
from .schemas import Intent


def understand(query: str) -> Intent:
    if not query.strip() or len(query) > 800:
        raise ValueError("Enter 1–800 characters")
    return validate_filters(query, ask(SYSTEM, query, Intent))


def validate_filters(query: str, parsed: Intent) -> Intent:
    """Do not let inferred constraints exclude formats the user never requested."""
    if parsed.required_type and not (FORMATS[parsed.required_type] & words(query)):
        parsed.required_type = ""
    # An activity such as "meeting" may be present verbatim but is not a restriction.
    if parsed.required_purpose.casefold() not in query.casefold() or not words(
        query
    ).intersection({"only", "exclusively", "strictly"}):
        parsed.required_purpose = ""
    return parsed
