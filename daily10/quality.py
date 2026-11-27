"""
Question quality checks for written questions, used when questions are generated or edited, by
the optional AI check, and by evals/question_quality.py.

1. Automatic checks (no LLM): there is a marking scheme, its points add up to the marks, every
   point's quote really is in the notes, there's a model answer, and the question isn't a
   near-duplicate of another one in the same topic.

2. Independent judge (a different model family, JSON mode). It reads the question, its marking
   scheme and the notes, and reports whether the notes answer it, whether every marking point
   is correct by the notes, whether the scheme misses something the marks call for, and whether
   the question is clear. With auto-publish on, a flagged live question is taken off students'
   sessions (back to draft) until someone looks at it; nobody has to approve the rest.
"""

import json
import re
import time

from pydantic import BaseModel, Field, ValidationError

_WORD = re.compile(r"[a-z0-9]+")
PASSED = "AI check passed"
FLAGGED = "AI check flagged"


def _words(t: str) -> set[str]:
    return set(_WORD.findall(t.lower()))


def automatic_issues(q: dict, same_topic: list[dict]) -> list[str]:
    """q: {"id", "prompt", "marks", "rubric", "model_answer", "notes"}."""
    from daily10.generate import evidence_found

    issues = []
    rubric = q.get("rubric") or []
    if not rubric:
        issues.append("no marking scheme")
    elif abs(sum(float(p.get("marks", 0)) for p in rubric) - (q.get("marks") or 0)) > 0.01:
        issues.append("marking points don't add up to the marks")
    unbacked = [p for p in rubric if not evidence_found(p.get("evidence", ""), q["notes"])]
    if unbacked:
        issues.append(f"{len(unbacked)} marking point{'s' if len(unbacked) > 1 else ''} not backed by the notes")
    if not (q.get("model_answer") or "").strip():
        issues.append("no model answer")
    mine = _words(q["prompt"])
    for other in same_topic:
        if other["id"] < q["id"]:
            theirs = _words(other["prompt"])
            if mine and len(mine & theirs) / len(mine | theirs) > 0.8:
                issues.append(f"near-duplicate of question {other['id']}")
                break
    return issues


# --- 2. Independent judge --------------------------------------------------------------------

class Verdict(BaseModel):
    answerable_from_notes: bool
    rubric_correct: bool = Field(description="Every marking point is right according to the notes")
    rubric_complete: bool = Field(description="Nothing the marks clearly call for is missing")
    clear: bool = Field(description="The question is unambiguous and well written")
    note: str = ""


JUDGE_PROMPT = """You are a senior examiner checking a written exam question and its marking scheme,
written for engineering students. Use ONLY the lecture notes below, not outside knowledge.

NOTES:
{notes}

QUESTION ({marks} marks): {prompt}
MARKING SCHEME:
{rubric}

Reply with one JSON object:
- "answerable_from_notes": true if the notes contain enough to write a full-marks answer
- "rubric_correct": true if every marking point is correct according to the notes
- "rubric_complete": true if the scheme covers what a {marks}-mark answer to this question needs
- "clear": true if the question is unambiguous and well written
- "note": one short sentence on any problem, else ""
"""


def _rubric_text(rubric: list[dict]) -> str:
    return "\n".join(f"- ({p.get('marks')} marks) {p.get('point')}" for p in rubric)


def judge(questions: list[dict], llm, progress: bool = False) -> dict[int, dict]:
    verdicts = {}
    for i, q in enumerate(questions, 1):
        prompt = JUDGE_PROMPT.format(notes=q["notes"][:6000], prompt=q["prompt"], marks=q.get("marks"),
                                     rubric=_rubric_text(q.get("rubric") or []))
        for attempt in range(4):
            try:
                v = Verdict.model_validate(json.loads(llm.invoke(prompt).content))
                verdicts[q["id"]] = v.model_dump()
                break
            except (ValueError, ValidationError) as e:  # bad JSON: retry once more, then record
                if attempt >= 1:
                    verdicts[q["id"]] = {"error": str(e)[:200]}
                    break
            except Exception as e:  # rate limits on the free tier: wait and retry
                if attempt == 3:
                    verdicts[q["id"]] = {"error": str(e)[:200]}
                else:
                    time.sleep(20 * (attempt + 1))
        if progress:
            print(f"\r  judged {i}/{len(questions)}", end="", flush=True)
    if progress:
        print()
    return verdicts


def judge_correct(q: dict, v: dict) -> bool | None:
    if "error" in v:
        return None
    return v["answerable_from_notes"] and v["rubric_correct"] and v["clear"]


def flag_reason(q: dict, v: dict) -> str | None:
    """Plain-language reason a question needs attention, or None if the judge agrees."""
    if "error" in v:
        return None
    if not v["answerable_from_notes"]:
        return "the notes don't cover this well enough for a full answer"
    if not v["rubric_correct"]:
        return "a marking point may be wrong" + (f": {v['note']}" if v.get("note") else "")
    if not v["clear"]:
        return "the question is unclear" + (f": {v['note']}" if v.get("note") else "")
    return None
