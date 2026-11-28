"""Faculty account, one student's view for faculty, and students browsing and searching their notes."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from daily10 import auth, insights, service
from tests.conftest import answer, fresh_database
from tests.test_study import NOTES, FakeLLM

TODAY = date.today()
CSRF = {"X-Requested-With": "daily10"}
PW = "a-long-password"


@pytest.fixture(autouse=True)
def fresh_db():
    fresh_database()
    yield


def subject():
    service.create_subject("cs501", "Operating Systems", "CSE", 5)
    service.add_notes("CS501", [("os_notes.pdf", NOTES * 3)])
    service.generate_questions("CS501", FakeLLM())
    for q in service.list_questions("CS501", "draft"):
        service.set_question_status(q["id"], "approved")


def enrolled(name="Asha Rao"):
    st = service.register_student(name)
    service.enroll(st.code, "CS501", exam_date=TODAY + timedelta(days=60), start_date=TODAY)
    return st


# --- faculty account -----------------------------------------------------------------------------

def test_faculty_change_password_signs_out_other_devices():
    auth.register("Dr A", "a@college.edu", PW, None)
    here, f = auth.login("a@college.edu", PW)
    other, _ = auth.login("a@college.edu", PW)
    with pytest.raises(auth.AuthError):
        auth.change_password(f.id, "wrong-password", "a-brand-new-password")
    auth.change_password(f.id, PW, "a-brand-new-password", keep_token=here)
    assert auth.faculty_for_token(here) is not None and auth.faculty_for_token(other) is None
    assert auth.login("a@college.edu", "a-brand-new-password")[1].id == f.id


# --- one student --------------------------------------------------------------------------------

def test_faculty_see_one_students_history():
    subject()
    st = enrolled()
    session = service.today_session(st.code, TODAY)
    q = session["questions"][0]
    answer(st.code, q["id"], False, TODAY)

    sid = next(s["id"] for s in insights.class_insights("CS501")["students"])
    d = insights.student_detail("CS501", sid, TODAY)
    assert d["name"] == "Asha Rao" and d["covered"] == 1 and d["answers"] == 1 and d["accuracy"] == 0
    assert d["activity"][-1] == {"day": TODAY.isoformat(), "answers": 1, "correct": 0}
    assert len(d["activity"]) == insights.ACTIVITY_DAYS
    assert d["recent_answers"][0]["question"] and d["topics_detail"][0]["state"] == "learning"
    outsider = service.register_student("Ravi")
    with pytest.raises(service.NotFound):
        insights.student_detail("CS501", service.get_student(outsider.code).id, TODAY)


# --- students: browse and search ----------------------------------------------------------------------

def test_students_browse_and_search_their_topics():
    subject()
    st = enrolled()
    service.add_past_paper("CS501", "1. Explain the Banker's algorithm and safe state. (10 Marks)", 2023)
    subjects = service.student_topics(st.code)
    topics = subjects[0]["topics"]
    assert topics[0]["number"] == 1 and topics[0]["next"] and not topics[0]["learned_on"]

    page = service.student_topic(st.code, topics[0]["id"])
    assert page["notes"] and page["previous_id"] is None and page["next_id"] == topics[1]["id"]

    hits = service.search_student_notes(st.code, "banker safe state")
    assert hits and "safe" in hits[0]["snippet"].lower()
    assert service.search_student_notes(st.code, "x") == []

    outsider = service.register_student("Ravi")
    with pytest.raises(service.NotFound):
        service.student_topic(outsider.code, topics[0]["id"])


def test_api_student_library():
    from daily10 import main

    subject()
    c = TestClient(main.app)
    c.post("/study/students/auth/register", json={"email": "asha@x.in", "name": "Asha", "password": PW})
    c.post("/study/students/me/join", json={"invite_code": service.invite_code("CS501"), "exam_date": str(TODAY + timedelta(days=60))}, headers=CSRF)
    tid = c.get("/study/students/me/topics").json()[0]["topics"][0]["id"]
    assert c.get(f"/study/students/me/topics/{tid}").json()["id"] == tid
    assert c.get("/study/students/me/search?q=deadlock").json()[0]["subject"] == "CS501"
