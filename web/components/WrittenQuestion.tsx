"use client";

import { useRef, useState } from "react";
import { api, ApiError, type AnswerResult, type NeedsSelfMark, type RubricPoint, type SessionQuestion } from "@/lib/api";
import Icon from "@/components/Icon";

// One written exam question, the way semester exams are answered: write from memory (or photograph
// a handwritten page), get marked point by point against the marking scheme, see the model answer.
// If the marking model is unavailable the student ticks the scheme themselves; same result either way.

type Props = {
  q: SessionQuestion;
  retry?: boolean; // the rewrite after seeing the scheme: marked, but doesn't move the review date
  previous?: AnswerResult; // the first try, shown above a rewrite
  onMarked: (r: AnswerResult) => void;
};

const STATUS = {
  full: { mark: "✓", cls: "bg-mint text-white", label: "covered" },
  partial: { mark: "½", cls: "bg-sun text-ink", label: "partly covered" },
  missing: { mark: "✕", cls: "bg-tomato text-white", label: "missed" },
} as const;

function words(text: string) {
  return text.trim() ? text.trim().split(/\s+/).length : 0;
}

export default function WrittenQuestion({ q, retry = false, previous, onMarked }: Props) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<"" | "marking" | "reading">("");
  const [error, setError] = useState("");
  const [selfMark, setSelfMark] = useState<NeedsSelfMark | null>(null);
  const photo = useRef<HTMLInputElement>(null);

  async function handle(reply: Promise<AnswerResult | NeedsSelfMark>) {
    setError("");
    try {
      const r = await reply;
      if ("needs_self_mark" in r) setSelfMark(r);
      else onMarked(r);
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : "Something went wrong. Try again.");
    } finally {
      setBusy("");
    }
  }

  function submit() {
    if (!text.trim() || busy) return;
    setBusy("marking");
    handle(api.answer(q.id, text, retry));
  }

  function submitPhoto(file: File | undefined) {
    if (!file || busy) return;
    setBusy("reading");
    handle(api.answerPhoto(q.id, file, retry));
  }

  // "I can't remember": that's an honest 0. Seeing the scheme now, then rewriting, is how it sticks.
  function giveUp() {
    if (busy) return;
    setBusy("marking");
    handle(api.selfMark(q.id, text, [], [], retry));
  }

  if (selfMark) {
    return <SelfMark q={q} scheme={selfMark} text={text} retry={retry} onMarked={onMarked} />;
  }

  const target = q.words;
  const n = words(text);
  return (
    <div className="space-y-3">
      {previous && (
        <div className="sticker-flat bg-plum-soft p-3 text-sm">
          <p className="font-bold">Last time: {previous.scored}/{previous.marks}. Points to get in this time:</p>
          <ul className="mt-1 list-disc pl-5 font-semibold">
            {previous.missed.map((m) => <li key={m}>{m}</li>)}
          </ul>
        </div>
      )}
      <label htmlFor={`answer-${q.id}`} className="sr-only">Your answer</label>
      <textarea
        id={`answer-${q.id}`}
        rows={q.marks >= 10 ? 10 : q.marks >= 5 ? 7 : 4}
        value={text}
        onChange={(e) => setText(e.target.value)}
        disabled={!!busy}
        className="input font-semibold leading-relaxed"
        placeholder={q.marks >= 5 ? "Definition first, then points:\n- …\n- …\nExample: …" : "Write it from memory…"}
      />
      <div className="flex items-center justify-between text-xs font-bold text-ink-soft">
        <span>Write in points, the way you would in the exam.</span>
        <span className={n >= target * 0.6 ? "text-mint" : ""}>{n} / ~{target} words</span>
      </div>
      {error && <p className="alert alert-error" role="alert">{error}</p>}
      <button type="button" onClick={submit} disabled={!text.trim() || !!busy} className="btn btn-primary btn-block btn-lg">
        {busy === "marking" ? "Marking your answer…" : busy === "reading" ? "Reading your handwriting…" : retry ? "Mark my rewrite" : "Mark my answer"}
      </button>
      <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-1">
        <button type="button" onClick={() => photo.current?.click()} disabled={!!busy}
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-ink-soft underline underline-offset-4 hover:text-ink">
          <Icon name="camera" size={15} /> Wrote it on paper? Snap it
        </button>
        <input ref={photo} type="file" accept="image/*" capture="environment" className="hidden"
          onChange={(e) => submitPhoto(e.target.files?.[0])} />
        <button type="button" onClick={giveUp} disabled={!!busy}
          className="text-sm font-semibold text-ink-soft underline underline-offset-4 hover:text-ink">
          I can&apos;t remember: show me
        </button>
      </div>
    </div>
  );
}

