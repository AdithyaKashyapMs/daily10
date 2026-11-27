"use client";

import { useState } from "react";
import type { Diagram, DiagramKind, ModelAnswer } from "@/lib/api";
import AnswerDiagram from "@/components/AnswerDiagram";

// Faculty editor for every part of a model answer. Lists are edited one item per line; the
// server re-checks the result (shape, diagrams, mnemonic initials) when it is saved.

const KINDS: { id: DiagramKind; label: string; hint: string }[] = [
  { id: "flow", label: "Flow (steps in order)", hint: "One box per line, in order." },
  { id: "cycle", label: "Cycle (steps that repeat)", hint: "One box per line; the last one loops back to the first." },
  { id: "layers", label: "Layers (top to bottom)", hint: "One layer per line. \"Name: detail\" adds a second line." },
  { id: "tree", label: "Tree (root and branches)", hint: "One branch per line. \"Branch: detail\" adds a second line." },
  { id: "table", label: "Table (comparison)", hint: "One row per line, cells separated by |" },
];

const lines = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);

/** A textarea edited as free text, reported upward as a list of non-empty lines. */
function Lines({ value, onChange, rows = 3, placeholder, label }: {
  value: string[]; onChange: (v: string[]) => void; rows?: number; placeholder?: string; label: string;
}) {
  const [text, setText] = useState(value.join("\n"));
  return (
    <textarea aria-label={label} rows={rows} value={text} placeholder={placeholder} className="input text-sm"
      onChange={(e) => { setText(e.target.value); onChange(lines(e.target.value)); }} />
  );
}

function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <div>
      <p className="label">{label}</p>
      {children}
      {hint && <p className="hint">{hint}</p>}
    </div>
  );
}

function Mover({ i, n, move, remove, what }: { i: number; n: number; move: (i: number, d: number) => void; remove: (i: number) => void; what: string }) {
  return (
    <span className="flex shrink-0 gap-1 text-sm">
      <button type="button" onClick={() => move(i, -1)} disabled={i === 0} aria-label={`Move ${what} up`} className="px-1.5 text-ink-soft disabled:opacity-30">↑</button>
      <button type="button" onClick={() => move(i, 1)} disabled={i === n - 1} aria-label={`Move ${what} down`} className="px-1.5 text-ink-soft disabled:opacity-30">↓</button>
      <button type="button" onClick={() => remove(i)} aria-label={`Remove ${what}`} className="px-1.5 text-tomato">✕</button>
    </span>
  );
}

const term = (t: string) => t.replace(/^\s*[A-Za-z]\s*[-–—:=]\s*/, "").trim();

/** Same rule as the server: the phrase's word initials (or an acronym's letters) match the terms. */
export function mnemonicOk(phrase: string, standsFor: string[]): boolean {
  const terms = standsFor.map(term).filter(Boolean);
  if (terms.length < 2) return false;
  const initials = terms.map((t) => (t.toLowerCase().match(/[a-z0-9]/) ?? [""])[0]);
  const words = phrase.match(/[A-Za-z0-9]+/g) ?? [];
  if (words.length === terms.length) return words.every((w, i) => w[0].toLowerCase() === initials[i]);
  if (words.length === 1 && words[0].length === terms.length) return [...words[0].toLowerCase()].every((c, i) => c === initials[i]);
  return false;
}

/** Same rule as the server: diagrams that would be dropped on save. */
export function diagramOk(d: Diagram): boolean {
  const n = d.items.filter((i) => i.trim()).length;
  if (d.kind === "table") return d.columns.length >= 2 && d.rows.length >= 1;
  if (d.kind === "tree") return !!d.root.trim() && n >= 2 && n <= 6;
  return n >= 2 && n <= 8;
}

