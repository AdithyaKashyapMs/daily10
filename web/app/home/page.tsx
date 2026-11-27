"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api, type Home, type SubjectProgress } from "@/lib/api";
import { useStudent } from "@/lib/session";
import { Loading, StudentFrame } from "@/components/BottomNav";
import Icon from "@/components/Icon";

// The first screen after logging in. Deliberately calm: no topic card, no questions. It shows
// how things stand (streak, each subject) and offers one clear next step.

function greeting(): string {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

// One gentle line under the greeting; a different one each day so it doesn't go stale.
const NUDGES = [
  "Ten minutes a day now saves you the all-nighter before the exam.",
  "A little every day beats a lot the night before.",
  "No last-minute panic: just ten calm minutes today.",
  "Small steps daily. By exam week, you'll already know it.",
  "Ten minutes today is one less headache in exam week.",
  "You don't need a marathon. Just today's ten.",
  "Future you, the night before the exam, says thanks.",
];

function nudge(): string {
  const day = Math.floor(Date.now() / 86_400_000);
  return NUDGES[day % NUDGES.length];
}

function ago(iso: string | null): string {
  if (!iso) return "Not started yet";
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(iso + "T00:00:00").getTime()) / 86_400_000);
  if (days <= 0) return "Studied today";
  if (days === 1) return "Studied yesterday";
  return `Last studied ${days} days ago`;
}

const PACE: Record<SubjectProgress["pace"], { label: string; cls: string }> = {
  ahead: { label: "Ahead", cls: "bg-mint-soft text-mint" },
  on_track: { label: "On track", cls: "bg-sky-soft text-sky" },
  behind: { label: "A bit behind", cls: "bg-sun-soft text-ink" },
  done: { label: "All covered", cls: "bg-mint-soft text-mint" },
  exam_passed: { label: "Exam done", cls: "bg-paper text-ink-soft" },
};

function StreakCard({ data }: { data: Home }) {
  const n = data.streak_days;
  const days = `${n} day${n === 1 ? "" : "s"}`;
  const message = {
    kept: { title: `${days} in a row`, body: "Today's done. Your streak is safe. See you tomorrow!" },
    at_risk: { title: `${days} in a row`, body: "Do today's 10 minutes to keep it going." },
    broken: {
      title: "Fresh start",
      body: `Your streak reset, and that's okay. Your best was ${data.best_streak} day${data.best_streak === 1 ? "" : "s"}. One session today starts a new one.`,
    },
    new: { title: "Start your first streak", body: "Ten minutes today is day one." },
  }[data.streak_state];
  const tint = data.streak_state === "kept" ? "block-mint" : data.streak_state === "broken" ? "block-sky" : "block-sun";

  return (
    <section className={`sticker-lg ${tint} p-5`} aria-label="Streak">
      <div className="flex items-center gap-4">
        <div className="flex h-16 w-16 shrink-0 flex-col items-center justify-center rounded-2xl bg-surface">
          <Icon name="fire" size={26} className={n > 0 ? "text-sun" : "text-muted"} />
          <span className="font-display text-xl font-extrabold leading-none tabular-nums">{n}</span>
        </div>
        <div className="min-w-0">
          <p className="font-display text-2xl font-extrabold leading-tight">{message.title}</p>
          <p className="mt-0.5 font-semibold text-ink/75">{message.body}</p>
        </div>
      </div>

      <ol className="mt-4 grid grid-cols-7 gap-1.5" aria-label="Last 7 days">
        {data.last_7_days.map((d, i) => {
          const isToday = i === data.last_7_days.length - 1;
          const label = new Date(d.day + "T00:00:00").toLocaleDateString(undefined, { weekday: "narrow" });
          const state = d.active ? "studied" : d.froze ? "saved by a freeze" : isToday ? "not yet" : "missed";
          return (
            <li key={d.day} className="flex flex-col items-center gap-1" title={`${d.day}: ${state}`}>
              <span
                className={`flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold ${
                  d.active
                    ? "bg-mint text-white"
                    : d.froze
                      ? "bg-sky-soft text-sky"
                      : isToday
                        ? "border-2 border-dashed border-ink/30 bg-surface"
                        : "bg-surface/70 text-ink/30"
                }`}
              >
                {d.active ? "✓" : d.froze ? "🧊" : ""}
              </span>
              <span className={`text-xs font-bold ${isToday ? "text-ink" : "text-ink/50"}`}>{isToday ? "Today" : label}</span>
              <span className="sr-only">{state}</span>
            </li>
          );
        })}
      </ol>

      <p className="mt-3 text-sm font-semibold text-ink/65">
        {data.streak_freezes > 0
          ? `🧊 ${data.streak_freezes} freeze${data.streak_freezes === 1 ? "" : "s"} saved up: a missed day won't break your streak.`
          : "🧊 Every 7 days in a row earns a freeze for a day you miss."}
        {data.best_streak > n ? ` Best: ${data.best_streak}.` : ""}
      </p>
    </section>
  );
}

