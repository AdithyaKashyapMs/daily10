"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  ApiError,
  type AnswerResult,
  type Card,
  type Level,
  type OutlineSaved,
  type PastQuestion,
  type Profile,
  type Session,
  type SessionQuestion,
  type SubjectProgress,
} from "@/lib/api";
import { useStudent } from "@/lib/session";
import { Loading, StudentFrame } from "@/components/BottomNav";
import SimpleExplanation from "@/components/SimpleExplanation";
import ModelAnswer, { SelfCheck } from "@/components/ModelAnswer";
import WrittenQuestion, { MarkedAnswer } from "@/components/WrittenQuestion";
import Snappy from "@/components/Snappy";
import Icon from "@/components/Icon";
import { openDoubts, setStudyContext } from "@/lib/studyContext";

// What the student is working through: today's session, or an extra they asked for.
type Run = {
  kind: "today" | "topic" | "mistakes";
  card: Card | null;
  questions: SessionQuestion[];
  past: PastQuestion | null;
};
type Step =
  | { kind: "card" }
  | { kind: "question"; index: number }
  | { kind: "retry"; index: number }
  | { kind: "past" }
  | { kind: "done" };
type Result = AnswerResult;

const LEVELS: Record<Level, { label: string; tint: string }> = {
  warmup: { label: "2-mark", tint: "bg-mint-soft" },
  core: { label: "5-mark", tint: "bg-sun-soft" },
  exam: { label: "10-mark", tint: "bg-tomato-soft" },
};

function todayRun(s: Session): Run {
  return { kind: "today", card: s.card, questions: s.questions, past: s.past_question };
}

function firstStep(run: Run, completed: boolean): Step {
  const open = run.questions.findIndex((q) => !q.answered);
  if (completed || (run.questions.length > 0 && open === -1)) return run.past ? { kind: "past" } : { kind: "done" };
  if (open > 0) return { kind: "question", index: open };
  if (run.card) return { kind: "card" };
  if (run.questions.length) return { kind: "question", index: 0 };
  return { kind: "done" };
}

