"""Courses that start from a syllabus: daily topics from its units, AI-written notes, a second
model before questions on them go live, and course-specific marks (e.g. 6, 8 and 10)."""

import json
from datetime import date, timedelta

import pytest

from daily10 import generate, service
from tests.conftest import fresh_database, trusted_client
from tests.test_study import FakeLLM

SYLLABUS = """21CIPC701 DATA MINING - THEORY
COURSE OBJECTIVES: 1. Understand the principles of Data warehousing and data mining.
UNIT I: INTRODUCTION TO DATA MINING 10 Hours
Importance of Data Mining, Data Mining Functionalities, Data Cleaning.
UNIT III: CLASSIFICATION AND PREDICTION 10 Hours
Decision Tree Induction, Bayesian classification.
CO-GA MAPPING | CO1 | H |
TEXT BOOKS: 1. Jiawei Han and Micheline Kamber, Data Mining, Concepts and Techniques."""

READ = {"course": "Data Mining", "books": ["Han and Kamber, Data Mining: Concepts and Techniques"],
        "units": [{"title": "Unit I: Introduction to Data Mining",
                   "topics": ["Importance of Data Mining", "Data Mining Functionalities", "Data Cleaning"]},
                  {"title": "Unit III: Classification and Prediction",
                   "topics": ["Decision Tree Induction", "Bayesian Classification"]},
                  {"title": "CO-GA mapping", "topics": []}]}


class Reply:
    def __init__(self, data):
        self.content = json.dumps(data)


class CourseLLM:
    """Reads the syllabus, writes notes per topic, then makes the usual question pack."""

    def __init__(self):
        self.calls = {"syllabus": 0, "notes": 0, "pack": 0}
        self.pack = FakeLLM()

    def invoke(self, prompt):
        if "Turn its CONTENT into daily study topics" in prompt:
            self.calls["syllabus"] += 1
            return Reply(READ)
        if prompt.startswith("You are writing study notes"):
            self.calls["notes"] += 1
            topic = prompt.split("Topic: ", 1)[1].split("\n", 1)[0]
            return Reply({"notes": f"{topic} is a core idea in data mining. " * 12 + "Diagram: a flow of the steps."})
        self.calls["pack"] += 1
        return self.pack.invoke(prompt)


class Judge:
    def __init__(self, agree=True):
        self.agree, self.calls = agree, 0

    def invoke(self, prompt):
        self.calls += 1
        return Reply({"answerable_from_notes": True, "rubric_correct": self.agree, "rubric_complete": True,
                      "clear": True, "note": "" if self.agree else "the second point is wrong"})


@pytest.fixture(autouse=True)
def fresh_db(monkeypatch):
    fresh_database()
    monkeypatch.setenv("STUDY_AUTO_PUBLISH", "1")       # the default in real use: checked questions go live
    yield


def test_a_syllabus_becomes_daily_topics_without_the_admin_parts():
    service.create_subject("dm", "Data Mining")
    out = service.add_syllabus("DM", SYLLABUS, CourseLLM())
    assert out == {"units": 2, "topics_added": 5, "next": out["next"]}      # the empty "unit" is dropped
    topics = service.topic_overview("DM")
    assert [t["title"] for t in topics] == ["Importance of Data Mining", "Data Mining Functionalities",
                                            "Data Cleaning", "Decision Tree Induction", "Bayesian Classification"]
    assert topics[3]["unit"] == "Unit III: Classification and Prediction"
    assert all(t["ai_notes"] and not t["has_notes"] for t in topics)
    assert service.get_subject("DM").syllabus["books"]


def test_notes_are_written_and_questions_wait_for_a_second_model():
    service.create_subject("dm", "Data Mining")
    llm = CourseLLM()
    service.add_syllabus("DM", SYLLABUS, llm)

    held = service.generate_questions("DM", llm, limit=1)               # no judge: nothing reaches students
    assert held["notes_written"] == 1 and held["held_for_check"] == 4 and held["published"] == 0
    assert all(q["status"] == "draft" for q in service.list_questions("DM"))
    assert service.topic_overview("DM")[0]["awaiting_check"] == 4

    judge = Judge()
    checked = service.check_questions("DM", judge)                      # run_ai_check: agreed ones go live
    assert checked["passed"] == 4 and judge.calls == 4
    assert {q["status"] for q in service.list_questions("DM")} == {"approved"}

    # With a judge during generation, the check happens straight away; a disagreement stays a draft.
    out = service.generate_questions("DM", llm, limit=1, judge_llm=Judge(agree=False))
    assert out["published"] == 0 and out["held_for_check"] == 0
    flagged = [q for q in service.list_questions("DM") if q["topic_id"] == service.topic_overview("DM")[1]["id"]]
    assert flagged and all(q["status"] == "draft" and "second point is wrong" in q["status_reason"] for q in flagged)
    assert llm.calls["notes"] == 2                                       # notes written once per topic


