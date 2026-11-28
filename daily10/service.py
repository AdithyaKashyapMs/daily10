"""
Daily 10 operations, used by the API, the UI, the CLI and the notifier.
"""

import secrets
from datetime import date, timedelta

import logging
from sqlalchemy import case, delete, func, select, update

from daily10 import config, content, db, generate, grade, scheduler
from daily10.db import (
    AnswerLog,
    DailySession,
    Enrollment,
    Faculty,
    PastAnswer,
    PastQuestion,
    Question,
    QuestionReport,
    Review,
    Student,
    Subject,
    Topic,
    TopicProgress,
    WrittenAnswer,
)


log = logging.getLogger(__name__)

REPORTS_TO_HIDE = 2       # distinct students saying "this is wrong" before it's pulled from sessions
OFTEN_MISSED_MIN = 10     # class answers before "most students miss this one" can be said
OFTEN_MISSED_BELOW = 0.5


class NotFound(LookupError):
    pass


# --- Teachers: courses ---------------------------------------------------------------------

def _code_from_name(name: str) -> str:
    """A short unique code when the teacher doesn't give one: "Class 8 Maths" -> "C8M-4K7Q"."""
    import re

    words = re.findall(r"[A-Za-z0-9]+", name)
    stem = "".join(w[0] for w in words)[:6].upper() or "COURSE"
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O or 1/I: codes get read aloud
    return f"{stem}-{''.join(secrets.choice(alphabet) for _ in range(4))}"


def create_subject(code: str | None, name: str, department: str = "", semester: int = 0,
                   created_by: int | None = None, exam_date: date | None = None) -> Subject:
    """A new course. Codes are unique across every teacher; with no code, one is made from the name."""
    code = (code or "").strip().upper() or _code_from_name(name)
    with db.session() as s:
        if s.scalar(select(Subject.id).where(Subject.code == code)):
            raise ValueError(f"The code {code} is already taken. Pick another, or leave it empty for one to be made.")
        subject = Subject(code=code, name=name.strip(), department=department, semester=semester,
                          created_by=created_by, exam_date=exam_date)
        s.add(subject)
        s.commit()
        return subject


def invite_code(subject_code: str, reset: bool = False) -> str:
    """The course's join code, made on first use. reset=True makes a new one: old links stop working."""
    subject = get_subject(subject_code)
    with db.session() as s:
        sub = s.get(Subject, subject.id)
        if reset or not sub.invite_code:
            sub.invite_code = secrets.token_urlsafe(9)   # 12 characters, about 72 bits: can't be guessed
            s.commit()
        return sub.invite_code


def course_for_invite(invite: str) -> dict:
    """What a student sees before joining: the course and who teaches it. Nothing else is shown."""
    with db.session() as s:
        sub = s.scalar(select(Subject).where(Subject.invite_code == (invite or "").strip())) if invite else None
        if sub is None:
            raise NotFound("This invite link isn't valid. Ask your teacher for a new one.")
        teacher = s.get(Faculty, sub.created_by) if sub.created_by else None
        topics = s.scalar(select(func.count(Topic.id)).where(Topic.subject_id == sub.id))
        return {"code": sub.code, "name": sub.name, "teacher": teacher.name if teacher else None,
                "topics": topics, "exam_date": sub.exam_date.isoformat() if sub.exam_date else None}


def join(student_code: str, invite: str, exam_date: date | None = None) -> dict:
    """Enrol a student through a teacher's invite link (the only way into a course)."""
    course = course_for_invite(invite)
    enroll(student_code, course["code"], exam_date)
    return course


def is_enrolled(student_code: str, subject_code: str) -> bool:
    student, subject = get_student(student_code), get_subject(subject_code)
    with db.session() as s:
        return s.scalar(select(Enrollment.id).where(Enrollment.student_id == student.id,
                                                    Enrollment.subject_id == subject.id)) is not None


def set_question_marks(subject_code: str, marks: list[int]) -> dict:
    """The marks this course's questions are set for, e.g. [6, 8, 10]. Applies to questions
    generated from now on; existing ones keep their marks (regenerate a topic to change them)."""
    clean = sorted({int(m) for m in marks})
    if not 2 <= len(clean) <= 4 or not all(1 <= m <= 20 for m in clean):
        raise ValueError("Give 2 to 4 different marks between 1 and 20, e.g. 6, 8, 10.")
    subject = get_subject(subject_code)
    with db.session() as s:
        sub = s.get(Subject, subject.id)
        sub.question_marks = clean
        s.commit()
    return {"code": subject.code, "question_marks": clean}


def add_syllabus(subject_code: str, text: str, llm, replace: bool = False) -> dict:
    """
    Read a syllabus into daily topics, one per syllabus item, unit by unit (one LLM call). The
    topics have no notes yet: generate_questions writes them (marked as written by AI). With
    replace=True, the course's current topics are removed first, which is allowed only while no
    student has practised any of them.
    """
    syllabus = generate.read_syllabus(text, llm)
    subject = get_subject(subject_code)
    with db.session() as s:
        existing = s.scalars(select(Topic).where(Topic.subject_id == subject.id)).all()
        if replace and existing:
            ids = [t.id for t in existing]
            if s.scalar(select(func.count()).select_from(TopicProgress).where(TopicProgress.topic_id.in_(ids))):
                raise ValueError("Students have already practised this course's topics, so they can't be replaced. "
                                 "Create a new course for the syllabus instead.")
            qids = list(s.scalars(select(Question.id).where(Question.topic_id.in_(ids))))
            if qids:
                s.execute(delete(Review).where(Review.question_id.in_(qids)))
                s.execute(delete(QuestionReport).where(QuestionReport.question_id.in_(qids)))
                s.execute(delete(Question).where(Question.id.in_(qids)))
            s.execute(update(PastQuestion).where(PastQuestion.topic_id.in_(ids)).values(topic_id=None))
            # Sessions already built around a removed topic are rebuilt on the next visit.
            for ds in s.scalars(select(DailySession).where(DailySession.day >= config.local_today())):
                if (ds.plan.get("card") or {}).get("topic_id") in ids:
                    s.delete(ds)
            s.execute(delete(Topic).where(Topic.id.in_(ids)))
            existing = []
        start = max((t.position for t in existing), default=0)
        n = 0
        for unit in syllabus.units:
            for title in unit.topics:
                n += 1
                s.add(Topic(subject_id=subject.id, position=start + n, source=f"Syllabus · {unit.title}"[:300],
                            text="", title=title, unit=unit.title[:200], notes_origin="ai"))
        sub = s.get(Subject, subject.id)
        sub.syllabus = syllabus.model_dump()
        s.commit()
    return {"units": len(syllabus.units), "topics_added": n,
            "next": "Generate: notes are written for each topic, then its questions"}


def get_subject(code: str) -> Subject:
    with db.session() as s:
        subject = s.scalar(select(Subject).where(Subject.code == code.strip().upper()))
        if not subject:
            raise NotFound(f"No subject {code}")
        return subject


def add_notes(subject_code: str, texts: list[tuple[str, str]]) -> int:
    """Append topics from (source name, text) pairs, in order. Returns topics added."""
    subject = get_subject(subject_code)
    with db.session() as s:
        position = s.scalar(select(func.coalesce(func.max(Topic.position), 0)).where(Topic.subject_id == subject.id))
        added = 0
        for source, text in texts:
            for t in content.split_into_topics(text, source):
                position += 1
                s.add(Topic(subject_id=subject.id, position=position, source=t["source"], text=t["text"]))
                added += 1
        s.commit()
    log.info(f"Added {added} topics to {subject.code}")
    return added


def add_past_paper(subject_code: str, text: str, year: int | None = None) -> int:
    """Split a past exam paper into questions, match each to a topic, update exam weights."""
    subject = get_subject(subject_code)
    with db.session() as s:
        topics = s.scalars(select(Topic).where(Topic.subject_id == subject.id).order_by(Topic.position)).all()
        if not topics:
            raise ValueError("Add the notes or the syllabus before the past papers (questions are matched to topics).")
        questions = content.split_past_paper(text)
        # Match on the title too: a topic from a syllabus may not have notes yet.
        matches = content.match_to_topics([q["text"] for q in questions],
                                          [{"text": f"{t.title} {t.unit} {t.text}"} for t in topics])
        for q, idx in zip(questions, matches):
            topic = topics[idx] if idx is not None else None
            s.add(PastQuestion(subject_id=subject.id, topic_id=topic.id if topic else None,
                               text=q["text"], year=year, marks=q["marks"]))
            if topic:
                topic.exam_weight += 1
        s.commit()
        return len(questions)


def _published() -> str:
    """Status for generated content that passed its automatic checks: live, unless auto-publish is off."""
    return "approved" if config.auto_publish() else "draft"


def _store_simple(topic: Topic, layer: "generate.SimpleLayer") -> bool:
    """Save a topic's simple layer (live with auto-publish, else a draft). False if the model gave nothing usable."""
    if not layer.has_content():
        return False
    topic.simple_explanation, topic.analogy = layer.simple_explanation.strip(), layer.analogy.strip()
    topic.glossary = [g.model_dump() for g in layer.glossary]
    topic.simple_status = _published()
    return True


def _rubric_dump(q: "generate.GeneratedQuestion") -> list[dict]:
    return [p.model_dump() for p in q.rubric]


