"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type TopicPreview } from "@/lib/api";
import { useFaculty } from "@/lib/session";
import FacultyShell from "@/components/FacultyShell";
import SimpleExplanation from "@/components/SimpleExplanation";

import { RubricView } from "@/components/WrittenQuestion";

// A topic exactly as students meet it: the card, then the approved questions. Try them: nothing is recorded.
export default function PreviewTopic() {
  const me = useFaculty();
  const { code, topic } = useParams<{ code: string; topic: string }>();
  const [data, setData] = useState<TopicPreview | null>(null);
  const [error, setError] = useState("");
  const [simple, setSimple] = useState(false);

  useEffect(() => {
    if (me) api.previewTopic(Number(topic)).then(setData).catch((e) => setError((e as Error).message));
  }, [me, topic]);

  const c = data?.card;
  return (
    <FacultyShell subject={code}>
      <Link href={`/faculty/${code}`} className="font-bold text-ink-soft underline">← Topics</Link>
      <h1 className="mt-2 font-display text-3xl font-semibold tracking-tight">Student view</h1>
      <p className="mt-1 font-semibold text-ink-soft">What students see for this topic. Answers you try here aren&apos;t recorded.</p>
      {error && <p className="alert alert-error mt-4">{error}</p>}
      {data && c && (
        <div className="mx-auto mt-6 max-w-md space-y-4">
          {data.questions.length === 0 && (
            <p className="alert alert-warn">
              No approved questions: students skip this topic until there are.
              {data.drafts > 0 && <> <Link href={`/faculty/${code}/review`} className="font-extrabold underline">Review {data.drafts} draft{data.drafts === 1 ? "" : "s"}</Link></>}
            </p>
          )}
          {data.simple_status === "draft" && <p className="alert alert-info">The simple explanation is waiting for your review, so students don&apos;t see it yet.</p>}
          <article className="sticker-lg p-5">
            <span className="chip">{c.subject}</span>
            <h2 className="mt-2 font-display text-3xl font-extrabold leading-tight">{c.title}</h2>
            {c.simple && (
              <div className="mt-3 flex gap-2">
                <button onClick={() => setSimple(false)} className={`chip ${!simple ? "bg-ink text-paper" : "bg-surface"}`}>📖 Full</button>
                <button onClick={() => setSimple(true)} className={`chip ${simple ? "bg-ink text-paper" : "bg-surface"}`}>🧩 Explain simply</button>
              </div>
            )}
            {simple && c.simple ? (
              <div className="mt-3"><SimpleExplanation layer={c.simple} /></div>
            ) : (
              <>
                <p className="mt-3 font-semibold leading-relaxed">{c.summary || "Summary not generated yet."}</p>
                <ul className="mt-3 space-y-2">
                  {c.key_points.map((p, i) => (
                    <li key={i} className="sticker-flat bg-sun-soft px-3 py-2 font-semibold">⭐ {p}</li>
                  ))}
                </ul>
              </>
            )}
          </article>
          {data.questions.map((q, n) => (
            <article key={q.id} className="sticker p-4">
              <p className="text-sm font-bold text-ink-soft">Question {n + 1} · {q.marks} marks</p>
              <h3 className="mt-1 font-display text-xl font-extrabold">{q.prompt}</h3>
              <div className="mt-3">
                <RubricView rubric={q.rubric} modelAnswer={q.model_answer} tip={q.tip} />
              </div>
            </article>
          ))}
        </div>
      )}
    </FacultyShell>
  );
}
