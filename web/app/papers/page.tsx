"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type PastPaperSubject } from "@/lib/api";
import { useStudent } from "@/lib/session";
import { LibrarySwitch, Loading, StudentFrame } from "@/components/BottomNav";
import Snappy from "@/components/Snappy";

type Filter = "all" | "repeated" | "answers" | "written";

const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "repeated", label: "Asked more than once" },
  { id: "answers", label: "Model answer ready" },
  { id: "written", label: "I've written" },
];

export default function Papers() {
  const ready = useStudent();
  const [data, setData] = useState<PastPaperSubject[] | null>(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [subject, setSubject] = useState<string | null>(null);

  useEffect(() => {
    if (!ready) return;
    api.pastPapers().then((d) => { setData(d); setSubject(d[0]?.code ?? null); }).catch((e) => setError((e as Error).message));
  }, [ready]);

  const current = data?.find((s) => s.code === subject) ?? null;
  const shown = (current?.questions ?? []).filter((q) =>
    filter === "all" ? true : filter === "repeated" ? q.asked > 1 : filter === "answers" ? q.has_answer : q.written);

  return (
    <StudentFrame>
      <LibrarySwitch active="papers" />
      <header>
        <h1 className="font-display text-3xl font-semibold tracking-tight">Exam answers</h1>
        <p className="mt-1 text-ink-soft">Past paper questions with model answers: how to structure them, what to draw, and how to remember them.</p>
      </header>
      {error && <p className="alert alert-error">{error}</p>}
      {!data && !error && <Loading label="Loading past papers…" />}

      {data && data.length === 0 && (
        <div className="sticker flex flex-col items-center gap-3 p-8 text-center">
          <Snappy pose="papers" size={100} />
          <p className="font-semibold">Add a subject first</p>
          <Link href="/settings" className="btn btn-primary">Add subjects</Link>
        </div>
      )}

      {data && data.length > 1 && (
        <div className="flex gap-1.5 overflow-x-auto" role="tablist" aria-label="Subject">
          {data.map((s) => (
            <button key={s.code} role="tab" aria-selected={s.code === subject} onClick={() => setSubject(s.code)} className="tab shrink-0">{s.name}</button>
          ))}
        </div>
      )}

      {current && current.questions.length === 0 && (
        <div className="sticker flex flex-col items-center gap-3 p-8 text-center">
          <Snappy pose="papers" size={100} />
          <p className="font-semibold">No past papers for {current.name} yet</p>
          <p className="text-sm text-ink-soft">They appear here once your teacher uploads them.</p>
        </div>
      )}

      {current && current.questions.length > 0 && (
        <>
          <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1" aria-label="Filter">
            {FILTERS.map((f) => (
              <button key={f.id} aria-pressed={filter === f.id} onClick={() => setFilter(f.id)}
                className={`chip shrink-0 cursor-pointer px-3 py-1 text-[13px] ${filter === f.id ? "!border-ink bg-ink !text-paper" : "hover:border-line-strong"}`}>
                {f.label}
              </button>
            ))}
          </div>
          {shown.length === 0 && <p className="text-sm text-ink-soft">Nothing here yet.</p>}
          <ul className="flex flex-col gap-2.5">
            {shown.map((q) => (
              <li key={q.id}>
                <Link href={`/papers/${q.id}`} className="sticker block p-4 transition hover:border-line-strong">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="chip">{q.marks} marks</span>
                    {q.asked > 1 && <span className="chip bg-tomato-soft text-tomato">Asked {q.asked}×</span>}
                    {q.years.length > 0 && <span className="text-xs text-muted">{q.years.join(", ")}</span>}
                    <span className="ml-auto text-xs font-semibold">
                      {q.written ? <span className="text-mint">✓ Written</span> : q.has_answer ? <span className="text-brand">Model answer ready</span> : <span className="text-muted">Answer coming soon</span>}
                    </span>
                  </div>
                  <p className="mt-2 line-clamp-3 font-medium leading-snug">{q.text}</p>
                  {q.topic && <p className="mt-1.5 text-xs text-ink-soft">{q.topic}</p>}
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </StudentFrame>
  );
}
