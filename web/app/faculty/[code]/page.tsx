"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Fragment, useCallback, useEffect, useState } from "react";
import { api, type Subject, type TopicRow } from "@/lib/api";
import { useFaculty } from "@/lib/session";
import FacultyShell from "@/components/FacultyShell";
import InviteCard from "@/components/InviteCard";
import Snappy from "@/components/Snappy";

export default function SubjectTopics() {
  const me = useFaculty();
  const { code } = useParams<{ code: string }>();
  const [topics, setTopics] = useState<TopicRow[] | null>(null);
  const [subject, setSubject] = useState<Subject | null>(null);
  const [exam, setExam] = useState("");
  const [marks, setMarks] = useState("");
  const [editing, setEditing] = useState<{ id: number; title: string } | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const load = useCallback(async () => {
    try {
      const [t, subjects] = await Promise.all([api.topics(code), api.subjects()]);
      setTopics(t);
      const s = subjects.find((x) => x.code === code.toUpperCase()) ?? null;
      setSubject(s);
      setExam(s?.exam_date ?? "");
      setMarks((s?.question_marks ?? [2, 5, 10]).join(", "));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [code]);

  useEffect(() => {
    load();
  }, [load]);

  async function act(fn: () => Promise<unknown>, done?: string) {
    if (!me) return;
    setError("");
    try {
      await fn();
      if (done) setNote(done);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const n = (t: TopicRow, k: keyof TopicRow["questions"]) => t.questions[k] ?? 0;
  const totals = topics?.reduce(
    (a, t) => ({ approved: a.approved + n(t, "approved"), draft: a.draft + n(t, "draft") }),
    { approved: 0, draft: 0 },
  );
  const maxWeight = Math.max(1, ...(topics ?? []).map((t) => t.exam_weight));

  return (
    <FacultyShell subject={code}>
      <h1 className="font-display text-3xl font-semibold tracking-tight">{code} · Topics</h1>
      <p className="mt-1 font-semibold text-ink-soft">
        Daily topics in the order students get them. Click a title to rename it; Preview shows it as students see it.
      </p>
      {error && <p className="alert alert-error mt-4">{error}</p>}
      {note && <p className="alert alert-ok mt-4">{note}</p>}

      <InviteCard code={code} />

      <section className="sticker mt-6 flex flex-wrap items-end gap-3 p-4">
        <div className="min-w-0 flex-1">
          <label htmlFor="exam" className="label">Exam date for everyone in {code}</label>
          <input id="exam" type="date" value={exam} onChange={(e) => setExam(e.target.value)} className="input" />
          <p className="hint">
            {subject?.exam_date
              ? "Students' plans follow this date; they can't change it."
              : "Not set: each student picks their own date, and some will get it wrong."}
          </p>
        </div>
        <button
          onClick={() => act(() => api.setExamDate(code, exam || null), exam ? "Exam date saved. Every student's plan now follows it." : "Exam date cleared.")}
          disabled={(exam || null) === (subject?.exam_date ?? null)}
          className="btn btn-primary"
        >
          Save date
        </button>
      </section>

      <section className="sticker mt-4 flex flex-wrap items-end gap-3 p-4">
        <div className="min-w-0 flex-1">
          <label htmlFor="marks" className="label">Questions are set for (marks)</label>
          <input id="marks" value={marks} onChange={(e) => setMarks(e.target.value)} className="input" placeholder="2, 5, 10" inputMode="numeric" />
          <p className="hint">
            Two to four values, e.g. 6, 8, 10 if your exam&apos;s 20-mark questions come in parts. Each topic gets one question per value.
            Applies to questions generated from now on.
          </p>
        </div>
        <button
          onClick={() => act(() => api.setMarks(code, marks.split(/[^0-9]+/).filter(Boolean).map(Number)), "Marks saved. New questions will be set for these marks.")}
          disabled={marks.replace(/\s/g, "") === (subject?.question_marks ?? [2, 5, 10]).join(",")}
          className="btn btn-primary"
        >
          Save marks
        </button>
      </section>

      {topics && topics.length === 0 && (
        <div className="sticker-lg mt-6 flex flex-col items-center gap-3 bg-sun-soft p-8 text-center">
          <Snappy pose="papers" size={130} />
          <p className="font-display text-2xl font-extrabold">No notes yet</p>
          <Link href={`/faculty/${code}/upload`} className="btn btn-primary">Upload notes</Link>
        </div>
      )}

      {topics && topics.length > 0 && totals && (
        <>
          <div className="mt-6 grid gap-4 sm:grid-cols-3">
            {[
              { label: "Daily topics", value: topics.length, tint: "bg-sky-soft" },
              { label: "Questions approved", value: totals.approved, tint: "bg-mint-soft" },
              { label: "Waiting for review", value: totals.draft, tint: "bg-sun-soft", href: `/faculty/${code}/review` },
            ].map((s) => (
              <div key={s.label} className={`sticker p-4 ${s.tint}`}>
                <p className="font-bold text-ink-soft">{s.label}</p>
                <p className="font-display text-3xl font-semibold tracking-tight tabular-nums">{s.value}</p>
                {s.href && s.value > 0 && <Link href={s.href} className="text-sm font-extrabold text-brand underline">Review now →</Link>}
              </div>
            ))}
          </div>

          <div className="sticker mt-6 overflow-x-auto">
            <table className="w-full min-w-[760px] text-left">
              <thead className="border-b border-line bg-sun-soft font-display text-lg">
                <tr>
                  <th className="px-4 py-2.5">#</th>
                  <th className="px-4 py-2.5">Topic</th>
                  <th className="px-4 py-2.5">Asked in exams</th>
                  <th className="px-4 py-2.5">Questions</th>
                  <th className="px-4 py-2.5"></th>
                </tr>
              </thead>
              <tbody>
                {topics.map((t, i) => {
                  // Asked in past papers but nothing approved: where an hour of review pays off most.
                  const gap = t.exam_weight > 0 && n(t, "approved") === 0;
                  const newUnit = t.unit && t.unit !== topics[i - 1]?.unit;
                  return (
                    <Fragment key={t.id}>
                    {newUnit && (
                      <tr className="border-b border-line bg-paper">
                        <td colSpan={5} className="px-4 py-2 font-display text-base font-semibold">{t.unit}</td>
                      </tr>
                    )}
                    <tr className={`border-b-2 border-ink/10 font-semibold last:border-0 ${gap ? "bg-tomato-soft" : ""}`}>
                      <td className="px-4 py-2.5 tabular-nums text-ink-soft">{i + 1}</td>
                      <td className="px-4 py-2.5">
                        {editing?.id === t.id ? (
                          <form
                            onSubmit={(e) => {
                              e.preventDefault();
                              const title = editing.title.trim();
                              setEditing(null);
                              if (title && title !== t.title) act(() => api.renameTopic(t.id, title));
                            }}
                            className="flex gap-2"
                          >
                            <input autoFocus value={editing.title} onChange={(e) => setEditing({ id: t.id, title: e.target.value })}
                              maxLength={200} className="input" aria-label="Topic title" />
                            <button type="submit" className="btn btn-white">Save</button>
                          </form>
                        ) : (
                          <button onClick={() => setEditing({ id: t.id, title: t.title })} className="text-left hover:underline" title="Rename">
                            {t.title} <span aria-hidden className="text-ink-soft">✎</span>
                          </button>
                        )}
                        {t.title !== t.source && !t.unit && <span className="block text-xs text-ink-soft">{t.source}</span>}
                        {t.ai_notes && (
                          <span className="block text-xs font-bold text-ink-soft">
                            {t.has_notes ? "Notes written by AI from the syllabus" : "From the syllabus · notes written on Generate"}
                          </span>
                        )}
                        {gap && <span className="block text-xs font-extrabold text-tomato">Asked in exams, no approved questions yet</span>}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-2">
                          <div className="meter w-24"><span style={{ width: `${(t.exam_weight / maxWeight) * 100}%`, background: "var(--tomato)" }} /></div>
                          <span className="tabular-nums">{t.exam_weight}×</span>
                        </div>
                      </td>
                      <td className="space-x-1 px-4 py-2.5">
                        {n(t, "approved") > 0 && <span className="chip bg-mint-soft">{n(t, "approved")} approved</span>}
                        {t.awaiting_check > 0 && <span className="chip bg-sky-soft">{t.awaiting_check} waiting for AI check</span>}
                        {n(t, "draft") - t.awaiting_check > 0 && <span className="chip bg-sun-soft">{n(t, "draft") - t.awaiting_check} to review</span>}
                        {n(t, "auto_rejected") > 0 && <span className="chip bg-tomato-soft">{n(t, "auto_rejected")} auto-rejected</span>}
                        {t.simple_status === "approved" && <span className="chip bg-sky-soft">🧩 simple ✓</span>}
                        {t.simple_status === "draft" && <span className="chip bg-sun-soft">🧩 simple to review</span>}
                        {!Object.keys(t.questions).length && <span className="text-sm text-ink-soft">not generated</span>}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 text-sm">
                        <Link href={`/faculty/${code}/preview/${t.id}`} className="font-extrabold text-brand underline">Preview</Link>
                      </td>
                    </tr>
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </FacultyShell>
  );
}
