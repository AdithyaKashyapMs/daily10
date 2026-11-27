"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, type LibrarySubject, type SearchHit } from "@/lib/api";
import { useStudent } from "@/lib/session";
import { LibrarySwitch, Loading, StudentFrame } from "@/components/BottomNav";
import Icon from "@/components/Icon";
import Snappy from "@/components/Snappy";

/** Bold the query words inside a search snippet. */
function Highlight({ text, query }: { text: string; query: string }) {
  const words = query.toLowerCase().match(/[a-z0-9]{3,}/g) ?? [];
  if (!words.length) return <>{text}</>;
  const re = new RegExp(`(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi");
  return <>{text.split(re).map((p, i) => (i % 2 ? <mark key={i} className="rounded bg-sun-soft px-0.5 text-ink">{p}</mark> : p))}</>;
}

export default function Notes() {
  const ready = useStudent();
  const [data, setData] = useState<LibrarySubject[] | null>(null);
  const [subject, setSubject] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!ready) return;
    api.library().then((d) => { setData(d); setSubject(d[0]?.code ?? null); }).catch((e) => setError((e as Error).message));
  }, [ready]);

  // Search as you type, after a short pause.
  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    const q = query.trim();
    if (q.length < 2) { setHits(null); return; }
    setSearching(true);
    timer.current = setTimeout(() => {
      api.searchNotes(q).then(setHits).catch((e) => setError((e as Error).message)).finally(() => setSearching(false));
    }, 300);
  }, [query]);

  const current = data?.find((s) => s.code === subject) ?? null;
  const learned = current?.topics.filter((t) => t.learned_on).length ?? 0;

  return (
    <StudentFrame>
      <LibrarySwitch active="notes" />
      <header>
        <h1 className="font-display text-3xl font-semibold tracking-tight">Notes</h1>
        <p className="mt-1 text-ink-soft">Every topic of your syllabus, to read again or look something up.</p>
      </header>

      <div className="relative">
        <Icon name="search" size={18} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search your notes, e.g. “page table”"
          aria-label="Search your notes" className="input !pl-10" />
      </div>
      {error && <p className="alert alert-error">{error}</p>}

      {hits !== null ? (
        <section aria-live="polite">
          <p className="mb-2 text-sm text-ink-soft">{searching ? "Searching…" : `${hits.length} topic${hits.length === 1 ? "" : "s"} found`}</p>
          {hits.length === 0 && !searching && <p className="sticker p-4 text-sm text-ink-soft">Nothing matched. Try fewer or different words, or ask the doubts chat.</p>}
          <ul className="flex flex-col gap-2">
            {hits.map((h) => (
              <li key={h.topic_id}>
                <Link href={`/notes/${h.topic_id}?q=${encodeURIComponent(query.trim())}`} className="sticker block p-4 transition hover:border-line-strong">
                  <p className="text-xs text-muted">{h.subject}</p>
                  <p className="font-semibold">{h.topic}</p>
                  <p className="mt-1 text-sm leading-relaxed text-ink-soft"><Highlight text={h.snippet} query={query} /></p>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <>
          {!data && !error && <Loading label="Loading your notes…" />}
          {data && data.length === 0 && (
            <div className="sticker flex flex-col items-center gap-3 p-8 text-center">
              <Snappy pose="book" size={100} />
              <p className="font-semibold">Add a subject to see its notes</p>
              <Link href="/settings" className="btn btn-primary">Add subjects</Link>
            </div>
          )}
          {data && data.length > 1 && (
            <div className="flex gap-1.5 overflow-x-auto" role="tablist" aria-label="Subject">
              {data.map((s) => <button key={s.code} role="tab" aria-selected={s.code === subject} onClick={() => setSubject(s.code)} className="tab shrink-0">{s.name}</button>)}
            </div>
          )}
          {current && (
            <section>
              <div className="mb-2 flex items-baseline justify-between text-sm">
                <span className="font-semibold">{current.name}</span>
                <span className="text-ink-soft">{learned} of {current.topics.length} learned</span>
              </div>
              <ol className="sticker divide-y divide-line overflow-hidden">
                {current.topics.map((t) => (
                  <li key={t.id}>
                    <Link href={`/notes/${t.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-paper">
                      <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-semibold tabular-nums ${t.learned_on ? "bg-mint-soft text-mint" : t.next ? "bg-brand text-white" : "bg-paper text-muted"}`}>
                        {t.learned_on ? "✓" : t.number}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className={`block truncate font-medium ${t.learned_on || t.next ? "" : "text-ink-soft"}`}>{t.title}</span>
                        {t.next && <span className="text-xs text-brand">Up next in your plan</span>}
                      </span>
                      {t.exam_weight > 0 && <span className="shrink-0 text-xs text-muted">asked {t.exam_weight}×</span>}
                    </Link>
                  </li>
                ))}
              </ol>
            </section>
          )}
        </>
      )}
    </StudentFrame>
  );
}
