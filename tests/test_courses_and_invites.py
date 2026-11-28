"""Any teacher (college faculty or a private tutor) owns their courses; students join only by invite link."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from daily10 import access, service
from tests.conftest import fresh_database
from tests.test_study import NOTES, FakeLLM

TODAY = date.today()
CSRF = {"X-Requested-With": "daily10"}
PW = "a-long-password"


@pytest.fixture(autouse=True)
def fresh_db():
    fresh_database()
    yield


def teacher(name: str, email: str) -> TestClient:
    from daily10 import main

    c = TestClient(main.app)
    r = c.post("/study/faculty/register", json={"name": name, "email": email, "password": PW})
    assert r.status_code == 200, r.text            # no sign-up code needed: anyone can teach
    return c


def course(c: TestClient, name: str, code: str = "") -> str:
    r = c.post("/study/subjects", json={"code": code, "name": name}, headers=CSRF)
    assert r.status_code == 200, r.text
    made = r.json()["code"]
    service.add_notes(made, [("notes.pdf", NOTES * 3)])
    service.generate_questions(made, FakeLLM())
    for q in service.list_questions(made, "draft"):
        service.set_question_status(q["id"], "approved")
    return made


def student(name: str, email: str) -> TestClient:
    from daily10 import main

    c = TestClient(main.app)
    assert c.post("/study/students/auth/register", json={"email": email, "name": name, "password": PW}).status_code == 200
    return c


def test_course_codes_are_made_from_the_name_and_stay_unique():
    a = service.create_subject("", "Class 8 Maths")
    assert a.code.startswith("C8M-") and len(a.code) == 8
    with pytest.raises(ValueError, match="already taken"):
        service.create_subject(a.code.lower(), "Something else")


def test_a_teacher_sees_and_changes_only_their_own_courses():
    tutor, lecturer = teacher("Meena (tutor)", "meena@gmail.com"), teacher("Dr Rao", "rao@college.edu")
    maths = course(tutor, "Class 8 Maths")
    os_code = course(lecturer, "Operating Systems", "CS501")
    q = service.list_questions(os_code)[0]
    topic = service.list_questions(os_code)[0]["topic_id"]

    assert [s["code"] for s in tutor.get("/study/subjects").json()] == [maths]
    assert [s["code"] for s in lecturer.get("/study/subjects").json()] == [os_code]

    # Every kind of id in a teacher route is checked, and another teacher's course looks missing.
    for method, path, body in (
        ("GET", f"/study/subjects/{os_code}/questions", None),
        ("GET", f"/study/subjects/{os_code}/topics", None),
        ("GET", f"/study/subjects/{os_code}/insights", None),
        ("GET", f"/study/subjects/{os_code}/invite", None),
        ("PATCH", f"/study/topics/{topic}", {"title": "Hacked"}),
        ("POST", f"/study/questions/{q['id']}/status", {"status": "rejected"}),
        ("POST", "/study/questions/status", {"question_ids": [q["id"]], "status": "rejected"}),
    ):
        r = tutor.request(method, path, json=body, headers=CSRF)
        assert r.status_code == 404, (path, r.status_code)
        assert "not found" in r.json()["detail"].lower()
    assert service.list_questions(os_code)[0]["status"] == "approved"
    assert lecturer.get(f"/study/subjects/{os_code}/questions").status_code == 200


def test_students_join_by_invite_link_only():
    tutor = teacher("Meena", "meena@gmail.com")
    maths = course(tutor, "Class 8 Maths")
    invite = tutor.get(f"/study/subjects/{maths}/invite").json()
    assert invite["url"].endswith(f"/join/{invite['invite_code']}") and len(invite["invite_code"]) >= 12
    assert tutor.get(f"/study/subjects/{maths}/invite").json()["invite_code"] == invite["invite_code"]  # stable

    kid = student("Ravi", "ravi.parent@gmail.com")       # any email: no college domain needed
    # Before signing in, the link shows the course and its teacher, nothing more.
    info = kid.get(f"/study/join/{invite['invite_code']}").json()
    assert info["name"] == "Class 8 Maths" and info["teacher"] == "Meena" and "invite_code" not in info

    # No browsing, no enrolling by code: only the invite gets you in.
    assert kid.post("/study/students/me/enroll", json={"subject_code": maths, "exam_date": str(TODAY + timedelta(days=30))},
                    headers=CSRF).status_code == 404
    assert kid.get("/study/subjects").status_code == 401
    r = kid.post("/study/students/me/join", json={"invite_code": invite["invite_code"],
                                                  "exam_date": str(TODAY + timedelta(days=30))}, headers=CSRF)
    assert r.status_code == 200 and r.json()["code"] == maths
    assert [s["code"] for s in kid.get("/study/students/me").json()["subjects"]] == [maths]
    assert kid.get("/study/students/me/today").json()["questions"]

    # Resetting the link stops the old one; students already in stay in.
    new = tutor.post(f"/study/subjects/{maths}/invite/reset", headers=CSRF).json()["invite_code"]
    assert new != invite["invite_code"]
    late = student("Late", "late@gmail.com")
    assert late.post("/study/students/me/join", json={"invite_code": invite["invite_code"],
                                                      "exam_date": str(TODAY + timedelta(days=30))},
                     headers=CSRF).status_code == 404
    assert [s["code"] for s in kid.get("/study/students/me").json()["subjects"]] == [maths]


def test_a_student_cannot_touch_a_course_they_have_not_joined():
    tutor = teacher("Meena", "meena@gmail.com")
    maths = course(tutor, "Class 8 Maths")
    q = service.list_questions(maths)[0]
    outsider = student("Other", "other@gmail.com")
    assert outsider.post("/study/students/me/answers", json={"question_id": q["id"], "text": "A guess at the answer."},
                         headers=CSRF).status_code == 404       # would otherwise return the marking scheme
    assert outsider.post(f"/study/questions/{q['id']}/report", json={"reason": "x"}, headers=CSRF).status_code == 404
    assert outsider.get(f"/study/students/me/topics/{q['topic_id']}").status_code == 404
    assert service.list_questions(maths)[0]["reports"] == 0


def test_wrong_invite_codes_are_rate_limited():
    kid = student("Ravi", "ravi@gmail.com")
    codes = [kid.post("/study/students/me/join", json={"invite_code": f"guess-{i:04d}"}, headers=CSRF).status_code
             for i in range(21)]
    assert codes[:20] == [404] * 20 and codes[20] == 429


def test_trusted_callers_and_old_courses():
    # The CLI / admin key (teacher None) reaches every course; others only their own.
    service.create_subject("cs501", "Operating Systems", created_by=7)
    access.check(None, subject="CS501")
    with pytest.raises(access.NotYours):
        access.check(8, subject="CS501")
