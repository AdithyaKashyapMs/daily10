"""
Topic -> title, summary, key points and WRITTEN exam questions, grounded in the notes.

Exams are written, so every question is one a student answers in their own words. By default
2 marks (define / list), 5 marks (explain how or why) or 10 marks (a full exam answer); a course
can set its own marks (e.g. 6, 8 and 10 where 20-mark questions come in parts). Each comes
with a marking scheme ("rubric"): the points an examiner gives marks for, with the keywords
they look for and a quote from the notes that backs each point; and a model answer written
the way examiners reward (definition, headed points, example, conclusion).

The LLM gets only the topic's own notes and must return a JSON object matching TopicPack
(JSON mode: the provider guarantees JSON; Pydantic checks the shape and that the rubric adds up).

Grounding check (no extra LLM call): every rubric point's quote must actually appear in the
notes (whitespace/case-insensitive), or at least 80% of its words must. A question with any
unbacked point is saved as `auto_rejected` with the reason, and students never see it. Passing
questions go live straight away when auto-publish is on (the default; see service), since the
marking scheme is the notes' own words: nobody has to review them first.

Each pack also has an "explain simply" layer: a plain-language explanation, an everyday
analogy and a glossary of the topic's technical terms. Glossary terms must appear in the notes
(others are dropped).

Generation runs once per topic per semester, shared by every student, so LLM cost scales
with the number of subjects, not students.
"""

import json
import re

import logging
from pydantic import BaseModel, Field, ValidationError, ValidationInfo, field_validator, model_validator

log = logging.getLogger(__name__)


LEVELS = ("warmup", "core", "exam")
MARKS = (2, 5, 10)                  # the default; a course can set its own (Subject.question_marks)
QUESTION_MIX = (2, 2, 5, 10)        # per topic, for the default marks: two short, one medium, one long
QUESTIONS_PER_TOPIC = len(QUESTION_MIX)


def course_marks(marks) -> tuple[int, ...]:
    """A course's question marks, smallest first; the default when it hasn't set any."""
    clean = sorted({int(m) for m in (marks or []) if 1 <= int(m) <= 20})
    return tuple(clean) if len(clean) >= 2 else MARKS


def level_for(marks: int, allowed: tuple[int, ...] = MARKS) -> str:
    """Smallest marks = warmup, largest = exam, anything between = core (the session ladder)."""
    if marks <= allowed[0]:
        return "warmup"
    return "exam" if marks >= allowed[-1] else "core"


def question_mix(allowed: tuple[int, ...]) -> tuple[int, ...]:
    """Which questions each topic gets: the default mix, or one of each of the course's marks."""
    return QUESTION_MIX if allowed == MARKS else allowed


def checked_question(data: dict, marks=None) -> "GeneratedQuestion":
    """Validate a question against a course's marks (snapping e.g. 7 to the nearest allowed)."""
    return GeneratedQuestion.model_validate(data, context={"marks": course_marks(marks)})
GLOSSARY_MAX = 8
_WORD = re.compile(r"[a-z0-9]+")


class RubricPoint(BaseModel):
    point: str = Field(description="One thing the answer must say, as the examiner would note it")
    marks: float = Field(description="Marks for this point")
    keywords: list[str] = Field(default_factory=list, description="1-4 technical words the examiner looks for")
    evidence: str = Field(description="A short quote copied word for word from the notes that backs this point")

    @field_validator("keywords", mode="before")
    @classmethod
    def _keywords(cls, v) -> list[str]:
        return [str(k).strip() for k in (v or []) if str(k).strip()][:4]