# Questions on notes the AI wrote from a syllabus wait for a second model (a different family) to
# agree before they go live: there's no teacher's source to check them against (generate.py).
AWAITING_CHECK = "waiting for the AI check (notes written by AI from the syllabus)"


def _new_question_row(topic: Topic, q: "generate.GeneratedQuestion", issue: str | None, reason: str = "") -> Question:
    live = _published()
    if topic.notes_origin == "ai" and not issue:
        return Question(topic_id=topic.id, kind="written", prompt=q.question, marks=q.marks, rubric=_rubric_dump(q),
                        model_answer=q.model_answer, explanation=q.tip, evidence=q.evidence, level=q.level,
                        status="draft", status_reason=AWAITING_CHECK)
    return Question(topic_id=topic.id, kind="written", prompt=q.question, marks=q.marks, rubric=_rubric_dump(q),
                    model_answer=q.model_answer, explanation=q.tip, evidence=q.evidence, level=q.level,
                    status="auto_rejected" if issue else live,
                    status_reason=issue or reason or ("published: passed the automatic checks" if live == "approved" else ""))


def generate_questions(subject_code: str, llm, only_missing: bool = True, limit: int | None = None,
                       judge_llm=None) -> dict:
    """
    Run the LLM over each topic that has no written questions yet: title, summary, key points,
    the simple layer and written questions (at the course's marks) with marking schemes. Questions
    whose every marking point is backed by the notes go live straight away (auto-publish); the rest
    are auto_rejected. A topic's existing title, summary and simple layer are kept (faculty may have
    edited them). `limit` counts topics, to stay inside free-tier quotas.

    A topic from a syllabus with no notes first gets notes written by the AI (one more call). Its
    questions go live only once `judge_llm` (a different model family) agrees with each of them;
    without a judge they wait as drafts for run_ai_check (check_questions).
    """
    subject = get_subject(subject_code)
    marks = generate.course_marks(subject.question_marks)
    stats = {"topics": 0, "published": 0, "draft": 0, "auto_rejected": 0, "failed_topics": 0, "simple_explanations": 0,
             "notes_written": 0, "held_for_check": 0}
    with db.session() as s:
        topics = s.scalars(select(Topic).where(Topic.subject_id == subject.id).order_by(Topic.position)).all()
        for i, topic in enumerate(topics):
            has_written = any(q.kind == "written" and q.status != "rejected" for q in topic.questions)
            if only_missing and has_written:
                continue
            if limit is not None and stats["topics"] >= limit:
                break
            try:
                if not topic.text.strip():
                    near = [t.title for t in topics[max(0, i - 2):i + 3] if t.id != topic.id and t.unit == topic.unit]
                    topic.text = generate.write_notes(topic.title, topic.unit, subject.name, llm, near,
                                                      (subject.syllabus or {}).get("books", []))
                    topic.notes_origin = "ai"
                    stats["notes_written"] += 1
                    s.commit()          # keep the notes even if the questions fail: no second call for them
                pack = generate.generate_pack(topic.text, llm, marks)
            except Exception as e:
                log.error(f"Generation failed for topic {topic.id}: {e}")
                stats["failed_topics"] += 1
                continue
            topic.title = topic.title or pack.title
            topic.summary = topic.summary or pack.summary
            topic.key_points = topic.key_points or pack.key_points
            if not topic.simple_status:
                stats["simple_explanations"] += _store_simple(topic, pack)
            rows = []
            for q in pack.questions:
                row = _new_question_row(topic, q, generate.grounding_issue(q, topic.text))
                s.add(row)
                rows.append(row)
            s.flush()
            held = [r for r in rows if r.status_reason == AWAITING_CHECK]
            if held and judge_llm is not None:
                _second_opinion(held, topic, judge_llm)
            for row in rows:
                if row.status_reason == AWAITING_CHECK:
                    stats["held_for_check"] += 1
                else:
                    stats["published" if row.status == "approved" else row.status] += 1
            stats["topics"] += 1
            for row in topic.questions:
                if row.status == "approved" and row.kind == "written":
                    _queue_for_learners(s, row)
            s.commit()
    return stats


def _second_opinion(rows: list[Question], topic: Topic, judge_llm) -> None:
    """The independent check on questions held back (AI-written notes), one judge call per question.
    Agreed ones go live; flagged ones stay drafts with the reason, for the teacher to look at."""
    from daily10 import quality

    items = [{"id": r.id, "notes": topic.text, "prompt": r.prompt, "marks": r.marks, "rubric": r.rubric} for r in rows]
    verdicts = quality.judge(items, judge_llm)
    for r, item in zip(rows, items):
        verdict = verdicts.get(r.id) or {"error": "no verdict"}
        if "error" in verdict:
            continue                                        # stays held; run_ai_check retries it
        reason = quality.flag_reason(item, verdict)
        if reason:
            r.status_reason = f"{quality.FLAGGED}: {reason}"
        else:
            r.status, r.status_reason = _published(), quality.PASSED


def list_questions(subject_code: str, status: str | None = None) -> list[dict]:
    subject = get_subject(subject_code)
    with db.session() as s:
        stmt = select(Question, Topic).join(Topic).where(Topic.subject_id == subject.id)
        if status:
            stmt = stmt.where(Question.status == status)
        rows = s.execute(stmt.order_by(Topic.position, Question.id)).all()
        views = [_question_view(q, t, reveal=True) for q, t in rows]
        # Reported or AI-flagged questions first: they need a closer look.
        return sorted(views, key=lambda v: not (v["reports"] or v["status_reason"].startswith("AI check flagged")))


def _queue_for_learners(s, q: Question) -> None:
    """A question approved after students already practised its topic reaches them as a review
    today, instead of never (reviews otherwise start only when a question is answered)."""
    learners = s.scalars(select(TopicProgress.student_id).where(TopicProgress.topic_id == q.topic_id))
    have = set(s.scalars(select(Review.student_id).where(Review.question_id == q.id)))
    today = config.local_today()
    for student_id in set(learners) - have:
        s.add(Review(student_id=student_id, question_id=q.id, box=0, due_on=today, attempts=0, correct=0))


def _set_status(s, q: Question, status: str, reason: str) -> None:
    """Change a question's status. Approving it means faculty looked at it, so earlier student
    reports are settled (a new report starts the count again)."""
    was = q.status
    q.status, q.status_reason = status, reason
    if status == "approved":
        if q.reports:
            q.reports = 0
            s.execute(delete(QuestionReport).where(QuestionReport.question_id == q.id))
        if was != "approved":
            _queue_for_learners(s, q)


def set_question_status(question_id: int, status: str, reason: str = "") -> None:
    if status not in ("approved", "rejected", "draft"):
        raise ValueError("status must be approved, rejected or draft")
    with db.session() as s:
        q = s.get(Question, question_id)
        if not q:
            raise NotFound(f"No question {question_id}")
        _set_status(s, q, status, reason)
        s.commit()


def set_question_statuses(question_ids: list[int], status: str, reason: str = "") -> int:
    """Several at once (bulk approve, and undo). Unknown ids are skipped. Returns how many changed."""
    if status not in ("approved", "rejected", "draft"):
        raise ValueError("status must be approved, rejected or draft")
    with db.session() as s:
        n = 0
        for q in s.scalars(select(Question).where(Question.id.in_(question_ids or [-1]))):
            _set_status(s, q, status, reason or q.status_reason)
            n += 1
        s.commit()
        return n


def approve_checked(subject_code: str, topic_id: int | None = None) -> list[int]:
    """
    Approve every draft that passed the independent AI check and that no student reported, so a
    busy faculty member clears the routine ones in one tap. Flagged and reported questions still
    need a look one by one. Returns the ids (for undo).
    """
    from daily10 import quality

    subject = get_subject(subject_code)
    with db.session() as s:
        stmt = (select(Question).join(Topic).where(Topic.subject_id == subject.id, Question.status == "draft",
                                                   Question.status_reason == quality.PASSED, Question.reports == 0))
        if topic_id is not None:
            stmt = stmt.where(Question.topic_id == topic_id)
        ids = []
        for q in s.scalars(stmt):
            _set_status(s, q, "approved", "approved in bulk: passed the AI check")
            ids.append(q.id)
        s.commit()
        return ids


def set_question_level(question_id: int, level: str) -> dict:
    """Re-tag a question warmup / core / exam. Its content doesn't change, so it keeps its status."""
    if level not in generate.LEVELS:
        raise ValueError(f"level must be one of {', '.join(generate.LEVELS)}")
    with db.session() as s:
        q = s.get(Question, question_id)
        if not q:
            raise NotFound(f"No question {question_id}")
        q.level = level
        s.commit()
        return _question_view(q, q.topic, reveal=True)


def _explanation_view(t: Topic) -> dict:
    return {"topic_id": t.id, "position": t.position, "title": t.title or t.source, "summary": t.summary,
            "simple_explanation": t.simple_explanation, "analogy": t.analogy, "glossary": t.glossary or [],
            "status": t.simple_status}


def list_explanations(subject_code: str, status: str | None = None) -> list[dict]:
    """Topics' simple layers for faculty review (topics without one are left out)."""
    subject = get_subject(subject_code)
    with db.session() as s:
        stmt = select(Topic).where(Topic.subject_id == subject.id, Topic.simple_status != "")
        if status:
            stmt = stmt.where(Topic.simple_status == status)
        return [_explanation_view(t) for t in s.scalars(stmt.order_by(Topic.position))]


