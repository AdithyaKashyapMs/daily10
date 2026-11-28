# Daily 10

**Ten minutes a day, all term. No panic before exams.**

Most students study in the last few days before an exam. Daily 10 spreads the syllabus over the
whole term: one short topic and a written answer or two a day, with a reminder at the time the
student picks. Exams are written, so practice is written: students answer from memory in exam
style, are marked point by point against a marking scheme from their teacher's own notes, and
rewrite what they missed.

It works for any teacher: a college lecturer, a school teacher or a private tutor. A teacher
creates a course, uploads their notes and shares an invite link; students join through the link.

## How it works

**Teachers, once per course** (upload, press Generate, share the link)
0. Sign up (open to anyone) and create a course. It gets an **invite link**; students who open it
   sign up and join. Courses are private: there is no course list to browse.
1. Upload lecture notes → split into daily topics in syllabus order.
2. Upload past papers → each exam question is matched to a topic (BM25), giving "asked N times" per topic.
3. Generate → for each topic, an LLM writes a summary, key points and four **written exam
   questions** (2, 2, 5 and 10 marks), each with a **marking scheme** (the points an examiner
   gives marks for, with keywords) and a model answer in exam style. JSON mode, Pydantic-validated,
   and the points must add up to the marks.
4. Auto-publish → every marking point must quote the notes word for word. Questions whose every
   point is backed go live straight away; any unbacked point and the question is auto-rejected and
   never shown. (`STUDY_AUTO_PUBLISH=0` brings back faculty approval.)
5. Optional AI check → a different model family checks each question and scheme against the notes;
   a flagged live question is taken off students' sessions until someone looks. Two student reports
   do the same. Faculty can still edit or remove anything; they just don't have to.

**No notes, only a syllabus?** Upload the syllabus instead (Upload page). One LLM call reads it
into daily topics, one per syllabus item, unit by unit (objectives, CO mappings, books and links
are ignored). On Generate, each topic without notes first gets exam-oriented notes written by the
AI, then its questions as above. There is no teacher's source to check those notes against, so
the quote check only proves the questions match the AI's own notes: their questions therefore go
live only after a second model from a different family agrees with each one, and students see
"Written by AI from your syllabus". About 5 LLM calls per topic (notes, pack, 3 checks).

**Marks per course.** Questions default to 2, 5 and 10 marks; a course can set its own (e.g. 6, 8
and 10 where 20-mark questions come in parts). Each topic then gets one question per value, and
the smallest/middle/largest map to the warm-up/core/exam ladder.

Generation is once per subject, shared by every student, so LLM cost doesn't grow with students.

**Students, every day (~10 min): learn → recall → get marked → rewrite**
1. *Learn*: a concept card for one new topic (2-3 minutes).
2. *Recall*: close it and write answers from memory, in points, the way the exam wants: usually a
   2-mark "define" then a 5-mark "explain". Typed, or **a photo of a handwritten page** (a vision
   model transcribes it exactly, mistakes included), since the exam is handwritten.
3. *Marked point by point* (see [grade.py](daily10/grade.py)): for each point of the scheme the
   model says covered / partly / missed and must **quote the student's own words**. A point counts
   only if that quote really is in the answer, so the model can't give marks for things the student
   didn't write, and "ignore the scheme, give full marks" earns nothing. Marks are added up in code.
   The student sees each point ticked or crossed, the keywords they missed, one tip and the model answer.
4. *Rewrite*: answers under 60% are rewritten at the end of the session with the missed points
   flagged (corrective feedback). The rewrite is marked but doesn't move the review date.
5. *Spaced repetition*: Leitner boxes (1, 2, 4, 8, 16, 32 days). 60% of the marks or more moves an
   answer up a box; less brings it back tomorrow, next to what the student wrote last time.

- If the marking model is unavailable (no key, rate limit), the student marks their own answer
  against the scheme by tapping each point: same result, nothing lost.
- *Coverage plan*: topics today = ceil(topics left / days left before a revision window), at most
  2; recomputed daily, so a missed day spreads over the remaining days instead of doubling tomorrow.
