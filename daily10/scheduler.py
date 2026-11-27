"""
What a student studies today. Pure functions: no database, easy to test.

Coverage plan (new topics). Each subject's topics should all be seen before a revision
window at the end (REVISION_DAYS before the exam, or less for short courses). Every day:

    topics needed today = ceil(topics left / days left before the revision window)

capped at MAX_NEW_PER_DAY so a session stays ~10 minutes. Because this is recomputed daily,
a missed day just spreads the backlog over the remaining days instead of doubling tomorrow;
if even the cap can't catch up, the session says the student is behind.
One subject gets the new topic each day: the one most behind (highest topics-left per
day-left), ties broken by the nearest exam. A topic is only handed out once faculty have approved
questions for it ("ready"); until then the student moves on to the next ready topic, and the
skipped one comes back as soon as it is ready. A topic counts as learned once the student has
answered one of its questions, not when the card was shown, so opening the app isn't progress.
Students can ask for extra topics beyond the daily one (see pick_extra), a few a day at most.

New questions are written answers and climb a ladder: warmup (2 marks: define it) -> core
(5 marks: explain how/why) -> exam (10 marks: a full exam answer). Writing takes longer than
ticking, so a day has two short answers at most: struggling students write two 2-markers,
most write a 2-marker then a 5-marker, and students who consistently score well write one
10-mark answer instead. Struggling students get the topic's simple explanation first (see learner_band). Nobody is labelled: it follows their recent
answers, and before there are enough of those, the style the student picked at sign-up.

Streaks (see streak). A day counts if the student answered at least one question: a short day still
counts, because on a bad day one question beats closing the app. Every 7 active days earn a
freeze (up to 2 banked) that covers one missed day, so one slip doesn't wipe out weeks of work.

Spaced repetition (reviews). Leitner boxes: an answer scoring at least 60% of the marks moves a
question up a box and schedules it further out (1, 2, 4, 8, 16, 32 days); below that it goes
back to box 0, due tomorrow. Each day shows the questions that are due, most overdue and weakest first.
"""

import math
from dataclasses import dataclass
from datetime import date, timedelta

REVISION_DAYS = 14
MAX_NEW_PER_DAY = 2
MAX_EXTRA_TOPICS = 2        # "keep going" topics a day, on top of the daily one: more is cramming
NEW_QUESTIONS = 2
REVIEWS_WITH_NEW_TOPIC = 1
REVIEWS_REVISION_ONLY = 3
LEITNER_DAYS = [1, 2, 4, 8, 16, 32]

LEVEL_ORDER = {"warmup": 0, "core": 1, "exam": 2}
LADDERS = {"struggling": ["warmup", "warmup"],
           "steady": ["warmup", "core"],
           "confident": ["exam"]}
BAND_MIN_ANSWERS = 6        # below this, too early to tell: go by the student's chosen style
RECENT_ANSWERS = 20         # the band follows the last 20 answers, so improvement shows quickly
STRUGGLING_BELOW = 0.6
CONFIDENT_FROM = 0.85
STYLE_BANDS = {"simple": "struggling", "direct": "steady"}

DAYS_PER_FREEZE = 7
MAX_FREEZES = 2

# Rough timings for "about N minutes" (seconds).
CARD_SECONDS = 150
PAST_SECONDS = 180
# Writing a point-wise answer from memory, in minutes, by marks (not the full exam time: the
# daily practice is the points and structure, not the prose).
MINUTES_PER_MARKS = {2: 2, 5: 4, 10: 7}


@dataclass
class SubjectPlan:
    subject_id: int
    exam_date: date
    start_date: date
    topic_ids: list[int]          # syllabus order
    learned: set[int]
    ready: set[int] | None = None  # topics with approved questions; None = all of them


@dataclass
class DueReview:
    question_id: int
    due_on: date
    box: int


