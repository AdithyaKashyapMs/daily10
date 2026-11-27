"use client";

// "How do you like new topics explained?" Neither choice is "the easy one": both are normal ways to
// learn, so nobody has to admit they find the material hard to get the simpler start.
const STYLES = [
  { value: "direct", label: "📖 Straight to the point", hint: "The summary and key points first" },
  { value: "simple", label: "🧩 Step by step", hint: "Plain words and an example first" },
] as const;

export default function ExplainStylePicker({
  value,
  onChange,
}: {
  value: string;
  onChange: (v: "simple" | "direct") => void;
}) {
  return (
    <div className="grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label="How new topics start">
      {STYLES.map((s) => (
        <button
          key={s.value}
          type="button"
          role="radio"
          aria-checked={value === s.value}
          onClick={() => onChange(s.value)}
          className={`sticker-flat px-3 py-2 text-left ${value === s.value ? "bg-ink text-paper" : "bg-surface"}`}
        >
          <span className="block font-extrabold">{s.label}</span>
          <span className={`block text-sm font-semibold ${value === s.value ? "text-paper/80" : "text-ink-soft"}`}>{s.hint}</span>
        </button>
      ))}
    </div>
  );
}
