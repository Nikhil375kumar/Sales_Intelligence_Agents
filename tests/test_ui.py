from streamlit.testing.v1 import AppTest

from database import db_manager as db
from shared.permissions import users
from ui import guide


def test_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB", tmp_path / "empty.db")
    app = AppTest.from_file("../main.py", default_timeout=45).run()
    assert not app.exception
    manager = next(k for k, v in users().items() if "content-admins" in v["groups"])
    assert app.sidebar.selectbox[0].value == manager
    assert app.session_state.page == guide.HOME
    app.main.button[0].click().run()
    assert app.session_state.page == guide.ADD
    for name in (guide.HOME, *guide.STEPS, "View file catalog", "View evaluation"):
        next(b for b in app.sidebar.button if b.label == name).click().run()
        assert not app.exception and not app.error
    rep = next(k for k, v in users().items() if "content-admins" not in v["groups"])
    app.sidebar.selectbox[0].select(rep).run()
    assert not app.sidebar.button
    assert app.main.text_input[0].label == "What are you preparing for?"


def test_guided_publish(tmp_path, monkeypatch):
    from agent_1_ingestion import metadata_generator, workflow
    from agent_1_ingestion.schemas import Extraction

    for module in (db, workflow):
        monkeypatch.setattr(module, "DB", tmp_path / "demo.db")

    def extract(*args, retry_fields):
        assert retry_fields
        fields = dict.fromkeys(Extraction.model_fields, "")
        fields["title"] = "Example architecture"
        return Extraction(**fields)

    monkeypatch.setattr(metadata_generator, "ask", extract)
    app = AppTest.from_file("../main.py", default_timeout=45).run()
    app.main.button[0].click().run()
    app.main.button[0].click().run()
    assert not app.exception and not app.error
    assert app.session_state.page == guide.REVIEW
    next(b for b in app.main.selectbox if b.label.startswith("Who can")).select(
        "internal"
    ).run()
    next(b for b in app.main.button if b.label.startswith("Approve")).click().run()
    assert not app.exception and not app.error
    assert app.session_state.page == guide.SEARCH
    assert "Example architecture" in app.main.text_input[0].value


def test_evaluation_screen_uses_isolated_catalog(tmp_path, monkeypatch):
    from evaluation import report
    from ui import evaluation_page

    for module in (report, db, evaluation_page):
        monkeypatch.setattr(module, "DB", tmp_path / "empty.db")
    app = AppTest.from_file("../main.py", default_timeout=45).run()
    next(b for b in app.sidebar.button if b.label == "View evaluation").click().run()
    next(b for b in app.main.button if b.label == "Run evaluation").click().run()
    assert not app.exception and not app.error
    assert len(app.metric) == 3
    assert db.DB.with_suffix(".evaluation.json").exists()
