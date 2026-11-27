"""
Views for faculty: a subject at a glance, one question in depth, and how the class is doing
(coverage, who is behind or inactive, hardest topics and questions), turned into a short list of
things to do.

Students appear by name only: no email addresses or internal ids.
"""

import logging
from datetime import date, timedelta

from sqlalchemy import func, select

from daily10 import config, db, quality, scheduler
from daily10.db import (AnswerLog, Enrollment, PastAnswer, PastQuestion, Question, Review, Student, Subject,
                        Topic, TopicProgress)
from daily10.service import NotFound, _question_view, get_subject, topic_overview

log = logging.getLogger(__name__)

INACTIVE_DAYS = 7
MIN_ATTEMPTS = 3   # before a question's accuracy counts as "hard"


def _is_flagged(q: dict) -> bool:
    return bool(q.get("reports")) or q.get("status_reason", "").startswith(quality.FLAGGED)


def subject_overview(subject_code: str) -> dict:
    subject = get_subject(subject_code)
    topics = topic_overview(subject_code)
    with db.session() as s:
        by_status = dict(s.execute(select(Question.status, func.count()).join(Topic)
                                   .where(Topic.subject_id == subject.id).group_by(Question.status)).all())
        flagged = s.scalar(select(func.count()).select_from(Question).join(Topic).where(
            Topic.subject_id == subject.id, Question.status == "draft",
            (Question.reports > 0) | Question.status_reason.startswith(quality.FLAGGED)))
        unchecked = s.scalar(select(func.count()).select_from(Question).join(Topic).where(
            Topic.subject_id == subject.id, Question.status == "draft",
            ~Question.status_reason.startswith(quality.FLAGGED), ~Question.status_reason.startswith(quality.PASSED)))
        papers = s.scalar(select(func.count()).select_from(PastQuestion).where(PastQuestion.subject_id == subject.id))
        enrolled = s.execute(select(func.count(), func.min(Enrollment.exam_date))
                             .where(Enrollment.subject_id == subject.id)).one()
    return {
        "code": subject.code, "name": subject.name, "department": subject.department, "semester": subject.semester,
        "topics": len(topics), "topics_generated": sum(1 for t in topics if t["title"] != t["source"]),
        "questions_by_status": by_status,
        "review_queue": {"drafts": by_status.get("draft", 0), "flagged_or_reported": flagged, "not_ai_checked": unchecked,
                         "simple_explanations": sum(1 for t in topics if t["simple_status"] == "draft")},
        "past_paper_questions": papers, "students_enrolled": enrolled[0],
        "earliest_exam": enrolled[1].isoformat() if enrolled[1] else None,
        "topic_list": topics,
    }


def question_detail(question_id: int) -> dict:
    with db.session() as s:
        q = s.get(Question, question_id)
        if q is None:
            raise NotFound(f"No question {question_id}")
        topic = q.topic
        view = _question_view(q, topic, reveal=True)
        same = [{"id": x.id, "prompt": x.prompt} for x in topic.questions]
        attempts, correct, students = s.execute(
            select(func.coalesce(func.sum(Review.attempts), 0), func.coalesce(func.sum(Review.correct), 0),
                   func.count(Review.id)).where(Review.question_id == q.id)).one()
        view["automatic_issues"] = quality.automatic_issues({**view, "notes": topic.text}, same)
        view["subject"] = topic.subject.code
        view["student_results"] = {"students": students, "attempts": attempts,
                                   "accuracy": round(correct / attempts, 3) if attempts else None}
        return view


