import type { Diagram } from "@/lib/api";

// Draws a model answer's diagram from data: steps in order (flow), steps that repeat (cycle),
// stacked layers, a root with branches (tree) or a comparison table. Kept deliberately plain:
// boxes, arrows and labels, the way a student would draw it on an answer sheet.

function Box({ children, strong = false }: { children: React.ReactNode; strong?: boolean }) {
  return (
    <div className={`rounded-lg border px-3 py-2 text-center text-sm leading-snug ${strong ? "border-brand bg-brand-soft font-semibold text-brand-strong" : "border-line-strong bg-surface"}`}>
      {children}
    </div>
  );
}

function split(item: string): [string, string] {
  const i = item.search(/[:–—]/);
  return i > 0 ? [item.slice(0, i).trim(), item.slice(i + 1).trim()] : [item, ""];
}

function Flow({ items }: { items: string[] }) {
  const across = items.length <= 4;
  return (
    <div className={`flex flex-col items-stretch gap-1 ${across ? "sm:flex-row sm:items-center" : ""}`}>
      {items.map((it, i) => (
        <div key={i} className={`flex flex-col items-center gap-1 ${across ? "sm:flex-1 sm:flex-row" : ""}`}>
          <div className="w-full"><Box strong={i === 0}>{it}</Box></div>
          {i < items.length - 1 && (
            <span aria-hidden className={`text-lg leading-none text-muted ${across ? "sm:rotate-[-90deg]" : ""}`}>↓</span>
          )}
        </div>
      ))}
    </div>
  );
}

function Cycle({ items }: { items: string[] }) {
  if (items.length > 6) {
    return (
      <div>
        <Flow items={items} />
        <p className="mt-1 text-center text-xs text-ink-soft">↺ then back to “{items[0]}”</p>
      </div>
    );
  }
  const n = items.length, C = 170, R = 112, W = 116, H = 50;
  const angle = (i: number) => -Math.PI / 2 + (2 * Math.PI * i) / n;
  const gap = Math.min(0.55, Math.PI / n - 0.08);
  const arc = (i: number) => {
    const a = angle(i) + gap, b = angle(i + 1) - gap;
    const p = (t: number) => `${C + R * Math.cos(t)} ${C + R * Math.sin(t)}`;
    return `M ${p(a)} A ${R} ${R} 0 0 1 ${p(b)}`;
  };
  return (
    <svg viewBox="0 0 340 340" className="mx-auto w-full max-w-[340px]" role="img" aria-label={`Cycle: ${items.join(", then ")}, and back`}>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--muted)" />
        </marker>
      </defs>
      {items.map((_, i) => <path key={`a${i}`} d={arc(i)} fill="none" stroke="var(--muted)" strokeWidth={1.5} markerEnd="url(#arrow)" />)}
      {items.map((it, i) => (
        <foreignObject key={i} x={C + R * Math.cos(angle(i)) - W / 2} y={C + R * Math.sin(angle(i)) - H / 2} width={W} height={H}>
          <div className={`flex h-full items-center justify-center rounded-lg border px-1.5 text-center text-[11px] leading-tight ${i === 0 ? "border-brand bg-brand-soft font-semibold text-brand-strong" : "border-line-strong bg-surface"}`}>
            {it}
          </div>
        </foreignObject>
      ))}
    </svg>
  );
}

function Layers({ items }: { items: string[] }) {
  return (
    <div className="mx-auto flex max-w-md flex-col gap-1">
      {items.map((it, i) => {
        const [label, detail] = split(it);
        return (
          <div key={i} className="rounded-lg border border-line-strong px-3 py-2 text-center text-sm"
            style={{ background: `color-mix(in srgb, var(--brand-soft) ${100 - (i * 70) / Math.max(1, items.length - 1)}%, var(--surface))` }}>
            <span className="font-semibold">{label}</span>
            {detail && <span className="block text-xs text-ink-soft">{detail}</span>}
          </div>
        );
      })}
    </div>
  );
}

function Tree({ root, items }: { root: string; items: string[] }) {
  return (
    <div className="flex flex-col items-center">
      <div className="min-w-40 max-w-xs"><Box strong>{root}</Box></div>
      <span className="h-4 w-px bg-line-strong" />
      <div className="relative grid w-full gap-2" style={{ gridTemplateColumns: `repeat(${Math.min(items.length, 3)}, minmax(0, 1fr))` }}>
        {items.map((it, i) => {
          const [label, detail] = split(it);
          return (
            <div key={i} className="flex flex-col items-center">
              <span className="h-3 w-px bg-line-strong" />
              <div className="w-full rounded-lg border border-line-strong bg-surface px-2 py-1.5 text-center text-sm">
                <span className="font-semibold">{label}</span>
                {detail && <span className="block text-xs text-ink-soft">{detail}</span>}
              </div>
            </div>
          );
        })}
        <span aria-hidden className="absolute left-[16%] right-[16%] top-0 h-px bg-line-strong" />
      </div>
    </div>
  );
}

function Table({ columns, rows }: { columns: string[]; rows: string[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-sm">
        <thead>
          <tr>{columns.map((c, i) => <th key={i} className="border border-line-strong bg-paper px-2.5 py-1.5 font-semibold">{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{r.map((c, j) => <td key={j} className={`border border-line-strong px-2.5 py-1.5 align-top ${j === 0 ? "font-medium" : ""}`}>{c}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function AnswerDiagram({ diagram, n }: { diagram: Diagram; n: number }) {
  const d = diagram;
  return (
    <figure className="rounded-xl border border-dashed border-line-strong bg-paper/60 p-4">
      {d.kind === "flow" && <Flow items={d.items} />}
      {d.kind === "cycle" && <Cycle items={d.items} />}
      {d.kind === "layers" && <Layers items={d.items} />}
      {d.kind === "tree" && <Tree root={d.root} items={d.items} />}
      {d.kind === "table" && <Table columns={d.columns} rows={d.rows} />}
      <figcaption className="mt-3 text-center text-sm">
        <span className="font-semibold">Fig. {n}{d.title ? `: ${d.title}` : ""}</span>
        {d.draw_tip && <span className="mt-0.5 block text-xs text-ink-soft">✏️ Drawing it in the exam: {d.draw_tip}</span>}
      </figcaption>
    </figure>
  );
}