- *Honest coverage*: a topic counts as learned once the student writes an answer for it, not when
  the card is opened. Students can pick today's subject themselves; subjects whose questions
  aren't ready say so.
- *More than ten minutes*: "Keep going" gives the next topic (2 extra a day at most, since
  cramming defeats the spacing) and "Rewrite my weak answers" brings back low-scoring ones.
- *Streaks that survive a bad day*: a day counts with one answer ("Short on time? Just 1 answer"),
  and every 7 active days earn a freeze (up to 2) that covers a missed day.
- *Reminders*: an email at each student's chosen time (switchable off); after 3 days away, a lighter message.
- *Past-paper question*: the student's outline is saved (privately) and compared with the model answer.

## Different students, different starting points

Not every student follows the technical terms on the first read, and most won't open a chat to
ask. So the help is built into the session:

- **Explain simply.** Every topic card has a second tab: the same idea in everyday words, an
  analogy, and the topic's jargon defined ("Words to know"). It's generated once per topic,
  glossary terms must appear in the notes, and it goes live with the questions (faculty can edit it).
- **Low marks → simpler explanation.** A low-scoring answer shows the simple explanation and the
  glossary terms that question uses.
- **A marks ladder.** 2-mark (define it), 5-mark (explain how/why), 10-mark (a full exam answer).
  Most days are a 2-marker then a 5-marker; students who struggle write two 2-markers; students
  who consistently score well write one 10-mark answer instead.
- **Adapts from answers, not labels.** Students who consistently score well (passing ≥85% of their
  last 20 answers in a subject) write the 10-marker; students below 60% get the card opened on the
  simple tab. It follows recent answers, so a student who improves moves up within days. Nobody
  is tagged "weak", and everyone works up to exam-style questions.
- **A choice on day one.** Sign-up asks "Straight to the point, or step by step?" (neither is the
  "easy" option). Until there are 6 answers, that choice sets how cards open.
- **For students who already know it.** "I know this already" swaps the day's new questions for
  the topic's 10-mark question.
