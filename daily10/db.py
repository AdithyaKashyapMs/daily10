"""
Data model. Content (subjects, topics, questions) is shared by every student taking a
subject and generated once; only progress (enrollments, reviews, sessions) is per student.

SQLite by default; set STUDY_DATABASE_URL=postgresql+psycopg://... for Postgres. Indexes
cover the hot queries: a student's due reviews, a subject's approved questions per topic.
"""

import os
import threading
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)          # e.g. "21CS53"
    name: Mapped[str] = mapped_column(String(200))
    department: Mapped[str] = mapped_column(String(64), default="")
    semester: Mapped[int] = mapped_column(Integer, default=0)
    # Set by the teacher: every enrolled student plans to this date (students can't get it wrong).
    exam_date: Mapped[date | None] = mapped_column(Date)
    # The teacher who owns the course: only they can manage it (access.py).
    created_by: Mapped[int | None] = mapped_column(Integer)
    # Secret part of the join link (/join/<invite_code>). Courses are private: students can only
    # enrol through this link, and the teacher can reset it to stop an old link working.
    invite_code: Mapped[str | None] = mapped_column(String(32), unique=True)
    # The marks questions are set for, smallest to largest, e.g. [6, 8, 10] for a university whose
    # 20-mark questions come in 2-3 parts. Empty = the default [2, 5, 10] (generate.MARKS).
    question_marks: Mapped[list] = mapped_column(JSON, default=list)
    # The syllabus as read (generate.Syllabus: course, books, units), when the course started from one.
    syllabus: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    topics: Mapped[list["Topic"]] = relationship(back_populates="subject", order_by="Topic.position")


