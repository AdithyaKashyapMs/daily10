"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, type ClassAction, type ClassInsights } from "@/lib/api";
import { useFaculty } from "@/lib/session";
import FacultyShell from "@/components/FacultyShell";
import Snappy from "@/components/Snappy";

const ICONS: Record<ClassAction["kind"], string> = {
  blocked: "⛔",
  soon: "⏳",
  reported: "⚠️",
  inactive: "💤",
  weak: "📉",
  exam_gap: "📝",
  never: "👀",
};

const pct = (x: number | null) => (x === null ? "–" : `${Math.round(x * 100)}%`);

// The class at a glance, led by what to do. Charts come second: a busy faculty member acts on a
// short list, not on a dashboard they have to interpret.
export default function ClassPage() {
  const me = useFaculty();
  const { code } = useParams<{ code: string }>();
  const [data, setData] = useState<ClassInsights | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!me) return;
    try {
      setData(await api.insights(code));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [me, code]);

  useEffect(() => {
    load();
  }, [load]);

  const sum = data?.summary;
  return (
    <FacultyShell subject={code}>
      <h1 className="font-display text-3xl font-semibold tracking-tight">{code} · Class</h1>
      <p className="mt-1 font-semibold text-ink-soft">What needs you this week, then how everyone is doing.</p>
      {error && <p className="alert alert-error mt-4">{error}</p>}
      {!data && !error && <p className="mt-6 font-semibold text-ink-soft">Loading…</p>}

      {data && (
        <>
          <section className="mt-6">
            <h2 className="font-display text-2xl font-extrabold">To do</h2>
            {data.actions.length === 0 ? (
              <div className="sticker-lg mt-3 flex items-center gap-4 bg-mint-soft p-5">
                <Snappy pose="celebrate" size={90} />
                <p className="font-display text-xl font-extrabold">Nothing needs you right now. Your class is on track.</p>
              </div>
            ) : (
              <ul className="mt-3 space-y-3">
                {data.actions.map((a, i) => (
                  <li key={i} className={`sticker flex flex-wrap items-center gap-3 p-4 ${a.urgent ? "bg-tomato-soft" : "bg-surface"}`}>
                    <span className="text-2xl" aria-hidden>{ICONS[a.kind]}</span>
                    <p className="min-w-0 flex-1 font-bold">{a.text}</p>
                    {a.href && <Link href={a.href} className="btn btn-white">Open →</Link>}
                  </li>
                ))}
              </ul>
            )}
          </section>

          {sum && (
            <div className="mt-8 grid gap-4 sm:grid-cols-4">
              {[
                { label: "Students", value: String(sum.students), tint: "bg-sky-soft" },
                { label: "Syllabus practised (avg)", value: pct(sum.average_coverage), tint: "bg-mint-soft" },
                { label: "Answers right (avg)", value: pct(sum.average_accuracy), tint: "bg-sun-soft" },
                { label: "Behind / inactive", value: `${sum.behind_schedule} / ${sum.inactive_7_days}`, tint: "bg-tomato-soft" },
              ].map((s) => (
                <div key={s.label} className={`sticker p-4 ${s.tint}`}>
                  <p className="font-bold text-ink-soft">{s.label}</p>
                  <p className="font-display text-3xl font-extrabold tabular-nums">{s.value}</p>
                </div>
              ))}
            </div>
          )}

          {data.weakest_topics.length > 0 && (
            <section className="sticker mt-8 p-5">
              <h2 className="font-display text-2xl font-extrabold">Hardest topics</h2>
              <ul className="mt-3 space-y-2">
                {data.weakest_topics.map((t) => (
                  <li key={t.topic_id} className="flex items-center gap-3 font-semibold">
                    <span className="min-w-0 flex-1">{t.title}</span>
                    <div className="meter w-32"><span style={{ width: `${(t.accuracy ?? 0) * 100}%`, background: "var(--tomato)" }} /></div>
                    <span className="w-12 text-right tabular-nums">{pct(t.accuracy)}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="sticker mt-8 overflow-x-auto">
            <table className="w-full min-w-[640px] text-left">
              <thead className="border-b border-line bg-sun-soft font-display text-lg">
                <tr>
                  <th className="px-4 py-2.5">Student</th>
                  <th className="px-4 py-2.5">Practised</th>
                  <th className="px-4 py-2.5">Passed</th>
                  <th className="px-4 py-2.5">Last active</th>
                  <th className="px-4 py-2.5"></th>
                </tr>
              </thead>
              <tbody>
                {data.students.map((st, i) => (
                  <tr key={st.id ?? i} className="border-b border-line font-semibold last:border-0 hover:bg-paper">
                    <td className="px-4 py-2.5">
                      <Link href={`/faculty/${code}/students/${st.id}`} className="text-brand hover:underline">{st.name || "(no name yet)"}</Link>
                    </td>
                    <td className="px-4 py-2.5 tabular-nums">{pct(st.coverage)}</td>
                    <td className="px-4 py-2.5 tabular-nums">{pct(st.accuracy)}</td>
                    <td className="px-4 py-2.5">
                      {st.last_active ? new Date(st.last_active + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "never"}
                    </td>
                    <td className="space-x-1 px-4 py-2.5">
                      {st.behind_schedule && <span className="chip bg-tomato-soft">behind</span>}
                      {st.inactive && st.answers > 0 && <span className="chip bg-sun-soft">inactive</span>}
                    </td>
                  </tr>
                ))}
                {data.students.length === 0 && (
                  <tr><td colSpan={5} className="px-4 py-4 font-semibold text-ink-soft">No students enrolled yet.</td></tr>
                )}
              </tbody>
            </table>
          </section>
        </>
      )}
    </FacultyShell>
  );
}