def revision_start(start: date, exam: date) -> date:
    """New material should be finished by this day; the rest is revision."""
    span = max((exam - start).days, 1)
    window = min(REVISION_DAYS, span // 5)  # short courses keep most days for new material
    return exam - timedelta(days=window)


def topics_due_today(plan: SubjectPlan, today: date) -> tuple[int, int]:
    """(topics to learn today, topics left). 0 if done or the exam has passed."""
    left = [t for t in plan.topic_ids if t not in plan.learned]
    if not left or today > plan.exam_date:
        return 0, len(left)
    days_left = max((revision_start(plan.start_date, plan.exam_date) - today).days + 1, 1)
    return min(math.ceil(len(left) / days_left), MAX_NEW_PER_DAY), len(left)


def _urgency(p: SubjectPlan, today: date) -> tuple[float, int]:
    left = len([t for t in p.topic_ids if t not in p.learned])
    days_left = max((revision_start(p.start_date, p.exam_date) - today).days + 1, 1)
    return (left / days_left, -(p.exam_date - today).days)


def pick_subject(plans: list[SubjectPlan], today: date) -> SubjectPlan | None:
    """The subject that gets today's new topic: most behind, then nearest exam. Only subjects
    with a ready topic count."""
    candidates = [p for p in plans if topics_due_today(p, today)[0] > 0 and next_topic(p) is not None]
    return max(candidates, key=lambda p: _urgency(p, today)) if candidates else None


def pick_extra(plans: list[SubjectPlan], today: date) -> SubjectPlan | None:
    """The subject for a "keep going" topic: any subject with a ready topic left, most behind first
    (a student ahead of schedule may still want to learn more)."""
    candidates = [p for p in plans if today <= p.exam_date and next_topic(p) is not None]
    return max(candidates, key=lambda p: _urgency(p, today)) if candidates else None


def next_topic(plan: SubjectPlan) -> int | None:
    """The first topic in syllabus order that isn't learned and is ready."""
    return next((t for t in plan.topic_ids if t not in plan.learned and (plan.ready is None or t in plan.ready)), None)


def skipped_topics(plan: SubjectPlan) -> list[int]:
    """Unlearned topics before the next ready one: waiting for faculty, so passed over for now."""
    upto = next_topic(plan)
    out = []
    for t in plan.topic_ids:
        if t == upto:
            break
        if t not in plan.learned:
            out.append(t)
    return out


def topics_behind(plan: SubjectPlan, today: date) -> int:
    """How many topics short of the pace that finishes on time (0 if on track)."""
    left = len([t for t in plan.topic_ids if t not in plan.learned])
    if not left or today > plan.exam_date:
        return 0
    days_left = max((revision_start(plan.start_date, plan.exam_date) - today).days + 1, 1)
    return max(left - days_left, 0)


def is_behind(plan: SubjectPlan, today: date) -> bool:
    """True if even MAX_NEW_PER_DAY a day won't finish the topics before revision starts."""
    left = len([t for t in plan.topic_ids if t not in plan.learned])
    days_left = max((revision_start(plan.start_date, plan.exam_date) - today).days + 1, 1)
    return left > days_left * MAX_NEW_PER_DAY


def select_reviews(due: list[DueReview], today: date, k: int) -> list[int]:
    """Up to k due question ids: most overdue first, then lowest box (weakest)."""
    ready = [r for r in due if r.due_on <= today]
    ready.sort(key=lambda r: (r.due_on, r.box, r.question_id))
    return [r.question_id for r in ready[:k]]


def learner_band(attempts: int, correct: int, style: str = "") -> str:
    """struggling | steady | confident, from a student's recent answers in one subject. Too few
    answers: the style they picked ("simple" starts on the gentle ladder)."""
    if attempts < BAND_MIN_ANSWERS:
        return STYLE_BANDS.get(style, "steady")
    accuracy = correct / attempts
    if accuracy < STRUGGLING_BELOW:
        return "struggling"
    return "confident" if accuracy >= CONFIDENT_FROM else "steady"


def pick_new_questions(available: list[tuple[int, str]], band: str, k: int = NEW_QUESTIONS) -> list[int]:
    """
    Up to k question ids from (id, level) pairs, following the band's ladder; a missing level is
    filled from the nearest other level. Returned easiest first, so the session climbs.
    """
    pool = sorted(available, key=lambda q: (LEVEL_ORDER.get(q[1], 1), q[0]))
    chosen: list[tuple[int, str]] = []
    for want in LADDERS.get(band, LADDERS["steady"])[:k]:
        rest = [q for q in pool if q not in chosen]
        if not rest:
            break
        target = LEVEL_ORDER[want]
        chosen.append(min(rest, key=lambda q: (abs(LEVEL_ORDER.get(q[1], 1) - target), LEVEL_ORDER.get(q[1], 1), q[0])))
    chosen.sort(key=lambda q: (LEVEL_ORDER.get(q[1], 1), q[0]))
    return [qid for qid, _ in chosen]


def leitner_update(box: int, correct: bool, today: date) -> tuple[int, date]:
    """New (box, due date) after an answer."""
    new_box = min(box + 1, len(LEITNER_DAYS) - 1) if correct else 0
    return new_box, today + timedelta(days=LEITNER_DAYS[new_box])


def streak(active_days: set[date], today: date) -> dict:
    """
    Current streak, banked freezes and best streak. A missed day uses a freeze if there is one;
    today not being done yet doesn't break anything.
    """
    if not active_days:
        return {"days": 0, "freezes": 0, "best": 0, "froze": []}
    day, end = min(active_days), today
    current = best = since = freezes = 0
    froze: list[date] = []
    while day <= end:
        if day in active_days:
            current += 1
            since += 1
            if since == DAYS_PER_FREEZE:
                freezes, since = min(freezes + 1, MAX_FREEZES), 0
        elif day != today:
            if freezes and current:
                freezes -= 1
                froze.append(day)
            else:
                current = since = 0
        best = max(best, current)
        day += timedelta(days=1)
    return {"days": current, "freezes": freezes, "best": best, "froze": [d.isoformat() for d in froze[-3:]]}


def minutes_for_marks(marks: int) -> int:
    return MINUTES_PER_MARKS.get(marks, max(1, round(marks * 0.7)))


def estimate_minutes(card: bool, marks: list[int], past: bool) -> int:
    """About how long a session takes: reading the card, writing each answer, a past-paper outline."""
    seconds = CARD_SECONDS * card + 60 * sum(minutes_for_marks(m) for m in marks) + PAST_SECONDS * past
    return max(1, round(seconds / 60))