def class_insights(subject_code: str, today: date | None = None) -> dict:
    today = today or config.local_today()
    subject = get_subject(subject_code)
    with db.session() as s:
        topics = s.scalars(select(Topic).where(Topic.subject_id == subject.id).order_by(Topic.position)).all()
        topic_ids = [t.id for t in topics]
        rows = s.execute(select(Enrollment, Student).join(Student).where(Enrollment.subject_id == subject.id)).all()

        learned_by: dict[int, set[int]] = {}
        for student_id, topic_id in s.execute(select(TopicProgress.student_id, TopicProgress.topic_id)
                                              .where(TopicProgress.topic_id.in_(topic_ids or [-1]))):
            learned_by.setdefault(student_id, set()).add(topic_id)

        review_rows = s.execute(select(Review, Question.topic_id).join(Question)
                                .where(Question.topic_id.in_(topic_ids or [-1]))).all()

        students = []
        for e, st in rows:
            learned = learned_by.get(st.id, set())
            mine = [r for r, _ in review_rows if r.student_id == st.id]
            attempts, correct = sum(r.attempts for r in mine), sum(r.correct for r in mine)
            last = max((r.last_answered_on for r in mine if r.last_answered_on), default=None)
            plan = scheduler.SubjectPlan(subject.id, e.exam_date, e.start_date, topic_ids, learned)
            students.append({
                "id": st.id, "name": st.name, "coverage": round(len(learned) / len(topic_ids), 3) if topic_ids else 0.0,
                "topics_left": len(topic_ids) - len(learned), "accuracy": round(correct / attempts, 3) if attempts else None,
                "answers": attempts, "last_active": last.isoformat() if last else None,
                "behind_schedule": scheduler.is_behind(plan, today),
                "inactive": last is None or (today - last).days >= INACTIVE_DAYS,
                "exam_date": e.exam_date.isoformat(),
            })

        per_topic = {t.id: {"topic_id": t.id, "title": t.title or t.source, "exam_weight": t.exam_weight,
                            "students_learned": 0, "attempts": 0, "correct": 0} for t in topics}
        for learned in learned_by.values():
            for tid in learned:
                per_topic[tid]["students_learned"] += 1
        per_q: dict[int, list[int]] = {}
        for r, tid in review_rows:
            per_topic[tid]["attempts"] += r.attempts
            per_topic[tid]["correct"] += r.correct
            per_q.setdefault(r.question_id, [0, 0])
            per_q[r.question_id][0] += r.attempts
            per_q[r.question_id][1] += r.correct
        topic_stats = []
        for t in per_topic.values():
            acc = round(t["correct"] / t["attempts"], 3) if t["attempts"] else None
            topic_stats.append({k: v for k, v in t.items() if k != "correct"} | {"accuracy": acc})

        hard_ids = sorted((qid for qid, (a, _) in per_q.items() if a >= MIN_ATTEMPTS),
                          key=lambda qid: per_q[qid][1] / per_q[qid][0])[:5]
        hardest = []
        for qid in hard_ids:
            q = s.get(Question, qid)
            hardest.append({"id": qid, "prompt": q.prompt, "topic_id": q.topic_id, "status": q.status,
                            "attempts": per_q[qid][0], "accuracy": round(per_q[qid][1] / per_q[qid][0], 3)})
        reported = [{"id": q.id, "prompt": q.prompt, "reports": q.reports, "status": q.status}
                    for q in s.scalars(select(Question).where(Question.topic_id.in_(topic_ids or [-1]),
                                                              Question.reports > 0, Question.status != "rejected")
                                       .order_by(Question.reports.desc()))]

        # Topics students have reached that have nothing approved: they get skipped until there is.
        approved = dict(s.execute(select(Question.topic_id, func.count()).where(
            Question.topic_id.in_(topic_ids or [-1]), Question.status == "approved").group_by(Question.topic_id)).all())
        drafts = dict(s.execute(select(Question.topic_id, func.count()).where(
            Question.topic_id.in_(topic_ids or [-1]), Question.status == "draft").group_by(Question.topic_id)).all())
        reached: dict[int, int] = {}
        for e, st in rows:
            learned = learned_by.get(st.id, set())
            for t in topic_ids[:]:
                if t not in learned:
                    if not approved.get(t):
                        reached[t] = reached.get(t, 0) + 1
                    break
        horizon = _horizon(topics, learned_by) if rows else 0
        rank = {t.id: i for i, t in enumerate(topics, 1)}   # "Topic 3" as the Topics page numbers them
        blocked = [{"topic_id": t.id, "position": rank[t.id], "title": t.title or t.source,
                    "students_waiting": reached.get(t.id, 0), "drafts": drafts.get(t.id, 0)}
                   for t in topics if not approved.get(t.id) and (reached.get(t.id) or rank[t.id] <= horizon)]
        exam_gaps = [{"topic_id": t.id, "title": t.title or t.source, "exam_weight": t.exam_weight}
                     for t in sorted(topics, key=lambda t: -t.exam_weight) if t.exam_weight > 0 and not approved.get(t.id)][:5]

    answered = [st for st in students if st["accuracy"] is not None]
    weak = sorted((t for t in topic_stats if t["accuracy"] is not None and t["attempts"] >= MIN_ATTEMPTS),
                  key=lambda t: t["accuracy"])[:5]
    inactive = [st for st in students if st["inactive"] and st["answers"]]
    never = [st for st in students if not st["answers"]]
    return {
        "actions": _actions(subject.code, blocked, reported, weak, inactive, never, exam_gaps),
        "blocked_topics": blocked,
        "exam_gaps": exam_gaps,
        "subject": subject.code, "as_of": today.isoformat(),
        "summary": {
            "students": len(students),
            "average_coverage": round(sum(st["coverage"] for st in students) / len(students), 3) if students else None,
            "average_accuracy": round(sum(st["accuracy"] for st in answered) / len(answered), 3) if answered else None,
            "behind_schedule": sum(st["behind_schedule"] for st in students),
            f"inactive_{INACTIVE_DAYS}_days": sum(st["inactive"] for st in students),
        },
        "weakest_topics": weak,
        "hardest_questions": hardest,
        "reported_questions": reported,
        "students": sorted(students, key=lambda st: (not st["behind_schedule"], st["coverage"])),
        "topics": topic_stats,
    }


