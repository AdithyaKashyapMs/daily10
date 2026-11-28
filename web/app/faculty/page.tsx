"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, type Subject } from "@/lib/api";
import { useFaculty } from "@/lib/session";
import FacultyShell from "@/components/FacultyShell";
import Snappy from "@/components/Snappy";

const BLOCKS = ["block-sky", "block-tomato", "block-mint", "block-plum", "block-sun"];

export default function FacultyHome() {
  const me = useFaculty();
  const router = useRouter();
  const [subjects, setSubjects] = useState<Subject[] | null>(null);
  const [form, setForm] = useState({ code: "", name: "", exam_date: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setSubjects(await api.subjects());
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!me) return;
    setBusy(true);
    setError("");
    try {
      const made = await api.createSubject({ ...form, exam_date: form.exam_date || null });
      setForm({ code: "", name: "", exam_date: "" });
      router.push(`/faculty/${made.code}/upload`);   // next step: add the notes
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <FacultyShell>
      <h1 className="font-display text-3xl font-semibold tracking-tight">Hi, {me?.name.split(" ").slice(0, 2).join(" ") ?? "…"}</h1>
      <p className="mt-1 font-semibold text-ink-soft">Your courses. Upload notes, share the invite link, and every student who joins gets a daily plan.</p>
      {error && <p className="alert alert-error mt-4">{error}</p>}

      <div className="mt-6 grid gap-6 sm:grid-cols-2 xl:grid-cols-3">
        {subjects?.map((s, i) => (
          <Link key={s.code} href={`/faculty/${s.code}`} className="sticker-lg block overflow-hidden transition hover:-translate-x-0.5 hover:-translate-y-0.5">
            <div className={`${BLOCKS[i % BLOCKS.length]} flex items-end justify-between border-b border-line px-5 pt-4`}>
              <span className="chip mb-4 bg-surface text-ink">{s.code}</span>
              <Snappy pose={i % 2 ? "pencil" : "book"} size={80} bob={false} />
            </div>
            <div className="p-5">
              <h2 className="font-display text-2xl font-extrabold leading-tight">{s.name}</h2>
              <p className="mt-1 font-semibold text-ink-soft">
                {s.topics} topic{s.topics === 1 ? "" : "s"}{s.exam_date ? ` · exam ${new Date(s.exam_date + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" })}` : ""}
              </p>
            </div>
          </Link>
        ))}

        <form onSubmit={create} className="sticker-lg flex flex-col gap-3 border-dashed bg-sun-soft p-5">
          <h2 className="font-display text-2xl font-extrabold">➕ New course</h2>
          <div>
            <label htmlFor="n-name" className="label">Name</label>
            <input id="n-name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required minLength={2} className="input" placeholder="Class 8 Maths, or Database Systems" />
          </div>
          <div>
            <label htmlFor="n-code" className="label">Short code (optional)</label>
            <input id="n-code" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} maxLength={32} className="input" placeholder="e.g. 21CS53" />
            <p className="hint">Leave it empty and one is made for you.</p>
          </div>
          <div>
            <label htmlFor="n-exam" className="label">Exam date (optional)</label>
            <input id="n-exam" type="date" value={form.exam_date} onChange={(e) => setForm({ ...form, exam_date: e.target.value })} className="input" />
            <p className="hint">Set it once and every student&apos;s plan follows it. You can change it later.</p>
          </div>
          <button type="submit" disabled={busy || !me} className="btn btn-primary">{busy ? "Creating…" : "Create course"}</button>
        </form>
      </div>
    </FacultyShell>
  );
}