class GeneratedQuestion(BaseModel):
    question: str
    marks: int = Field(description="The question's marks: one of the course's marks (default 2, 5 or 10)")
    rubric: list[RubricPoint] = Field(description="The marking scheme: points that add up to `marks`")
    model_answer: str = Field(description="A full-marks answer, written as a student should in the exam")
    tip: str = Field("", description="One line on how to write this answer well in the exam")
    level: str = "core"

    @field_validator("marks", mode="before")
    @classmethod
    def _marks(cls, v, info: ValidationInfo) -> int:
        try:
            m = int(float(v))
        except (TypeError, ValueError):
            raise ValueError("marks must be a number")
        return min(_allowed(info), key=lambda x: abs(x - m))

    @model_validator(mode="after")
    def _check(self, info: ValidationInfo) -> "GeneratedQuestion":
        # "Explain X (6 marks)." -> "Explain X.": the marks are shown separately.
        self.question = re.sub(r"\s*[\(\[]\s*\d{1,2}\s*marks?\s*[\)\]]", "", self.question.strip(), flags=re.I).strip()
        self.model_answer = self.model_answer.strip()
        self.rubric = [p for p in self.rubric if p.point.strip() and p.marks > 0]
        if not self.question or not self.model_answer:
            raise ValueError("needs a question and a model answer")
        if not 1 <= len(self.rubric) <= 10:
            raise ValueError("the marking scheme needs 1 to 10 points")
        total = sum(p.marks for p in self.rubric)
        if abs(total - self.marks) > 0.01:      # make the points add up, in half marks
            for p in self.rubric:
                p.marks = max(0.5, round(p.marks * self.marks / total * 2) / 2)
            diff = self.marks - sum(p.marks for p in self.rubric)
            self.rubric[-1].marks = max(0.5, self.rubric[-1].marks + diff)
        self.level = level_for(self.marks, _allowed(info))
        return self

    @property
    def evidence(self) -> str:
        return self.rubric[0].evidence if self.rubric else ""


def _allowed(info: ValidationInfo | None) -> tuple[int, ...]:
    return ((info.context or {}).get("marks") if info else None) or MARKS


class GlossaryTerm(BaseModel):
    term: str
    meaning: str


class SimpleLayer(BaseModel):
    simple_explanation: str = Field("", description="The topic in everyday words, no jargon, at most 80 words")
    analogy: str = Field("", description="One everyday analogy, 1-2 sentences")
    glossary: list[GlossaryTerm] = Field(default_factory=list, description="Technical terms with one-line plain meanings")

    def has_content(self) -> bool:
        return bool(self.simple_explanation.strip() or self.glossary)


class TopicPack(SimpleLayer):
    title: str = Field(description="Short topic title, at most 8 words")
    summary: str = Field(description="Plain-language summary of the notes, at most 120 words")
    key_points: list[str] = Field(description="3 to 5 key points to remember")
    questions: list[GeneratedQuestion]


PROMPT = """You are an experienced examiner helping students prepare for WRITTEN exams,
10 minutes a day. Below are the lecture notes for one topic.
Using ONLY these notes:

1. A short title (max 8 words).
2. A plain-language summary (max 120 words) a student can read in 2 minutes.
3. 3 to 5 key points to remember.
4. {n} written exam questions, as they appear in university papers: {mix}.
{styles}
   - "rubric": the marking scheme, the points an examiner gives marks for, adding up to the
     question's marks (half marks allowed). Each point: "point" (what the answer must say),
     "marks", "keywords" (1-4 technical words the examiner looks for) and "evidence" (a short
     quote copied WORD FOR WORD from the notes that backs the point).
   - "model_answer": a full-marks answer in exam style: a one-line definition first, then short
     headed points (use "- " bullets), an example from the notes if there is one, and for the
     longest answers a line "Diagram: ..." saying what to draw. About 40 words per mark.
   - "tip": one line on how to score well on it (e.g. "Start with the definition, then list
     all four conditions").
{simple}
Do not use facts that are not in the notes. Reply with one JSON object with keys
"title", "summary", "key_points", "simple_explanation", "analogy", "glossary", "questions"
(each question: "question", "marks", "rubric", "model_answer", "tip"; each glossary entry:
"term", "meaning").

NOTES:
{notes}"""


