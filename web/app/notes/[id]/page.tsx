"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { api, type TopicPage } from "@/lib/api";
import { useStudent } from "@/lib/session";
import { Loading, StudentFrame } from "@/components/BottomNav";
import SimpleExplanation from "@/components/SimpleExplanation";
import Icon from "@/components/Icon";
import { openDoubts, setStudyContext } from "@/lib/studyContext";

type View = "summary" | "simple" | "notes";

/** The notes text with the search words marked, paragraphs kept. */
function NotesText({ text, query }: { text: string; query: string }) {
  const words = query.toLowerCase().match(/[a-z0-9]{3,}/g) ?? [];
  const re = words.length ? new RegExp(`(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi") : null;
  return (
    <div className="space-y-3 leading-relaxed">
      {text.split(/\n{2,}/).map((para, i) => (
        <p key={i} className="whitespace-pre-line">
          {re ? para.split(re).map((p, j) => (j % 2 ? <mark key={j} className="rounded bg-sun-soft px-0.5 text-ink">{p}</mark> : p)) : para}
        </p>
      ))}
    </div>
  );
}

function TopicInner() {
  const ready = useStudent();
  const { id } = useParams<{ id: string }>();
  const query = useSearchParams()?.get("q") ?? "";
  const [t, setT] = useState<TopicPage | null>(null);
  const [view, setView] = useState<View>(query ? "notes" : "summary");
  const [error, setError] = useState("");
  const body = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!ready) return;
    setT(null);
    api.libraryTopic(Number(id)).then(setT).catch((e) => setError((e as Error).message));
  }, [ready, id]);

  useEffect(() => {
    if (!t) return;
    setStudyContext({ subject: t.subject, topic: t.title });
    return () => setStudyContext(null);
  }, [t]);

  // Arriving from search: jump to the first match.
  useEffect(() => {
    if (t && query && view === "notes") body.current?.querySelector("mark")?.scrollIntoView({ block: "center" });
  }, [t, query, view]);

  if (!t) return error ? <p className="alert alert-error">{error}</p> : <Loading label="Opening topic…" />;

  const views: { id: View; label: string }[] = [
    { id: "summary", label: "Summary" },
    ...(t.simple ? [{ id: "simple" as View, label: "Explain simply" }] : []),
    { id: "notes", label: "Full notes" },
  ];

  return (
    <>
      <Link href="/notes" className="text-sm font-semibold text-ink-soft hover:text-ink">← Notes</Link>
      <header>
        <p className="text-sm text-ink-soft">{t.subject} · Topic {t.number} of {t.of}</p>
        <h1 className="mt-1 font-display text-3xl font-semibold leading-tight tracking-tight">{t.title}</h1>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {t.learned_on
            ? <span className="chip bg-mint-soft text-mint">Learned {new Date(t.learned_on + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" })}</span>
            : <span className="chip">Not practised yet</span>}
          {t.exam_weight > 0 && <span className="chip bg-tomato-soft text-tomato">Asked {t.exam_weight}× in exams</span>}
        </div>
      </header>

      <div className="flex gap-1.5" role="tablist" aria-label="How to read it">
        {views.map((v) => <button key={v.id} role="tab" aria-selected={view === v.id} onClick={() => setView(v.id)} className="tab">{v.label}</button>)}
      </div>

      <article ref={body} className="sticker p-5">
        {view === "summary" && (
          <>
            {t.summary ? <p className="leading-relaxed">{t.summary}</p> : <p className="text-ink-soft">No summary yet: read the full notes.</p>}
            {t.key_points.length > 0 && (
              <>
                <p className="mt-5 text-sm font-semibold">Key points</p>
                <ul className="mt-2 space-y-1.5">
                  {t.key_points.map((p, i) => (
                    <li key={i} className="flex gap-2.5"><span aria-hidden className="mt-[0.6em] h-1.5 w-1.5 shrink-0 rounded-full bg-brand" />{p}</li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
        {view === "simple" && t.simple && <SimpleExplanation layer={t.simple} />}
        {view === "notes" && <NotesText text={t.notes} query={query} />}
        <p className="mt-5 border-t border-line pt-3 text-xs text-muted">
          {t.ai_notes ? "Notes written by AI from your syllabus (your teacher hasn't added notes for this topic). Check anything doubtful in your textbook." : `From your notes: ${t.source}`}
        </p>
      </article>

      <button onClick={() => openDoubts()} className="inline-flex items-center gap-1.5 self-start rounded-lg px-2 py-1 text-sm font-semibold text-plum hover:bg-plum-soft">
        <Icon name="sparkle" size={15} /> Ask a doubt about this topic
      </button>

      {t.past_questions.length > 0 && (
        <section>
          <h2 className="mb-2 font-semibold">Asked in past exams</h2>
          <ul className="flex flex-col gap-2">
            {t.past_questions.map((p) => (
              <li key={p.id}>
                <Link href={`/papers/${p.id}`} className="sticker block p-3 transition hover:border-line-strong">
                  <p className="text-sm font-medium">{p.text}</p>
                  <p className="mt-1 text-xs text-muted">
                    {p.marks} marks{p.year ? ` · ${p.year}` : ""} · {p.has_answer ? <span className="text-brand">Model answer ready</span> : "answer coming soon"}
                  </p>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <nav className="flex justify-between gap-2 pt-2">
        {t.previous_id ? <Link href={`/notes/${t.previous_id}`} className="btn btn-white">← Previous topic</Link> : <span />}
        {t.next_id && <Link href={`/notes/${t.next_id}`} className="btn btn-white">Next topic →</Link>}
      </nav>
    </>
  );
}

export default function TopicReader() {
  return (
    <StudentFrame>
      <Suspense fallback={<Loading label="Opening topic…" />}>
        <TopicInner />
      </Suspense>
    </StudentFrame>
  );
}
