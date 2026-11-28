"""The fixes from the student/faculty review: honest coverage, topics that wait for approval,
extra practice, forgiving streaks, starting bands, same-session retries, and faculty actions."""

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from daily10 import db, insights, notify, quality, ratelimit, scheduler, service
from daily10.db import Review
from tests.conftest import answer, fresh_database, trusted_client
from tests.test_study import NOTES, FakeLLM

TODAY = date.today()
CSRF = {"X-Requested-With": "daily10"}


@pytest.fixture(autouse=True)
def fresh_db():
    fresh_database()
    yield


def subject(approve_topics: int | None = None):
    """CS501 with ~3 topics; approve the questions of the first `approve_topics` (None: all)."""
    service.create_subject("cs501", "Operating Systems", "CSE", 5)
    service.add_notes("CS501", [("os_notes.pdf", NOTES * 3)])
    service.generate_questions("CS501", FakeLLM())
    topics = service.topic_overview("CS501")
    for t in topics[: len(topics) if approve_topics is None else approve_topics]:
        approve_topic(t["id"])
    return topics


def approve_topic(topic_id: int):
    for q in service.list_questions("CS501", "draft"):
        if q["topic_id"] == topic_id:
            service.set_question_status(q["id"], "approved")


def student(name="Asha Rao", exam_in=90, style=""):
    st = service.register_student(name)
    service.enroll(st.code, "CS501", exam_date=TODAY + timedelta(days=exam_in), start_date=TODAY)
    if style:
        service.set_preferences(st.code, explain_style=style)
    return st


def answer_all(code, session, day, right=True):
    for q in session["questions"]:
        answer(code, q["id"], right, day)


# --- Coverage is practice, not opening the app ----------------------------------------------------

def test_opening_the_app_isnt_learning_the_topic():
    subject()
    st = student()
    first = service.today_session(st.code, TODAY)["card"]["topic_id"]
    assert service.progress(st.code, TODAY)["subjects"][0]["covered"] == 0
    assert service.today_session(st.code, TODAY + timedelta(days=1))["card"]["topic_id"] == first  # comes back

    s3 = service.today_session(st.code, TODAY + timedelta(days=2))
    answer(st.code, s3["questions"][0]["id"], True, TODAY + timedelta(days=2))
    assert service.progress(st.code, TODAY + timedelta(days=2))["subjects"][0]["covered"] == 1
    assert service.today_session(st.code, TODAY + timedelta(days=3))["card"]["topic_id"] != first


# --- Topics wait for faculty, then come back ------------------------------------------------------

def test_unapproved_topic_is_skipped_then_comes_back_when_approved():
    topics = subject(approve_topics=0)
    approve_topic(topics[1]["id"])                                  # topic 2 ready, topic 1 not yet
    st = student()
    s1 = service.today_session(st.code, TODAY)
    assert s1["card"]["topic_id"] == topics[1]["id"]
    assert any("still being checked" in n for n in s1["notes"])
    answer_all(st.code, s1, TODAY)

    approve_topic(topics[0]["id"])
    assert service.today_session(st.code, TODAY + timedelta(days=1))["card"]["topic_id"] == topics[0]["id"]


def test_questions_approved_after_practice_reach_students_as_reviews():
    topics = subject(approve_topics=0)
    drafts = [q for q in service.list_questions("CS501", "draft") if q["topic_id"] == topics[0]["id"]]
    service.set_question_status(drafts[0]["id"], "approved")
    st = student()
    s1 = service.today_session(st.code, TODAY)
    answer_all(st.code, s1, TODAY)

    service.set_question_status(drafts[1]["id"], "approved")        # approved later
    with db.session() as s:
        late = s.query(Review).filter_by(question_id=drafts[1]["id"]).one()
    assert late.due_on == TODAY and late.attempts == 0


# --- More than ten minutes ------------------------------------------------------------------------

def test_keep_going_gives_the_next_topic_and_stops_before_cramming():
    subject()
    st = student()
    today = service.today_session(st.code, TODAY)
    extra = service.extra_practice(st.code, "topic", TODAY)
    assert extra["card"]["topic_id"] != today["card"]["topic_id"] and extra["questions"]
    answer_all(st.code, extra, TODAY)
    extra2 = service.extra_practice(st.code, "topic", TODAY)
    answer_all(st.code, extra2, TODAY)
    with pytest.raises((ValueError, service.NotFound)):
        service.extra_practice(st.code, "topic", TODAY)            # 2 extra a day at most (or none left)


def test_practise_my_mistakes():
    subject()
    st = student()
    s1 = service.today_session(st.code, TODAY)
    answer_all(st.code, s1, TODAY, right=False)
    assert service.extra_practice(st.code, "mistakes", TODAY)["questions"] == []   # not again the same day
    later = service.extra_practice(st.code, "mistakes", TODAY + timedelta(days=1))["questions"]
    assert {q["id"] for q in later} == {q["id"] for q in s1["questions"]}
    assert service.progress(st.code, TODAY + timedelta(days=1))["mistakes_to_practise"] == len(later)


