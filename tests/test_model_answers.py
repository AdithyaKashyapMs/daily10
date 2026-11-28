"""Model answers for past exam questions: standard structure, diagrams, mnemonics, faculty review."""

import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from daily10 import generate, service
from tests.conftest import fresh_database, trusted_client
from tests.test_study import NOTES, FakeLLM

TODAY = date.today()
CSRF = {"X-Requested-With": "daily10"}
PAPER = ("1. Explain the necessary conditions for deadlock with a neat diagram. (10 Marks)\n"
         "2. What is a safe state in the Banker's algorithm? (5 Marks)")


def answer_json(notes: str, **over) -> dict:
    quote = " ".join(notes.split()[:10])
    data = {
        "introduction": "A deadlock is when processes wait on each other forever.",
        "diagrams": [
            {"kind": "cycle", "title": "Circular wait", "items": ["P1 holds R1", "P2 holds R2"], "draw_tip": "Two circles, two arrows"},
            {"kind": "hexagon", "items": ["x", "y"]},          # unknown kind: dropped
        ],
        "sections": [
            {"heading": "Mutual exclusion", "points": ["Only one process uses a resource at a time"]},
            {"heading": "Hold and wait", "points": ["A process holds one resource and waits for another"]},
            {"heading": "Broken", "points": []},               # no points: dropped
        ],
        "example": "Two processes each holding a printer and a scanner.",
        "conclusion": "All four must hold for a deadlock.",
        "marks_plan": [{"part": "Intro", "marks": 1}, {"part": "Diagram", "marks": 2}, {"part": "Points", "marks": 7}],
        "keywords": ["mutual exclusion", "hold and wait", "no preemption", "circular wait"],
        "mnemonic": {"phrase": "My Hen Never Cries", "stands_for": ["Mutual exclusion", "Hold and wait", "No preemption", "Circular wait"]},
        "evidence": [quote],
    }
    data.update(over)
    return data


class AnswerLLM:
    """Topic packs for generation prompts; model answers for model-answer prompts."""

    def __init__(self, **over):
        self.over, self.calls, self.pack = over, 0, FakeLLM()

    def invoke(self, prompt):
        if "model answer" not in prompt:
            return self.pack.invoke(prompt)
        self.calls += 1
        notes = prompt.split("NOTES:\n", 1)[1]

        class R:
            content = json.dumps(answer_json(notes, **self.over))
        return R()


@pytest.fixture(autouse=True)
def fresh_db():
    fresh_database()
    yield


def setup(paper=PAPER, year=2023):
    service.create_subject("cs501", "Operating Systems", "CSE", 5)
    service.add_notes("CS501", [("os_notes.pdf", NOTES * 3)])
    service.generate_questions("CS501", FakeLLM())
    service.add_past_paper("CS501", paper, year)


def student(enroll=True):
    st = service.register_student("Asha Rao")
    if enroll:
        service.enroll(st.code, "CS501", exam_date=TODAY + timedelta(days=60), start_date=TODAY)
    return st


# --- checks ------------------------------------------------------------------------------------

def test_mnemonic_must_match_the_initials():
    terms = ["Mutual exclusion", "Hold and wait", "No preemption", "Circular wait"]
    assert generate.mnemonic_ok(generate.Mnemonic(phrase="My Hen Never Cries", stands_for=terms))
    assert generate.mnemonic_ok(generate.Mnemonic(phrase="MHNC", stands_for=terms))
    assert generate.mnemonic_ok(generate.Mnemonic(phrase="My Hen Never Cries",
                                                  stands_for=["M - Mutual exclusion", "H - Hold and wait", "N: No preemption", "C = Circular wait"]))
    assert not generate.mnemonic_ok(generate.Mnemonic(phrase="Many Happy New Years", stands_for=terms))
    assert not generate.mnemonic_ok(generate.Mnemonic(phrase="Hi", stands_for=["Hello"]))


def test_generated_answer_drops_bad_parts_and_notes_them_for_faculty():
    notes = NOTES
    llm = AnswerLLM(mnemonic={"phrase": "Many Happy New Years", "stands_for": ["Mutual exclusion", "Hold and wait", "No preemption", "Circular wait"]},
                    evidence=["quantum computers break deadlocks instantly", " ".join(notes.split()[:10])],
                    marks_plan=[{"part": "All", "marks": 3}])
    answer, check = generate.generate_model_answer("Explain deadlock.", notes, llm, 10)
    assert [d.kind for d in answer.diagrams] == ["cycle"]
    assert [s.heading for s in answer.sections] == ["Mutual exclusion", "Hold and wait"]
    assert answer.mnemonic is None and "mnemonic" in check
    assert "1 of 2 quotes" in check
    assert sum(p.marks for p in answer.marks_plan) == 10            # fixed to add up to the marks