def review_explanation(topic_id: int, status: str, changes: dict | None = None) -> dict:
    """
    Approve or reject a topic's simple layer, optionally fixing the wording first. Glossary terms
    must still appear in the topic's notes; students see the layer only once it is approved.
    """
    if status not in ("approved", "rejected", "draft"):
        raise ValueError("status must be approved, rejected or draft")
    changes = {k: v for k, v in (changes or {}).items() if v is not None}
    unknown = set(changes) - {"simple_explanation", "analogy", "glossary"}
    if unknown:
        raise ValueError(f"Can't edit {sorted(unknown)}")
    with db.session() as s:
        t = s.get(Topic, topic_id)
        if not t:
            raise NotFound(f"No topic {topic_id}")
        if "simple_explanation" in changes:
            t.simple_explanation = changes["simple_explanation"].strip()
        if "analogy" in changes:
            t.analogy = changes["analogy"].strip()
        if "glossary" in changes:
            terms = [generate.GlossaryTerm.model_validate(g) for g in changes["glossary"]]
            t.glossary = [g.model_dump() for g in generate.grounded_glossary(terms, t.text)]
        if status == "approved" and not (t.simple_explanation or t.glossary):
            raise ValueError("Nothing to approve: this topic has no simple explanation yet.")
        t.simple_status = status
        s.commit()
        return _explanation_view(t)


# --- Model answers for past exam questions -----------------------------------------------------

def _norm_question(text: str) -> str:
    return " ".join(text.lower().split())


def _answer_meta(marks: int | None) -> dict:
    m = marks or generate.DEFAULT_MARKS
    return {"marks": m, "words": m * generate.WORDS_PER_MARK, "minutes": max(2, round(m * generate.MINUTES_PER_MARK))}


def _past_view(pq: PastQuestion) -> dict:
    t = pq.topic
    return {"id": pq.id, "text": pq.text, "year": pq.year, "topic_id": pq.topic_id,
            "topic": (t.title or t.source) if t else None, "status": pq.answer_status,
            "check": pq.answer_check, "answer": pq.model_answer, **_answer_meta(pq.marks)}


def generate_model_answers(subject_code: str, llm, only_missing: bool = True, limit: int | None = None) -> dict:
    """
    Write a model answer (live with auto-publish when its quotes check out) for each past exam question matched to a
    topic. The same question asked in several years is generated once and shared.
    `limit` counts LLM calls.
    """
    subject = get_subject(subject_code)
    stats = {"model_answers": 0, "reused": 0, "failed": 0, "no_topic": 0, "waiting_for_notes": 0}
    with db.session() as s:
        pqs = s.scalars(select(PastQuestion).where(PastQuestion.subject_id == subject.id)
                        .order_by(PastQuestion.id)).all()
        done = {_norm_question(p.text): p for p in pqs if p.answer_status and p.model_answer}
        calls = 0
        for pq in pqs:
            if pq.topic is None:
                stats["no_topic"] += 1
                continue
            if only_missing and pq.answer_status:
                continue
            if not pq.topic.text.strip():        # a syllabus topic whose notes aren't written yet
                stats["waiting_for_notes"] += 1
                continue
            twin = done.get(_norm_question(pq.text))
            if twin is not None and twin.id != pq.id and (twin.marks or 0) == (pq.marks or 0):
                pq.model_answer, pq.answer_status, pq.answer_check = twin.model_answer, twin.answer_status, twin.answer_check
                stats["reused"] += 1
                s.commit()
                continue
            if limit is not None and calls >= limit:
                break
            calls += 1
            try:
                answer, check = generate.generate_model_answer(pq.text, pq.topic.text, llm, pq.marks)
            except Exception as e:
                log.error(f"Model answer failed for past question {pq.id}: {e}")
                stats["failed"] += 1
                continue
            # Live straight away (auto-publish) unless its quotes didn't check out against the notes.
            unbacked = "aren't in the notes" in check or "no quotes" in check
            if pq.topic.notes_origin == "ai":
                check = f"{check} Notes written by AI from the syllabus.".strip()
            pq.model_answer, pq.answer_status, pq.answer_check = answer.model_dump(), "draft" if unbacked else _published(), check
            done[_norm_question(pq.text)] = pq
            stats["model_answers"] += 1
            s.commit()
    return stats


def list_model_answers(subject_code: str, status: str | None = None) -> list[dict]:
    """Past exam questions with their model answers, for faculty review."""
    subject = get_subject(subject_code)
    with db.session() as s:
        stmt = select(PastQuestion).where(PastQuestion.subject_id == subject.id, PastQuestion.answer_status != "")
        if status:
            stmt = stmt.where(PastQuestion.answer_status == status)
        out, seen = [], {}
        for p in s.scalars(stmt.order_by(PastQuestion.topic_id, PastQuestion.id)):
            key = (_norm_question(p.text), p.marks or 0)
            if key in seen:  # the same question from another year: one review covers both
                seen[key]["asked"] += 1
                continue
            seen[key] = _past_view(p) | {"asked": 1}
            out.append(seen[key])
        return out


def review_model_answer(past_question_id: int, status: str, answer: dict | None = None) -> dict:
    """
    Approve, reject or send back a model answer, optionally replacing it with an edited version.
    Edits get the same checks as generated answers (shape, diagrams, mnemonic initials). The
    decision applies to every copy of the same question from other years.
    """
    if status not in ("approved", "rejected", "draft"):
        raise ValueError("status must be approved, rejected or draft")
    with db.session() as s:
        pq = s.get(PastQuestion, past_question_id)
        if pq is None:
            raise NotFound(f"No past question {past_question_id}")
        if answer is not None:
            ma = generate.ModelAnswer.model_validate(answer)
            ma.diagrams = [d.tidy() for d in ma.diagrams if d.tidy().usable()]
            if ma.mnemonic and not generate.mnemonic_ok(ma.mnemonic):
                raise ValueError("The mnemonic's letters don't match the terms it stands for.")
            if not ma.introduction.strip() or not ma.sections:
                raise ValueError("A model answer needs an introduction and at least one section.")
            pq.model_answer = ma.model_dump()
            pq.answer_check = ""
        if status == "approved" and not pq.model_answer:
            raise ValueError("Nothing to approve: this question has no model answer yet.")
        twins = s.scalars(select(PastQuestion).where(PastQuestion.subject_id == pq.subject_id,
                                                     PastQuestion.id != pq.id)).all()
        for p in [pq] + [t for t in twins if _norm_question(t.text) == _norm_question(pq.text)
                         and (t.marks or 0) == (pq.marks or 0)]:
            p.model_answer, p.answer_status, p.answer_check = pq.model_answer, status, pq.answer_check
        s.commit()
        return _past_view(pq)


def regenerate_model_answer(past_question_id: int, llm) -> dict:
    """Write a fresh draft for one past question (e.g. after rejecting the first one)."""
    with db.session() as s:
        pq = s.get(PastQuestion, past_question_id)
        if pq is None:
            raise NotFound(f"No past question {past_question_id}")
        if pq.topic is None:
            raise ValueError("This question isn't matched to a topic, so there are no notes to answer from.")
        answer, check = generate.generate_model_answer(pq.text, pq.topic.text, llm, pq.marks)
        pq.model_answer, pq.answer_status, pq.answer_check = answer.model_dump(), "draft", check
        s.commit()
        return _past_view(pq)


def _enrolled_subject_ids(s, student: Student) -> list[int]:
    return list(s.scalars(select(Enrollment.subject_id).where(Enrollment.student_id == student.id)))


def _require_enrolled(s, student: Student, subject_id: int, not_found: str) -> None:
    """Courses are private: a student sees only the courses they joined. Anything else is "not found"."""
    if subject_id not in _enrolled_subject_ids(s, student):
        raise NotFound(not_found)


def _question_subject_id(s, q: Question) -> int:
    return s.get(Topic, q.topic_id).subject_id


def past_papers(student_code: str) -> list[dict]:
    """
    Past exam questions for the student's subjects, in syllabus order, one entry per distinct
    question (with every year it was asked). Model answers show only once faculty approve them.
    """
    student = get_student(student_code)
    with db.session() as s:
        out = []
        written = set(s.scalars(select(PastAnswer.past_question_id).where(PastAnswer.student_id == student.id)))
        for sid in _enrolled_subject_ids(s, student):
            subject = s.get(Subject, sid)
            pqs = s.scalars(select(PastQuestion).where(PastQuestion.subject_id == sid)).all()
            groups: dict[str, list[PastQuestion]] = {}
            for p in pqs:
                groups.setdefault(_norm_question(p.text), []).append(p)
            items = []
            for group in groups.values():
                group.sort(key=lambda p: (p.answer_status != "approved", -(p.year or 0), p.id))
                p = group[0]
                items.append({
                    "id": p.id, "text": p.text, "marks": _answer_meta(p.marks)["marks"],
                    "years": sorted({g.year for g in group if g.year}, reverse=True), "asked": len(group),
                    "topic": (p.topic.title or p.topic.source) if p.topic else None,
                    "position": p.topic.position if p.topic else 10**6,
                    "has_answer": p.answer_status == "approved",
                    "written": any(g.id in written for g in group),
                })
            items.sort(key=lambda i: (i["position"], -i["asked"], i["id"]))
            out.append({"code": subject.code, "name": subject.name, "questions": items})
        return out


