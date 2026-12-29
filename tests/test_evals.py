"""The eval runner's own plumbing, with the fake model: no network, no cost."""
from app.agent import FakeModelClient
from evals import run as evals_run


def test_case_history_reaches_the_model_as_earlier_turns(client):
    fake = FakeModelClient()
    case = {"id": "t", "input": "Do you have airplane tickets?",
            "history": [{"role": "user", "content": "how much does vanilla cost?"},
                        {"role": "assistant", "content": "We usually pay $89 per litre to Madagascar Vanilla Co."}]}
    result = evals_run.run_case(case, fake)
    sent = fake.last_messages
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert sent[0]["content"] == "how much does vanilla cost?"
    assert "Madagascar Vanilla Co." in sent[1]["content"]
    assert sent[2]["content"][-1]["text"] == "Do you have airplane tickets?"
    assert result["status"] == "ok"


def test_case_without_history_is_a_single_turn(client):
    fake = FakeModelClient()
    evals_run.run_case({"id": "t", "input": "Revenue by category in 2026"}, fake)
    assert [m["role"] for m in fake.last_messages] == ["user"]


def test_cases_file_uses_only_the_storylab_tools():
    import yaml

    from app.tools.registry import TOOL_NAMES

    cases = yaml.safe_load((evals_run.HERE / "cases.yaml").read_text(encoding="utf-8"))
    assert len(cases) >= 12 and len({c["id"] for c in cases}) == len(cases)
    for c in cases:
        exp = c.get("expect", {})
        assert set(exp.get("tools_called", [])) | set(exp.get("tools_not_called", [])) <= TOOL_NAMES, c["id"]


def test_lead_grading():
    case = {"expect": {"lead": {"status": "needs_a_look", "phone": None}, "tools_called": ["log_lead"]}}
    good = {"answer": "", "tools": ["log_lead"], "status": "ok",
            "leads": [{"contact_name": "x", "business": None, "service": None, "phone": None, "budget": None,
                       "status": "needs_a_look", "hot": False, "source_ref": "img_1"}]}
    assert evals_run.grade_facts(case, good) == []
    bad = {**good, "leads": [{**good["leads"][0], "phone": "0521234567", "status": "new"}]}
    assert len(evals_run.grade_facts(case, bad)) == 2