def test_an_answer_without_structure_is_refused():
    with pytest.raises(ValueError):
        generate.generate_model_answer("Explain deadlock.", NOTES, AnswerLLM(sections=[{"heading": "Only", "points": ["one"]}]), 10)


# --- service ------------------------------------------------------------------------------------

def test_students_see_model_answers_only_after_faculty_approve():
    setup()
    st = student()
    stats = service.generate_model_answers("CS501", AnswerLLM())
    assert stats["model_answers"] == 2

    listing = service.past_papers(st.code)[0]["questions"]
    assert {q["marks"] for q in listing} == {10, 5} and not any(q["has_answer"] for q in listing)
    ten = next(q for q in listing if q["marks"] == 10)
    page = service.past_paper(st.code, ten["id"])
    assert page["answer"] is None and page["pending"] is True and page["words"] == 400

    service.review_model_answer(ten["id"], "approved")
    page = service.past_paper(st.code, ten["id"])
    assert page["answer"]["mnemonic"]["phrase"] == "My Hen Never Cries"
    assert page["answer"]["diagrams"][0]["kind"] == "cycle"

    saved = service.save_outline(st.code, ten["id"], "mutual exclusion, hold and wait")
    assert saved["model_answer"]["introduction"] and saved["marks"] == 10
    assert next(q for q in service.past_papers(st.code)[0]["questions"] if q["id"] == ten["id"])["written"]


def test_the_same_question_in_another_year_is_answered_once_and_approved_together():
    setup()
    service.add_past_paper("CS501", "1. Explain the necessary conditions for deadlock with a neat diagram. (10 Marks)", 2024)
    llm = AnswerLLM()
    stats = service.generate_model_answers("CS501", llm)
    assert llm.calls == 2 and stats["reused"] == 1

    st = student()
    entry = next(q for q in service.past_papers(st.code)[0]["questions"] if q["marks"] == 10)
    assert entry["years"] == [2024, 2023] and entry["asked"] == 2
    service.review_model_answer(entry["id"], "approved")
    tens = [a for a in service.list_model_answers("CS501") if a["marks"] == 10]
    assert len(tens) == 1 and tens[0]["asked"] == 2 and tens[0]["status"] == "approved"


def test_faculty_edits_are_checked_and_other_subjects_stay_private():
    setup()
    service.generate_model_answers("CS501", AnswerLLM())
    pid = service.list_model_answers("CS501", "draft")[0]["id"]
    edited = service.list_model_answers("CS501")[0]["answer"] | {"introduction": "Edited by faculty."}
    assert service.review_model_answer(pid, "approved", edited)["answer"]["introduction"] == "Edited by faculty."
    bad = edited | {"mnemonic": {"phrase": "Wrong Letters", "stands_for": ["Mutual exclusion", "Hold and wait"]}}
    with pytest.raises(ValueError):
        service.review_model_answer(pid, "approved", bad)

    outsider = student(enroll=False)
    with pytest.raises(service.NotFound):
        service.past_paper(outsider.code, pid)


# --- API ------------------------------------------------------------------------------------------

def test_api_model_answers(monkeypatch):
    from daily10 import llm as llm_module, main

    setup()
    monkeypatch.setattr(llm_module, "get_json_llm", lambda *a, **k: AnswerLLM())
    c = trusted_client(monkeypatch)
    assert c.post("/study/subjects/CS501/model-answers/generate").json()["model_answers"] == 2
    drafts = c.get("/study/subjects/CS501/model-answers?status=draft").json()
    pid = drafts[0]["id"]
    assert c.post(f"/study/past-questions/{pid}/model-answer", json={"status": "approved"}).json()["status"] == "approved"
    assert c.post(f"/study/past-questions/{pid}/model-answer",
                  json={"status": "approved", "answer": {"introduction": "x"}}).status_code == 422
    assert c.post(f"/study/past-questions/{pid}/model-answer/regenerate").json()["status"] == "draft"

    c.post("/study/students/auth/register", json={"email": "asha@x.in", "name": "Asha", "password": "a-good-password"})
    c.post("/study/students/me/join", json={"invite_code": service.invite_code("CS501"), "exam_date": str(TODAY + timedelta(days=60))}, headers=CSRF)
    papers = c.get("/study/students/me/past-papers").json()
    assert papers[0]["code"] == "CS501" and len(papers[0]["questions"]) == 2
    assert c.get(f"/study/students/me/past-papers/{pid}").json()["pending"] is True
    assert c.get("/study/students/me/past-papers/99999").status_code == 404