/** Marking unavailable (or chosen): the student ticks which points of the scheme their answer has. */
function SelfMark({ q, scheme, text, retry, onMarked }: {
  q: SessionQuestion; scheme: NeedsSelfMark; text: string; retry: boolean; onMarked: (r: AnswerResult) => void;
}) {
  const [marks, setMarks] = useState<("full" | "partial" | "missing")[]>(scheme.rubric.map(() => "missing"));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const cycle = { missing: "full", full: "partial", partial: "missing" } as const;

  async function save() {
    setBusy(true);
    setError("");
    try {
      const covered = marks.flatMap((m, i) => (m === "full" ? [i] : []));
      const partly = marks.flatMap((m, i) => (m === "partial" ? [i] : []));
      onMarked(await api.selfMark(q.id, text, covered, partly, retry));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <div className="sticker-flat bg-sun-soft p-3 text-sm font-semibold">
        Automatic marking is busy right now, so mark it yourself, like an examiner: tap each point your answer has.
      </div>
      {text.trim() && (
        <details className="sticker-flat bg-surface p-3" open>
          <summary className="cursor-pointer text-sm font-bold">Your answer</summary>
          <p className="mt-2 whitespace-pre-wrap text-sm">{text}</p>
        </details>
      )}
      <ul className="space-y-2" aria-label="Marking scheme">
        {scheme.rubric.map((p, i) => (
          <li key={i}>
            <button type="button" onClick={() => setMarks((m) => m.map((v, j) => (j === i ? cycle[v] : v)))}
              aria-label={`${p.point}: ${STATUS[marks[i]].label}. Tap to change.`}
              className="sticker-flat flex w-full items-start gap-3 bg-surface px-3 py-2 text-left">
              <span className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-sm font-bold ${STATUS[marks[i]].cls}`}>
                {STATUS[marks[i]].mark}
              </span>
              <span className="flex-1 font-semibold">{p.point}</span>
              <span className="shrink-0 text-xs font-bold text-ink-soft">{p.marks}m</span>
            </button>
          </li>
        ))}
      </ul>
      <ModelAnswerBox text={scheme.model_answer} />
      {error && <p className="alert alert-error">{error}</p>}
      <button type="button" onClick={save} disabled={busy} className="btn btn-primary btn-block btn-lg">
        {busy ? "Saving…" : "Save my marks"}
      </button>
    </div>
  );
}

export function ModelAnswerBox({ text, open = false }: { text: string; open?: boolean }) {
  if (!text) return null;
  return (
    <details className="sticker-flat bg-surface p-3" open={open}>
      <summary className="cursor-pointer font-bold">📄 Model answer (full marks)</summary>
      <div className="mt-2 whitespace-pre-wrap text-sm font-semibold leading-relaxed">{text}</div>
    </details>
  );
}

/** How an answer was marked: the score, each point of the scheme ticked or not, what to fix. */
export function MarkedAnswer({ r, retry = false }: { r: AnswerResult; retry?: boolean }) {
  const pct = Math.round(r.share * 100);
  const better = r.previous_scored !== null && r.previous_scored !== undefined && r.scored > r.previous_scored;
  return (
    <div className="space-y-3" aria-live="polite">
      <div className={`sticker pop-in p-4 ${r.passed ? "bg-mint-soft" : r.share >= 0.3 ? "bg-sun-soft" : "bg-tomato-soft"}`}>
        <div className="flex items-baseline justify-between gap-2">
          <p className="font-display text-3xl font-extrabold tabular-nums">{r.scored}<span className="text-xl">/{r.marks}</span></p>
          <span className="chip bg-surface">{r.mode === "self" ? "your marking" : "marked from your notes"}</span>
        </div>
        <p className="mt-1 font-display text-lg font-extrabold">
          {r.passed
            ? retry ? "That's the way to write it!" : better ? `Up from ${r.previous_scored}. It's sticking! 💪` : r.fixed ? "You fixed an old weak spot! 💪" : "Well written!"
            : pct >= 30 ? "Good start: a few points short." : "Not there yet, and that's fine. This is how it sticks."}
        </p>
        {r.often_missed && <p className="mt-1 text-sm font-bold">Most of your class scores low on this one too.</p>}
        {!retry && r.next_review && (
          <p className="mt-1 text-xs font-bold text-ink-soft">
            {r.passed ? "You'll write it again " : "It comes back "}
            {new Date(r.next_review + "T00:00:00").toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" })}
          </p>
        )}
      </div>

      {r.transcript && (
        <details className="sticker-flat bg-surface p-3">
          <summary className="cursor-pointer text-sm font-bold">What we read from your photo</summary>
          <p className="mt-2 whitespace-pre-wrap text-sm">{r.transcript}</p>
        </details>
      )}

      <section className="sticker bg-surface p-4">
        <p className="font-display text-lg font-extrabold">Marking scheme</p>
        <ul className="mt-2 space-y-2">
          {r.points.map((p, i) => (
            <li key={i} className="flex items-start gap-2.5">
              <span className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-sm font-bold ${STATUS[p.status].cls}`}
                aria-label={STATUS[p.status].label}>{STATUS[p.status].mark}</span>
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{p.point}</p>
                {p.status !== "full" && p.keywords.length > 0 && (
                  <p className="text-xs font-bold text-ink-soft">Key words: {p.keywords.join(", ")}</p>
                )}
                {p.quote && <p className="text-xs italic text-ink-soft">You wrote: “{p.quote}”</p>}
              </div>
              <span className="shrink-0 text-sm font-bold tabular-nums">{p.scored}/{p.marks}</span>
            </li>
          ))}
        </ul>
        {r.mistakes.length > 0 && (
          <div className="mt-3 rounded-lg bg-tomato-soft p-3 text-sm">
            <p className="font-bold">Check these:</p>
            <ul className="list-disc pl-5">{r.mistakes.map((m) => <li key={m}>{m}</li>)}</ul>
          </div>
        )}
        {(r.tip || r.structure) && (
          <p className="mt-3 text-sm font-semibold"><span aria-hidden>💡 </span>{r.tip || r.structure}</p>
        )}
      </section>
      <ModelAnswerBox text={r.model_answer} open={!r.passed} />
    </div>
  );
}

export type { RubricPoint };

/** For faculty: a question's marking scheme, with the quote from the notes behind each point. */
export function RubricView({ rubric, modelAnswer, tip }: { rubric: RubricPoint[]; modelAnswer?: string; tip?: string }) {
  return (
    <div className="space-y-2">
      <ul className="space-y-1.5">
        {rubric.map((p, i) => (
          <li key={i} className="sticker-flat bg-surface px-3 py-2 text-sm">
            <div className="flex items-start justify-between gap-2 font-semibold">
              <span>{p.point}</span>
              <span className="shrink-0 font-bold tabular-nums">{p.marks}m</span>
            </div>
            {p.keywords.length > 0 && <p className="text-xs font-bold text-ink-soft">Key words: {p.keywords.join(", ")}</p>}
            {p.evidence && <p className="mt-1 border-l-4 border-sun pl-2 text-xs italic">“{p.evidence}”</p>}
          </li>
        ))}
      </ul>
      {tip && <p className="text-sm font-semibold"><b>Tip for students:</b> {tip}</p>}
      {modelAnswer && <ModelAnswerBox text={modelAnswer} />}
    </div>
  );
}