SIMPLE_TASK = """5. "simple_explanation": the same topic for a student who finds the technical words hard:
   everyday language, short sentences, no jargon, at most 80 words.
6. "analogy": one everyday analogy (1-2 sentences) that matches how the notes describe it.
   Don't stretch it beyond what the notes say.
7. "glossary": up to 8 technical terms that appear in the notes, each with a one-line meaning
   in plain words.
"""

SIMPLE_PROMPT = """You are helping engineering students who find technical terms hard to follow.
Below are the lecture notes for one topic. Using ONLY these notes, write:

""" + SIMPLE_TASK.replace("5. ", "1. ").replace("6. ", "2. ").replace("7. ", "3. ") + """
Reply with one JSON object with keys "simple_explanation", "analogy", "glossary"
(each glossary entry: "term", "meaning").

NOTES:
{notes}"""

def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def evidence_found(evidence: str, notes: str, min_overlap: float = 0.8) -> bool:
    """Is the quote in the notes? Exact (ignoring case/spacing), or ≥80% of its words present."""
    ev, nt = " ".join(_words(evidence)), " ".join(_words(notes))
    if len(ev) < 12:
        return False
    if ev in nt:
        return True
    words = _words(evidence)
    note_words = set(_words(notes))
    return sum(w in note_words for w in words) / len(words) >= min_overlap


def grounding_issue(q: GeneratedQuestion, notes: str) -> str | None:
    """Why this question can't be trusted, or None if it passes: every marking point must be
    backed by a quote that really is in the notes."""
    unbacked = [p for p in q.rubric if not evidence_found(p.evidence, notes)]
    if unbacked:
        return (f"{len(unbacked)} of {len(q.rubric)} marking points aren't backed by the notes "
                f"(e.g. \"{unbacked[0].point[:80]}\")")
    return None


def grounded_glossary(terms: list[GlossaryTerm], notes: str) -> list[GlossaryTerm]:
    """Glossary entries whose term appears in the notes, de-duplicated, at most GLOSSARY_MAX."""
    text = " " + " ".join(_words(notes)) + " "
    out, seen = [], set()
    for t in terms:
        key = " ".join(_words(t.term))
        if key and key not in seen and t.meaning.strip() and f" {key} " in text:
            seen.add(key)
            out.append(GlossaryTerm(term=t.term.strip(), meaning=t.meaning.strip()))
    return out[:GLOSSARY_MAX]


def _parse_glossary(data: dict) -> None:
    """Keep the well-formed glossary entries, so one bad entry doesn't sink the whole pack."""
    good = []
    for g in data.get("glossary") or []:
        try:
            good.append(GlossaryTerm.model_validate(g))
        except ValidationError:
            continue
    data["glossary"] = good


def generate_simple(notes: str, llm, attempts: int = 2) -> SimpleLayer:
    """Only the "explain simply" layer, for topics generated before it existed."""
    prompt = SIMPLE_PROMPT.format(notes=notes)
    error = None
    for _ in range(attempts):
        try:
            data = json.loads(llm.invoke(prompt).content)
            _parse_glossary(data)
            layer = SimpleLayer.model_validate({k: data.get(k) or v for k, v in
                                                (("simple_explanation", ""), ("analogy", ""), ("glossary", []))})
            layer.glossary = grounded_glossary(layer.glossary, notes)
            return layer
        except (ValueError, ValidationError) as e:
            error = e
            log.warning(f"Simple-layer generation returned invalid JSON, retrying: {e}")
    raise ValueError(f"Could not generate a simple explanation: {error}")


def _mix(mix: tuple[int, ...]) -> str:
    return ", ".join(f"{mix.count(m)} of {m} marks" for m in sorted(set(mix)))


def _styles(allowed: tuple[int, ...]) -> str:
    """How each kind of question is asked, by its place in the course's marks."""
    if allowed == MARKS:
        return ('   - 2 marks: "Define ...", "List ...", "What is ...". 5 marks: "Explain how/why ...",\n'
                '     "Differentiate ...". 10 marks: "Explain ... with a neat diagram", "Describe ... in detail".')
    lines = []
    for m in allowed:
        kind = {"warmup": '"Explain ... with an example", "Differentiate ...", "List and explain ..."',
                "core": '"Explain ... with an example", "Explain the steps of ...", a worked example',
                "exam": '"Explain ... with a neat diagram", "Describe ... in detail", "Apply ... to ..."'}[level_for(m, allowed)]
        lines.append(f"{m} marks: {kind}")
    return "   - " + ". ".join(lines) + "."


