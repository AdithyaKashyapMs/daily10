"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Snappy, { type SnappyPose } from "@/components/Snappy";
import Icon from "@/components/Icon";
import { getFaculty, isStudent } from "@/lib/session";

const SCENES: { pose: SnappyPose; block: string; step: string; title: string; text: string }[] = [
  {
    pose: "papers",
    block: "block-sky",
    step: "1",
    title: "Your teacher shares the course",
    text: "Your lecturer or tutor uploads the notes and past papers once and sends you a link. The notes become small daily topics, with questions checked against them.",
  },
  {
    pose: "book",
    block: "block-tomato",
    step: "2",
    title: "You study 10 minutes a day",
    text: "One short topic, five quick questions and one past exam question. A reminder arrives at the time you pick.",
  },
  {
    pose: "celebrate",
    block: "block-mint",
    step: "3",
    title: "Exams come, no panic",
    text: "By exam day you've seen every topic, and the ones you got wrong came back until they stuck.",
  },
];

const FEATURES: { pose: SnappyPose; title: string; text: string; tint: string }[] = [
  {
    pose: "shield",
    title: "From your own notes",
    text: "Every marking point is backed by a quote from your notes, or the question doesn't reach you. Your teacher can fix any of them.",
    tint: "bg-mint-soft",
  },
  {
    pose: "search",
    title: "Comes back before you forget",
    text: "Got it wrong? It's back tomorrow. Got it right? You'll see it in 2, then 4, then 8 days.",
    tint: "bg-sky-soft",
  },
  {
    pose: "fire",
    title: "Missed a day? That's fine",
    text: "Your plan spreads the backlog over the coming days instead of doubling tomorrow.",
    tint: "bg-sun-soft",
  },
];

export default function HomePage() {
  const router = useRouter();
  useEffect(() => {
    // Signed-in users go straight to their own home.
    if (getFaculty()) router.replace("/faculty");
    else if (isStudent()) router.replace("/home");
  }, [router]);

  return (
    <div className="bg-surface">
      <section className="border-b border-line bg-gradient-to-b from-brand-soft/70 to-white">
        <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-14 sm:px-6 md:grid-cols-[1.15fr_1fr] md:py-24">
          <div>
            <span className="chip mb-6 bg-surface">For college courses · school subjects · tuition classes</span>
            <h1 className="font-display text-5xl font-semibold leading-[1.05] tracking-tight sm:text-6xl">
              Ten minutes a day.
              <br />
              <span className="text-brand">No exam panic.</span>
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-ink-soft">
              Most of us study in the last five days before an exam. Daily 10 spreads your whole syllabus across the
              term, in ten-minute sessions built from your own teacher&apos;s notes and past papers.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/auth/student" className="btn btn-primary btn-lg">I&apos;m a student</Link>
              <Link href="/auth/faculty" className="btn btn-white btn-lg">I&apos;m a teacher</Link>
            </div>
          </div>

          {/* A glimpse of a session */}
          <div className="sticker-lg mx-auto w-full max-w-sm p-5">
            <div className="flex items-center justify-between text-xs font-semibold text-muted">
              <span>Today · about 10 minutes</span>
              <span>3/5</span>
            </div>
            <div className="mt-2 flex gap-1">
              {["bg-mint", "bg-mint", "bg-tomato", "bg-line", "bg-line"].map((c, i) => <span key={i} className={`h-1.5 flex-1 rounded-full ${c}`} />)}
            </div>
            <p className="mt-5 text-xs font-semibold text-ink-soft">Operating Systems · Deadlocks</p>
            <p className="mt-1 font-display text-lg font-semibold leading-snug">Which condition does a resource-allocation graph with a cycle not guarantee?</p>
            <div className="mt-4 space-y-2 text-sm">
              <div className="option option-right"><span className="option-letter bg-mint text-white">✓</span>Deadlock, when resources have many instances</div>
              <div className="option"><span className="option-letter">B</span>Mutual exclusion</div>
            </div>
            <div className="mt-4 flex items-center gap-2 rounded-xl bg-plum-soft px-3 py-2 text-sm text-plum">
              <Icon name="sparkle" size={16} /> Doubt? Ask right beside the question
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <h2 className="font-display text-3xl font-semibold tracking-tight">How it works</h2>
        <p className="mt-2 text-ink-soft">Three steps. No all-nighters.</p>
        <div className="mt-10 grid gap-6 md:grid-cols-3">
          {SCENES.map((scene) => (
            <article key={scene.step} className="sticker p-6">
              <div className="flex items-center gap-3">
                <Snappy pose={scene.pose} size={96} />
                <span className="text-sm font-semibold text-muted">Step {scene.step}</span>
              </div>
              <h3 className="mt-5 font-display text-xl font-semibold">{scene.title}</h3>
              <p className="mt-2 leading-relaxed text-ink-soft">{scene.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="border-y border-line bg-paper">
        <div className="mx-auto grid max-w-6xl gap-8 px-4 py-16 sm:px-6 md:grid-cols-3">
          {FEATURES.map((f) => (
            <div key={f.title} className="flex gap-4">
              <Snappy pose={f.pose} size={88} />
              <div>
                <h3 className="font-semibold">{f.title}</h3>
                <p className="mt-1 text-sm leading-relaxed text-ink-soft">{f.text}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <div className="flex flex-col items-start gap-6 rounded-3xl bg-ink px-8 py-12 text-paper md:flex-row md:items-center">
          <div className="flex-1">
            <h2 className="font-display text-3xl font-semibold tracking-tight">Teaching a subject?</h2>
            <p className="mt-2 max-w-xl text-paper/70">
              Lecturer, school teacher or private tutor: upload your notes once and share a link. Every student who joins gets a daily plan.
            </p>
          </div>
          <Link href="/auth/faculty" className="btn btn-lg bg-paper text-ink hover:bg-paper/90">Teacher login</Link>
        </div>
      </section>

      <footer className="mx-auto max-w-6xl px-4 pb-10 text-sm text-muted sm:px-6">Daily 10 · ten minutes a day, built from your teacher&apos;s notes.</footer>
    </div>
  );
}