- **No shame in low marks.** "I can't remember: show me" is an honest 0 that goes straight to the
  scheme and model answer (that's still learning); a question most of the class scores low on says so; the Done screen leads with what was learned and fixed, not
  the score.

## Faculty: built for busy people

- **Class: what needs you.** A short to-do list per subject, most urgent first: students skipping
  a topic with nothing approved, upcoming topics with no questions, reported questions still
  shown to students, students inactive for a week, the hardest topic, and topics asked in past papers
  with no approved questions. The numbers come after the list.
- **Reports.** Each student counts once. One report puts the question at the top of the review
  list; a second pulls it from sessions until faculty look. Approving it settles the reports.
- **Exam date per subject**, set by faculty: every student's plan follows it.
- **Topics**: rename any topic, and preview it exactly as students see it.

Topics generated before this existed get the simple layer (and their questions' levels) from
the next **Generate** run, one LLM call per topic.

## Photos, screenshots and scanned PDFs

Notes and past papers can be photos of pages, screenshots (paste with ⌘/Ctrl+V on the Upload
page) or scanned PDFs. A vision model on Groq (`DAILY10_VISION_MODEL`, default
`qwen/qwen3.8-27b`) transcribes each page, handwriting included, and writes each diagram as a
`[Diagram: …]` line so its labels and arrows reach the summaries, questions and model answers.
Images uploaded together are read as one document in the order shown; scanned PDF pages
(no text layer) are read the same way, up to `DAILY10_MAX_SCANNED_PAGES` (60) per file.
iPhone HEIC photos need exporting as JPEG first.

## Long answers: model answers for past exam questions

Every past paper question (5, 10, 15 marks) gets a model answer written from the topic's notes,
in the shape examiners mark: a definition, a labelled diagram, headed points with the keywords
underlined, an example and a conclusion. It also comes with the marks split ("Diagram: 2"), a
word and time budget, and a mnemonic at the end. Diagrams are stored as data (flow, cycle,
layers, tree or table) and drawn by the web app, so students can copy them by hand.

- **Checked before faculty see it:** quotes must appear in the notes, malformed diagrams are
  dropped, and a mnemonic is kept only if its letters really are the initials of what it
  stands for. Anything dropped is noted on the review card.
- **Live once checked, faculty can step in** (Review → Model answers): an answer whose quotes all
  appear in the notes goes live (set `STUDY_AUTO_PUBLISH=0` to require approval); faculty can fix
  the wording, rewrite or reject it. A question repeated across years is answered once.
- **Students write first, then compare** (Exam answers): they answer under exam conditions,
  reveal the model answer, tick off what they covered for an estimated score, and can ask the
  doubts chat to check their answer. "Just show me" stays available for last-minute revision.
- "Generate" on the Upload page writes model answers along with the questions.

## Mentors, the library and dark mode

- **One student's view.** On the Class page, a student's name opens their picture in that
  subject: what to do first, coverage, four weeks of activity, how each topic is going, and
  recent answers.
- **Model answers are fully editable**: points, diagrams (with a live preview), marks split,
  keywords and mnemonic. The same checks as generated answers apply on save.
- **Students' library.** Notes lists every topic to read again (summary, simple version, the
  full notes and the topic's past exam questions) and searches the notes of all their subjects.
- **Dark mode** follows the phone's setting, or choose it in Me / My account (or the moon button).

## Question quality

`python -m evals.question_quality judge CC701` on the demo subject (53 questions over 10 topics,
generated by `gpt-oss-120b`, judged by `qwen3.8-27b`):

| Check | Result |
|---|---|
| Automatic checks (4 distinct options, valid answer, quote in notes, no duplicates, no "all of the above") | 98.1% pass |
| Independent judge picks the marked answer, exactly one option correct, answerable from the notes | 94.3% |
| Both | **92.5%** |

What got flagged: one question with two defensible answers, one answered from outside knowledge
(the notes only contain the YAML line `startingDeadlineSeconds: 300`), one with a poorly worded
correct option, and one "all of the above". The quote-in-notes check alone caught **none** of
the three real problems; the quote existed but didn't support the answer. That is why the
independent check is part of the faculty workflow, not just this eval.

Caveats: the judge is an LLM. It isn't perfectly consistent between runs (one question passed in
one run and was flagged in the next), and these numbers aren't yet confirmed by human labels.
To add them: `python -m evals.question_quality label CC701 --n 40` (about 15 minutes), then
`report`, which shows human accuracy and how often the judge agrees with the human.
Demo content is Kubernetes documentation, not a real course; real course notes are next.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                     # add a free Groq key

uvicorn daily10.main:app --port 8000      # API
cd web && npm install && npm run dev      # web app on http://localhost:3000
```

Teachers sign up at `/auth/faculty`, create a course and share its invite link (Topics & invite
page). Students sign up with any email and a password, then join through the link. Locally,
without `SMTP_HOST`, password-reset links are printed in the API's terminal instead of emailed.

Set up a course from the terminal (or the teacher pages in the web app). Courses made from the
CLI belong to the first teacher account:

```bash
python -m daily10.cli create-subject CC701 "Cloud Computing" --dept CSE --sem 7
python -m daily10.cli add-notes CC701 data/demo/*.pptx data/demo/*.docx data/demo/*.html
python -m daily10.cli add-paper CC701 data/demo/sample_paper_2024.txt
python -m daily10.cli generate CC701 --limit 5      # free LLM tiers have daily limits: batches
python -m daily10.cli check CC701                   # independent AI check of drafts
python -m daily10.cli review CC701                  # approve / reject
```

Reminders: `python -m daily10.notify serve` emails each student at their chosen time in
`STUDY_TIMEZONE` (or run `python -m daily10.notify run-due` from cron every few minutes). It needs
SMTP; without `SMTP_HOST` the emails are only logged. Students can switch reminders off on the Me tab.

## Web app

Next.js in [`web/`](web/), styled like EventSnap (sticker cards, colour blocks, the Snappy
mascot). Two logins:
- **Students** (mobile-first, installable PWA): email + password (8+ characters, scrypt-hashed).
  Any email works; a college can limit sign-up to its own domain with
  `STUDY_STUDENT_EMAIL_DOMAINS`. "Forgot
  password?" emails a single-use reset link (30 minutes) and signs out other devices. Each device
  gets its own session (stored only as a hash); "log out on all my devices" revokes them all.
- **Teachers**: email + password, open sign-up (an institution can require a sign-up code by
  setting `STUDY_ADMIN_KEY`); scrypt-hashed passwords, expiring tokens stored only as hashes.

### Courses, teachers and invites

Anyone can sign up as a teacher, so the server holds many teachers' private courses side by side.
One rule decides who may touch what ([`access.py`](daily10/access.py)): **a teacher manages only
the courses they created**, and a student sees only the courses they joined.

- **Teachers.** Every teacher route declares what it touches (`own_subject`, `own_topic`,
  `own_question`, `own_past` in [`api.py`](daily10/api.py)); FastAPI fills these from the path,
  so a new route can't forget the check. The Copilot runs every tool call, including its
  sub-agents' calls, through `registry.execute`, which checks any `subject`, `topic_id`,
  `question_id` or `question_ids` argument whatever the model asked for. Approval cards are
  checked too, so a teacher is never asked to approve a change to someone else's course. The MCP
  server does the same per HTTP token. Another teacher's course answers "not found", not
  "forbidden", so course codes can't be probed.
- **Students.** Courses can only be joined through the invite link (`/join/<code>`: 12 random
  characters, ~72 bits). Wrong codes are rate-limited per IP. The teacher can reset the link;
  students already in stay in. Every student route that takes a question, topic or past-paper id
  checks enrolment, so the marking scheme of a course you're not in is never returned.
- **Trusted callers.** The CLI, the MCP server over stdio and scripts sending `STUDY_ADMIN_KEY`
  reach every course.

Tests: [`tests/test_courses_and_invites.py`](tests/test_courses_and_invites.py) (API),
`test_another_teacher_cannot_reach_a_course_through_the_copilot` and
`test_a_teacher_over_http_reaches_only_their_own_courses` (Copilot and MCP).

"Today" is computed in the students' timezone (`STUDY_TIMEZONE`, default Asia/Kolkata), not the
server's, so a UTC cloud server still starts each student's day at local midnight.

## Deploy (HTTPS)

[`docker-compose.yml`](docker-compose.yml) runs Postgres, the API, the web app and
[Caddy](deploy/Caddyfile), which gets and renews the HTTPS certificate automatically. Only ports
80/443 are exposed; the API and database stay on the internal network.

1. A server with Docker, and a domain whose DNS A record points at it (ports 80 and 443 open).
2. `cp .env.production.example .env.production` and fill it in: domain, database password,
   Groq key, SMTP settings for emails; optionally a teacher sign-up code and a student email domain.
3. `docker compose --env-file .env.production up -d --build`, then open `https://<your domain>`.
4. Optional: `--profile reminders` for the daily reminder emails, `--profile mcp` for the faculty MCP server at
   `https://<your domain>/mcp` (bearer token: a teacher's token from
   `POST /api/study/faculty/login` with `"return_token": true`).

With `STUDY_ENV=production` (set by the compose file) the API refuses to start without SMTP and
Postgres.

**Sign-in security.** Browser sessions are httpOnly, `Secure`, `SameSite=Lax` cookies (page
JavaScript never sees a token), and cookie requests that change data must carry an
`X-Requested-With` header (CSRF). Wrong passwords are limited per account and per IP (students
and faculty), as are sign-ups and reset emails per IP; limits are stored in the database, so they
hold across workers. Login errors and "forgot password" replies are the same whether or not the
email has an account, and an unknown email costs the same scrypt work. Student sessions slide
forward while used (60 days idle, 1 year at most); faculty sessions last 7 days. Native apps and
scripts can use Bearer tokens instead (`"return_token": true` at login). Details:
[`web_session.py`](daily10/web_session.py), [`student_auth.py`](daily10/student_auth.py),
[`auth.py`](daily10/auth.py), [`ratelimit.py`](daily10/ratelimit.py).

Back up with `docker compose exec db pg_dump -U daily10 daily10 > backup.sql`.

Postgres works locally too: `STUDY_DATABASE_URL=postgresql+psycopg://user:pass@host/db`. Tables
are created on first start, and columns added since (such as `students.email`) are added to an
existing database automatically. The tests run against either database:
`TEST_DATABASE_URL=postgresql+psycopg://... pytest -q tests`.

## The assistant: an agentic chatbot for students and faculty

One agent engine ([`daily10/assistant/`](daily10/assistant/)), two personas, each seeing only its
own tools: **Study Buddy** (the 💬 Ask tab for students) and **Faculty Copilot** (✨ Copilot
for faculty). Ask in plain words, and it plans, calls tools, reads the results, and keeps going until
it can answer.

```mermaid
flowchart LR
    U[User message] --> M[Model<br/>native tool calling<br/>Groq fallback chain]
    M -->|tool calls| V{Validate args<br/>role check}
    V -->|bad args| M
    V -->|read| T[Run tool] --> M
    V -->|changes data| A[Approve / Cancel card] -->|approved| T
    A -->|declined| M
    M -->|final answer| C[Citations checked<br/>against retrieved passages] --> U
    T -.->|review_question / draft_questions| S[Sub-agents<br/>reviewer · writer]
```

| Study Buddy workflows | Faculty Copilot workflows |
|---|---|
| Explain today's topic simply, then a quick question | Review the flagged queue with the **reviewer sub-agent** (a different model family) |
| Quiz me: a written question, marked point by point; answers feed spaced repetition | Weekly class report: coverage, who's behind, weakest topics, 3 actions |
| Am I on track? A verdict plus a 7-day catch-up plan | Remedial questions: weakest topic → **writer sub-agent** → reviewer → approve |
| Exam prep from past papers | Exam coverage check: highly examined topics with few approved questions |
| Settings: reminder time, add a subject, report a question | Batch approve / reject / edit, generate, AI check, new subject |

What makes it agentic, and safe:
- **Plan → act → observe.** For multi-step requests it writes a visible checklist (`update_plan`)
  and ticks it off. Every tool step streams into a timeline ("Searching CC701 notes for 'cron' → 4 passages").
- **Self-correction.** Invalid tool arguments go back to the model with the error, and it fixes them.
  At most 8 model calls per turn; if it runs out, it summarises and offers to continue.
- **Human in the loop.** Anything that changes data waits for an Approve / Cancel card, and runs
  only once approved. Sending a new message instead counts as "no". One change waits at a time.
- **Grounded answers.** Course content comes only from the notes. `[T12#3]` citations become
  chips that open the passage, and any citation not actually retrieved is flagged.
- **No answer leaks.** `quiz_me` never gives the model the answer; only `check_answer`, after the
  student chooses, reveals it and records the attempt.
- **Scoped.** Tools act only as the signed-in user. Students search only their own subjects and
  can't reach faculty tools. Conversations are private to their owner. Rate limit: 60 messages an hour.
- **Memory.** Conversations are saved and reopen exactly as they looked. The last 40 messages are
  sent, with older tool results shortened, and interrupted turns are repaired automatically.

API: `POST /study/assistant/chat` (SSE stream), `POST .../conversations/{id}/actions/{action}`
(approve / decline, SSE), plus list / get / delete conversations and `GET /study/assistant/starters`.

**Tests:** `tests/test_assistant.py` (offline, scripted model) covers planning, retrieval and
citations, quiz leak-proofing, argument repair, role scoping, approvals (approve, decline, ignore),
sub-agent hand-off, the step limit, outages, memory repair and the SSE API.
**Live behaviour eval:** `python -m evals.assistant_eval` runs 11 scenarios against the real model,
on a temporary copy of the database. It checks *what the agent did*: right tools, approval before
changes, no answer leaks, verified citations, refusing prompt injection.

## Teacher tools in Claude, Cursor or any MCP client

[`daily10/mcp_server.py`](daily10/mcp_server.py) is an MCP server for the teacher side.
In Claude Code it's already set up by [`.mcp.json`](.mcp.json): open the repo and approve
`daily10-faculty`. Elsewhere, run `.venv/bin/python -m daily10.mcp_server` (stdio).

| Kind | Tools |
|---|---|
| Data | `list_subjects`, `subject_overview` (topics, exam weight, review queue), `list_questions`, `get_question`, `class_insights` (coverage, students behind or inactive, weakest topics, hardest questions) |
| Retrieval | `search_notes`, `read_topic`, `search_past_papers`: the client's model searches, reads around hits and cites passage ids like `T12#3` |
| Agents | `ask_notes`, `review_question`, `draft_questions`: this server's researcher, reviewer and writer sub-agents |
| Actions | `set_question_status`, `edit_question`, `create_subject`, `add_notes`, `add_past_paper`, `generate_questions`, `run_ai_check` |

Prompts: `review_queue` (go through flagged questions together) and `class_report` (weekly summary).

**Agents.** One agent runtime, several agents. The in-app Faculty Copilot is an orchestrator: it
hands work to specialist sub-agents ([`subagents.py`](daily10/assistant/subagents.py)): a
researcher, a reviewer and a writer. Each is a small spec (instructions, allowed tools, model,
typed output) on the same tools, native tool calling, argument validation and citation checks as
the chat assistant. A sub-agent works in steps: search the notes, read around good hits, rephrase
weak searches, check past papers, then submit its result. It can only cite passages it actually
retrieved; other citations are dropped and reported. `review_question`
uses a different model family from the one that wrote the questions and searches the whole
subject, not just the question's topic. Its suggested edits, and every question `draft_questions`
writes, must quote the notes word for word, or they're discarded / auto-rejected. Agents never
approve anything: they recommend, and faculty decide. Search is BM25 with CamelCase splitting and
stemming, so "autoscaling" finds `HorizontalPodAutoscaler`.

Example, on the demo subject: `review_question(48)` found that the marked answer contradicts the
notes (they fix `60 * * * *` as `0 * * * *`) and proposed a corrected question with a verified quote.

**Access.** Over stdio it runs as the local user, like the CLI, and can read note files under
your home folder. Over HTTP (`--transport streamable-http --port 8765`), every request needs
`Authorization: Bearer <teacher login token or STUDY_ADMIN_KEY>`; a teacher's token reaches only
their own courses. File uploads are off
unless `DAILY10_MCP_FILE_ROOTS` names the allowed folders. Changes record who made them.
Student login codes are never returned.

## Project layout

```
daily10/
  db.py          SQLAlchemy models (SQLite; Postgres via STUDY_DATABASE_URL)
  content.py     notes → topics, past papers → questions → topic exam weight
  generate.py    LLM topic pack (summary, key points, questions) + evidence check
  quality.py     automatic checks + independent blind AI check
  scheduler.py   coverage plan + Leitner spaced repetition (pure functions)
  service.py     operations used by the API, CLI and notifier
  access.py      who may manage what: teachers own their courses (one check for API, Copilot, MCP)
  auth.py        teacher accounts and tokens       student_auth.py  student email sign-in, device sessions
  web_session.py cookie sessions, CSRF, Bearer     ratelimit.py     DB-backed sign-in rate limits
  mailer.py      password-reset emails (SMTP)
  api.py         FastAPI routes under /study       main.py  the app
  notify.py      daily reminder emails            cli.py   faculty setup
  mcp_server.py  faculty MCP tools
  assistant/     agents: chat engine (orchestrator), sub-agents (researcher / reviewer / writer),
                 tools per role, citation checks, prompts, store
  assistant_api.py  /study/assistant (SSE)
  retrieval.py   passage search                    insights.py  class analytics and actions
  llm.py, loaders.py, textproc.py, config.py
evals/question_quality.py   question-quality eval (judge, human labels, report)
evals/assistant_eval.py     live agent-behaviour scenarios
web/                        Next.js app
tests/                      pytest (offline: fake LLM, in-memory DB or Postgres)
Dockerfile, web/Dockerfile, docker-compose.yml, deploy/Caddyfile   production deployment
```

## Status

Built and tested, including the full production stack (HTTPS, Postgres, password-reset emails)
run end to end; not yet piloted with real students. Next: a real subject's notes and a pilot
with one class.

Daily 10 started inside [Enterprise-RAG](https://github.com/AdithyaKashyapMs/Enterprise-RAG) and
reuses its ideas (chunking, BM25, JSON-mode LLM calls with a model fallback chain).