def generate_pack(notes: str, llm, marks=None, attempts: int = 2) -> TopicPack:
    """Ask the LLM (JSON mode) for a TopicPack with questions at the course's marks; retry once if
    the JSON doesn't match the schema."""
    allowed = course_marks(marks)
    mix = question_mix(allowed)
    error = None
    for _ in range(attempts):
        raw = llm.invoke(PROMPT.format(n=len(mix), mix=_mix(mix), styles=_styles(allowed), notes=notes,
                                       simple=SIMPLE_TASK)).content
        try:
            data = json.loads(raw)
            # Drop malformed questions individually instead of rejecting the whole topic.
            good = []
            for q in data.get("questions", []):
                try:
                    good.append(checked_question(q, allowed))
                except ValidationError as e:
                    log.warning(f"Dropped malformed generated question: {e.errors()[0]['msg']}")
            data["questions"] = good
            _parse_glossary(data)
            for key in ("simple_explanation", "analogy"):
                data[key] = data.get(key) or ""
            pack = TopicPack.model_validate(data)
            pack.glossary = grounded_glossary(pack.glossary, notes)
            return pack
        except (ValueError, ValidationError) as e:
            error = e
            log.warning(f"Topic generation returned invalid JSON, retrying: {e}")
    raise ValueError(f"Could not generate a valid topic pack: {error}")


# --- Model answers for past exam questions ----------------------------------------------------
#
# A long-answer question (5, 10, 15 marks) is marked on structure as much as content: a crisp
# definition, a labelled diagram, headed points, an example and a conclusion. The model answer
# is written in that standard shape, from the topic's notes only, with a marks split, keywords
# examiners look for, and a mnemonic. Diagrams are data (boxes and arrows, layers, a tree, a
# table) that the web app draws, so they stay sharp and a student can copy them by hand.
#
# Checks without another LLM call: every evidence quote must be in the notes (misses are noted
# for faculty), malformed diagrams are dropped one by one, and a mnemonic is kept only if its
# letters really are the initials of what it stands for (models often get that wrong).

DIAGRAM_KINDS = ("flow", "cycle", "layers", "tree", "table")
DEFAULT_MARKS = 10
WORDS_PER_MARK = 40
MINUTES_PER_MARK = 1.8


