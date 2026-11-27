"use client";

import { Fragment, useMemo, useState } from "react";
import type { AnswerMeta, ModelAnswer as Answer } from "@/lib/api";
import AnswerDiagram from "@/components/AnswerDiagram";

// A model answer laid out the way examiners mark long answers: a marks plan, then the answer
// itself (definition, figure, headed points, example, conclusion) with the keywords underlined,
// and a mnemonic to remember it by at the end.

const PLAN_TINTS = ["bg-brand", "bg-sky", "bg-mint", "bg-sun", "bg-plum", "bg-tomato"];

function escape(s: string) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Underline the examiner's keywords inside a line, as a student should in the exam. */
function Marked({ text, keywords }: { text: string; keywords: string[] }) {
  const re = useMemo(() => {
    const ks = keywords.filter((k) => k.trim().length > 2).sort((a, b) => b.length - a.length).map(escape);
    return ks.length ? new RegExp(`(${ks.join("|")})`, "gi") : null;
  }, [keywords]);
  if (!re) return <>{text}</>;
  return (
    <>
      {text.split(re).map((part, i) =>
        i % 2 ? <span key={i} className="underline decoration-brand decoration-2 underline-offset-[3px]">{part}</span> : <Fragment key={i}>{part}</Fragment>,
      )}
    </>
  );
}

function Label({ n, children }: { n?: string; children: React.ReactNode }) {
  return (
    <h3 className="mb-1.5 flex items-baseline gap-2 text-[15px] font-semibold">
      {n && <span className="text-xs font-semibold tabular-nums text-muted">{n}</span>}
      {children}
    </h3>
  );
}

