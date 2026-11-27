"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, type Progress } from "@/lib/api";
import { useStudent } from "@/lib/session";
import { Loading, StudentFrame } from "@/components/BottomNav";
import Snappy from "@/components/Snappy";

export default function ProgressPage() {
  const ready = useStudent();
  const [data, setData] = useState<Progress | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!ready) return;
    setError("");
    try {
      setData(await api.progress());
    } catch (e) {
      setError((e as Error).message);
    }
  }, [ready]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <StudentFrame>
      <header>
        <p className="font-bold text-ink-soft">{data?.student ?? ""}</p>
        <h1 className="font-display text-3xl font-semibold tracking-tight">Progress</h1>
      </header>
      {error && <p className="alert alert-error">{error}</p>}
      {!data && !error && <Loading label="Counting your streak…" />}
      {data && (
        <>
          {data.welcome_back && (
            <div className="sticker bg-sky-soft p-4">
              <p className="font-display text-xl font-extrabold">Welcome back! 👋</p>
              <p className="mt-1 font-semibold">
                Your best run was {data.best_streak} day{data.best_streak === 1 ? "" : "s"}. One question today starts a new one. No catching up needed.
              </p>
              <Link href="/today" className="btn btn-primary btn-block mt-3">Start today</Link>
            </div>
          )}
          <div className="sticker-lg block-sun flex items-center gap-4 overflow-hidden px-5 py-4">
            <Snappy pose="fire" size={96} />
            <div>
              <p className="font-display text-6xl font-extrabold leading-none tabular-nums">{data.streak_days}</p>
              <p className="font-display text-xl font-bold">day streak</p>
              <p className="text-sm font-bold text-ink/70">
                {data.active_this_week} of the last 7 days
                {data.best_streak > data.streak_days ? ` · best ${data.best_streak}` : ""}
              </p>
              <p className="mt-1 text-sm font-bold text-ink/70">
                {data.streak_freezes > 0
                  ? `🧊 ${data.streak_freezes} streak freeze${data.streak_freezes === 1 ? "" : "s"}: covers a missed day`
                  : "🧊 Every 7 days earns a freeze for a missed day"}
              </p>
              {data.froze_on.length > 0 && (
                <p className="text-xs font-bold text-ink/60">
                  A freeze saved your streak on {new Date(data.froze_on[data.froze_on.length - 1] + "T00:00:00").toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" })}.
                </p>
              )}
            </div>
          </div>

          <section className="sticker p-5">
            <h2 className="font-display text-2xl font-extrabold">Syllabus covered</h2>
            {data.subjects.length === 0 && <p className="mt-2 font-semibold text-ink-soft">No subjects yet.</p>}
            <div className="mt-3 space-y-4">
              {data.subjects.map((s) => (
                <div key={s.code}>
                  <div className="flex items-baseline justify-between gap-2 font-bold">
                    <span>{s.subject}</span>
                    <span className="shrink-0 tabular-nums">{s.covered}/{s.topics}</span>
                  </div>
                  <div className="meter mt-1.5" role="progressbar" aria-valuenow={Math.round(s.coverage * 100)} aria-valuemin={0} aria-valuemax={100}>
                    <span style={{ width: `${Math.max(s.coverage * 100, 3)}%` }} />
                  </div>
                  <p className="mt-1 text-sm font-semibold text-ink-soft">
                    {s.days_to_exam >= 0 ? `Exam in ${s.days_to_exam} day${s.days_to_exam === 1 ? "" : "s"}` : "Exam done"} ·{" "}
                    {new Date(s.exam_date + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" })}
                  </p>
                </div>
              ))}
            </div>
          </section>

          <section className="sticker bg-plum-soft p-5">
            <h2 className="font-display text-2xl font-extrabold">Getting stronger</h2>
            {data.mistakes_fixed > 0 && (
              <p className="mt-1 font-bold">💪 {data.mistakes_fixed} answer{data.mistakes_fixed === 1 ? "" : "s"} you once struggled with, now solid.</p>
            )}
            {data.weak_topics.length === 0 ? (
              <p className="mt-2 font-semibold text-ink-soft">Nothing yet. Answers that score low come back in your reviews until you can write them.</p>
            ) : (
              <>
                <p className="mt-1 font-semibold text-ink-soft">Topics to give a little more time:</p>
                <ul className="mt-3 space-y-2">
                  {data.weak_topics.map((w) => (
                    <li key={w.topic} className="sticker-flat flex items-center justify-between gap-3 bg-surface px-3 py-2 font-bold">
                      <span>{w.topic}</span>
                      {w.accuracy !== null && <span className="chip shrink-0 bg-surface">{Math.round(w.accuracy * 100)}% so far</span>}
                    </li>
                  ))}
                </ul>
              </>
            )}
            {data.mistakes_to_practise > 0 && (
              <Link href="/today?practice=mistakes" className="btn btn-primary btn-block mt-4">
                ✍️ Rewrite {data.mistakes_to_practise} weak answer{data.mistakes_to_practise === 1 ? "" : "s"} now
              </Link>
            )}
          </section>
          {data.accuracy !== null && (
            <p className="text-center text-sm font-semibold text-ink-soft">
              Average {Math.round(data.accuracy * 100)}% of the marks · {data.answers} answer{data.answers === 1 ? "" : "s"} written
            </p>
          )}
        </>
      )}
    </StudentFrame>
  );
}
