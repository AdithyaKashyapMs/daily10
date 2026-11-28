"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type OutlineSaved, type PastPaper } from "@/lib/api";
import { useStudent } from "@/lib/session";
import { Loading, StudentFrame } from "@/components/BottomNav";
import ModelAnswer, { MarksPlan, SelfCheck } from "@/components/ModelAnswer";
import Icon from "@/components/Icon";
import { openDoubts, setStudyContext } from "@/lib/studyContext";

// Write first, then compare: recalling an answer before reading it is what makes it stick
// (and it is the closest thing to the exam). "Just show me" stays available for last-minute revision.

export default function PaperQuestion() {
  const ready = useStudent();
  const { id } = useParams<{ id: string }>();
  const [paper, setPaper] = useState<PastPaper | null>(null);
  const [text, setText] = useState("");
  const [revealed, setRevealed] = useState(false);
  const [saved, setSaved] = useState<OutlineSaved | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!ready) return;
    api.pastPaper(Number(id)).then((p) => {
      setPaper(p);
      setText(p.mine);
      setRevealed(Boolean(p.mine && p.answer));
    }).catch((e) => setError((e as Error).message));
  }, [ready, id]);

  useEffect(() => {
    if (!paper) return;
    setStudyContext({ subject: paper.subject, topic: paper.topic ?? paper.subject, question: paper.text,
      written: { marks: paper.marks, mine: text, revealed } });
  }, [paper, text, revealed]);
  useEffect(() => () => setStudyContext(null), []);

  async function save(reveal: boolean) {
    if (!paper) return;
    setBusy(true);
    setError("");
    try {
      if (text.trim()) setSaved(await api.saveOutline(paper.id, text));
      if (reveal) setRevealed(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const words = text.trim() ? text.trim().split(/\s+/).length : 0;

  if (!paper) {
    return <StudentFrame>{error ? <p className="alert alert-error">{error}</p> : <Loading label="Loading question…" />}</StudentFrame>;
  }

  return (
    <StudentFrame>
      <Link href="/papers" className="text-sm font-semibold text-ink-soft hover:text-ink">← Exam answers</Link>

      <article className="sticker-lg p-5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="chip">{paper.marks} marks</span>
          {paper.years.length > 0 && <span className="chip">{paper.years.length > 1 ? `Asked ${paper.years.length}×: ` : "Asked "}{paper.years.join(", ")}</span>}
          <span className="text-xs text-muted">{paper.subject}{paper.topic ? ` · ${paper.topic}` : ""}</span>
        </div>
        <h1 className="mt-3 font-display text-xl font-semibold leading-snug tracking-tight">{paper.text}</h1>

        <div className="mt-4">
          <div className="flex items-baseline justify-between">
            <label htmlFor="answer" className="label">Your answer</label>
            <span className={`text-xs tabular-nums ${words >= paper.words * 0.7 ? "text-mint" : "text-muted"}`}>{words} / ~{paper.words} words</span>
          </div>
          <textarea id="answer" rows={revealed ? 6 : 12} value={text} onChange={(e) => setText(e.target.value)} maxLength={5000}
            className="input font-[450] leading-relaxed"
            placeholder={"Definition: …\n\n[Fig. 1: what you'd draw]\n\n1. First heading\n   • point\n   • point\n2. Second heading\n   • point\n\nExample: …\nConclusion: …"} />
          <p className="hint">Exam conditions: about {paper.minutes} minutes, no peeking. Only you can see this.</p>
        </div>
        {error && <p className="alert alert-error mt-3">{error}</p>}

        {!revealed ? (
          <div className="mt-4 flex flex-col gap-2 sm:flex-row">
            <button onClick={() => save(true)} disabled={busy || !text.trim()} className="btn btn-primary min-w-0 flex-1 whitespace-normal">
              {busy ? "Saving…" : paper.answer ? "Save and compare with the model answer" : "Save my answer"}
            </button>
            {paper.answer && (
              <button onClick={() => save(true)} disabled={busy} className="btn btn-white">Just show me the answer</button>
            )}
          </div>
        ) : (
          <div className="mt-4 flex flex-wrap gap-2">
            <button onClick={() => save(false)} disabled={busy || !text.trim()} className="btn btn-white btn-sm">{busy ? "Saving…" : "Save changes"}</button>
            {text.trim() && (
              <button onClick={() => openDoubts("Check my answer and tell me what I missed")} className="btn btn-sm inline-flex bg-plum-soft text-plum hover:bg-plum/15">
                <Icon name="sparkle" size={15} /> Ask AI to check my answer
              </button>
            )}
          </div>
        )}
        {saved && !paper.answer && <p className="alert alert-ok mt-3">Saved.</p>}
      </article>

      {!paper.answer && (
        <div className="sticker p-4">
          <p className="font-semibold">{paper.pending ? "Your teacher is checking the model answer for this one." : "No model answer for this question yet."}</p>
          {saved && saved.key_points.length > 0 ? (
            <>
              <p className="mt-2 text-sm text-ink-soft">Meanwhile, a good answer covers these points from your notes:</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm">{saved.key_points.map((p, i) => <li key={i}>{p}</li>)}</ul>
            </>
          ) : (
            <p className="mt-1 text-sm text-ink-soft">You can still write your answer and ask the AI to check it.</p>
          )}
          <button onClick={() => openDoubts("How should I structure this answer?")} className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-plum">
            <Icon name="sparkle" size={15} /> Ask how to structure it
          </button>
        </div>
      )}

      {paper.answer && !revealed && paper.answer.marks_plan.length > 0 && (
        <div>
          <p className="mb-2 text-sm text-ink-soft">Hint: this is how the marks are split.</p>
          <MarksPlan answer={paper.answer} meta={paper} />
        </div>
      )}

      {paper.answer && revealed && (
        <>
          {text.trim() && <SelfCheck answer={paper.answer} meta={paper} />}
          <ModelAnswer answer={paper.answer} meta={paper} />
        </>
      )}
    </StudentFrame>
  );
}