function TodayCard({ data }: { data: Home }) {
  const t = data.today;
  if (data.subjects.length === 0) {
    return (
      <section className="sticker p-5">
        <p className="font-display text-xl font-extrabold">Pick your first subject</p>
        <p className="mt-1 font-semibold text-ink-soft">Add a subject and its exam date. We&apos;ll plan ten minutes a day from there.</p>
        <Link href="/settings" className="btn btn-primary btn-block mt-4">Add a subject</Link>
      </section>
    );
  }
  if (data.done_today || t.completed) {
    return (
      <section className="sticker flex items-center justify-between gap-3 p-4">
        <div>
          <p className="font-display text-lg font-extrabold">Today&apos;s 10 is done ✓</p>
          <p className="text-sm font-semibold text-ink-soft">Feeling good? You can always do a little more.</p>
        </div>
        <Link href="/today" className="btn btn-block shrink-0 !w-auto">Do more</Link>
      </section>
    );
  }
  const what = t.topic ? `${t.subject}: ${t.topic}` : t.reviews ? `${t.reviews} quick review${t.reviews === 1 ? "" : "s"}` : "Revision";
  return (
    <section className="sticker p-5">
      <p className="text-sm font-bold uppercase tracking-wide text-ink-soft">Today · about {t.minutes} min</p>
      <p className="mt-1 font-display text-xl font-extrabold leading-snug">{what}</p>
      {t.topic && t.reviews > 0 && (
        <p className="mt-0.5 text-sm font-semibold text-ink-soft">plus {t.reviews} review{t.reviews === 1 ? "" : "s"} from earlier</p>
      )}
      <Link href="/today" className="btn btn-primary btn-block btn-lg mt-4">Start today&apos;s 10</Link>
      {data.subjects.filter((x) => x.ready_topics > 0).length > 1 && (
        <p className="mt-2 text-center text-sm font-semibold text-ink-soft">Rather study something else? Pick a subject below.</p>
      )}
    </section>
  );
}

function SubjectAction({ s, isToday, doneToday }: { s: SubjectProgress; isToday: boolean; doneToday: boolean }) {
  if (s.days_to_exam < 0 || s.covered >= s.topics) return null;
  if (s.ready_topics === 0) {
    return (
      <p className="mt-3 rounded-lg bg-paper px-3 py-2 text-sm font-semibold text-ink-soft">
        ⏳ Questions for this subject aren&apos;t ready yet. Your faculty is preparing them.
      </p>
    );
  }
  if (isToday && !doneToday) {
    return <p className="mt-3 text-sm font-bold text-brand">✓ Today&apos;s subject</p>;
  }
  return (
    <Link href={`/today?subject=${encodeURIComponent(s.code)}`} className="btn btn-white btn-block mt-3">
      {doneToday ? "Learn another topic from this" : "Study this today instead"}
    </Link>
  );
}