class Topic(Base):
    """One daily bite: a few pages of the notes, in syllabus order."""

    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("subject_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)                       # syllabus order
    source: Mapped[str] = mapped_column(String(300))                     # "dbms_notes.pdf, part 4"
    text: Mapped[str] = mapped_column(Text)                              # the notes for this topic
    title: Mapped[str] = mapped_column(String(200), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    key_points: Mapped[list] = mapped_column(JSON, default=list)
    exam_weight: Mapped[int] = mapped_column(Integer, default=0)         # marks asked in past papers
    # The "explain simply" layer: plain words, an everyday analogy, and the topic's jargon defined.
    # Faculty review it like questions (an analogy can be subtly wrong); students see it only when approved.
    simple_explanation: Mapped[str] = mapped_column(Text, default="")
    analogy: Mapped[str] = mapped_column(Text, default="")
    glossary: Mapped[list] = mapped_column(JSON, default=list)           # [{"term", "meaning"}]
    simple_status: Mapped[str] = mapped_column(String(16), default="")   # "" (none) | draft | approved | rejected
    # Where `text` came from: "" = the teacher's notes; "ai" = written by the AI from a syllabus
    # line (the course has no notes for it yet). Questions on AI notes need a second model to agree
    # before they go live, and students see the label.
    notes_origin: Mapped[str] = mapped_column(String(8), default="")
    unit: Mapped[str] = mapped_column(String(200), default="")           # syllabus unit, e.g. "Unit III: Classification"

    subject: Mapped[Subject] = relationship(back_populates="topics")
    questions: Mapped[list["Question"]] = relationship(back_populates="topic")
    past_questions: Mapped[list["PastQuestion"]] = relationship(back_populates="topic")


class Question(Base):
    """
    A written exam question generated from one topic's notes: 2 marks (define), 5 (explain) or
    10 (exam-style). `rubric` is the marking scheme: the points an examiner gives marks for, each
    with a quote from the notes that backs it. Answers are marked against it (see grade.py).
    Questions from the multiple-choice era have kind "mcq" and status "retired": never shown.
    """

    __tablename__ = "questions"
    __table_args__ = (Index("ix_questions_topic_status", "topic_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    prompt: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(8), default="written")      # written | mcq (retired)
    marks: Mapped[int] = mapped_column(Integer, default=2)
    # [{"point": "...", "marks": 1, "keywords": [...], "evidence": "quote from the notes"}]
    rubric: Mapped[list] = mapped_column(JSON, default=list)
    model_answer: Mapped[str] = mapped_column(Text, default="")          # what a full-marks answer looks like
    explanation: Mapped[str] = mapped_column(Text, default="")           # a tip on how to answer it in the exam
    evidence: Mapped[str] = mapped_column(Text, default="")              # main quote from the notes
    level: Mapped[str] = mapped_column(String(8), default="core")        # warmup (2m) | core (5m) | exam (10m)
    options: Mapped[list] = mapped_column(JSON, default=list)            # multiple-choice era only; unused
    answer_index: Mapped[int] = mapped_column(Integer, default=-1)       # multiple-choice era only; unused
    # approved = live for students. Generated questions that pass the automatic checks are
    # published straight away (STUDY_AUTO_PUBLISH, on by default); faculty may still edit or
    # reject. auto_rejected = failed a check; draft = waiting (reported, or auto-publish off).
    status: Mapped[str] = mapped_column(String(16), default="draft")
    status_reason: Mapped[str] = mapped_column(String(300), default="")
    reports: Mapped[int] = mapped_column(Integer, default=0)            # distinct students who said "this is wrong"

    topic: Mapped[Topic] = relationship(back_populates="questions")


class PastQuestion(Base):
    """A question from a previous exam paper, matched to the topic it belongs to."""

    __tablename__ = "past_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), index=True)
    text: Mapped[str] = mapped_column(Text)
    year: Mapped[int | None] = mapped_column(Integer)
    marks: Mapped[int | None] = mapped_column(Integer)
    # The model answer, written the way examiners expect (intro, diagram, points, example,
    # conclusion, marks split, keywords, mnemonic): see generate.ModelAnswer. Generated from the
    # topic's notes and reviewed by faculty like questions; students see it only when approved.
    model_answer: Mapped[dict | None] = mapped_column(JSON, default=None)
    answer_status: Mapped[str] = mapped_column(String(16), default="")   # "" | draft | approved | rejected
    answer_check: Mapped[str] = mapped_column(Text, default="")          # grounding notes for faculty

    topic: Mapped[Topic | None] = relationship(back_populates="past_questions")


class Student(Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)          # internal id; not a login
    email: Mapped[str | None] = mapped_column(String(254), unique=True)  # college email: how students sign in
    password_hash: Mapped[str | None] = mapped_column(String(300))       # scrypt; None until a password is set
    name: Mapped[str] = mapped_column(String(120))
    notify_time: Mapped[str] = mapped_column(String(5), default="19:00")  # HH:MM, local time
    email_reminders: Mapped[bool] = mapped_column(Boolean, default=True)  # the daily reminder email
    last_notified_on: Mapped[date | None] = mapped_column(Date)
    # Asked once at sign-up: "simple" (step by step) | "direct" (straight to the point) | "" (not asked).
    # Sets how new topics are explained until there are enough answers to go on.
    explain_style: Mapped[str] = mapped_column(String(8), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="student")


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("student_id", "subject_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"))
    start_date: Mapped[date] = mapped_column(Date)
    exam_date: Mapped[date] = mapped_column(Date)

    student: Mapped[Student] = relationship(back_populates="enrollments")
    subject: Mapped[Subject] = relationship()


class TopicProgress(Base):
    """When a student first practised a topic: answered one of its questions (not just opened the card)."""

    __tablename__ = "topic_progress"
    __table_args__ = (UniqueConstraint("student_id", "topic_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    learned_on: Mapped[date] = mapped_column(Date)


class Review(Base):
    """Spaced-repetition state of one question for one student (Leitner box + next due date)."""

    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("student_id", "question_id"),
        Index("ix_reviews_student_due", "student_id", "due_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    box: Mapped[int] = mapped_column(Integer, default=0)
    due_on: Mapped[date] = mapped_column(Date)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    correct: Mapped[int] = mapped_column(Integer, default=0)
    last_answered_on: Mapped[date | None] = mapped_column(Date)


class AnswerLog(Base):
    """Every answer, in order. Reviews keep the spaced-repetition state; this keeps the history: recent
    accuracy (so a student who improves leaves the easy ladder), and which days a student was active."""

    __tablename__ = "answer_log"
    __table_args__ = (Index("ix_answer_log_student_day", "student_id", "day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(Integer)
    correct: Mapped[bool] = mapped_column(Boolean)                       # scored at least PASS_SHARE of the marks
    score: Mapped[float | None] = mapped_column(Float)                   # share of the marks, 0-1
    retry: Mapped[bool] = mapped_column(Boolean, default=False)          # a same-session second try
    day: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class WrittenAnswer(Base):
    """What a student wrote for a question, and how it was marked. Private to the student."""

    __tablename__ = "written_answers"
    __table_args__ = (Index("ix_written_answers_student_question", "student_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(8), default="typed")      # typed | photo | self (ticked the scheme)
    marks: Mapped[int] = mapped_column(Integer)
    scored: Mapped[float] = mapped_column(Float)                          # marks earned
    result: Mapped[dict] = mapped_column(JSON, default=dict)             # per-point marking, feedback
    retry: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QuestionReport(Base):
    """One student saying a question is wrong. Counted once per student, so one person can't pull it."""

    __tablename__ = "question_reports"
    __table_args__ = (UniqueConstraint("student_id", "question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PastAnswer(Base):
    """A student's outline for a past exam question. Private to the student."""

    __tablename__ = "past_answers"
    __table_args__ = (UniqueConstraint("student_id", "past_question_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    past_question_id: Mapped[int] = mapped_column(ForeignKey("past_questions.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Faculty(Base):
    """A teacher: a college lecturer or a private tutor. Creates courses, uploads notes, fixes questions."""

    __tablename__ = "faculty"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    department: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class FacultyToken(Base):
    """A login session. Only a hash of the token is stored, so a database leak can't be replayed."""

    __tablename__ = "faculty_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("faculty.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StudentToken(Base):
    """A signed-in device. Only a hash of the token is stored. Expiry slides forward while the
    device is in use (see student_auth.student_for_token), up to an absolute limit from created_at."""

    __tablename__ = "student_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    user_agent: Mapped[str | None] = mapped_column(String(200))           # "which devices am I signed in on"


class OneTimeCode(Base):
    """
    Short-lived single-use codes, stored hashed: "reset" tokens are emailed as password-reset links.
    """

    __tablename__ = "one_time_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    purpose: Mapped[str] = mapped_column(String(16))
    email: Mapped[str | None] = mapped_column(String(254), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    code_hash: Mapped[str] = mapped_column(String(64), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuthAttempt(Base):
    """One rate-limited auth event (a code sent, a code checked, a password tried), by key."""

    __tablename__ = "auth_attempts"
    __table_args__ = (Index("ix_auth_attempts_key_time", "key", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(300))          # e.g. "code-ip:203.0.113.7"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class DailySession(Base):
    """The session built for a student on a day: fixed once built, so reloading shows the same one."""

    __tablename__ = "daily_sessions"
    __table_args__ = (UniqueConstraint("student_id", "day"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    plan: Mapped[dict] = mapped_column(JSON)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)


class AssistantConversation(Base):
    """A chat with the in-app assistant. Owned by one student or one faculty member."""

    __tablename__ = "assistant_conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)          # uuid
    owner_kind: Mapped[str] = mapped_column(String(8))                     # student | faculty
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(120), default="New chat")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AssistantMessage(Base):
    """
    One message in the model's own format: user text, an assistant reply (text and/or tool calls),
    or a tool result. `events` keeps what the UI showed for this turn (plan, steps, cards), so a
    conversation reopens exactly as it looked.
    """

    __tablename__ = "assistant_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("assistant_conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))                          # user | assistant | tool
    content: Mapped[str] = mapped_column(Text, default="")
    tool_calls: Mapped[list | None] = mapped_column(JSON)                  # assistant: [{id, name, args}]
    tool_call_id: Mapped[str | None] = mapped_column(String(64))           # tool: which call this answers
    name: Mapped[str | None] = mapped_column(String(64))                   # tool: tool name
    events: Mapped[list | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PendingAction(Base):
    """A change the assistant proposed; it runs only after the user approves it in the chat."""

    __tablename__ = "assistant_pending_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("assistant_conversations.id", ondelete="CASCADE"), index=True)
    tool_call_id: Mapped[str] = mapped_column(String(64))
    tool: Mapped[str] = mapped_column(String(64))
    args: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="pending")    # pending | approved | rejected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


_engine = None
_Session = None


def database_url() -> str:
    return os.getenv("STUDY_DATABASE_URL", "sqlite:///daily10.sqlite")


def init(url: str | None = None, reset: bool = False):
    """Create the engine and tables (idempotent). Tests pass "sqlite://" for an in-memory DB,
    or a Postgres URL with reset=True to start each test from empty tables."""
    global _engine, _Session
    url = url or database_url()
    kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {"pool_pre_ping": True}
    if _engine is not None:
        _engine.dispose()
    if url in ("sqlite://", "sqlite:///:memory:"):
        from sqlalchemy.pool import StaticPool

        kwargs["poolclass"] = StaticPool
    _engine = create_engine(url, **kwargs)
    if reset:
        Base.metadata.drop_all(_engine)
    Base.metadata.create_all(_engine)
    _migrate(_engine)
    _Session = sessionmaker(_engine, expire_on_commit=False)
    return _engine


# Columns added after the first release. create_all() makes new tables but never changes an
# existing one, so these are added in place (nullable or with a default, so existing rows stay valid).
_ADDED_COLUMNS = [
    ("students", "email", "VARCHAR(254)", "CREATE UNIQUE INDEX IF NOT EXISTS ix_students_email ON students (email)"),
    ("topics", "simple_explanation", "TEXT DEFAULT ''", None),
    ("topics", "analogy", "TEXT DEFAULT ''", None),
    ("topics", "glossary", "JSON DEFAULT '[]'", None),
    ("topics", "simple_status", "VARCHAR(16) DEFAULT ''", None),
    ("questions", "level", "VARCHAR(8) DEFAULT 'core'", None),
    ("student_tokens", "user_agent", "VARCHAR(200)", None),
    ("students", "password_hash", "VARCHAR(300)", None),
    ("students", "explain_style", "VARCHAR(8) DEFAULT ''", None),
    ("subjects", "exam_date", "DATE", None),
    ("subjects", "created_by", "INTEGER", None),
    ("students", "email_reminders", "BOOLEAN DEFAULT TRUE", None),
    ("past_questions", "model_answer", "JSON", None),
    ("past_questions", "answer_status", "VARCHAR(16) DEFAULT ''", None),
    ("past_questions", "answer_check", "TEXT DEFAULT ''", None),
    ("questions", "kind", "VARCHAR(8) DEFAULT 'mcq'", None),       # rows from before are multiple choice
    ("questions", "marks", "INTEGER DEFAULT 2", None),
    ("questions", "rubric", "JSON DEFAULT '[]'", None),
    ("questions", "model_answer", "TEXT DEFAULT ''", None),
    ("answer_log", "score", "FLOAT", None),
    ("subjects", "question_marks", "JSON DEFAULT '[]'", None),
    ("subjects", "syllabus", "JSON DEFAULT '{}'", None),
    ("topics", "notes_origin", "VARCHAR(8) DEFAULT ''", None),
    ("topics", "unit", "VARCHAR(200) DEFAULT ''", None),
    ("subjects", "invite_code", "VARCHAR(32)",
     "CREATE UNIQUE INDEX IF NOT EXISTS ix_subjects_invite_code ON subjects (invite_code)"),
]


def _migrate(engine) -> None:
    from sqlalchemy import inspect, text
    from sqlalchemy.exc import OperationalError, ProgrammingError

    inspector = inspect(engine)
    for table, column, sql_type, index_sql in _ADDED_COLUMNS:
        if column in {c["name"] for c in inspector.get_columns(table)}:
            continue
        # Each column in its own transaction: another worker starting at the same moment may add it
        # first, and then this one just moves on.
        try:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}"))
        except (OperationalError, ProgrammingError) as e:
            if "duplicate column" not in str(e).lower() and "already exists" not in str(e).lower():
                raise
        if index_sql:
            with engine.begin() as conn:
                conn.execute(text(index_sql))
    with engine.begin() as conn:
        # Multiple choice is gone (semester exams are written): retire those questions, so every
        # "approved" query only ever sees written ones. Their history stays for progress.
        conn.execute(text("UPDATE questions SET status = 'retired' WHERE kind = 'mcq' AND status != 'retired'"))
        # Courses made before ownership (or from the CLI) belong to the first teacher account, so
        # nobody loses access to them and no other teacher can manage them.
        conn.execute(text("UPDATE subjects SET created_by = (SELECT MIN(id) FROM faculty) WHERE created_by IS NULL"))


_init_lock = threading.Lock()


def session():
    if _Session is None:
        # The first requests can arrive together on several threads: set up the database once.
        with _init_lock:
            if _Session is None:
                init()
    return _Session()
