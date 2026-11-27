"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type StudentDetail, type TopicState } from "@/lib/api";
import { useFaculty } from "@/lib/session";
import FacultyShell from "@/components/FacultyShell";
import { Loading } from "@/components/BottomNav";

const STATES: Record<TopicState, { label: string; cls: string }> = {
  strong: { label: "Strong", cls: "bg-mint-soft text-mint" },
  learning: { label: "Learning", cls: "bg-sky-soft text-sky" },
  struggling: { label: "Struggling", cls: "bg-tomato-soft text-tomato" },
  not_started: { label: "Not yet", cls: "text-muted" },
};

const pct = (x: number | null) => (x == null ? "–" : `${Math.round(x * 100)}%`);
const dayLabel = (iso: string, opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short" }) =>
  new Date(iso + "T00:00:00").toLocaleDateString(undefined, opts);

/** What a mentor should do first, in plain words. */
function advice(d: StudentDetail): { tone: "alert-error" | "alert-warn" | "alert-ok" | "alert-info"; text: string } {
  const weak = d.topics_detail.filter((t) => t.state === "struggling");
  if (d.answers === 0) return { tone: "alert-warn", text: `${d.name.split(" ")[0]} hasn't started yet. A short personal message works better than a reminder.` };
  if ((d.days_inactive ?? 0) >= 7) return { tone: "alert-error", text: `No activity for ${d.days_inactive} days. Check in personally; ask what's getting in the way, not why they stopped.` };
  if (weak.length) return { tone: "alert-warn", text: `Struggling with ${weak.slice(0, 3).map((t) => t.title).join(", ")}. Worth 10 minutes together on these, or pointing them to the simple explanations.` };
  if (d.behind_schedule) return { tone: "alert-info", text: `Active but ${d.topics_behind} topic${d.topics_behind === 1 ? "" : "s"} behind the plan. One bonus topic a day after their session closes the gap.` };
  return { tone: "alert-ok", text: "On track. A word of encouragement keeps it that way." };
}

export default function StudentPage() {
  const me = useFaculty();
  const { code, id } = useParams<{ code: string; id: string }>();
  const [d, setD] = useState<StudentDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (me) api.studentDetail(code, Number(id)).then(setD).catch((e) => setError((e as Error).message));
  }, [me, code, id]);

  if (!d) {
    return <FacultyShell subject={code}>{error ? <p className="alert alert-error">{error}</p> : <Loading label="Loading…" />}</FacultyShell>;
  }

  const max = Math.max(1, ...d.activity.map((a) => a.answers));
  const tip = advice(d);
  const counts = d.topics_detail.reduce<Record<string, number>>((m, t) => ({ ...m, [t.state]: (m[t.state] ?? 0) + 1 }), {});

  return (
    <FacultyShell subject={code}>
      <Link href={`/faculty/${code}/class`} className="text-sm font-semibold text-ink-soft hover:text-ink">← Class</Link>
      <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight">{d.name}</h1>
          <p className="mt-1 text-ink-soft">
            {code} · exam {dayLabel(d.exam_date, { day: "numeric", month: "long" })} ({d.days_to_exam} days)
            {d.email && <> · <a href={`mailto:${d.email}`} className="text-brand hover:underline">{d.email}</a></>}
          </p>
        </div>
        {d.email && <a href={`mailto:${d.email}?subject=${encodeURIComponent(`${code}: checking in`)}`} className="btn btn-white">Email {d.name.split(" ")[0]}</a>}
      </div>

      <p className={`alert ${tip.tone} mt-5`}>{tip.text}</p>

      <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Syllabus covered", value: `${d.covered}/${d.topics}`, note: d.behind_schedule ? `${d.topics_behind} behind plan` : "on plan" },
          { label: "Right first time", value: pct(d.accuracy), note: `${d.answers} answers` },
          { label: "Active last 7 days", value: `${d.active_last_7}/7`, note: d.last_active ? `last ${dayLabel(d.last_active)}` : "never" },
          { label: "Long answers written", value: String(d.past_answers_written), note: "past exam questions" },
        ].map((s) => (
          <div key={s.label} className="sticker p-4">
            <p className="text-sm text-ink-soft">{s.label}</p>
            <p className="mt-1 font-display text-3xl font-semibold tabular-nums">{s.value}</p>
            <p className="text-xs text-muted">{s.note}</p>
          </div>
        ))}
      </div>

      <section className="sticker mt-5 p-5">
        <div className="flex items-baseline justify-between">
          <h2 className="font-semibold">Last 4 weeks</h2>
          <span className="text-xs text-muted">answers per day · green = right</span>
        </div>
        <div className="mt-4 flex h-28 items-end gap-1" role="img"
          aria-label={`Answers per day over the last 4 weeks: active on ${d.activity.filter((a) => a.answers).length} days`}>
          {d.activity.map((a) => (
            <div key={a.day} className="group relative flex h-full flex-1 flex-col justify-end" title={`${dayLabel(a.day, { weekday: "short", day: "numeric", month: "short" })}: ${a.answers} answers, ${a.correct} right`}>
              {a.answers ? (
                <div className="flex flex-col overflow-hidden rounded-sm" style={{ height: `${(a.answers / max) * 100}%` }}>
                  <span className="bg-tomato/70" style={{ flex: a.answers - a.correct }} />
                  <span className="bg-mint" style={{ flex: a.correct }} />
                </div>
              ) : <span className="h-1 rounded-sm bg-line" />}
            </div>
          ))}
        </div>
        <div className="mt-1 flex justify-between text-xs text-muted">
          <span>{dayLabel(d.activity[0].day)}</span><span>today</span>
        </div>
      </section>

      <div className="mt-5 grid gap-5 xl:grid-cols-[1.4fr_1fr]">
        <section className="sticker overflow-hidden">
          <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line px-5 py-3">
            <h2 className="font-semibold">Topics</h2>
            <span className="text-xs text-muted">
              {(["strong", "learning", "struggling"] as const).filter((k) => counts[k]).map((k) => `${counts[k]} ${STATES[k].label.toLowerCase()}`).join(" · ")}
            </span>
          </div>
          <div className="max-h-[480px] overflow-y-auto">
            <table className="w-full text-left text-sm">
              <tbody>
                {d.topics_detail.map((t) => (
                  <tr key={t.topic_id} className="border-b border-line last:border-0">
                    <td className="w-10 py-2 pl-5 tabular-nums text-muted">{t.position}</td>
                    <td className="py-2 pr-2">
                      {t.title}
                      {t.exam_weight > 0 && <span className="ml-1.5 text-xs text-muted">asked {t.exam_weight}×</span>}
                    </td>
                    <td className="py-2 pr-2 text-right tabular-nums text-ink-soft">{t.attempts ? pct(t.accuracy) : ""}</td>
                    <td className="py-2 pr-5 text-right"><span className={`chip border-0 ${STATES[t.state].cls}`}>{STATES[t.state].label}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="sticker overflow-hidden">
          <h2 className="border-b border-line px-5 py-3 font-semibold">Recent answers</h2>
          {d.recent_answers.length === 0 && <p className="px-5 py-4 text-sm text-ink-soft">No answers yet.</p>}
          <ul className="max-h-[480px] divide-y divide-line overflow-y-auto">
            {d.recent_answers.map((a, i) => (
              <li key={i} className="flex gap-3 px-5 py-2 text-sm">
                <span className={a.correct ? "text-mint" : "text-tomato"} aria-label={a.correct ? "right" : "wrong"}>{a.correct ? "✓" : "✕"}</span>
                <span className="min-w-0 flex-1">
                  {a.question}
                  {a.retry && <span className="ml-1 text-xs text-muted">(second try)</span>}
                </span>
                <span className="shrink-0 text-xs text-muted">{dayLabel(a.day)}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </FacultyShell>
  );
}
