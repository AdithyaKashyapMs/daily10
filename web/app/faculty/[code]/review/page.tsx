"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, type Explanation, type GlossaryTerm, type Level, type ModelAnswerReview, type ReviewQuestion } from "@/lib/api";
import ModelAnswerReviewCard from "@/components/ModelAnswerReviewCard";
import { useFaculty } from "@/lib/session";
import FacultyShell from "@/components/FacultyShell";
import Snappy from "@/components/Snappy";

import { RubricView } from "@/components/WrittenQuestion";
const LEVELS: { value: Level; label: string }[] = [
  { value: "warmup", label: "🌱 Warm-up: what a term means" },
  { value: "core", label: "📘 Core: why / how it works" },
  { value: "exam", label: "🎯 Exam-style: apply it" },
];

type Tab = "questions" | "simple" | "answers";

export default function ReviewPage() {
  const me = useFaculty();
  const { code } = useParams<{ code: string }>();
  const [tab, setTab] = useState<Tab>("questions");
  const [drafts, setDrafts] = useState<ReviewQuestion[] | null>(null);
  const [rejected, setRejected] = useState<ReviewQuestion[]>([]);
  const [explanations, setExplanations] = useState<Explanation[] | null>(null);
  const [live, setLive] = useState<ReviewQuestion[]>([]);
  const [answers, setAnswers] = useState<ModelAnswerReview[] | null>(null);
  const [writing, setWriting] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(0);
  // The last decision, so a mis-tap (or a bulk approve) can be taken back.
  const [undo, setUndo] = useState<{ ids: number[]; label: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!me) return;
    try {
      const [d, r, e, l, m] = await Promise.all([
        api.questions(code, "draft"),
        api.questions(code, "auto_rejected"),
        api.explanations(code, "draft"),
        api.reportedLive(code),
        api.modelAnswers(code, "draft"),
      ]);
      setAnswers(m);
      setDrafts(d);
      setRejected(r);
      setExplanations(e);
      setLive(l);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [me, code]);

  useEffect(() => {
    load();
  }, [load]);

  async function decide(q: ReviewQuestion, status: "approved" | "rejected") {
    if (!me) return;
    try {
      await api.setStatus(q.id, status);
      setDrafts((d) => d?.filter((x) => x.id !== q.id) ?? null);
      setDone((n) => n + 1);
      setUndo({ ids: [q.id], label: `${status === "approved" ? "Approved" : "Rejected"}: “${q.prompt.slice(0, 60)}${q.prompt.length > 60 ? "…" : ""}”` });
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function approveChecked() {
    setBusy(true);
    setError("");
    try {
      const { approved } = await api.approveChecked(code);
      setDone((n) => n + approved.length);
      setUndo(approved.length ? { ids: approved, label: `Approved ${approved.length} question${approved.length === 1 ? "" : "s"} that passed the AI check` } : null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function undoLast() {
    if (!undo) return;
    try {
      await api.setStatuses(undo.ids, "draft");
      setDone((n) => Math.max(0, n - undo.ids.length));
      setUndo(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function pull(q: ReviewQuestion, status: "approved" | "draft" | "rejected") {
    try {
      await api.setStatus(q.id, status);
      setUndo(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const checked = drafts?.filter((q) => q.status_reason === "AI check passed" && q.reports === 0) ?? [];

  async function changeLevel(q: ReviewQuestion, level: Level) {
    if (!me) return;
    try {
      const updated = await api.setLevel(q.id, level);
      setDrafts((d) => d?.map((x) => (x.id === q.id ? { ...x, level: updated.level } : x)) ?? null);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function explanationDone(topicId: number) {
    setExplanations((list) => list?.filter((x) => x.topic_id !== topicId) ?? null);
    setDone((n) => n + 1);
  }

  const tabs: { id: Tab; label: string; count: number | undefined }[] = [
    { id: "questions", label: "Questions", count: drafts?.length },
    { id: "simple", label: "Simple explanations", count: explanations?.length },
    { id: "answers", label: "Model answers", count: answers?.length },
  ];

  async function writeAnswers() {
    setWriting("Writing model answers… this takes a minute.");
    try {
      const r = await api.generateModelAnswers(code, 10);
      setWriting(r.model_answers + r.reused
        ? `Wrote ${r.model_answers} model answer${r.model_answers === 1 ? "" : "s"}${r.reused ? ` (+${r.reused} repeated questions)` : ""}.${r.failed ? ` ${r.failed} failed; try again.` : ""}`
        : r.no_topic ? "The remaining past questions aren't matched to a topic, so there are no notes to answer from." : "Every past question already has a model answer.");
      setAnswers(await api.modelAnswers(code, "draft"));
    } catch (e) {
      setWriting("");
      setError((e as Error).message);
    }
  }

  return (
    <FacultyShell subject={code}>
      <h1 className="font-display text-3xl font-semibold tracking-tight">Review</h1>
      <p className="mt-1 font-semibold text-ink-soft">
        Students only ever see what you approve. Questions an independent AI check flagged, or students reported, are shown first.
      </p>
      {error && <p className="alert alert-error mt-4">{error}</p>}
      {done > 0 && <p className="alert alert-ok mt-4">{done} reviewed this session.</p>}
      {undo && (
        <p className="alert alert-info mt-4 flex flex-wrap items-center justify-between gap-2">
          <span>{undo.label}</span>
          <button onClick={undoLast} className="font-extrabold underline">Undo</button>
        </p>
      )}

      <div className="mt-5 flex flex-wrap gap-2" role="tablist" aria-label="What to review">
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`btn ${tab === t.id ? "btn-primary" : "btn-white"}`}
          >
            {t.label}
            {t.count !== undefined && <span className="chip ml-1 bg-surface text-ink">{t.count}</span>}
          </button>
        ))}
      </div>

      {tab === "questions" && (
        <>
          {live.length > 0 && (
            <section className="sticker mt-6 bg-tomato-soft p-5">
              <h2 className="font-display text-xl font-extrabold">⚠️ Reported, still shown to students ({live.length})</h2>
              <p className="mt-1 text-sm font-semibold">
                One student said these look wrong. They&apos;re pulled automatically after a second report. Check them now.
              </p>
              <ul className="mt-3 space-y-2">
                {live.map((q) => (
                  <li key={q.id} className="sticker-flat flex flex-wrap items-center gap-2 bg-surface px-3 py-2">
                    <span className="min-w-0 flex-1 font-semibold">
                      {q.prompt}
                      <span className="block text-xs text-ink-soft">{q.status_reason}</span>
                    </span>
                    <button onClick={() => pull(q, "approved")} className="btn btn-mint">Looks right</button>
                    <button onClick={() => pull(q, "draft")} className="btn btn-white">Pull for review</button>
                    <button onClick={() => pull(q, "rejected")} className="btn btn-white">Reject</button>
                  </li>
                ))}
              </ul>
            </section>
          )}
          {checked.length > 1 && (
            <div className="sticker mt-6 flex flex-wrap items-center gap-3 bg-mint-soft p-4">
              <p className="min-w-0 flex-1 font-bold">
                {checked.length} questions passed the independent AI check and nobody reported them. Approve them together, then check
                the flagged ones one by one.
              </p>
              <button onClick={approveChecked} disabled={busy} className="btn btn-mint">
                {busy ? "Approving…" : `Approve all ${checked.length}`}
              </button>
            </div>
          )}
          {drafts && drafts.length === 0 && <AllCaughtUp what="questions" />}
          <div className="mt-6 grid gap-5 xl:grid-cols-2">
            {drafts?.map((q) => (
              <article key={q.id} className="sticker-lg flex flex-col p-5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="chip bg-sky-soft">{q.topic}</span>
                  {q.reports > 0 && <span className="chip bg-tomato-soft">⚠️ reported by {q.reports} student{q.reports === 1 ? "" : "s"}</span>}
                  {q.status_reason.startsWith("AI check passed") && <span className="chip bg-mint-soft">✓ AI check passed</span>}
                </div>
                {q.status_reason.startsWith("AI check flagged") && (
                  <p className="alert alert-warn mt-3">⚠️ Check closely: {q.status_reason.replace("AI check flagged: ", "")}</p>
                )}
                <h2 className="mt-3 font-display text-xl font-extrabold leading-snug">{q.prompt}</h2>
                <p className="mt-1 text-sm font-bold text-ink-soft">{q.marks} marks · marking scheme</p>
                <div className="mt-2"><RubricView rubric={q.rubric} modelAnswer={q.model_answer} tip={q.tip} /></div>
                <label className="mt-3 text-sm font-bold">
                  Level <span className="font-semibold text-ink-soft">(sessions go warm-up → core → exam)</span>
                  <select
                    value={q.level}
                    onChange={(e) => changeLevel(q, e.target.value as Level)}
                    className="input mt-1"
                  >
                    {LEVELS.map((l) => (
                      <option key={l.value} value={l.value}>{l.label}</option>
                    ))}
                  </select>
                </label>
                <div className="mt-4 flex gap-2">
                  <button onClick={() => decide(q, "approved")} className="btn btn-mint flex-1">Approve</button>
                  <button onClick={() => decide(q, "rejected")} className="btn btn-white flex-1">Reject</button>
                </div>
              </article>
            ))}
          </div>

          {rejected.length > 0 && (
            <details className="sticker mt-8 p-5">
              <summary className="cursor-pointer font-display text-xl font-extrabold">Auto-rejected: quote not found in the notes ({rejected.length})</summary>
              <ul className="mt-3 space-y-2">
                {rejected.map((q) => (
                  <li key={q.id} className="sticker-flat bg-tomato-soft px-3 py-2 text-sm font-semibold">
                    {q.prompt}
                    <span className="block text-ink-soft">claimed quote: “{q.evidence}”</span>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}

      {tab === "answers" && (
        <>
          <p className="alert alert-info mt-5">
            Model answers for past exam questions, written from your notes the way examiners mark: definition, diagram, headed
            points, example, conclusion, the marks split and a mnemonic. Students see one only after you approve it.
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button onClick={writeAnswers} disabled={writing.startsWith("Writing")} className="btn btn-white">Write model answers for new past papers</button>
            {writing && <span className="text-sm text-ink-soft">{writing}</span>}
          </div>
          {answers && answers.length === 0 && <AllCaughtUp what="model answers" />}
          <div className="mt-6 grid gap-5 2xl:grid-cols-2">
            {answers?.map((a) => (
              <ModelAnswerReviewCard key={a.id} item={a} onError={setError}
                onDone={(id) => { setAnswers((l) => l?.filter((x) => x.id !== id) ?? null); setDone((n) => n + 1); }} />
            ))}
          </div>
        </>
      )}

      {tab === "simple" && (
        <>
          <p className="alert alert-info mt-5">
            The simple version is for students who find the technical words hard. Check that the analogy matches your notes: a
            misleading analogy is worse than none. Fix the wording here, or reject it.
          </p>
          {explanations && explanations.length === 0 && <AllCaughtUp what="simple explanations" />}
          <div className="mt-6 grid gap-5 xl:grid-cols-2">
            {explanations?.map((e) =>
              me ? (
                <ExplanationCard key={e.topic_id} item={e} onDone={explanationDone} onError={setError} />
              ) : null,
            )}
          </div>
        </>
      )}
    </FacultyShell>
  );
}

function AllCaughtUp({ what }: { what: string }) {
  return (
    <div className="sticker-lg mt-6 flex flex-col items-center gap-2 bg-mint-soft p-8 text-center">
      <Snappy pose="celebrate" size={130} />
      <p className="font-display text-2xl font-extrabold">All caught up!</p>
      <p className="font-semibold text-ink-soft">No {what} waiting for review.</p>
    </div>
  );
}

function ExplanationCard({
  item,
  onDone,
  onError,
}: {
  item: Explanation;
  onDone: (topicId: number) => void;
  onError: (message: string) => void;
}) {
  const [text, setText] = useState(item.simple_explanation);
  const [analogy, setAnalogy] = useState(item.analogy);
  const [glossary, setGlossary] = useState<GlossaryTerm[]>(item.glossary);
  const [busy, setBusy] = useState(false);

  async function decide(status: "approved" | "rejected") {
    setBusy(true);
    try {
      await api.reviewExplanation(item.topic_id, status === "approved"
        ? { status, simple_explanation: text, analogy, glossary }
        : { status });
      onDone(item.topic_id);
    } catch (e) {
      onError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <article className="sticker-lg flex flex-col p-5">
      <span className="chip self-start bg-sky-soft">Topic {item.position}</span>
      <h2 className="mt-2 font-display text-xl font-extrabold leading-snug">{item.title}</h2>
      {item.summary && (
        <details className="mt-1">
          <summary className="cursor-pointer text-sm font-bold text-ink-soft">Full summary, for comparison</summary>
          <p className="mt-1 text-sm font-semibold text-ink-soft">{item.summary}</p>
        </details>
      )}
      <label className="mt-3 text-sm font-bold">
        Simple explanation
        <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} className="input mt-1" />
      </label>
      <label className="mt-3 text-sm font-bold">
        💡 Analogy
        <textarea rows={2} value={analogy} onChange={(e) => setAnalogy(e.target.value)} className="input mt-1" />
      </label>
      {glossary.length > 0 && (
        <div className="mt-3">
          <p className="text-sm font-bold">Words to know</p>
          <ul className="mt-1 space-y-1.5">
            {glossary.map((g) => (
              <li key={g.term} className="sticker-flat flex items-start justify-between gap-2 px-3 py-1.5 text-sm font-semibold">
                <span><b>{g.term}</b>: {g.meaning}</span>
                <button
                  onClick={() => setGlossary((list) => list.filter((x) => x.term !== g.term))}
                  aria-label={`Remove ${g.term}`}
                  className="font-extrabold text-tomato"
                >
                  ✕
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="mt-4 flex gap-2">
        <button disabled={busy} onClick={() => decide("approved")} className="btn btn-mint flex-1">Approve</button>
        <button disabled={busy} onClick={() => decide("rejected")} className="btn btn-white flex-1">Reject</button>
      </div>
    </article>
  );
}