def test_ai_notes_are_labelled_for_students():
    service.create_subject("dm", "Data Mining")
    llm = CourseLLM()
    service.add_syllabus("DM", SYLLABUS, llm)
    service.generate_questions("DM", llm, limit=1, judge_llm=Judge())
    st = service.register_student("Asha")
    service.enroll(st.code, "DM", exam_date=date.today() + timedelta(days=60), start_date=date.today())
    card = service.today_session(st.code)["card"]
    assert card["ai_notes"] is True and card["title"] == "Importance of Data Mining"
    assert service.student_topic(st.code, card["topic_id"])["ai_notes"] is True


def test_course_marks_set_the_questions_marks_and_levels():
    assert generate.course_marks([10, 6, 8, 8]) == (6, 8, 10) and generate.course_marks([]) == (2, 5, 10)
    assert [generate.level_for(m, (6, 8, 10)) for m in (6, 8, 10)] == ["warmup", "core", "exam"]
    q = generate.checked_question({"question": "Explain KNN.", "marks": 7, "model_answer": "...",
                                   "rubric": [{"point": "p", "marks": 7, "evidence": "e"}]}, [6, 8, 10])
    assert q.marks == 6 and sum(p.marks for p in q.rubric) == 6 and q.level == "warmup"

    service.create_subject("dm", "Data Mining")
    service.set_question_marks("DM", [10, 6, 8])
    with pytest.raises(ValueError):
        service.set_question_marks("DM", [25])
    llm = CourseLLM()
    service.add_syllabus("DM", SYLLABUS, llm)
    service.generate_questions("DM", llm, limit=1, judge_llm=Judge())
    assert {q["marks"] for q in service.list_questions("DM")} <= {6, 8, 10}
    assert "6 marks" in generate._styles((6, 8, 10)) and generate.question_mix((6, 8, 10)) == (6, 8, 10)


def test_replacing_topics_with_a_syllabus_is_refused_once_students_practised():
    service.create_subject("dm", "Data Mining")
    service.add_notes("DM", [("old.pdf", "Some old notes about data mining. " * 40)])
    service.generate_questions("DM", FakeLLM())
    out = service.add_syllabus("DM", SYLLABUS, CourseLLM(), replace=True)
    assert out["topics_added"] == 5 and len(service.topic_overview("DM")) == 5 and not service.list_questions("DM")

    st = service.register_student("Asha")
    service.enroll(st.code, "DM", exam_date=date.today() + timedelta(days=60), start_date=date.today())
    llm = CourseLLM()
    service.generate_questions("DM", llm, limit=1, judge_llm=Judge())
    qid = service.today_session(st.code)["questions"][0]["id"]
    service.submit_answer(st.code, qid, covered=[0])
    with pytest.raises(ValueError, match="already practised"):
        service.add_syllabus("DM", SYLLABUS, CourseLLM(), replace=True)


def test_past_papers_match_syllabus_topics_by_title_before_notes_exist():
    service.create_subject("dm", "Data Mining")
    service.add_syllabus("DM", SYLLABUS, CourseLLM())
    service.add_past_paper("DM", "1. Explain decision tree induction with an example. (10 Marks)", 2024)
    weights = {t["title"]: t["exam_weight"] for t in service.topic_overview("DM")}
    assert weights["Decision Tree Induction"] == 1
    assert service.generate_model_answers("DM", CourseLLM())["waiting_for_notes"] == 1


def test_api_syllabus_upload_and_marks(monkeypatch):
    from daily10 import llm as llm_mod

    monkeypatch.setattr(llm_mod, "get_json_llm", lambda *a, **k: CourseLLM())
    c = trusted_client(monkeypatch)
    h = {"X-Requested-With": "daily10"}
    assert c.post("/study/subjects", json={"code": "DM", "name": "Data Mining", "exam_date": "2027-01-20"},
                  headers=h).status_code == 200
    r = c.post("/study/subjects/DM/syllabus", files=[("files", ("syllabus.txt", SYLLABUS.encode(), "text/plain"))], headers=h)
    assert r.status_code == 200 and r.json()["topics_added"] == 5
    assert c.patch("/study/subjects/DM", json={"question_marks": [6, 8, 10]}, headers=h).json()["question_marks"] == [6, 8, 10]
    subject = next(s for s in c.get("/study/subjects").json() if s["code"] == "DM")
    assert subject["question_marks"] == [6, 8, 10] and subject["exam_date"] == "2027-01-20"   # marks didn't clear the date
    assert c.patch("/study/subjects/DM", json={"question_marks": [50]}, headers=h).status_code == 422