def _horizon(topics, learned_by, ahead: int = 3) -> int:
    """Topics up to this one (1-based, in order) are needed soon: a few past the furthest any student has practised."""
    furthest = max((i for i, t in enumerate(topics, 1) for learned in learned_by.values() if t.id in learned), default=0)
    return furthest + ahead


def _actions(code: str, blocked, reported, weak, inactive, never, exam_gaps) -> list[dict]:
    """The few things worth a faculty member's time this week, most urgent first. Each has a place
    to do it ("href" in the web app, or "do": an API action)."""
    out = []
    waiting = [b for b in blocked if b["students_waiting"]]
    for b in waiting[:2]:
        what = f"{b['drafts']} draft{'s' if b['drafts'] != 1 else ''} to review" if b["drafts"] else "no questions yet: generate them"
        out.append({"kind": "blocked", "urgent": True,
                    "text": f"{b['students_waiting']} student{'s are' if b['students_waiting'] > 1 else ' is'} skipping "
                            f"Topic {b['position']} ({b['title']}): nothing approved ({what}).",
                    "href": f"/faculty/{code}/review" if b["drafts"] else f"/faculty/{code}/upload"})
    soon = [b for b in blocked if not b["students_waiting"]]
    if soon:
        out.append({"kind": "soon", "urgent": False,
                    "text": f"{len(soon)} upcoming topic{'s have' if len(soon) > 1 else ' has'} no approved questions "
                            f"(next: Topic {soon[0]['position']}). Students reach them within days.",
                    "href": f"/faculty/{code}/review"})
    live = [r for r in reported if r["status"] == "approved"]
    if reported:
        out.append({"kind": "reported", "urgent": bool(live),
                    "text": f"{len(reported)} question{'s' if len(reported) > 1 else ''} reported by students"
                            + (f", {len(live)} still shown to students" if live else "") + ".",
                    "href": f"/faculty/{code}/review"})
    if inactive:
        names = ", ".join(st["name"].split()[0] for st in inactive[:3] if st["name"]) or "some students"
        out.append({"kind": "inactive", "urgent": False,
                    "text": f"{len(inactive)} student{'s' if len(inactive) > 1 else ''} stopped for a week ({names}"
                            f"{'…' if len(inactive) > 3 else ''}). A word in class helps more than a reminder.",
                    "count": len(inactive)})
    for t in weak[:1]:
        if t["accuracy"] is not None and t["accuracy"] < 0.6:
            out.append({"kind": "weak", "urgent": False,
                        "text": f"Only {round(t['accuracy'] * 100)}% right on \"{t['title']}\". Worth 5 minutes in class, "
                                f"or approve its simple explanation.", "href": f"/faculty/{code}/review"})
    if exam_gaps:
        g = exam_gaps[0]
        out.append({"kind": "exam_gap", "urgent": False,
                    "text": f"\"{g['title']}\" was asked {g['exam_weight']}× in past papers but has no approved questions.",
                    "href": f"/faculty/{code}"})
    if never:
        out.append({"kind": "never", "urgent": False,
                    "text": f"{len(never)} enrolled student{'s have' if len(never) > 1 else ' has'} never answered a question."})
    return out


def filter_questions(questions: list[dict], flagged_only: bool = False, topic_id: int | None = None) -> list[dict]:
    return [q for q in questions
            if (not flagged_only or _is_flagged(q)) and (topic_id is None or q["topic_id"] == topic_id)]


# --- One student, for their faculty or mentor ---------------------------------------------------------

ACTIVITY_DAYS = 28


