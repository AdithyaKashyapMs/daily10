"use client";

import { useState } from "react";
import { api, type ModelAnswer as Answer, type ModelAnswerReview } from "@/lib/api";
import ModelAnswer from "@/components/ModelAnswer";
import ModelAnswerEditor, { diagramOk, mnemonicOk } from "@/components/ModelAnswerEditor";

/** One model answer waiting for faculty: preview as students will see it, edit any part, decide. */
export default function ModelAnswerReviewCard({ item, onDone, onError }: {
  item: ModelAnswerReview; onDone: (id: number) => void; onError: (msg: string) => void;
}) {
  const [current, setCurrent] = useState(item);
  const [draft, setDraft] = useState<Answer | null>(item.answer);
  const [mode, setMode] = useState<"preview" | "edit">("preview");
  const [editKey, setEditKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const changed = JSON.stringify(draft) !== JSON.stringify(current.answer);

  const problem = !draft ? null
    : !draft.introduction.trim() ? "Add an introduction."
      : !draft.sections.some((s) => s.heading.trim() && s.points.length) ? "Add at least one heading with points."
        : draft.mnemonic && !mnemonicOk(draft.mnemonic.phrase, draft.mnemonic.stands_for) ? "Fix or remove the mnemonic."
          : draft.diagrams.some((d) => !diagramOk(d)) ? "A diagram needs 2–8 boxes (a tree: a root and 2–6 branches; a table: 2+ columns and a row)."
          : null;

  async function run(fn: () => Promise<ModelAnswerReview>, finished: boolean) {
    setBusy(true);
    try {
      const next = await fn();
      if (finished) onDone(item.id);
      else {
        setCurrent(next);
        setDraft(next.answer);
        setEditKey((k) => k + 1);
        setMode("preview");
      }
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const clean = (a: Answer): Answer => ({ ...a, sections: a.sections.filter((s) => s.heading.trim() && s.points.length) });

  return (
    <article className="sticker p-5">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="chip">{current.marks} marks</span>
        {current.year && <span className="chip">{current.year}</span>}
        {(current.asked ?? 1) > 1 && <span className="chip bg-tomato-soft">Asked {current.asked}×</span>}
        {current.topic && <span className="text-xs text-ink-soft">{current.topic}</span>}
        {changed && <span className="ml-auto text-xs font-semibold text-sun">Unsaved changes</span>}
      </div>
      <h2 className="mt-2 font-display text-lg font-semibold leading-snug">{current.text}</h2>
      {current.check && <p className="alert alert-warn mt-3">Check this: {current.check}</p>}

      {draft ? (
        <>
          <div className="mt-4 flex gap-1.5" role="tablist">
            <button role="tab" aria-selected={mode === "preview"} onClick={() => setMode("preview")} className="tab">Preview</button>
            <button role="tab" aria-selected={mode === "edit"} onClick={() => setMode("edit")} className="tab">Edit</button>
          </div>
          <div className="mt-4">
            {mode === "edit"
              ? <ModelAnswerEditor key={editKey} value={draft} onChange={setDraft} marks={current.marks} />
              : <ModelAnswer answer={clean(draft)} meta={current} />}
          </div>
        </>
      ) : (
        <p className="mt-3 text-ink-soft">No answer yet.</p>
      )}

      {problem && changed && <p className="alert alert-error mt-4">{problem}</p>}
      <div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4">
        <button disabled={busy || !draft || (changed && !!problem)} className="btn btn-mint"
          onClick={() => run(() => api.reviewModelAnswer(item.id, "approved", changed && draft ? clean(draft) : undefined), true)}>
          {changed ? "Save and approve" : "Approve"}
        </button>
        {changed && (
          <>
            <button disabled={busy || !!problem} onClick={() => run(() => api.reviewModelAnswer(item.id, "draft", clean(draft!)), false)} className="btn btn-white">Save draft</button>
            <button disabled={busy} onClick={() => { setDraft(current.answer); setEditKey((k) => k + 1); }} className="btn btn-white">Discard changes</button>
          </>
        )}
        <button disabled={busy} onClick={() => { if (!changed || confirm("Rewrite from scratch? Your edits will be lost.")) run(() => api.regenerateModelAnswer(item.id), false); }} className="btn btn-white">
          {busy ? "Working…" : "Rewrite"}
        </button>
        <button disabled={busy} onClick={() => run(() => api.reviewModelAnswer(item.id, "rejected"), true)} className="btn btn-white text-tomato">Reject</button>
      </div>
    </article>
  );
}