def past_paper(student_code: str, past_question_id: int) -> dict:
    """One past exam question: the approved model answer and the student's own attempt."""
    student = get_student(student_code)
    with db.session() as s:
        pq = s.get(PastQuestion, past_question_id)
        if pq is None or pq.subject_id not in _enrolled_subject_ids(s, student):
            raise NotFound(f"No past question {past_question_id}")
        mine = s.scalar(select(PastAnswer).where(PastAnswer.student_id == student.id,
                                                 PastAnswer.past_question_id == pq.id))
        years = sorted({p.year for p in s.scalars(select(PastQuestion).where(PastQuestion.subject_id == pq.subject_id))
                        if p.year and _norm_question(p.text) == _norm_question(pq.text)}, reverse=True)
        return {"id": pq.id, "text": pq.text, "subject": s.get(Subject, pq.subject_id).name,
                "topic": (pq.topic.title or pq.topic.source) if pq.topic else None, "years": years,
                "answer": pq.model_answer if pq.answer_status == "approved" else None,
                "pending": pq.answer_status == "draft",
                "mine": mine.text if mine else "", **_answer_meta(pq.marks)}


# --- Students: browse and search their notes ---------------------------------------------------------

def student_topics(student_code: str) -> list[dict]:
    """Every topic of the student's subjects, in syllabus order, marked learned / next / later."""
    student = get_student(student_code)
    with db.session() as s:
        learned = dict(s.execute(select(TopicProgress.topic_id, TopicProgress.learned_on)
                                 .where(TopicProgress.student_id == student.id)).all())
        out = []
        for sid in _enrolled_subject_ids(s, student):
            sub = s.get(Subject, sid)
            topics = s.scalars(select(Topic).where(Topic.subject_id == sid).order_by(Topic.position)).all()
            nxt = next((t.id for t in topics if t.id not in learned), None)
            out.append({"code": sub.code, "name": sub.name, "topics": [
                {"id": t.id, "number": i, "title": t.title or t.source, "summary": t.summary[:160],
                 "exam_weight": t.exam_weight, "learned_on": learned[t.id].isoformat() if t.id in learned else None,
                 "next": t.id == nxt}
                for i, t in enumerate(topics, 1)]})
        return out


def student_topic(student_code: str, topic_id: int) -> dict:
    """One topic to read again: summary, key points, the simple version, the notes, its past questions."""
    student = get_student(student_code)
    with db.session() as s:
        t = s.get(Topic, topic_id)
        if t is None or t.subject_id not in _enrolled_subject_ids(s, student):
            raise NotFound(f"No topic {topic_id}")
        ids = list(s.scalars(select(Topic.id).where(Topic.subject_id == t.subject_id).order_by(Topic.position)))
        i = ids.index(t.id)
        learned = s.scalar(select(TopicProgress.learned_on).where(TopicProgress.student_id == student.id,
                                                                  TopicProgress.topic_id == t.id))
        past = s.scalars(select(PastQuestion).where(PastQuestion.topic_id == t.id)
                         .order_by(PastQuestion.year.desc().nulls_last())).all()
        seen, papers = set(), []
        for p in past:
            if _norm_question(p.text) in seen:
                continue
            seen.add(_norm_question(p.text))
            papers.append({"id": p.id, "text": p.text, "year": p.year, "marks": _answer_meta(p.marks)["marks"],
                           "has_answer": p.answer_status == "approved"})
        return {"id": t.id, "number": i + 1, "of": len(ids), "subject": t.subject.name, "subject_code": t.subject.code,
                "title": t.title or t.source, "summary": t.summary, "key_points": t.key_points or [],
                "simple": _simple_layer(t), "source": t.source, "notes": t.text, "exam_weight": t.exam_weight,
                "ai_notes": t.notes_origin == "ai",
                "learned_on": learned.isoformat() if learned else None,
                "previous_id": ids[i - 1] if i > 0 else None, "next_id": ids[i + 1] if i + 1 < len(ids) else None,
                "past_questions": papers}