export function MarksPlan({ answer, meta }: { answer: Answer; meta: AnswerMeta }) {
  const total = answer.marks_plan.reduce((t, p) => t + p.marks, 0) || meta.marks;
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-sm font-semibold">How to write it for {meta.marks} marks</p>
        <p className="text-xs text-ink-soft">about {meta.words} words · {meta.minutes} minutes</p>
      </div>
      <div className="mt-3 flex h-2 gap-0.5 overflow-hidden rounded-full">
        {answer.marks_plan.map((p, i) => (
          <span key={i} className={PLAN_TINTS[i % PLAN_TINTS.length]} style={{ width: `${(p.marks / total) * 100}%` }} />
        ))}
      </div>
      <ul className="mt-2.5 grid gap-x-4 gap-y-1 text-xs text-ink-soft sm:grid-cols-2">
        {answer.marks_plan.map((p, i) => (
          <li key={i} className="flex items-center gap-1.5">
            <span className={`h-2 w-2 shrink-0 rounded-full ${PLAN_TINTS[i % PLAN_TINTS.length]}`} />
            <span className="min-w-0 flex-1 truncate">{p.part}</span>
            <span className="font-semibold tabular-nums text-ink">{p.marks}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Mnemonic({ m }: { m: NonNullable<Answer["mnemonic"]> }) {
  const words = m.phrase.match(/[A-Za-z0-9]+/g) ?? [];
  const acronym = words.length === 1 && words[0].length === m.stands_for.length;
  const term = (t: string) => t.replace(/^\s*[A-Za-z]\s*[-–—:=]\s*/, "");
  return (
    <div className="rounded-xl border border-plum/25 bg-plum-soft p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-plum">Remember it with</p>
      <p className="mt-1 font-display text-2xl font-semibold tracking-tight">
        {acronym
          ? <span className="tracking-[0.15em] text-plum">{words[0].toUpperCase()}</span>
          : words.map((w, i) => (
            <span key={i} className="mr-2 inline-block"><span className="text-plum">{w[0]}</span>{w.slice(1)}</span>
          ))}
      </p>
      <ul className="mt-3 space-y-1 text-sm">
        {m.stands_for.map((t, i) => {
          const letter = acronym ? words[0][i] : words[i]?.[0];
          return (
            <li key={i} className="flex items-center gap-2">
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-md bg-surface text-xs font-bold text-plum">{letter?.toUpperCase()}</span>
              {term(t)}
            </li>
          );
        })}
      </ul>
      {m.tip && <p className="mt-3 text-sm text-ink-soft">{m.tip}</p>}
    </div>
  );
}

export default function ModelAnswer({ answer, meta, showPlan = true }: { answer: Answer; meta: AnswerMeta; showPlan?: boolean }) {
  const k = answer.keywords;
  let n = 0;
  const num = () => `${++n}`;
  return (
    <div className="flex flex-col gap-4">
      {showPlan && answer.marks_plan.length > 0 && <MarksPlan answer={answer} meta={meta} />}

      <article className="rounded-xl border border-line bg-surface p-5 shadow-[var(--shadow)]">
        <p className="mb-4 text-xs font-semibold uppercase tracking-wide text-muted">Model answer</p>
        <div className="flex flex-col gap-5 leading-relaxed">
          <section>
            <Label n={num()}>Introduction</Label>
            <p><Marked text={answer.introduction} keywords={k} /></p>
          </section>

          {answer.diagrams.length > 0 && (
            <section>
              <Label n={num()}>Diagram</Label>
              <div className="flex flex-col gap-3">
                {answer.diagrams.map((d, i) => <AnswerDiagram key={i} diagram={d} n={i + 1} />)}
              </div>
            </section>
          )}

          {answer.sections.map((s, i) => (
            <section key={i}>
              <Label n={num()}>{s.heading}</Label>
              <ul className="space-y-1.5">
                {s.points.map((p, j) => (
                  <li key={j} className="flex gap-2.5">
                    <span aria-hidden className="mt-[0.6em] h-1.5 w-1.5 shrink-0 rounded-full bg-ink-soft" />
                    <span><Marked text={p} keywords={k} /></span>
                  </li>
                ))}
              </ul>
            </section>
          ))}

          {answer.example && (
            <section>
              <Label n={num()}>Example</Label>
              <p className="rounded-lg bg-sky-soft px-3 py-2"><Marked text={answer.example} keywords={k} /></p>
            </section>
          )}

          {answer.conclusion && (
            <section>
              <Label n={num()}>Conclusion</Label>
              <p><Marked text={answer.conclusion} keywords={k} /></p>
            </section>
          )}
        </div>
      </article>

      {k.length > 0 && (
        <div>
          <p className="mb-1.5 text-sm font-semibold">Keywords examiners look for <span className="font-normal text-ink-soft">(underline them in your answer)</span></p>
          <div className="flex flex-wrap gap-1.5">{k.map((w) => <span key={w} className="chip bg-brand-soft text-brand-strong">{w}</span>)}</div>
        </div>
      )}

      <div className="rounded-xl border border-line bg-surface p-4 text-sm">
        <p className="font-semibold">The standard way to write a {meta.marks}-mark answer</p>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-ink-soft">
          <li>Open with a one- or two-line definition.</li>
          {answer.diagrams.length > 0 && <li>Draw the figure early, in pencil, labelled, with a caption (“Fig. 1: …”).</li>}
          <li>Write the body as headed points, not one long paragraph. One idea per point.</li>
          <li>Underline the keywords. Examiners skim for them.</li>
          {answer.example && <li>Add a short example.</li>}
          <li>Close with a one-line conclusion. Spend about {meta.minutes} minutes in all.</li>
        </ol>
      </div>

      {answer.mnemonic && <Mnemonic m={answer.mnemonic} />}

      {answer.evidence.length > 0 && (
        <details className="text-sm text-ink-soft">
          <summary className="cursor-pointer font-semibold">Where this comes from in your notes</summary>
          <ul className="mt-2 space-y-1.5">
            {answer.evidence.map((e, i) => <li key={i} className="border-l-2 border-line-strong pl-3 italic">“{e}”</li>)}
          </ul>
        </details>
      )}
    </div>
  );
}

/** Self-marking against the model answer: tick what you wrote, see roughly what it would score. */
export function SelfCheck({ answer, meta }: { answer: Answer; meta: AnswerMeta }) {
  const items = useMemo(() => {
    const plan = answer.marks_plan;
    const find = (re: RegExp) => plan.filter((p) => re.test(p.part)).reduce((t, p) => t + p.marks, 0);
    const M = meta.marks;
    const intro = find(/intro|defin/i) || M * 0.1;
    const diagram = answer.diagrams.length ? find(/diagram|figure|fig/i) || M * 0.2 : 0;
    const end = find(/conclu|example|summary/i) || M * 0.1;
    const body = Math.max(0, M - intro - diagram - end);
    const list = [{ label: "Started with a clear definition", marks: intro }];
    answer.diagrams.forEach((d, i) => list.push({ label: `Drew Fig. ${i + 1}${d.title ? ` (${d.title})` : ""}, labelled`, marks: diagram / answer.diagrams.length }));
    answer.sections.forEach((s) => list.push({ label: `Covered “${s.heading}”`, marks: body / answer.sections.length }));
    const tail = [answer.example && "Gave an example", answer.conclusion && "Ended with a conclusion"].filter(Boolean) as string[];
    tail.forEach((t) => list.push({ label: t, marks: end / tail.length }));
    return list;
  }, [answer, meta.marks]);
  const [ticked, setTicked] = useState<Set<number>>(new Set());
  const score = items.reduce((t, it, i) => t + (ticked.has(i) ? it.marks : 0), 0);
  const rounded = Math.round(score * 2) / 2;

  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <div className="flex items-baseline justify-between gap-2">
        <p className="text-sm font-semibold">Mark your own answer</p>
        <p className="text-sm"><span className="font-display text-2xl font-semibold tabular-nums">{rounded}</span><span className="text-ink-soft"> / {meta.marks}</span></p>
      </div>
      <p className="mt-0.5 text-xs text-ink-soft">Tick only what you actually wrote. Being strict here is what makes the real exam feel easy.</p>
      <ul className="mt-3 space-y-1">
        {items.map((it, i) => (
          <li key={i}>
            <label className="flex cursor-pointer items-center gap-2.5 rounded-lg px-1.5 py-1 text-sm hover:bg-paper">
              <input type="checkbox" className="h-4 w-4 accent-[var(--brand)]" checked={ticked.has(i)}
                onChange={() => setTicked((t) => { const n = new Set(t); if (n.has(i)) n.delete(i); else n.add(i); return n; })} />
              <span className="flex-1">{it.label}</span>
              <span className="text-xs tabular-nums text-muted">{Math.round(it.marks * 10) / 10}</span>
            </label>
          </li>
        ))}
      </ul>
      {ticked.size > 0 && (
        <p className="mt-2 text-sm text-ink-soft">
          {score >= meta.marks * 0.8 ? "That's a top-band answer. Keep the same structure in the exam."
            : score >= meta.marks * 0.5 ? "Solid pass. The unticked parts are your quickest extra marks."
              : "The structure above is worth marks on its own. Rewrite it once with these headings."}
        </p>
      )}
    </div>
  );
}