function TodayInner() {
  const ready = useStudent();
  const router = useRouter();
  // Opened from Progress → "Practise my mistakes": start that run once, after today's session loads.
  const params = useSearchParams();
  const practice = useRef(params?.get("practice") ?? null);
  // Opened from Home → a subject's "Study this today": switch today's session to it (or, once
  // today is started, give the next topic from it as extra).
  const wanted = useRef(params?.get("subject") ?? null);
  const [subjects, setSubjects] = useState<SubjectProgress[]>([]);
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [step, setStep] = useState<Step>({ kind: "card" });
  const [results, setResults] = useState<Record<number, Result>>({});
  const [retries, setRetries] = useState<Record<number, Result>>({});
  const [busy, setBusy] = useState(false);
  const [reported, setReported] = useState<Set<number>>(new Set());
  const [simpleView, setSimpleView] = useState(false);
  const [quick, setQuick] = useState(false);
  const [mistakesLeft, setMistakesLeft] = useState<number | null>(null);

  const start = useCallback((r: Run, completed = false) => {
    setRun(r);
    setResults({});
    setRetries({});
    setQuick(false);
    setSimpleView(Boolean(r.card?.simple && r.card.start_simple));
    setStep(firstStep(r, completed));
  }, []);

  const startExtra = useCallback(async (kind: "topic" | "mistakes", subjectCode?: string) => {
    setError("");
    setInfo("");
    setBusy(true);
    try {
      const x = await api.extra(kind, subjectCode);
      if (!x.questions.length && !x.card) {
        setInfo(kind === "mistakes" ? "No mistakes to practise right now. 🎉" : "Nothing new is ready right now.");
        return;
      }
      start({ kind, card: x.card, questions: x.questions, past: null });
    } catch (e) {
      // 404 "nothing left" and 429 "plenty for today" are information, not failures.
      if (e instanceof ApiError && (e.status === 404 || e.status === 429)) setInfo(e.message);
      else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, [start]);

  async function switchSubject(code: string) {
    setError("");
    setInfo("");
    setBusy(true);
    try {
      const s = await api.chooseSubject(code);
      setSession(s);
      start(todayRun(s), s.completed);
    } catch (e) {
      if (e instanceof ApiError && (e.status === 409 || e.status === 404)) setInfo(e.message);
      else setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const load = useCallback(async () => {
    if (!ready) return;
    setError("");
    try {
      const [s0, p, prog] = await Promise.all([api.today(), api.profile(), api.progress().catch(() => null)]);
      if (p.needs_profile) return router.replace("/auth/student?step=profile");
      let s = s0;
      setProfile(p);
      if (prog) setSubjects(prog.subjects);
      const code = wanted.current;
      if (code) {
        wanted.current = null;
        window.history.replaceState(null, "", "/today");
        const started = s.completed || s.questions.some((q) => q.answered);
        if (started) {
          setSession(s);
          setRun(todayRun(s));
          setStep({ kind: "done" });
          return await startExtra("topic", code);
        }
        try {
          s = await api.chooseSubject(code);
        } catch (e) {
          if (e instanceof ApiError && (e.status === 409 || e.status === 404)) setInfo(e.message);
          else throw e;
        }
      }
      setSession(s);
      if (practice.current === "mistakes") {
        practice.current = null;
        window.history.replaceState(null, "", "/today");
        setRun(todayRun(s));
        setStep({ kind: "done" });
        await startExtra("mistakes");
      } else start(todayRun(s), s.completed);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [ready, router, start, startExtra]);

  useEffect(() => {
    load();
  }, [load]);

  // Answers that scored under 60% get rewritten at the end, after seeing the scheme: the rewrite
  // is what turns "I read it" into "I can write it".
  const missed = useMemo(
    () => (run ? run.questions.filter((q) => results[q.id] && !results[q.id].passed) : []),
    [run, results],
  );

  useEffect(() => {
    if (step.kind === "done") api.progress().then((p) => setMistakesLeft(p.mistakes_to_practise)).catch(() => {});
  }, [step.kind]);

  function marked(qid: number, r: Result) {
    setResults((prev) => ({ ...prev, [qid]: r }));
  }

  function rewritten(qid: number, r: Result) {
    setRetries((prev) => ({ ...prev, [qid]: r }));
  }

  function afterQuestions(): Step {
    if (!run) return { kind: "done" };
    if (missed.length && step.kind !== "retry") return { kind: "retry", index: 0 };
    return run.past ? { kind: "past" } : { kind: "done" };
  }

  function next() {
    if (!run) return;
    const total = run.questions.length;
    if (step.kind === "card") return setStep(total ? { kind: "question", index: 0 } : afterQuestions());
    if (step.kind === "question") {
      const after = run.questions.findIndex((q, i) => i > step.index && !q.answered && !results[q.id]);
      return setStep(after !== -1 ? { kind: "question", index: after } : afterQuestions());
    }
    if (step.kind === "retry") {
      return setStep(step.index + 1 < missed.length ? { kind: "retry", index: step.index + 1 } : afterQuestions());
    }
    if (step.kind === "past") setStep({ kind: "done" });
  }

  async function testOut() {
    setBusy(true);
    try {
      const s = await api.testOut();
      setSession(s);
      start(todayRun(s));
      setStep({ kind: "question", index: 0 });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function report(qid: number) {
    try {
      await api.report(qid);
      setReported((prev) => new Set(prev).add(qid));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const day = session ? new Date(session.day + "T00:00:00").toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "short" }) : "";
  const total = run?.questions.length ?? 0;
  const firstTries = Object.values(results);
  const startedToday = run?.kind === "today" && run.questions.some((q) => q.answered || results[q.id]);

  // Tell the doubts panel what's on screen, so "why is this wrong?" needs no retyping.
  const onScreen = (() => {
    if (!run) return null;
    if (step.kind === "card" && run.card) return { subject: run.card.subject, topic: run.card.title };
    if (step.kind === "question" || step.kind === "retry") {
      const q = step.kind === "retry" ? missed[step.index] : run.questions[step.index];
      if (!q) return null;
      const r = step.kind === "retry" ? retries[q.id] : results[q.id];
      return {
        subject: run.card?.subject ?? "",
        topic: q.topic,
        question: q.prompt,
        correct: r ? r.passed : null,
        rightAnswer: r ? `${r.scored}/${r.marks} marks; missed: ${r.missed.join("; ") || "nothing"}` : undefined,
      };
    }
    return null;
  })();
  const onScreenKey = JSON.stringify(onScreen);
  useEffect(() => {
    setStudyContext(onScreenKey === "null" ? null : JSON.parse(onScreenKey));
  }, [onScreenKey]);
  useEffect(() => () => setStudyContext(null), []);

  let body: React.ReactNode;
  if (!ready || ((!session || !run) && !error)) {
    body = <Loading label="Getting today's 10 minutes ready…" />;
  } else if (!session || !run) {
    body = (
      <div className="alert alert-error">
        {error} <button onClick={load} className="ml-1 font-extrabold underline">Try again</button>
      </div>
    );
  } else if (profile && profile.subjects.length === 0) {
    body = (
      <div className="sticker-lg overflow-hidden">
        <div className="block-sky flex items-end gap-3 border-b border-line px-5 pt-4">
          <Snappy pose="confused" size={90} bob={false} />
          <p className="pb-4 font-display text-xl font-bold">No subjects yet!</p>
        </div>
        <div className="p-5">
          <p className="font-semibold text-ink-soft">Add your subjects. Daily 10 spreads the syllabus over the days before your exam.</p>
          <Link href="/settings" className="btn btn-primary btn-block btn-lg mt-4">Add subjects</Link>
        </div>
      </div>
    );
  } else if (step.kind === "card" && run.card) {
    const c = run.card;
    const canTestOut = run.kind === "today" && !session.tested_out && !startedToday && run.questions.some((q) => q.kind === "new");
    body = (
      <>
        {run.kind === "today" && (
          <p className="text-center font-bold text-ink-soft">
            ⏱️ About {session.minutes} minute{session.minutes === 1 ? "" : "s"} · 1 topic · {total} question{total === 1 ? "" : "s"}
            {run.past ? " · 1 exam question" : ""}
          </p>
        )}
        {run.kind === "topic" && <p className="alert alert-info">Bonus topic: about 5 minutes. Nice!</p>}
        <article className="sticker-lg overflow-hidden">
          <div className="block-sun flex items-end gap-3 border-b border-line px-5 pt-3">
            <Snappy pose="book" size={86} bob={false} />
            <div className="pb-3">
              <span className="chip">{c.subject}</span>
              {c.exam_weight > 0 && <span className="chip ml-1 mt-1 bg-tomato-soft">📝 asked {c.exam_weight}× in exams</span>}
            </div>
          </div>
          <div className="p-5">
            <h2 className="font-display text-3xl font-extrabold leading-tight">{c.title}</h2>
            {c.simple && (
              <div className="mt-3 flex gap-2" role="tablist" aria-label="Explanation style">
                {[
                  { simple: false, label: "📖 Full" },
                  { simple: true, label: "🧩 Explain simply" },
                ].map((t) => (
                  <button
                    key={t.label}
                    role="tab"
                    aria-selected={simpleView === t.simple}
                    onClick={() => setSimpleView(t.simple)}
                    className={`chip cursor-pointer ${simpleView === t.simple ? "bg-ink text-paper" : "bg-surface"}`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
            )}
            {c.simple && simpleView ? (
              <div className="mt-3">
                <SimpleExplanation layer={c.simple} />
              </div>
            ) : (
              <>
                {c.summary ? <p className="mt-3 font-semibold leading-relaxed text-ink/85">{c.summary}</p> : <p className="mt-3 text-ink-soft">Summary not ready yet.</p>}
                {c.key_points?.length > 0 && (
                  <ul className="mt-4 space-y-2">
                    {c.key_points.map((p, i) => (
                      <li key={i} className="sticker-flat flex gap-2.5 bg-sun-soft px-3 py-2 font-semibold">
                        <span aria-hidden>⭐</span>
                        {p}
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
              <p className="text-sm text-ink-soft">
                {c.ai_notes ? "Written by AI from your syllabus: check anything doubtful in your textbook." : `From your notes: ${c.source}`}
              </p>
              <button onClick={() => openDoubts()} className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-sm font-semibold text-plum hover:bg-plum-soft">
                <Icon name="sparkle" size={15} /> Have a doubt? Ask
              </button>
            </div>
          </div>
        </article>
        {total > 0 && (
          <p className="text-center text-sm font-semibold text-ink-soft">
            Next: close the notes and write {total === 1 ? "the answer" : `${total} answers`} from memory.
          </p>
        )}
        <button onClick={next} className="btn btn-primary btn-block btn-lg">{total ? "I'm ready to write →" : "Continue →"}</button>
        <div className="flex flex-col items-center gap-1">
          {canTestOut && (
            <button onClick={testOut} disabled={busy} className="text-sm font-semibold text-ink-soft underline underline-offset-4 hover:text-ink">
              I know this already: give me the 10-mark question
            </button>
          )}
          {run.kind === "today" && total > 1 && (
            <button
              onClick={() => {
                setQuick(true);
                setStep({ kind: "question", index: 0 });
              }}
              className="text-sm font-semibold text-ink-soft underline underline-offset-4 hover:text-ink"
            >
              Short on time? Just 1 answer keeps your streak
            </button>
          )}
        </div>
      </>
    );
  } else if (step.kind === "question" || step.kind === "retry") {
    const isRetry = step.kind === "retry";
    const q = isRetry ? missed[step.index] : run.questions[step.index];
    const r = isRetry ? retries[q.id] : results[q.id];
    const firstTry = results[q.id];
    body = (
      <>
        {isRetry && step.index === 0 && !r && (
          <p className="alert alert-info">
            ✍️ Now rewrite {missed.length > 1 ? "those answers" : "that answer"} from memory, with the points you missed.
            Writing it right once is what makes it stick.
          </p>
        )}
        <article className="sticker-lg p-5">
          <div className="flex items-center justify-between gap-2">
            <span className="flex flex-wrap gap-1.5">
              {isRetry ? (
                <span className="chip bg-plum-soft">✍️ Rewrite</span>
              ) : (
                <span className={`chip ${q.kind === "new" ? "bg-sky-soft" : "bg-plum-soft"}`}>{q.kind === "new" ? "🆕 New" : "🔁 Review"}</span>
              )}
              <span className={`chip ${LEVELS[q.level]?.tint ?? "bg-surface"}`}>{q.marks} marks · ~{q.minutes} min</span>
            </span>
            <span className="font-display text-lg font-extrabold">
              {isRetry ? `${step.index + 1}/${missed.length}` : `${step.index + 1}/${total}`}
            </span>
          </div>
          <p className="mt-1 text-sm font-semibold text-ink-soft">{q.topic}</p>
          <h2 className="mt-3 font-display text-2xl font-extrabold leading-snug">{q.prompt}</h2>
          {!r && (
            <div className="mt-4">
              <WrittenQuestion key={`${q.id}-${isRetry}`} q={q} retry={isRetry} previous={isRetry ? firstTry : undefined}
                onMarked={(res) => (isRetry ? rewritten(q.id, res) : marked(q.id, res))} />
            </div>
          )}
          {!r && (
            <button onClick={() => openDoubts("Give me a hint")} className="mt-3 inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-sm font-semibold text-plum hover:bg-plum-soft">
              <Icon name="sparkle" size={15} /> Stuck? Get a hint
            </button>
          )}
        </article>
        {r && <MarkedAnswer r={r} retry={isRetry} />}
        {r && !r.passed && (r.simple ?? firstTry?.simple) && (
          <div className="sticker pop-in bg-surface p-4" aria-live="polite">
            <p className="mb-2 font-display text-xl font-extrabold">🧩 Let&apos;s make it simpler</p>
            <SimpleExplanation layer={(r.simple ?? firstTry?.simple)!} compact />
          </div>
        )}
        {r && !r.passed && (
          <button onClick={() => openDoubts("Which points did I miss, and how do I remember them?")}
            className="inline-flex items-center gap-1.5 self-start rounded-lg bg-surface px-2.5 py-1 text-sm font-semibold text-plum ring-1 ring-line hover:ring-plum">
            <Icon name="sparkle" size={15} /> Help me remember the missed points
          </button>
        )}
        {r && quick && !isRetry ? (
          <div className="sticker bg-mint-soft p-4 text-center">
            <p className="font-display text-xl font-extrabold">✅ Streak kept for today.</p>
            <p className="mt-1 font-semibold text-ink-soft">Got a few more minutes?</p>
            <div className="mt-3 flex gap-2">
              <button onClick={() => { setQuick(false); next(); }} className="btn btn-primary flex-1">Keep going</button>
              <button onClick={() => setStep({ kind: "done" })} className="btn btn-white flex-1">Stop here</button>
            </div>
          </div>
        ) : (
          r && <button onClick={next} className="btn btn-primary btn-block btn-lg">Next →</button>
        )}
        {r && !isRetry && (
          <button onClick={() => report(q.id)} disabled={reported.has(q.id)} className="text-sm font-semibold text-ink-soft underline underline-offset-4 hover:text-ink disabled:no-underline">
            {reported.has(q.id) ? "Thanks! We'll take another look. It doesn't affect your marks." : "Something wrong with this question or its marking? Tell us"}
          </button>
        )}
      </>
    );
  } else if (step.kind === "past" && run.past) {
    body = <PastExam past={run.past} onDone={next} />;
  } else {
    body = (
      <Done
        run={run}
        session={session}
        profile={profile}
        firstTries={firstTries}
        retries={Object.values(retries)}
        mistakesLeft={mistakesLeft}
        busy={busy}
        info={info}
        onExtra={startExtra}
        subjects={subjects}
        onBack={() => start(todayRun(session), true)}
      />
    );
  }

  return (
    <StudentFrame>
      <header>
        <p className="font-bold text-ink-soft">{day}</p>
        <h1 className="font-display text-3xl font-semibold tracking-tight">
          {run?.kind === "mistakes" ? "Weak answers" : run?.kind === "topic" ? "Keep going" : "Today"}
        </h1>
      </header>
      {run && total > 0 && step.kind !== "done" && step.kind !== "past" && (
        <div className="flex gap-1.5" aria-label="Question progress">
          {run.questions.map((q) => (
            <span
              key={q.id}
              className={`h-1.5 flex-1 rounded-full ${
                results[q.id] ? (results[q.id].correct || retries[q.id]?.correct ? "bg-mint" : "bg-tomato") : q.answered ? "bg-sky" : "bg-line"
              }`}
            />
          ))}
        </div>
      )}
      {run?.kind === "today" && session && !session.completed && step.kind !== "done" &&
        !session.questions.some((q) => q.answered) && Object.keys(results).length === 0 && (
        <SubjectSwitch subjects={subjects} current={run.card?.subject ?? null} busy={busy} onPick={switchSubject} />
      )}
      {info && step.kind !== "done" && <p className="alert alert-info">{info}</p>}
      {step.kind === "card" && run?.kind === "today" && session?.notes.map((n, i) => <p key={i} className="alert alert-info">{n}</p>)}
      {step.kind === "card" && run?.kind === "today" && session?.behind && (
        <p className="alert alert-info">
          You&apos;re a few topics behind in {session.behind.subject}. No stress: when you finish, one bonus topic helps you catch up.
        </p>
      )}
      {error && session && <p className="alert alert-error">{error}</p>}
      {body}
    </StudentFrame>
  );
}

function PastExam({ past, onDone }: { past: PastQuestion; onDone: () => void }) {
  const [text, setText] = useState(past.outline ?? "");
  const [compare, setCompare] = useState<OutlineSaved | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save() {
    if (!past.id) return onDone();
    setBusy(true);
    try {
      setCompare(await api.saveOutline(past.id, text));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <article className="sticker-lg overflow-hidden">
        <div className="block-plum flex items-end gap-3 border-b border-line px-5 pt-3">
          <Snappy pose="pencil" size={86} bob={false} />
          <p className="pb-4 font-display text-xl font-bold">
            Past exam{past.year ? ` · ${past.year}` : ""}{past.marks ? ` · ${past.marks} marks` : ""}
          </p>
        </div>
        <div className="p-5">
          <h2 className="font-display text-2xl font-extrabold leading-snug">{past.text}</h2>
          <p className="mt-2 font-semibold text-ink-soft">
            Take 2 minutes: jot down the points you&apos;d write. Only you see this.
            {past.has_answer ? " Then compare with the model answer." : ""}
          </p>
          <textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} aria-label="Your answer outline" className="input mt-3" placeholder="• First point…" />
          {error && <p className="alert alert-error mt-3">{error}</p>}
          {compare && !compare.model_answer && (
            <div className="sticker-flat mt-4 bg-mint-soft p-4">
              <p className="font-display text-lg font-extrabold">Compare: a good answer covers these points from your notes</p>
              {compare.key_points.length ? (
                <ul className="mt-2 space-y-1.5">
                  {compare.key_points.map((p, i) => (
                    <li key={i} className="flex gap-2 font-semibold"><span aria-hidden>⭐</span>{p}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 font-semibold">{compare.summary || "Your teacher hasn't added key points for this topic yet."}</p>
              )}
              <p className="mt-2 text-sm font-semibold text-ink-soft">Missed one? That&apos;s the one to remember for the exam.</p>
            </div>
          )}
        </div>
      </article>
      {compare?.model_answer && (
        <>
          <SelfCheck answer={compare.model_answer} meta={compare} />
          <ModelAnswer answer={compare.model_answer} meta={compare} />
        </>
      )}
      {compare || !past.id ? (
        <button onClick={onDone} className="btn btn-primary btn-block btn-lg">Finish today 🎉</button>
      ) : (
        <>
          <button onClick={save} disabled={busy || !text.trim()} className="btn btn-primary btn-block btn-lg">
            {busy ? "Saving…" : "Save and compare →"}
          </button>
          <button onClick={onDone} className="text-sm font-bold text-ink-soft underline">Skip for today</button>
        </>
      )}
    </>
  );
}

function Done({
  run,
  session,
  profile,
  firstTries,
  retries,
  mistakesLeft,
  busy,
  info,
  onExtra,
  subjects,
  onBack,
}: {
  run: Run;
  session: Session;
  profile: Profile | null;
  firstTries: Result[];
  retries: Result[];
  mistakesLeft: number | null;
  busy: boolean;
  info: string;
  onExtra: (kind: "topic" | "mistakes", subjectCode?: string) => void;
  subjects: SubjectProgress[];
  onBack: () => void;
}) {
  const studyable = subjects.filter((x) => x.ready_topics > 0 && x.days_to_exam >= 0);
  const nothing = run.kind === "today" && run.questions.length === 0 && !run.card;
  const right = firstTries.filter((r) => r.correct).length;
  const fixed = firstTries.filter((r) => r.fixed).length;
  const secondTry = retries.filter((r) => r.correct).length;
  const learned = run.card && (firstTries.length > 0 || run.questions.some((q) => q.answered)) ? run.card.title : null;
  const heading = nothing ? "Nothing due today" : run.kind === "today" ? "Done for today!" : "Nice extra work!";

  return (
    <>
      <div className="sticker-lg overflow-hidden text-center">
        <div className={`${nothing ? "block-sky" : "block-mint"} flex justify-center border-b border-line pt-6`}>
          <Snappy pose={nothing ? "wave" : "celebrate"} size={150} />
        </div>
        <div className="p-6">
          <h2 className="font-display text-3xl font-extrabold">{heading}</h2>
          {/* Lead with what they gained; the score comes last and small. */}
          {learned && <p className="mt-2 text-lg font-bold">📚 You learned: {learned}</p>}
          {fixed > 0 && <p className="mt-1 text-lg font-bold">💪 {fixed} mistake{fixed === 1 ? "" : "s"} fixed</p>}
          {secondTry > 0 && <p className="mt-1 font-bold">🔁 {secondTry} more right on the second try</p>}
          {firstTries.length > 0 && <p className="mt-1 font-semibold text-ink-soft">{right} of {firstTries.length} right on the first try</p>}
          {run.kind === "today" && session.notes.map((n, i) => (
            <p key={i} className="mt-2 font-semibold text-ink-soft">{n}</p>
          ))}
          {run.kind === "today" && profile && <p className="mt-2 font-semibold text-ink-soft">See you tomorrow at {profile.notify_time}.</p>}
        </div>
      </div>

      {info && <p className="alert alert-info">{info}</p>}
      <section className="sticker flex flex-col gap-2 p-4">
        <p className="font-display text-xl font-extrabold">Got a few more minutes?</p>
        {session.behind && run.kind === "today" && (
          <p className="font-semibold text-ink-soft">One bonus topic today helps you catch up in {session.behind.subject}.</p>
        )}
        <button onClick={() => onExtra("topic")} disabled={busy} className={`btn btn-block ${session.behind ? "btn-primary" : "btn-white"}`}>
          ➕ Keep going: next topic (about 5 min)
        </button>
        {studyable.length > 1 && (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-sm font-semibold text-ink-soft">or a topic from:</span>
            {studyable.map((x) => (
              <button key={x.code} type="button" onClick={() => onExtra("topic", x.code)} disabled={busy} className="chip bg-surface">
                {x.subject}
              </button>
            ))}
          </div>
        )}
        {mistakesLeft !== 0 && (
          <button onClick={() => onExtra("mistakes")} disabled={busy} className="btn btn-white btn-block">
            ✍️ Rewrite my weak answers{mistakesLeft ? ` (${mistakesLeft})` : ""}
          </button>
        )}
        {run.kind !== "today" && (
          <button onClick={onBack} className="text-sm font-bold text-ink-soft underline">Back to today</button>
        )}
      </section>
      <Link href="/progress" className="btn btn-sun btn-block">See my streak 🔥</Link>
    </>
  );
}

/** Before starting: study a different subject today. Subjects with nothing ready say why. */
function SubjectSwitch({ subjects, current, busy, onPick }: {
  subjects: SubjectProgress[];
  current: string | null;
  busy: boolean;
  onPick: (code: string) => void;
}) {
  const open = subjects.filter((x) => x.days_to_exam >= 0 && x.covered < x.topics);
  if (open.length < 2) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Today's subject">
      <span className="text-sm font-semibold text-ink-soft">Subject:</span>
      {open.map((x) => {
        const active = x.subject === current;
        const ready = x.ready_topics > 0;
        return (
          <button
            key={x.code}
            type="button"
            disabled={busy || active || !ready}
            onClick={() => onPick(x.code)}
            aria-pressed={active}
            title={ready ? undefined : "Questions for this subject aren't ready yet"}
            className={`chip ${active ? "bg-brand-soft text-brand-strong" : ready ? "bg-surface" : "bg-paper text-ink-soft opacity-70"}`}
          >
            {active ? "✓ " : ""}{x.subject}{ready ? "" : " · not ready"}
          </button>
        );
      })}
    </div>
  );
}

export default function Today() {
  return (
    <Suspense fallback={<StudentFrame><Loading label="Getting today's 10 minutes ready…" /></StudentFrame>}>
      <TodayInner />
    </Suspense>
  );
}