# --- Streaks forgive one slip ---------------------------------------------------------------------

def test_streak_freezes_cover_a_missed_day():
    start = date(2026, 1, 1)
    week = {start + timedelta(days=i) for i in range(7)}           # 7 days earn a freeze
    assert scheduler.streak(week, start + timedelta(days=6))["freezes"] == 1
    missed_one = week | {start + timedelta(days=8)}                # day 8 (index 7) missed
    out = scheduler.streak(missed_one, start + timedelta(days=8))
    assert out["days"] == 8 and out["freezes"] == 0 and out["froze"] == [(start + timedelta(days=7)).isoformat()]
    missed_two = week | {start + timedelta(days=9)}
    assert scheduler.streak(missed_two, start + timedelta(days=9))["days"] == 1
    assert scheduler.streak({start}, start + timedelta(days=1))["days"] == 1   # today not done yet: still on


def test_one_question_keeps_the_streak_and_returning_students_are_welcomed():
    subject()
    st = student()
    s1 = service.today_session(st.code, TODAY - timedelta(days=5))
    answer(st.code, s1["questions"][0]["id"], True, TODAY - timedelta(days=5))   # just one
    p = service.progress(st.code, TODAY - timedelta(days=5))
    assert p["streak_days"] == 1
    back = service.progress(st.code, TODAY)
    assert back["streak_days"] == 0 and back["welcome_back"] is True


# --- Starting band, recency, test-out --------------------------------------------------------------

def test_step_by_step_students_start_simple_from_day_one():
    subject()
    assert service.today_session(student("A", style="simple").code, TODAY)["card"]["start_simple"] is True
    assert service.today_session(student("B", style="direct").code, TODAY)["card"]["start_simple"] is False


def test_band_follows_recent_answers():
    subject()
    st = student(style="simple")
    with db.session() as s:
        from daily10.db import AnswerLog, Student

        sid = s.query(Student).filter_by(code=st.code).one().id
        qid = service.list_questions("CS501", "approved")[0]["id"]
        s.add_all([AnswerLog(student_id=sid, question_id=qid, subject_id=1, correct=False, day=TODAY) for _ in range(20)]
                  + [AnswerLog(student_id=sid, question_id=qid, subject_id=1, correct=True, day=TODAY) for _ in range(20)])
        s.commit()
        assert service._band(s, s.get(Student, sid), 1) == "confident"   # the last 20 were right


def test_i_know_this_swaps_in_harder_questions():
    subject()
    st = student()
    s1 = service.today_session(st.code, TODAY)
    out = service.test_out(st.code, TODAY)
    assert out["tested_out"] is True and len(out["questions"]) >= 1
    answer(st.code, out["questions"][0]["id"], True, TODAY)
    with pytest.raises(ValueError):
        service.test_out(st.code, TODAY)                            # not after starting
    assert s1["card"]["topic_id"] == out["card"]["topic_id"]


# --- Answers: retry, fixed, often missed, outlines -------------------------------------------------

def test_same_session_retry_doesnt_move_the_box():
    subject()
    st = student()
    q = service.today_session(st.code, TODAY)["questions"][0]
    answer(st.code, q["id"], False, TODAY)              # wrong (answer is 0)
    retry = answer(st.code, q["id"], True, TODAY, retry=True)
    assert retry["correct"] and retry["retry"]
    with db.session() as s:
        r = s.query(Review).filter_by(question_id=q["id"]).one()
    assert (r.box, r.attempts, r.correct) == (0, 1, 0)
    fixed = answer(st.code, q["id"], True, TODAY + timedelta(days=1))
    assert fixed["fixed"] is True


def test_often_missed_questions_say_so():
    subject()
    qid = service.list_questions("CS501", "approved")[0]["id"]
    for i in range(service.OFTEN_MISSED_MIN):
        answer(student(f"S{i}").code, qid, False, TODAY)
    assert answer(student("Late").code, qid, False, TODAY)["often_missed"] is True


def test_past_exam_outline_is_saved_with_key_points_to_compare():
    subject()
    service.add_past_paper("CS501", "1. Explain the four necessary conditions for deadlock. (10 Marks)", 2024)
    st = student()
    past = service.today_session(st.code, TODAY)["past_question"]
    assert past and past["id"] and past["outline"] == ""
    out = service.save_outline(st.code, past["id"], "• mutual exclusion\n• circular wait")
    assert out["saved"] and out["key_points"]
    assert service.today_session(st.code, TODAY)["past_question"]["outline"].startswith("• mutual")


def test_session_says_how_long_it_takes():
    subject()
    s1 = service.today_session(student().code, TODAY)
    assert 1 <= s1["minutes"] <= 10