function DiagramEditor({ d, onChange }: { d: Diagram; onChange: (d: Diagram) => void }) {
  const kind = KINDS.find((k) => k.id === d.kind)!;
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <div className="flex flex-col gap-3">
        <div className="grid grid-cols-2 gap-2">
          <Field label="Type">
            <select value={d.kind} onChange={(e) => onChange({ ...d, kind: e.target.value as DiagramKind })} className="input text-sm">
              {KINDS.map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
            </select>
          </Field>
          <Field label="Caption">
            <input value={d.title} onChange={(e) => onChange({ ...d, title: e.target.value })} className="input text-sm" placeholder="Fig. title" />
          </Field>
        </div>
        {d.kind === "tree" && (
          <Field label="Root">
            <input value={d.root} onChange={(e) => onChange({ ...d, root: e.target.value })} className="input text-sm" />
          </Field>
        )}
        {d.kind === "table" ? (
          <>
            <Field label="Columns" hint="Separated by |">
              <input defaultValue={d.columns.join(" | ")} onChange={(e) => onChange({ ...d, columns: e.target.value.split("|").map((c) => c.trim()).filter(Boolean) })} className="input text-sm" />
            </Field>
            <Field label="Rows" hint={kind.hint}>
              <Lines label="Rows" rows={4} value={d.rows.map((r) => r.join(" | "))} onChange={(v) => onChange({ ...d, rows: v.map((r) => r.split("|").map((c) => c.trim())) })} />
            </Field>
          </>
        ) : (
          <Field label={d.kind === "tree" ? "Branches" : "Boxes"} hint={kind.hint}>
            <Lines key={d.kind} label="Boxes" rows={4} value={d.items} onChange={(v) => onChange({ ...d, items: v })} />
          </Field>
        )}
        <Field label="How to draw it in the exam">
          <input value={d.draw_tip} onChange={(e) => onChange({ ...d, draw_tip: e.target.value })} className="input text-sm" />
        </Field>
      </div>
      <div>
        <p className="label">Preview</p>
        <AnswerDiagram diagram={d} n={1} />
      </div>
    </div>
  );
}

const blankDiagram = (): Diagram => ({ kind: "flow", title: "", items: ["Step 1", "Step 2", "Step 3"], root: "", columns: [], rows: [], draw_tip: "" });