function SubjectCard({ s, isToday, doneToday }: { s: SubjectProgress; isToday: boolean; doneToday: boolean }) {
  const pace = PACE[s.pace];
  const pct = Math.round(s.coverage * 100);
  return (
    <li className="sticker p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-display text-lg font-extrabold leading-tight">{s.subject}</p>
          <p className="text-sm font-semibold text-ink-soft">{s.code}</p>
        </div>
        <span className={`chip shrink-0 ${pace.cls}`}>{pace.label}</span>
      </div>
      <div className="mt-3 flex items-baseline justify-between text-sm font-bold">
        <span>{s.covered} of {s.topics} topics</span>
        <span className="tabular-nums">{pct}%</span>
      </div>
      <div className="meter mt-1.5" role="progressbar" aria-label={`${s.subject} syllabus covered`}
        aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <span style={{ width: `${Math.max(pct, 3)}%` }} />
      </div>
      <dl className="mt-3 grid grid-cols-3 gap-2 text-center">
        <div className="rounded-lg bg-paper px-2 py-1.5">
          <dt className="text-xs font-bold text-ink-soft">Exam</dt>
          <dd className="font-bold tabular-nums">{s.days_to_exam >= 0 ? `${s.days_to_exam}d` : "Done"}</dd>
        </div>
        <div className="rounded-lg bg-paper px-2 py-1.5">
          <dt className="text-xs font-bold text-ink-soft">Marks</dt>
          <dd className="font-bold tabular-nums">{s.accuracy === null ? "–" : `${Math.round(s.accuracy * 100)}%`}</dd>
        </div>
        <div className="rounded-lg bg-paper px-2 py-1.5">
          <dt className="text-xs font-bold text-ink-soft">Left</dt>
          <dd className="font-bold tabular-nums">{s.topics - s.covered}</dd>
        </div>
      </dl>
      <p className="mt-2 text-xs font-semibold text-ink-soft">{ago(s.last_studied)}</p>
      <SubjectAction s={s} isToday={isToday} doneToday={doneToday} />
    </li>
  );
}

export default function HomePage() {
  const ready = useStudent();
  const [data, setData] = useState<Home | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!ready) return;
    setError("");
    try {
      setData(await api.home());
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
        <p className="font-bold text-ink-soft">{greeting()}{data ? `, ${data.student.split(" ")[0]}` : ""}</p>
        <h1 className="font-display text-3xl font-semibold tracking-tight">How you&apos;re doing</h1>
        <p className="mt-2 border-l-4 border-brand pl-3 font-semibold italic text-ink-soft">{nudge()}</p>
      </header>
      {error && (
        <div className="alert alert-error">
          {error} <button type="button" onClick={load} className="font-bold underline">Try again</button>
        </div>
      )}
      {!data && !error && <Loading label="Getting your day ready…" />}
      {data && (
        <>
          <StreakCard data={data} />
          <TodayCard data={data} />
          {data.subjects.length > 0 && (
            <section aria-labelledby="subjects-h">
              <div className="mb-2 flex items-baseline justify-between">
                <h2 id="subjects-h" className="font-display text-xl font-extrabold">Your subjects</h2>
                <Link href="/progress" className="text-sm font-bold text-brand underline">Details</Link>
              </div>
              <ul className="space-y-3">
                {[...data.subjects]
                  .sort((a, b) => (a.days_to_exam < 0 ? 1 : 0) - (b.days_to_exam < 0 ? 1 : 0) || a.days_to_exam - b.days_to_exam)
                  .map((s) => (
                    <SubjectCard key={s.code} s={s} isToday={s.code === data.today.subject_code}
                      doneToday={data.done_today || data.today.completed} />
                  ))}
              </ul>
            </section>
          )}
        </>
      )}
    </StudentFrame>
  );
}