# --- Faculty ---------------------------------------------------------------------------------------

def test_faculty_exam_date_applies_to_everyone():
    subject()
    early = student(exam_in=200)
    service.set_subject_exam_date("CS501", TODAY + timedelta(days=40))
    late = service.register_student("New")
    service.enroll(late.code, "CS501", exam_date=TODAY + timedelta(days=300))   # ignored
    for st in (early, late):
        prof = service.student_profile(st.code)["subjects"][0]
        assert prof["exam_date"] == (TODAY + timedelta(days=40)).isoformat() and prof["exam_set_by_faculty"]


def test_bulk_approve_takes_only_checked_unreported_drafts_and_undo_works():
    subject(approve_topics=0)
    drafts = service.list_questions("CS501", "draft")
    with db.session() as s:
        from daily10.db import Question

        for q in drafts[:3]:
            s.get(Question, q["id"]).status_reason = quality.PASSED
        s.get(Question, drafts[3]["id"]).status_reason = f"{quality.FLAGGED}: two answers"
        s.get(Question, drafts[2]["id"]).reports = 1
        s.commit()
    ids = service.approve_checked("CS501")
    assert sorted(ids) == sorted(q["id"] for q in drafts[:2])
    assert service.set_question_statuses(ids, "draft") == 2
    assert service.list_questions("CS501", "approved") == []


def test_topic_rename_and_preview():
    topics = subject()
    first = topics[0]["id"]
    service.rename_topic(first, "Deadlock conditions")
    assert service.topic_overview("CS501")[0]["title"] == "Deadlock conditions"
    preview = service.topic_preview(first)
    assert preview["card"]["title"] == "Deadlock conditions" and preview["questions"][0]["rubric"]


def test_class_actions_name_blocked_topics_and_inactive_students():
    topics = subject(approve_topics=1)
    st = student()
    answer_all(st.code, service.today_session(st.code, TODAY - timedelta(days=10)), TODAY - timedelta(days=10))
    data = insights.class_insights("CS501", TODAY)
    kinds = [a["kind"] for a in data["actions"]]
    assert "blocked" in kinds and "inactive" in kinds
    blocked = next(b for b in data["blocked_topics"] if b["students_waiting"])
    assert blocked["topic_id"] == topics[1]["id"]


def test_reminders_get_gentle_after_days_away():
    gentle = notify.reminder_text("Asha Rao", {"topic": "Paging", "subject": "OS", "reviews": 2, "days_away": 4}, "u")
    assert "no catching up" in gentle.lower() and "one question" in gentle
    normal = notify.reminder_text("Asha Rao", {"topic": "Paging", "subject": "OS", "reviews": 2, "minutes": 6,
                                               "days_away": 1}, "u")
    assert "6 minutes" in normal and "Paging" in normal


# --- API ---------------------------------------------------------------------------------------------

def test_api_extra_retry_outline_and_faculty_actions(monkeypatch):
    from daily10 import main

    subject()
    c = trusted_client(monkeypatch)
    c.post("/study/students/auth/register", json={"email": "asha@x.in", "name": "Asha", "password": "a-good-password"})
    c.post("/study/students/me/join", json={"invite_code": service.invite_code("CS501"), "exam_date": str(TODAY + timedelta(days=60))},
           headers=CSRF)
    assert c.patch("/study/students/me", json={"explain_style": "simple"}, headers=CSRF).status_code == 200
    today = c.get("/study/students/me/today").json()
    assert today["card"]["start_simple"] is True and today["minutes"] >= 1
    qid = today["questions"][0]["id"]
    assert c.post("/study/students/me/answers", json={"question_id": qid, "text": "not sure", "covered": []},
                  headers=CSRF).status_code == 200
    r = c.post("/study/students/me/answers", json={"question_id": qid, "text": "better now", "covered": [0, 1], "retry": True},
               headers=CSRF)
    assert r.json()["retry"] is True
    assert c.post("/study/students/me/extra", json={"kind": "topic"}, headers=CSRF).json()["card"]
    assert c.post(f"/study/questions/{qid}/report", json={"reason": "typo"}, headers=CSRF).json()["reports"] == 1

    # faculty (fresh install: open)
    assert c.get("/study/subjects/CS501/insights").json()["actions"] is not None
    assert c.patch("/study/subjects/CS501", json={"exam_date": str(TODAY + timedelta(days=30))}).status_code == 200
    assert c.get("/study/subjects").json()[0]["exam_date"] == str(TODAY + timedelta(days=30))
    assert c.get("/study/subjects/CS501/questions?reported=true").json()[0]["id"] == qid
    tid = service.topic_overview("CS501")[0]["id"]
    assert c.get(f"/study/topics/{tid}/preview").json()["card"]["topic_id"] == tid
    assert c.post("/study/subjects/CS501/approve-checked").json() == {"approved": []}