def _snippet(text: str, query: str, width: int = 280) -> str:
    """The part of a passage around the first query word it contains."""
    import re

    text = " ".join(text.split())
    low = text.lower()
    words = sorted((w for w in re.findall(r"[a-z0-9]{3,}", query.lower())), key=len, reverse=True)
    at = min((i for i in (low.find(w) for w in words) if i >= 0), default=0)
    start = max(0, at - width // 3)
    if start:
        space = text.find(" ", start)
        start = space + 1 if 0 <= space < at else start
    cut = text[start:start + width]
    return ("…" if start else "") + cut + ("…" if start + width < len(text) else "")


def search_student_notes(student_code: str, query: str, limit: int = 12) -> list[dict]:
    """Search the notes of every subject the student takes; best passages first, grouped by topic."""
    from daily10 import retrieval

    student = get_student(student_code)
    query = (query or "").strip()
    if len(query) < 2:
        return []
    with db.session() as s:
        codes = [s.get(Subject, sid).code for sid in _enrolled_subject_ids(s, student)]
    hits = []
    for code in codes:
        for h in retrieval.search_notes(code, query, top_k=limit):
            hits.append(h | {"subject": code})
    hits.sort(key=lambda h: -h["score"])
    out, seen = [], set()
    for h in hits:
        if h["score"] <= 0 or h["topic_id"] in seen:
            continue
        seen.add(h["topic_id"])
        out.append({"topic_id": h["topic_id"], "topic": h["topic"], "subject": h["subject"],
                    "snippet": _snippet(h["content"], query)})
        if len(out) >= limit:
            break
    return out


EDITABLE = {"prompt", "marks", "rubric", "model_answer", "tip"}


def edit_question(question_id: int, changes: dict, editor: str = "faculty") -> dict:
    """
    Change a question's wording, marks, marking scheme or model answer. The result goes through
    the same checks as generated questions (every marking point quoted from the topic's notes,
    points adding up to the marks). A checked edit stays live with auto-publish (it was made by
    a person, or by the agent on a person's request); without auto-publish it waits for approval.
    """
    unknown = set(changes) - EDITABLE
    if unknown:
        raise ValueError(f"Can't edit {sorted(unknown)}; editable fields: {sorted(EDITABLE)}")
    with db.session() as s:
        q = s.get(Question, question_id)
        if not q:
            raise NotFound(f"No question {question_id}")
        merged = {"question": q.prompt, "marks": q.marks, "rubric": q.rubric, "model_answer": q.model_answer,
                  "tip": q.explanation}
        for k, v in changes.items():
            if v is not None:
                merged["question" if k == "prompt" else k] = v
        try:
            checked = generate.checked_question(merged, q.topic.subject.question_marks)
        except Exception as e:
            raise ValueError(f"That edit doesn't make a valid question: {e}")
        issue = generate.grounding_issue(checked, q.topic.text)
        if issue:
            raise ValueError(f"{issue}: quote each point's evidence word for word from topic {q.topic_id}'s notes")
        q.prompt, q.marks, q.rubric, q.level = checked.question, checked.marks, _rubric_dump(checked), checked.level
        q.model_answer, q.explanation, q.evidence = checked.model_answer, checked.tip, checked.evidence
        q.status = _published()
        q.status_reason = f"edited by {editor}" + ("" if q.status == "approved" else "; needs approval")
        s.commit()
        return _question_view(q, q.topic, reveal=True)


def add_question(topic_id: int, q: "generate.GeneratedQuestion", reason: str) -> dict:
    """Save a question written on request (not by bulk generation) after the usual checks."""
    from daily10 import quality

    with db.session() as s:
        topic = s.get(Topic, topic_id)
        if not topic:
            raise NotFound(f"No topic {topic_id}")
        same_topic = [{"id": x.id, "prompt": x.prompt} for x in topic.questions if x.kind == "written"]
        issues = quality.automatic_issues(
            {"id": 10**9, "prompt": q.question, "marks": q.marks, "rubric": _rubric_dump(q),
             "model_answer": q.model_answer, "notes": topic.text}, same_topic)
        row = _new_question_row(topic, q, "; ".join(issues) if issues else None, reason)
        s.add(row)
        s.flush()
        if row.status == "approved":
            _queue_for_learners(s, row)
        s.commit()
        return _question_view(row, topic, reveal=True)


def report_question(question_id: int, reason: str = "", student_id: int | None = None) -> dict:
    """
    A student says the question is wrong. Each student counts once. Faculty see it at the top of
    their review list straight away; after REPORTS_TO_HIDE students it is also pulled from sessions
    until faculty look at it (one confused student can't remove a good question for everyone).
    """
    with db.session() as s:
        q = s.get(Question, question_id)
        if not q:
            raise NotFound(f"No question {question_id}")
        if student_id is not None:
            _require_enrolled(s, s.get(Student, student_id), _question_subject_id(s, q), f"No question {question_id}")
            if s.scalar(select(QuestionReport).where(QuestionReport.student_id == student_id,
                                                     QuestionReport.question_id == q.id)):
                return {"reports": q.reports, "hidden": q.status != "approved"}
            s.add(QuestionReport(student_id=student_id, question_id=q.id, reason=reason.strip()[:200]))
        q.reports += 1
        note = f": {reason.strip()[:200]}" if reason.strip() else ""
        q.status_reason = f"reported by students ({q.reports}){note}"
        if q.reports >= REPORTS_TO_HIDE and q.status == "approved":
            q.status = "draft"
        s.commit()
        return {"reports": q.reports, "hidden": q.status != "approved"}


def topic_overview(subject_code: str) -> list[dict]:
    """Topics with exam weight and question counts: the "most asked topics" view."""
    subject = get_subject(subject_code)
    with db.session() as s:
        topics = s.scalars(select(Topic).where(Topic.subject_id == subject.id).order_by(Topic.position)).all()
        out = []
        for t in topics:
            counts = dict(s.execute(select(Question.status, func.count()).where(Question.topic_id == t.id)
                                    .group_by(Question.status)).all())
            out.append({"id": t.id, "position": t.position, "title": t.title or t.source, "source": t.source,
                        "exam_weight": t.exam_weight, "questions": counts, "simple_status": t.simple_status,
                        "unit": t.unit, "ai_notes": t.notes_origin == "ai", "has_notes": bool(t.text.strip()),
                        "awaiting_check": s.scalar(select(func.count()).where(
                            Question.topic_id == t.id, Question.status_reason == AWAITING_CHECK)) or 0})
        return out


def set_subject_exam_date(subject_code: str, exam_date: date | None) -> dict:
    """Faculty set the exam date once; every enrolled student's plan follows it."""
    subject = get_subject(subject_code)
    with db.session() as s:
        sub = s.get(Subject, subject.id)
        sub.exam_date = exam_date
        if exam_date:
            for e in s.scalars(select(Enrollment).where(Enrollment.subject_id == sub.id)):
                e.exam_date = exam_date
        s.commit()
        return {"code": sub.code, "exam_date": exam_date.isoformat() if exam_date else None}


def _topic(s, topic_id: int) -> Topic:
    t = s.get(Topic, topic_id)
    if not t:
        raise NotFound(f"No topic {topic_id}")
    return t


def rename_topic(topic_id: int, title: str) -> dict:
    with db.session() as s:
        t = _topic(s, topic_id)
        t.title = title.strip()[:200]
        s.commit()
        return {"id": t.id, "title": t.title}


def topic_preview(topic_id: int) -> dict:
    """A topic exactly as a student meets it: the card, then the approved questions (with answers,
    so faculty can try them)."""
    with db.session() as s:
        t = _topic(s, topic_id)
        card = _card(t, t.subject, start_simple=False) | {"simple": _simple_layer(t)}
        questions = [_question_view(q, t, reveal=True) for q in sorted(t.questions, key=lambda q: (scheduler.LEVEL_ORDER.get(q.level, 1), q.id))
                     if q.status == "approved"]
        return {"card": card, "questions": questions, "simple_status": t.simple_status,
                "drafts": sum(q.status == "draft" for q in t.questions)}


# --- Students ------------------------------------------------------------------------------

def register_student(name: str, notify_time: str = "19:00", email: str | None = None) -> Student:
    with db.session() as s:
        student = Student(code=secrets.token_hex(3).upper(), name=name.strip(), notify_time=notify_time, email=email)
        s.add(student)
        s.commit()
        return student


def get_student(code: str) -> Student:
    with db.session() as s:
        student = s.scalar(select(Student).where(Student.code == code.strip().upper()))
        if not student:
            raise NotFound(f"No student {code}")
        return student


def enroll(student_code: str, subject_code: str, exam_date: date | None = None, start_date: date | None = None) -> None:
    """Add a subject. If faculty set the exam date, that's the date (the student's is ignored)."""
    student, subject = get_student(student_code), get_subject(subject_code)
    exam_date = subject.exam_date or exam_date
    if exam_date is None:
        raise ValueError("Pick your exam date: your teacher hasn't set one for this course.")
    with db.session() as s:
        existing = s.scalar(select(Enrollment).where(Enrollment.student_id == student.id,
                                                     Enrollment.subject_id == subject.id))
        if existing:
            existing.exam_date = exam_date
        else:
            s.add(Enrollment(student_id=student.id, subject_id=subject.id,
                             start_date=start_date or config.local_today(), exam_date=exam_date))
        s.commit()


EXPLAIN_STYLES = ("simple", "direct")


def set_preferences(student_code: str, notify_time: str | None = None, name: str | None = None,
                    explain_style: str | None = None, email_reminders: bool | None = None) -> None:
    student = get_student(student_code)
    if explain_style is not None and explain_style not in EXPLAIN_STYLES:
        raise ValueError(f"explain_style must be one of {', '.join(EXPLAIN_STYLES)}")
    with db.session() as s:
        st = s.get(Student, student.id)
        if explain_style is not None:
            st.explain_style = explain_style
        if name:
            st.name = name.strip()[:120]
        if notify_time:
            st.notify_time = notify_time
        if email_reminders is not None:
            st.email_reminders = email_reminders
        s.commit()


# --- The daily session ---------------------------------------------------------------------

def _question_view(q: Question, topic: Topic, reveal: bool = False) -> dict:
    """What a student sees before answering: the question and its marks (the scheme comes after)."""
    view = {"id": q.id, "topic": topic.title or topic.source, "prompt": q.prompt, "marks": q.marks,
            "level": q.level or "core", "words": q.marks * generate.WORDS_PER_MARK,
            "minutes": scheduler.minutes_for_marks(q.marks)}
    if reveal:
        view |= {"topic_id": topic.id, "rubric": q.rubric or [], "model_answer": q.model_answer, "tip": q.explanation,
                 "evidence": q.evidence, "status": q.status, "status_reason": q.status_reason, "reports": q.reports}
    return view


def _subject_plans(s, student: Student) -> list[scheduler.SubjectPlan]:
    learned = set(s.scalars(select(TopicProgress.topic_id).where(TopicProgress.student_id == student.id)))
    plans = []
    for e in s.scalars(select(Enrollment).where(Enrollment.student_id == student.id)):
        topic_ids = list(s.scalars(select(Topic.id).where(Topic.subject_id == e.subject_id).order_by(Topic.position)))
        ready = set(s.scalars(select(Question.topic_id).join(Topic).where(Topic.subject_id == e.subject_id,
                                                                         Question.status == "approved")))
        plans.append(scheduler.SubjectPlan(e.subject_id, e.exam_date, e.start_date, topic_ids, learned, ready))
    return plans


def _simple_layer(topic: Topic) -> dict | None:
    """What students see of the "explain simply" layer: only once faculty approved it."""
    if topic.simple_status != "approved":
        return None
    return {"explanation": topic.simple_explanation, "analogy": topic.analogy, "glossary": topic.glossary or []}


def _terms_in(glossary: list[dict], text: str) -> list[dict]:
    """Glossary entries whose term appears in `text` (a question, its options and explanation)."""
    words = " " + " ".join(generate._words(text)) + " "
    return [g for g in glossary if f" {' '.join(generate._words(g['term']))} " in words]


def _band(s, student: Student, subject_id: int) -> str:
    """
    The student's learner band in one subject, from their last RECENT_ANSWERS answers (so a student
    who improves moves up quickly). Answers from before the history was kept count as a fallback;
    with too few answers either way, the style they chose at sign-up decides.
    """
    recent = s.scalars(select(AnswerLog.correct).where(AnswerLog.student_id == student.id,
                                                       AnswerLog.subject_id == subject_id, AnswerLog.retry.is_(False))
                       .order_by(AnswerLog.id.desc()).limit(scheduler.RECENT_ANSWERS)).all()
    if len(recent) >= scheduler.BAND_MIN_ANSWERS:
        return scheduler.learner_band(len(recent), sum(recent), student.explain_style)
    attempts, correct = s.execute(
        select(func.coalesce(func.sum(Review.attempts), 0), func.coalesce(func.sum(Review.correct), 0))
        .select_from(Review).join(Question).join(Topic)
        .where(Review.student_id == student.id, Topic.subject_id == subject_id)).one()
    return scheduler.learner_band(int(attempts), int(correct), student.explain_style)


def _card(topic: Topic, subject: Subject, start_simple: bool) -> dict:
    return {"topic_id": topic.id, "subject": subject.name, "title": topic.title or topic.source,
            "summary": topic.summary, "key_points": topic.key_points, "source": topic.source,
            "exam_weight": topic.exam_weight, "start_simple": start_simple, "ai_notes": topic.notes_origin == "ai"}


def _new_questions(s, topic: Topic, band: str) -> list[int]:
    available = s.execute(select(Question.id, Question.level)
                          .where(Question.topic_id == topic.id, Question.status == "approved")).all()
    return scheduler.pick_new_questions([(qid, level or "core") for qid, level in available], band)


def _past_question(s, topic: Topic) -> dict | None:
    past = s.scalar(select(PastQuestion).where(PastQuestion.topic_id == topic.id)
                    .order_by(PastQuestion.year.desc().nulls_last(), PastQuestion.id))
    return {"id": past.id, "text": past.text, "year": past.year, "marks": past.marks,
            "has_answer": past.answer_status == "approved"} if past else None


def _build_plan(s, student: Student, today: date, subject_id: int | None = None) -> dict:
    """Today's plan. `subject_id` is the student's own pick; otherwise the most-behind subject."""
    plans = _subject_plans(s, student)
    if subject_id is None:
        chosen = scheduler.pick_subject(plans, today)
    else:
        chosen = next((p for p in plans if p.subject_id == subject_id), None)
        if chosen is None:
            raise NotFound("You're not enrolled in that subject.")
        if scheduler.next_topic(chosen) is None:
            raise ValueError("That subject has no topic ready right now. Its questions are still being prepared.")
    plan: dict = {"day": today.isoformat(), "card": None, "questions": [], "past_question": None, "notes": [],
                  "behind": None}

    for p in plans:
        waiting = scheduler.skipped_topics(p)
        if waiting and scheduler.next_topic(p) is not None:
            name = s.get(Subject, p.subject_id).name
            plan["notes"].append(f"{len(waiting)} {name} topic{'s are' if len(waiting) > 1 else ' is'} still being "
                                 f"checked by your faculty, so we moved on. {'They' if len(waiting) > 1 else 'It'}'ll "
                                 f"come back when ready.")
    if chosen:
        topic = s.get(Topic, scheduler.next_topic(chosen))
        subject = s.get(Subject, chosen.subject_id)
        band = _band(s, student, subject.id)
        plan["card"] = _card(topic, subject, start_simple=band == "struggling")
        plan["questions"] += [{"id": qid, "kind": "new"} for qid in _new_questions(s, topic, band)]
        plan["past_question"] = _past_question(s, topic)
        behind = scheduler.topics_behind(chosen, today)
        if scheduler.is_behind(chosen, today) or behind >= 3:
            plan["behind"] = {"subject": subject.name, "topics": behind}
    elif any(t not in p.learned for p in plans for t in p.topic_ids if today <= p.exam_date):
        plan["notes"].append("Your next topics are waiting for faculty approval, so today is reviews only.")

    k = scheduler.REVIEWS_WITH_NEW_TOPIC if chosen else scheduler.REVIEWS_REVISION_ONLY
    due = [scheduler.DueReview(r.question_id, r.due_on, r.box)
           for r in s.scalars(select(Review).join(Question)
                              .where(Review.student_id == student.id, Review.due_on <= today,
                                     Question.status == "approved"))]
    plan["questions"] += [{"id": qid, "kind": "review"} for qid in scheduler.select_reviews(due, today, k)]
    if not chosen and not plan["questions"] and not plan["notes"]:
        plan["notes"].append("Nothing due today. You're on track!")
    return plan


def _hydrate(s, student: Student, plan: dict, today: date) -> dict:
    """A stored plan as the student sees it: questions without answers, the simple layer, the
    saved outline, and how long it should take."""
    answered = set(s.scalars(select(Review.question_id).where(Review.student_id == student.id,
                                                              Review.last_answered_on == today)))
    questions = []
    for item in plan["questions"]:
        q = s.get(Question, item["id"])
        if q is None or q.kind != "written":
            continue
        questions.append({**_question_view(q, q.topic), "kind": item["kind"], "answered": q.id in answered})
    card = plan.get("card")
    if card:
        topic = s.get(Topic, card["topic_id"])
        card = {"start_simple": False, **card, "simple": _simple_layer(topic) if topic else None}
    past = plan.get("past_question")
    if past and past.get("id"):
        saved = s.scalar(select(PastAnswer.text).where(PastAnswer.student_id == student.id,
                                                       PastAnswer.past_question_id == past["id"]))
        past = {**past, "outline": saved or ""}
    open_qs = [q for q in questions if not q["answered"]]
    minutes = scheduler.estimate_minutes(bool(card), [q["marks"] for q in open_qs], bool(past))
    return {**plan, "card": card, "questions": questions, "past_question": past, "minutes": minutes,
            "behind": plan.get("behind")}


def _has_retired(s, plan: dict) -> bool:
    ids = [i["id"] for i in plan.get("questions", [])]
    return bool(ids) and bool(s.scalar(select(func.count()).select_from(Question).where(
        Question.id.in_(ids), Question.kind != "written")))


def today_session(student_code: str, today: date | None = None) -> dict:
    """Today's session for a student. Built on first open, then fixed for the day."""
    today = today or config.local_today()
    student = get_student(student_code)
    with db.session() as s:
        existing = s.scalar(select(DailySession).where(DailySession.student_id == student.id,
                                                       DailySession.day == today))
        if existing is not None and not existing.completed and _has_retired(s, existing.plan):
            existing.plan = _build_plan(s, student, today)    # planned before multiple choice was retired
            s.commit()
        if existing is None:
            existing = DailySession(student_id=student.id, day=today, plan=_build_plan(s, student, today))
            s.add(existing)
            s.commit()
        view = _hydrate(s, student, dict(existing.plan), today)
        return {**view, "completed": existing.completed, "student": student.name}


def choose_subject(student_code: str, subject_code: str, today: date | None = None) -> dict:
    """
    The student picks today's subject instead of the scheduler. Only before today's session is
    started (nothing answered yet); after that, more study goes through extra_practice.
    """
    today = today or config.local_today()
    student = get_student(student_code)
    subject = get_subject(subject_code)
    with db.session() as s:
        _require_enrolled(s, student, subject.id, f"No subject {subject_code}")
        session = s.scalar(select(DailySession).where(DailySession.student_id == student.id, DailySession.day == today))
        if session is not None:
            ids = [i["id"] for i in session.plan["questions"]]
            started = session.completed or s.scalar(select(func.count()).select_from(Review).where(
                Review.student_id == student.id, Review.question_id.in_(ids or [-1]), Review.last_answered_on == today))
            if started:
                raise ValueError("You've already started today's session. Pick a subject under \"Do more\" instead.")
            if (session.plan.get("card") or {}).get("subject") == subject.name:
                return today_session(student_code, today)
        plan = _build_plan(s, student, today, subject_id=subject.id) | {"chosen_by_student": True}
        if session is None:
            s.add(DailySession(student_id=student.id, day=today, plan=plan))
        else:
            session.plan = plan
        s.commit()
    return today_session(student_code, today)


def test_out(student_code: str, today: date | None = None) -> dict:
    """
    "I know this, test me": swap today's new questions for harder ones (core and exam level) and
    skip the card. Only before any of them is answered; if they get them right, the topic is learned.
    """
    today = today or config.local_today()
    student = get_student(student_code)
    with db.session() as s:
        session = s.scalar(select(DailySession).where(DailySession.student_id == student.id, DailySession.day == today))
        if session is None or not session.plan.get("card"):
            raise ValueError("There's no new topic today.")
        plan = dict(session.plan)
        new_ids = [i["id"] for i in plan["questions"] if i["kind"] == "new"]
        if s.scalar(select(func.count()).select_from(Review).where(
                Review.student_id == student.id, Review.question_id.in_(new_ids or [-1]),
                Review.last_answered_on == today)):
            raise ValueError("You've already started these questions.")
        topic = s.get(Topic, plan["card"]["topic_id"])
        harder = _new_questions(s, topic, "confident")
        plan["questions"] = [{"id": qid, "kind": "new"} for qid in harder] + \
                            [i for i in plan["questions"] if i["kind"] != "new"]
        plan["tested_out"] = True
        session.plan = plan
        s.commit()
    return today_session(student_code, today)


def extra_practice(student_code: str, kind: str, today: date | None = None, subject_code: str | None = None) -> dict:
    """
    More than ten minutes, on the student's terms:
      "topic"     the next topic now (a card and its questions), up to MAX_EXTRA_TOPICS a day
      "mistakes"  up to 5 questions they got wrong before, weakest first
    Answers count like any other (spaced repetition, progress); today's session is unchanged.
    """
    today = today or config.local_today()
    student = get_student(student_code)
    with db.session() as s:
        if kind == "mistakes":
            rows = s.execute(
                select(Question, Topic).join(Review, Review.question_id == Question.id).join(Topic)
                .where(Review.student_id == student.id, Question.status == "approved",
                       Review.correct < Review.attempts,
                       (Review.last_answered_on.is_(None)) | (Review.last_answered_on != today))
                .order_by(Review.box, (Review.attempts - Review.correct).desc(), Question.id).limit(5)).all()
            return {"kind": "mistakes", "card": None,
                    "questions": [{**_question_view(q, t), "kind": "review", "answered": False} for q, t in rows]}
        if kind != "topic":
            raise ValueError("kind must be topic or mistakes")
        session = s.scalar(select(DailySession).where(DailySession.student_id == student.id, DailySession.day == today))
        todays = (session.plan.get("card") or {}).get("topic_id") if session else None
        extra_today = s.scalar(select(func.count()).select_from(TopicProgress).where(
            TopicProgress.student_id == student.id, TopicProgress.learned_on == today,
            TopicProgress.topic_id != (todays or -1)))
        if extra_today >= scheduler.MAX_EXTRA_TOPICS:
            raise ValueError("That's plenty of new topics for one day: they stick better spread out. "
                             "Try \"Rewrite my weak answers\", or come back tomorrow.")
        plans = _subject_plans(s, student)
        if subject_code:
            wanted = get_subject(subject_code).id
            _require_enrolled(s, student, wanted, f"No subject {subject_code}")
            plans = [p for p in plans if p.subject_id == wanted]
            if not plans:
                raise NotFound("You're not enrolled in that subject.")
        for p in plans:
            if todays:
                p.learned = p.learned | {todays}
        chosen = scheduler.pick_extra(plans, today)
        if chosen is None:
            if any(t not in p.learned for p in plans for t in p.topic_ids):
                raise NotFound("The next topics are still being checked by your faculty. "
                               "Try \"Rewrite my weak answers\" for now.")
            raise NotFound("You've done every topic. Nice! Rewrite your weak answers to keep them fresh.")
        topic = s.get(Topic, scheduler.next_topic(chosen))
        subject = s.get(Subject, chosen.subject_id)
        band = _band(s, student, subject.id)
        qs = [s.get(Question, qid) for qid in _new_questions(s, topic, band)]
        return {"kind": "topic",
                "card": _card(topic, subject, start_simple=band == "struggling") | {"simple": _simple_layer(topic)},
                "questions": [{**_question_view(q, topic), "kind": "new", "answered": False} for q in qs]}


def save_outline(student_code: str, past_question_id: int, text: str) -> dict:
    """Keep the student's outline for a past exam question, and return what to compare it with:
    the key points of the topic it was matched to."""
    student = get_student(student_code)
    with db.session() as s:
        past = s.get(PastQuestion, past_question_id)
        if past is None:
            raise NotFound(f"No past question {past_question_id}")
        _require_enrolled(s, student, past.subject_id, f"No past question {past_question_id}")
        row = s.scalar(select(PastAnswer).where(PastAnswer.student_id == student.id,
                                                PastAnswer.past_question_id == past.id))
        if row is None:
            row = PastAnswer(student_id=student.id, past_question_id=past.id, text="")
            s.add(row)
        row.text = text.strip()[:5000]
        from daily10.db import _now
        row.updated_at = _now()
        topic = past.topic
        s.commit()
        return {"saved": True, "topic": (topic.title or topic.source) if topic else None,
                "key_points": topic.key_points if topic else [], "summary": topic.summary if topic else "",
                "model_answer": past.model_answer if past.answer_status == "approved" else None,
                **_answer_meta(past.marks)}


def _class_accuracy(s, question_id: int) -> tuple[int, int]:
    attempts, correct = s.execute(select(func.coalesce(func.sum(Review.attempts), 0),
                                         func.coalesce(func.sum(Review.correct), 0))
                                  .where(Review.question_id == question_id)).one()
    return int(attempts), int(correct)


def submit_answer(student_code: str, question_id: int, text: str | None = None, today: date | None = None,
                  retry: bool = False, llm=None, covered: list[int] | None = None, partly: list[int] | None = None,
                  source: str = "typed") -> dict:
    """
    Mark a written answer and update spaced repetition.

    With `text`, the answer is marked point by point against the question's scheme by `llm`
    (see grade.py). If the model can't be used, nothing is recorded and the reply says
    {"needs_self_mark": true} with the scheme, so the student ticks what their answer covered and
    sends `covered` (and `partly`) instead. Scoring at least grade.PASS_SHARE of the marks counts
    as knowing it: the question moves up a Leitner box; below that it comes back tomorrow.

    retry=True is the rewrite after seeing the scheme: it's marked and kept, but doesn't move the
    box, since writing it a minute after reading the answer isn't recall.
    """
    today = today or config.local_today()
    student = get_student(student_code)
    with db.session() as s:
        q = s.get(Question, question_id)
        if q is None or q.kind != "written":
            raise NotFound(f"No question {question_id}")
        _require_enrolled(s, student, _question_subject_id(s, q), f"No question {question_id}")
        rubric = q.rubric or []
        text = (text or "").strip()
        if covered is not None or partly is not None:
            result = grade.self_mark(rubric, q.marks, covered or [], partly)
            source = "self"
        else:
            try:
                result = grade.grade(q.prompt, q.marks, rubric, text, llm)
            except grade.GradingUnavailable as e:
                log.warning(f"Marking unavailable, asking the student to self-mark: {e}")
                return {"needs_self_mark": True, "rubric": rubric, "model_answer": q.model_answer, "marks": q.marks,
                        "tip": q.explanation}
        passed = result["passed"]
        class_attempts, class_correct = _class_accuracy(s, q.id)
        often_missed = class_attempts >= OFTEN_MISSED_MIN and class_correct / class_attempts < OFTEN_MISSED_BELOW
        s.add(AnswerLog(student_id=student.id, question_id=q.id, subject_id=q.topic.subject_id,
                        correct=passed, score=result["share"], retry=retry, day=today))
        s.add(WrittenAnswer(student_id=student.id, question_id=q.id, day=today, text=text[:grade.MAX_ANSWER_CHARS],
                            source=source, marks=q.marks, scored=result["scored"], result=result, retry=retry))
        review = s.scalar(select(Review).where(Review.student_id == student.id, Review.question_id == q.id))
        fixed, before = False, None
        if review is not None:
            before = s.scalar(select(WrittenAnswer.scored).where(
                WrittenAnswer.student_id == student.id, WrittenAnswer.question_id == q.id, WrittenAnswer.retry.is_(False))
                .order_by(WrittenAnswer.id.desc()).limit(1))
        if not retry:
            if review is None:
                review = Review(student_id=student.id, question_id=q.id, box=0, due_on=today, attempts=0, correct=0)
                s.add(review)
            fixed = passed and review.attempts > review.correct and review.box == 0
            review.box, review.due_on = scheduler.leitner_update(review.box, passed, today)
            review.attempts += 1
            review.correct += int(passed)
            review.last_answered_on = today
            if not s.scalar(select(TopicProgress).where(TopicProgress.student_id == student.id,
                                                        TopicProgress.topic_id == q.topic_id)):
                s.add(TopicProgress(student_id=student.id, topic_id=q.topic_id, learned_on=today))

        session = s.scalar(select(DailySession).where(DailySession.student_id == student.id, DailySession.day == today))
        if session and not retry:
            planned = {item["id"] for item in session.plan["questions"]}
            s.flush()
            done = set(s.scalars(select(Review.question_id).where(Review.student_id == student.id,
                                                                  Review.last_answered_on == today)))
            session.completed = planned <= done
        help_ = None
        layer = None if passed else _simple_layer(q.topic)
        if layer:
            help_ = {"explanation": layer["explanation"], "analogy": layer["analogy"],
                     "glossary": _terms_in(layer["glossary"], " ".join([q.prompt, q.model_answer]))}
        s.commit()
        return {**result, "correct": passed, "model_answer": q.model_answer, "tip": q.explanation,
                "evidence": q.evidence, "next_review": review.due_on.isoformat() if review else None,
                "session_completed": bool(session and session.completed), "simple": help_,
                "fixed": fixed, "often_missed": often_missed, "retry": retry, "source": source,
                "previous_scored": before}


def answer_from_photo(student_code: str, question_id: int, image: bytes, today: date | None = None,
                      retry: bool = False, llm=None) -> dict:
    """A photo of a handwritten answer: transcribe it (vision model), then mark the text."""
    from daily10 import vision

    text = vision.transcribe_answer(image)
    if not text.strip():
        raise ValueError("Couldn't read any writing in that photo. Try again in good light, the page filling the frame.")
    return {**submit_answer(student_code, question_id, text, today, retry, llm, source="photo"), "transcript": text}


def last_answer(student_code: str, question_id: int) -> dict | None:
    """The student's most recent written answer to a question (to compare with on a review)."""
    student = get_student(student_code)
    with db.session() as s:
        w = s.scalar(select(WrittenAnswer).where(WrittenAnswer.student_id == student.id,
                                                 WrittenAnswer.question_id == question_id)
                     .order_by(WrittenAnswer.id.desc()).limit(1))
        return {"text": w.text, "scored": w.scored, "marks": w.marks, "day": w.day.isoformat(),
                "missed": w.result.get("missed", [])} if w else None


def _active_days(s, student_id: int) -> set[date]:
    """Days with at least one answer, plus completed sessions from before answers were logged."""
    days = set(s.scalars(select(AnswerLog.day).where(AnswerLog.student_id == student_id,
                                                     AnswerLog.retry.is_(False)).distinct()))
    return days | set(s.scalars(select(DailySession.day).where(DailySession.student_id == student_id,
                                                               DailySession.completed.is_(True))))


PACE_SLACK = 0.1   # within 10% of the straight-line pace still counts as on track


def _pace(e: Enrollment, coverage: float, today: date) -> str:
    """Ahead / on track / behind, against covering the syllabus evenly between enrolling and the exam."""
    if e.exam_date <= today or coverage >= 1:
        return "done" if coverage >= 1 else "exam_passed"
    span = (e.exam_date - e.start_date).days
    expected = min(max((today - e.start_date).days / span, 0.0), 1.0) if span > 0 else 1.0
    if coverage >= expected + PACE_SLACK:
        return "ahead"
    return "on_track" if coverage >= expected - PACE_SLACK else "behind"


def progress(student_code: str, today: date | None = None) -> dict:
    """Coverage per subject, streak, and the topics to practise."""
    today = today or config.local_today()
    student = get_student(student_code)
    with db.session() as s:
        learned = set(s.scalars(select(TopicProgress.topic_id).where(TopicProgress.student_id == student.id)))
        ready = set(s.scalars(select(Question.topic_id).where(Question.status == "approved")))
        # Share of the marks, averaged (answers from before written questions count 1 if right, else 0).
        share = func.coalesce(AnswerLog.score, case((AnswerLog.correct, 1.0), else_=0.0))
        per_subject = {sid: (n, avg, last) for sid, n, avg, last in s.execute(
            select(AnswerLog.subject_id, func.count(), func.avg(share), func.max(AnswerLog.day))
            .where(AnswerLog.student_id == student.id, AnswerLog.retry.is_(False))
            .group_by(AnswerLog.subject_id))}
        subjects = []
        for e in s.scalars(select(Enrollment).where(Enrollment.student_id == student.id)):
            topic_ids = list(s.scalars(select(Topic.id).where(Topic.subject_id == e.subject_id)))
            covered = len([t for t in topic_ids if t in learned])
            coverage = round(covered / len(topic_ids), 3) if topic_ids else 0.0
            answered, avg, last = per_subject.get(e.subject_id, (0, None, None))
            subjects.append({"subject": e.subject.name, "code": e.subject.code, "exam_date": e.exam_date.isoformat(),
                             "topics": len(topic_ids), "covered": covered, "coverage": coverage,
                             "days_to_exam": (e.exam_date - today).days,
                             "accuracy": round(float(avg), 3) if answered else None,   # average share of marks
                             "last_studied": last.isoformat() if last else None,
                             "pace": _pace(e, coverage, today),
                             # unlearned topics with approved questions: 0 means nothing can be studied yet
                             "ready_topics": len([t for t in topic_ids if t not in learned and t in ready])})
        active = _active_days(s, student.id)
        streak = scheduler.streak(active, today)
        week = sum((today - timedelta(days=i)) in active for i in range(7))
        done_today = today in active
        if done_today:
            streak_state = "kept"          # today counts already
        elif streak["days"] > 0:
            streak_state = "at_risk"       # alive, but today isn't done yet
        elif streak["best"] > 0:
            streak_state = "broken"
        else:
            streak_state = "new"
        attempts, avg_share = s.execute(select(func.count(), func.avg(share)).where(
            AnswerLog.student_id == student.id, AnswerLog.retry.is_(False))).one()
        weak = s.execute(
            select(Topic.title, Topic.source, func.sum(Review.attempts - Review.correct).label("misses"),
                   func.sum(Review.attempts), func.sum(Review.correct))
            .select_from(Review).join(Question).join(Topic)
            .where(Review.student_id == student.id)
            .group_by(Topic.id).having(func.sum(Review.attempts - Review.correct) > 0)
            .order_by(func.sum(Review.attempts - Review.correct).desc()).limit(3)
        ).all()
        to_practise = s.scalar(select(func.count()).select_from(Review).join(Question).where(
            Review.student_id == student.id, Question.status == "approved", Review.correct < Review.attempts,
            (Review.last_answered_on.is_(None)) | (Review.last_answered_on != today)))
        fixed = s.scalar(select(func.count()).select_from(Review).where(
            Review.student_id == student.id, Review.correct < Review.attempts, Review.box >= 2))
        return {"student": student.name, "subjects": subjects, "streak_days": streak["days"],
                "streak_freezes": streak["freezes"], "best_streak": streak["best"], "froze_on": streak["froze"],
                "active_this_week": week, "welcome_back": streak["days"] == 0 and streak["best"] > 0,
                "done_today": done_today, "streak_state": streak_state,
                "last_7_days": [{"day": d.isoformat(), "active": d in active, "froze": d.isoformat() in streak["froze"]}
                                for d in (today - timedelta(days=i) for i in range(6, -1, -1))],
                "accuracy": round(float(avg_share), 3) if attempts else None, "answers": attempts,
                "weak_topics": [{"topic": t or src, "misses": m, "accuracy": round(c / a, 3) if a else None}
                                for t, src, m, a, c in weak],
                "mistakes_to_practise": to_practise, "mistakes_fixed": fixed}


def students_to_notify(now_hhmm: str, today: date) -> list[Student]:
    """Students with reminder emails on whose reminder time has passed today and who weren't reminded yet."""
    with db.session() as s:
        return list(s.scalars(select(Student).where(
            Student.email.is_not(None), Student.email_reminders.isnot(False),
            Student.notify_time <= now_hhmm,
            (Student.last_notified_on.is_(None)) | (Student.last_notified_on < today),
        )))


def mark_notified(student_id: int, today: date) -> None:
    with db.session() as s:
        st = s.get(Student, student_id)
        st.last_notified_on = today
        s.commit()


def preview_today(student_code: str, today: date | None = None) -> dict:
    """What today's session will cover, without building it (used for reminders)."""
    today = today or config.local_today()
    student = get_student(student_code)
    with db.session() as s:
        active = _active_days(s, student.id)
        last = max((d for d in active if d < today), default=None)
        away = (today - last).days if last else None
        existing = s.scalar(select(DailySession).where(DailySession.student_id == student.id, DailySession.day == today))
        if existing:
            card = existing.plan.get("card") or {}
            reviews = sum(q["kind"] == "review" for q in existing.plan["questions"])
            topic = s.get(Topic, card["topic_id"]) if card.get("topic_id") else None
            marks = [m for m in s.scalars(select(Question.marks).where(
                Question.id.in_([q["id"] for q in existing.plan["questions"]] or [-1]), Question.kind == "written"))]
            return {"subject": card.get("subject"), "subject_code": topic.subject.code if topic else None,
                    "topic": card.get("title"), "completed": existing.completed,
                    "reviews": reviews, "days_away": away,
                    "minutes": scheduler.estimate_minutes(bool(card), marks, bool(existing.plan.get("past_question")))}
        plans = _subject_plans(s, student)
        chosen = scheduler.pick_subject(plans, today)
        topic = s.get(Topic, scheduler.next_topic(chosen)) if chosen else None
        due = s.scalar(select(func.count()).select_from(Review).join(Question).where(
            Review.student_id == student.id, Review.due_on <= today, Question.status == "approved"))
        reviews = min(due, scheduler.REVIEWS_WITH_NEW_TOPIC if topic else scheduler.REVIEWS_REVISION_ONLY)
        return {"subject": s.get(Subject, chosen.subject_id).name if chosen else None,
                "subject_code": s.get(Subject, chosen.subject_id).code if chosen else None,
                "topic": (topic.title or topic.source) if topic else None, "completed": False, "reviews": reviews,
                "days_away": away,
                "minutes": scheduler.estimate_minutes(bool(topic), [2] * reviews + ([2, 5] if topic else []), False)}


def list_subjects() -> list[dict]:
    with db.session() as s:
        rows = s.execute(select(Subject, func.count(Topic.id)).outerjoin(Topic).group_by(Subject.id)
                         .order_by(Subject.semester, Subject.code)).all()
        return [{"code": sub.code, "name": sub.name, "department": sub.department, "semester": sub.semester,
                 "topics": n, "exam_date": sub.exam_date.isoformat() if sub.exam_date else None,
                 "question_marks": list(generate.course_marks(sub.question_marks)),
                 "created_by": sub.created_by} for sub, n in rows]


def student_profile(student_code: str) -> dict:
    student = get_student(student_code)
    with db.session() as s:
        enrolled = [{"code": e.subject.code, "name": e.subject.name, "exam_date": e.exam_date.isoformat(),
                     "exam_set_by_faculty": e.subject.exam_date is not None}
                    for e in s.scalars(select(Enrollment).where(Enrollment.student_id == student.id))]
    return {"name": student.name, "email": student.email, "notify_time": student.notify_time,
            "explain_style": student.explain_style or "",
            "email_reminders": student.email_reminders is not False, "subjects": enrolled,
            "needs_profile": not (student.name or "").strip()}


def check_questions(subject_code: str, llm, recheck: bool = False) -> dict:
    """
    Run the independent AI check on written questions (drafts, and live ones not checked yet).
    Passing ones are marked passed. A flagged LIVE question is taken out of sessions (back to
    draft) until someone looks, so a doubtful marking scheme never reaches students unattended.
    """
    from daily10 import quality

    subject = get_subject(subject_code)
    stats = {"checked": 0, "passed": 0, "flagged": 0, "pulled": 0, "errors": 0}
    with db.session() as s:
        rows = s.execute(select(Question, Topic).join(Topic)
                         .where(Topic.subject_id == subject.id, Question.kind == "written",
                                Question.status.in_(("draft", "approved")))).all()
        for q, topic in rows:
            if not recheck and q.status_reason.startswith((quality.PASSED, quality.FLAGGED)) and q.status_reason != AWAITING_CHECK:
                continue
            item = {"id": q.id, "notes": topic.text, "prompt": q.prompt, "marks": q.marks, "rubric": q.rubric}
            verdict = quality.judge([item], llm)[q.id]
            stats["checked"] += 1
            if "error" in verdict:
                stats["errors"] += 1
                continue
            reason = quality.flag_reason(item, verdict)
            if not reason and q.status_reason == AWAITING_CHECK:
                q.status = _published()                     # AI-written notes: a second model agreed
            q.status_reason = f"{quality.FLAGGED}: {reason}" if reason else quality.PASSED
            if reason and q.status == "approved":
                q.status = "draft"
                stats["pulled"] += 1
            stats["flagged" if reason else "passed"] += 1
            s.commit()
    return stats