export default function ModelAnswerEditor({ value, onChange, marks }: { value: ModelAnswer; onChange: (a: ModelAnswer) => void; marks: number }) {
  const a = value;
  const set = (patch: Partial<ModelAnswer>) => onChange({ ...a, ...patch });
  function moveIn<T>(list: T[], i: number, d: number): T[] {
    const next = [...list];
    [next[i], next[i + d]] = [next[i + d], next[i]];
    return next;
  }
  const planTotal = a.marks_plan.reduce((t, p) => t + (Number(p.marks) || 0), 0);
  const m = a.mnemonic;
  const mOk = m ? mnemonicOk(m.phrase, m.stands_for) : true;

  return (
    <div className="flex flex-col gap-5">
      <Field label="Introduction">
        <textarea rows={3} value={a.introduction} onChange={(e) => set({ introduction: e.target.value })} className="input text-sm" />
      </Field>

      <div>
        <div className="mb-2 flex items-center justify-between">
          <p className="label !mb-0">Diagrams</p>
          {a.diagrams.length < 2 && <button type="button" onClick={() => set({ diagrams: [...a.diagrams, blankDiagram()] })} className="btn btn-white btn-sm">+ Add diagram</button>}
        </div>
        {a.diagrams.length === 0 && <p className="text-sm text-muted">No diagram.</p>}
        <div className="flex flex-col gap-3">
          {a.diagrams.map((d, i) => (
            <div key={i} className="rounded-xl border border-line p-3">
              <div className="mb-2 flex items-center justify-between text-sm font-semibold">
                <span>Fig. {i + 1}</span>
                <Mover i={i} n={a.diagrams.length} what="diagram" move={(j, dd) => set({ diagrams: moveIn(a.diagrams, j, dd) })} remove={(j) => set({ diagrams: a.diagrams.filter((_, k) => k !== j) })} />
              </div>
              <DiagramEditor d={d} onChange={(nd) => set({ diagrams: a.diagrams.map((x, k) => (k === i ? nd : x)) })} />
            </div>
          ))}
        </div>
      </div>

      <div>
        <div className="mb-2 flex items-center justify-between">
          <p className="label !mb-0">Main points</p>
          <button type="button" onClick={() => set({ sections: [...a.sections, { heading: "", points: [] }] })} className="btn btn-white btn-sm">+ Add heading</button>
        </div>
        <div className="flex flex-col gap-2.5">
          {a.sections.map((sec, i) => (
            <div key={`${i}-${a.sections.length}`} className="rounded-xl border border-line p-3">
              <div className="flex items-center gap-2">
                <input value={sec.heading} placeholder="Heading" aria-label={`Heading ${i + 1}`}
                  onChange={(e) => set({ sections: a.sections.map((x, k) => (k === i ? { ...x, heading: e.target.value } : x)) })} className="input text-sm font-semibold" />
                <Mover i={i} n={a.sections.length} what="heading" move={(j, d) => set({ sections: moveIn(a.sections, j, d) })} remove={(j) => set({ sections: a.sections.filter((_, k) => k !== j) })} />
              </div>
              <div className="mt-2">
                <Lines label={`Points under heading ${i + 1}`} value={sec.points} placeholder="One point per line"
                  onChange={(v) => set({ sections: a.sections.map((x, k) => (k === i ? { ...x, points: v } : x)) })} />
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Example">
          <textarea rows={3} value={a.example} onChange={(e) => set({ example: e.target.value })} className="input text-sm" />
        </Field>
        <Field label="Conclusion">
          <textarea rows={3} value={a.conclusion} onChange={(e) => set({ conclusion: e.target.value })} className="input text-sm" />
        </Field>
      </div>

      <div>
        <div className="mb-2 flex items-center justify-between">
          <p className="label !mb-0">How the {marks} marks split</p>
          <button type="button" onClick={() => set({ marks_plan: [...a.marks_plan, { part: "", marks: 1 }] })} className="btn btn-white btn-sm">+ Add part</button>
        </div>
        <div className="flex flex-col gap-1.5">
          {a.marks_plan.map((p, i) => (
            <div key={i} className="flex items-center gap-2">
              <input value={p.part} aria-label={`Part ${i + 1}`} onChange={(e) => set({ marks_plan: a.marks_plan.map((x, k) => (k === i ? { ...x, part: e.target.value } : x)) })} className="input text-sm" />
              <input type="number" min={0} step={0.5} value={p.marks} aria-label={`Marks for part ${i + 1}`}
                onChange={(e) => set({ marks_plan: a.marks_plan.map((x, k) => (k === i ? { ...x, marks: Number(e.target.value) } : x)) })} className="input w-24 text-sm" />
              <button type="button" onClick={() => set({ marks_plan: a.marks_plan.filter((_, k) => k !== i) })} aria-label={`Remove part ${i + 1}`} className="px-1.5 text-tomato">✕</button>
            </div>
          ))}
        </div>
        {a.marks_plan.length > 0 && Math.abs(planTotal - marks) > 0.01 && (
          <p className="hint !text-tomato">These add up to {planTotal}, not {marks}.</p>
        )}
      </div>

      <Field label="Keywords to underline" hint="Separated by commas">
        <input defaultValue={a.keywords.join(", ")} onChange={(e) => set({ keywords: e.target.value.split(",").map((k) => k.trim()).filter(Boolean) })} className="input text-sm" />
      </Field>

      <div className="rounded-xl border border-line p-3">
        <div className="flex items-center justify-between">
          <p className="label !mb-0">Mnemonic</p>
          {m
            ? <button type="button" onClick={() => set({ mnemonic: null })} className="text-sm text-tomato">Remove</button>
            : <button type="button" onClick={() => set({ mnemonic: { phrase: "", stands_for: [], tip: "" } })} className="btn btn-white btn-sm">+ Add mnemonic</button>}
        </div>
        {m && (
          <div className="mt-2 grid gap-3 md:grid-cols-2">
            <div className="flex flex-col gap-3">
              <Field label="Phrase or acronym">
                <input value={m.phrase} onChange={(e) => set({ mnemonic: { ...m, phrase: e.target.value } })} className="input text-sm" placeholder="My Hen Never Cries" />
              </Field>
              <Field label="Tip">
                <input value={m.tip} onChange={(e) => set({ mnemonic: { ...m, tip: e.target.value } })} className="input text-sm" />
              </Field>
            </div>
            <Field label="Stands for" hint="One term per line, in order">
              <Lines label="Stands for" rows={4} value={m.stands_for} onChange={(v) => set({ mnemonic: { ...m, stands_for: v } })} />
            </Field>
            <p className={`text-sm md:col-span-2 ${mOk ? "text-mint" : "text-tomato"}`}>
              {mOk ? "✓ The letters match the terms." : "The first letters of the phrase must match the terms, in order."}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