class Diagram(BaseModel):
    kind: str = Field(description="flow | cycle | layers | tree | table")
    title: str = ""
    items: list[str] = Field(default_factory=list, description="flow/cycle/layers: boxes in order; tree: branches")
    root: str = Field("", description="tree only: the top box")
    columns: list[str] = Field(default_factory=list, description="table only")
    rows: list[list[str]] = Field(default_factory=list, description="table only")
    draw_tip: str = Field("", description="How to draw it quickly in the exam")

    @field_validator("kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in DIAGRAM_KINDS:
            raise ValueError(f"unknown diagram kind {v!r}")
        return v

    def usable(self) -> bool:
        items = [i for i in self.items if i.strip()]
        if self.kind in ("flow", "cycle", "layers"):
            return 2 <= len(items) <= 8
        if self.kind == "tree":
            return bool(self.root.strip()) and 2 <= len(items) <= 6
        return len(self.columns) >= 2 and len(self.rows) >= 1

    def tidy(self) -> "Diagram":
        self.items = [i.strip() for i in self.items if i.strip()]
        if self.kind == "table":
            n = len(self.columns)
            self.rows = [(r + [""] * n)[:n] for r in self.rows if any(c.strip() for c in r)][:10]
        return self


class AnswerSection(BaseModel):
    heading: str
    points: list[str] = Field(min_length=1)


class MarksPart(BaseModel):
    part: str
    marks: float


class Mnemonic(BaseModel):
    phrase: str = Field(description="e.g. 'My Hen Never Cries' or an acronym like 'ACID'")
    stands_for: list[str] = Field(description="The term each word or letter stands for, in order")
    tip: str = ""


class ModelAnswer(BaseModel):
    introduction: str
    diagrams: list[Diagram] = Field(default_factory=list)
    sections: list[AnswerSection]
    example: str = ""
    conclusion: str = ""
    marks_plan: list[MarksPart] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    mnemonic: Mnemonic | None = None
    evidence: list[str] = Field(default_factory=list)


def _term(item: str) -> str:
    """'M - Mutual exclusion' -> 'Mutual exclusion'."""
    m = re.match(r"^\s*[A-Za-z]\s*[-–—:=]\s*(.+)$", item)
    return (m.group(1) if m else item).strip()


def mnemonic_ok(m: Mnemonic) -> bool:
    """True when the phrase's word initials (or an acronym's letters) match the terms' initials."""
    terms = [_term(t) for t in m.stands_for if t.strip()]
    if len(terms) < 2:
        return False
    initials = [next((c for c in t.lower() if c.isalnum()), "") for t in terms]
    words = re.findall(r"[A-Za-z0-9]+", m.phrase)
    if len(words) == len(terms):
        return [w[0].lower() for w in words] == initials
    if len(words) == 1 and len(words[0]) == len(terms):
        return list(words[0].lower()) == initials
    return False


def default_marks_plan(marks: int, has_diagram: bool) -> list[MarksPart]:
    intro = 1 if marks >= 5 else 0.5
    end = 1 if marks >= 8 else 0.5
    diagram = (2 if marks >= 8 else 1) if has_diagram else 0
    plan = [MarksPart(part="Introduction / definition", marks=intro)]
    if diagram:
        plan.append(MarksPart(part="Diagram", marks=diagram))
    plan.append(MarksPart(part="Explanation with headings", marks=max(1, marks - intro - end - diagram)))
    plan.append(MarksPart(part="Example and conclusion", marks=end))
    return plan


ANSWER_PROMPT = """You are an experienced university examiner in engineering. Write the model answer a
student should write in the exam for the question below, using ONLY the lecture notes given.
It is worth {marks} marks: aim for about {words} words, written the standard way examiners reward.

Reply with one JSON object with these keys:
- "introduction": a crisp definition or opening, 2-3 sentences.
- "diagrams": 0 to 2 diagrams a student should draw, only if one genuinely helps. Each is
  {{"kind": "flow" | "cycle" | "layers" | "tree" | "table", "title": "...", "items": [...],
    "root": "...", "columns": [...], "rows": [[...]], "draw_tip": "how to draw it in 1 minute"}}.
  flow = steps in order (items), cycle = steps that repeat (items), layers = stacked layers
  from top to bottom (items), tree = a "root" with branches (items, e.g. "Branch: detail"),
  table = a comparison ("columns" and "rows"). Keep each box under 6 words.
- "sections": 3 to 6 parts of the main answer, each {{"heading": "...", "points": ["...", ...]}},
  points short and exam-ready.
- "example": a short example from the notes (empty string if the notes have none).
- "conclusion": 1-2 sentences.
- "marks_plan": how the {marks} marks split across the parts, [{{"part": "...", "marks": n}}],
  adding up to {marks}.
- "keywords": 4 to 8 technical terms the examiner looks for (to underline in the answer).
- "mnemonic": a memory aid for the main list in this answer, {{"phrase": "...", "stands_for":
  ["term 1", "term 2", ...], "tip": "..."}}. The phrase's words (or an acronym's letters) must
  start with the same letters as the terms, in order. Use null if there is no list to remember.
- "evidence": 2 to 4 short quotes copied word for word from the notes that support the answer.

Do not add facts that are not in the notes.

QUESTION ({marks} marks):
{question}

NOTES:
{notes}"""


def generate_model_answer(question: str, notes: str, llm, marks: int | None = None,
                          attempts: int = 2) -> tuple[ModelAnswer, str]:
    """A model answer for a past exam question, and notes for faculty on what didn't check out."""
    marks = marks or DEFAULT_MARKS
    prompt = ANSWER_PROMPT.format(marks=marks, words=marks * WORDS_PER_MARK, question=question.strip(), notes=notes)
    error = None
    for _ in range(attempts):
        try:
            data = json.loads(llm.invoke(prompt).content)
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object")
            issues = []
            diagrams = []
            for d in (data.get("diagrams") or [])[:2]:
                try:
                    dg = Diagram.model_validate(d).tidy()
                except ValidationError:
                    dg = None
                if dg and dg.usable():
                    diagrams.append(dg)
                else:
                    issues.append("a diagram was malformed and dropped")
            data["diagrams"] = diagrams
            sections = []
            for sec in data.get("sections") or []:
                try:
                    sections.append(AnswerSection.model_validate(sec))
                except ValidationError:
                    continue
            data["sections"] = sections
            mn = data.get("mnemonic")
            data["mnemonic"] = None
            if isinstance(mn, dict):
                try:
                    m = Mnemonic.model_validate(mn)
                    if mnemonic_ok(m):
                        data["mnemonic"] = m
                    else:
                        issues.append(f"mnemonic \"{m.phrase}\" didn't match its terms, so it was dropped")
                except ValidationError:
                    pass
            plan = []
            for p in data.get("marks_plan") or []:
                try:
                    plan.append(MarksPart.model_validate(p))
                except ValidationError:
                    continue
            data["marks_plan"] = plan
            for key in ("example", "conclusion"):
                data[key] = data.get(key) or ""
            data["keywords"] = [str(k).strip() for k in data.get("keywords") or [] if str(k).strip()][:8]
            data["evidence"] = [str(e) for e in data.get("evidence") or [] if str(e).strip()][:4]
            answer = ModelAnswer.model_validate(data)
            if not answer.introduction.strip() or len(answer.sections) < 2:
                raise ValueError("the answer needs an introduction and at least two sections")
            if abs(sum(p.marks for p in answer.marks_plan) - marks) > 0.5:
                answer.marks_plan = default_marks_plan(marks, bool(answer.diagrams))
            missing = [e for e in answer.evidence if not evidence_found(e, notes)]
            if not answer.evidence:
                issues.append("no quotes from the notes were given: check the facts")
            elif missing:
                issues.append(f"{len(missing)} of {len(answer.evidence)} quotes aren't in the notes: check those points")
            return answer, "; ".join(issues)
        except (ValueError, ValidationError) as e:
            error = e
            log.warning(f"Model answer generation returned invalid JSON, retrying: {e}")
    raise ValueError(f"Could not generate a model answer: {error}")


# --- Courses that start from a syllabus ----------------------------------------------------------
#
# A teacher may have only the syllabus. It is read into units and daily topics (one LLM call for
# the whole syllabus); then, for each topic with no notes, the LLM writes exam-oriented study notes
# (one call per topic), and questions are made from those notes in the usual way.
#
# There is no teacher's source to check AI-written notes against, so the grounding check alone
# proves only that the questions agree with the AI's own notes. service.generate_questions therefore
# holds such questions back until a second model, from a different family, agrees with them
# (quality.judge), and students see that the notes were written by AI from the syllabus.

class SyllabusUnit(BaseModel):
    title: str = Field(description='The unit as the syllabus names it, e.g. "Unit III: Classification and Prediction"')
    topics: list[str] = Field(description="Daily topics in syllabus order, each about 10 minutes of study")

    @field_validator("topics", mode="before")
    @classmethod
    def _topics(cls, v) -> list[str]:
        return [str(x).strip()[:200] for x in (v or []) if str(x).strip()]


class Syllabus(BaseModel):
    course: str = ""
    books: list[str] = Field(default_factory=list, description="Text books named in the syllabus")
    units: list[SyllabusUnit]

    @model_validator(mode="after")
    def _check(self) -> "Syllabus":
        self.units = [u for u in self.units if u.topics]
        if not self.units:
            raise ValueError("no units with topics found")
        return self

    def topic_count(self) -> int:
        return sum(len(u.topics) for u in self.units)


SYLLABUS_PROMPT = """Below is a course syllabus, read from a PDF or photos (so it may have OCR slips such
as words run together). Turn its CONTENT into daily study topics for a student who studies 10 minutes
a day.

- Use only the units/modules and their content lines. Ignore course objectives, outcomes, CO/PO or
  CO-GA mappings, hours, credits, the exam scheme, text books, reference books, links and MOOCs.
- Keep the syllabus order, unit by unit. Fix obvious OCR slips ("Datawarehousing" -> "Data warehousing").
- Each daily topic is one teachable idea, about 10 minutes of study: usually one item of the content
  line. Join items too small to stand alone ("Central Tendency" with "Measures of Central Tendency");
  split an item that is really several ideas. Short, specific titles, at most 10 words.
- Also list the text books by title (for the notes writer to follow their treatment).

Reply with one JSON object: {{"course": "...", "books": ["..."], "units": [{{"title": "Unit I: ...",
"topics": ["...", "..."]}}]}}

SYLLABUS:
{syllabus}"""


def read_syllabus(text: str, llm, attempts: int = 2) -> Syllabus:
    """The syllabus's units and daily topics, in order (one LLM call, JSON mode)."""
    error = None
    for _ in range(attempts):
        raw = llm.invoke(SYLLABUS_PROMPT.format(syllabus=text[:30000])).content
        try:
            return Syllabus.model_validate(json.loads(raw))
        except (ValueError, ValidationError) as e:
            error = e
            log.warning(f"Syllabus reading returned invalid JSON, retrying: {e}")
    raise ValueError(f"Couldn't find the units and topics in that syllabus: {error}")


NOTES_PROMPT = """You are writing study notes for students preparing for a WRITTEN university exam.
Course: {course}
{unit}
Topic: {topic}
{neighbours}{books}
Write the notes for this topic only, as a good teacher's handout, about 350-500 words:
- Start with a one-line definition. Then the key ideas under short headings ("## ..."), with "- "
  bullets: what it is, how it works (numbered steps for an algorithm or a process), why it matters,
  advantages and limitations where relevant.
- One small worked example OF THIS TOPIC ITSELF (with numbers for anything computational), not of a
  neighbouring topic, and, if it helps, a line "Diagram: ..." describing the diagram to draw.
- Everything must be about "{topic}": exam questions will be set on exactly these notes.
- Standard textbook facts only, the way the text books treat it. If you are not sure of a detail,
  leave it out rather than guess. No history, no references, no links.

Reply with one JSON object: {{"notes": "..."}}"""


def write_notes(topic: str, unit: str, course: str, llm, neighbours: list[str] = (),
                books: list[str] = (), attempts: int = 2) -> str:
    """Study notes for a syllabus topic that has no teacher's notes (one LLM call)."""
    prompt = NOTES_PROMPT.format(
        course=course or "(not given)", unit=f"Unit: {unit}" if unit else "", topic=topic,
        neighbours=f"Covered in the topics next to it (don't repeat them): {'; '.join(neighbours)}\n" if neighbours else "",
        books=f"Text books: {'; '.join(books)}\n" if books else "")
    error = None
    for _ in range(attempts):
        try:
            notes = str(json.loads(llm.invoke(prompt).content).get("notes", "")).strip()
            if len(notes) >= 200:
                # The title heads the notes, so the questions made from them stay on this topic.
                return notes if notes.lstrip("# ").lower().startswith(topic.lower()) else f"# {topic}\n\n{notes}"
            error = ValueError("notes too short")
        except ValueError as e:
            error = e
        log.warning(f"Notes for {topic!r} came back unusable, retrying: {error}")
    raise ValueError(f"Couldn't write notes for {topic}: {error}")