def student_detail(subject_code: str, student_id: int, today: date | None = None) -> dict:
    """
    One student's picture in one subject: plan and coverage, the last four weeks of activity,
    how each topic is going, and recent answers. Only for students enrolled in the subject.
    """
    today = today or config.local_today()
    subject = get_subject(subject_code)
    with db.session() as s:
        e = s.scalar(select(Enrollment).where(Enrollment.subject_id == subject.id, Enrollment.student_id == student_id))
        st = s.get(Student, student_id)
        if e is None or st is None:
            raise NotFound("That student isn't enrolled in this subject.")
        topics = s.scalars(select(Topic).where(Topic.subject_id == subject.id).order_by(Topic.position)).all()
        topic_ids = [t.id for t in topics]
        learned = dict(s.execute(select(TopicProgress.topic_id, TopicProgress.learned_on).where(
            TopicProgress.student_id == st.id, TopicProgress.topic_id.in_(topic_ids or [-1]))).all())
        reviews = s.execute(select(Review, Question.topic_id).join(Question).where(
            Review.student_id == st.id, Question.topic_id.in_(topic_ids or [-1]))).all()
        logs = s.scalars(select(AnswerLog).where(AnswerLog.student_id == st.id, AnswerLog.subject_id == subject.id)
                         .order_by(AnswerLog.created_at.desc())).all()

        per_topic: dict[int, list[int]] = {}
        for r, tid in reviews:
            per_topic.setdefault(tid, [0, 0, 0])
            per_topic[tid][0] += r.attempts
            per_topic[tid][1] += r.correct
            per_topic[tid][2] += r.box == 0 and r.attempts > 0       # still being relearnt
        rank = {t.id: i for i, t in enumerate(topics, 1)}
        topic_rows = []
        for t in topics:
            a, c, shaky = per_topic.get(t.id, [0, 0, 0])
            acc = round(c / a, 3) if a else None
            state = ("not_started" if t.id not in learned else
                     "struggling" if acc is not None and a >= MIN_ATTEMPTS and acc < 0.5 else
                     "strong" if acc is not None and acc >= 0.8 else "learning")
            topic_rows.append({"topic_id": t.id, "position": rank[t.id], "title": t.title or t.source,
                               "learned_on": learned[t.id].isoformat() if t.id in learned else None,
                               "attempts": a, "accuracy": acc, "to_relearn": shaky, "state": state,
                               "exam_weight": t.exam_weight})

        start = today - timedelta(days=ACTIVITY_DAYS - 1)
        days = {start + timedelta(days=i): [0, 0] for i in range(ACTIVITY_DAYS)}
        for log in logs:
            if log.day in days and not log.retry:
                days[log.day][0] += 1
                days[log.day][1] += bool(log.correct)
        first = [l for l in logs if not l.retry]
        attempts, correct = len(first), sum(bool(l.correct) for l in first)
        last = logs[0].day if logs else None
        prompts = dict(s.execute(select(Question.id, Question.prompt).where(
            Question.id.in_([l.question_id for l in logs[:25]] or [-1]))).all())
        written = s.scalar(select(func.count()).select_from(PastAnswer).join(
            PastQuestion, PastAnswer.past_question_id == PastQuestion.id).where(
            PastAnswer.student_id == st.id, PastQuestion.subject_id == subject.id))
        plan = scheduler.SubjectPlan(subject.id, e.exam_date, e.start_date, topic_ids, set(learned))
        recent_week = [d for d in days if d > today - timedelta(days=7)]
        return {
            "id": st.id, "name": st.name, "email": st.email, "subject": subject.code,
            "start_date": e.start_date.isoformat(), "exam_date": e.exam_date.isoformat(),
            "days_to_exam": (e.exam_date - today).days,
            "covered": len(learned), "topics": len(topics),
            "behind_schedule": scheduler.is_behind(plan, today),
            "topics_behind": scheduler.topics_behind(plan, today),
            "accuracy": round(correct / attempts, 3) if attempts else None, "answers": attempts,
            "last_active": last.isoformat() if last else None,
            "days_inactive": (today - last).days if last else None,
            "active_last_7": sum(1 for d in recent_week if days[d][0]),
            "past_answers_written": written or 0,
            "activity": [{"day": d.isoformat(), "answers": a, "correct": c} for d, (a, c) in days.items()],
            "topics_detail": topic_rows,
            "recent_answers": [{"day": l.day.isoformat(), "question": prompts.get(l.question_id, ""), "correct": bool(l.correct),
                                "retry": bool(l.retry)} for l in logs[:25]],
        }
