"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { setFaculty } from "@/lib/session";
import AuthShell from "@/components/AuthShell";

export default function FacultyLogin() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [form, setForm] = useState({ name: "", email: "", password: "", department: "", invite_code: "" });
  // A sign-up code is asked for only if the institution running this server set one.
  const [codeRequired, setCodeRequired] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    api.signupInfo().then((r) => setCodeRequired(r.code_required)).catch(() => {});
  }, []);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = mode === "login" ? await api.facultyLogin(form.email, form.password) : await api.facultyRegister(form);
      setFaculty(res.faculty);
      router.replace("/faculty");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthShell
      block="block-sky"
      pose="papers"
      bubble={mode === "login" ? "Got new notes for me?" : "Welcome, teacher!"}
      tagline="Upload your notes once. Share a link, and every student gets a daily plan."
      title={mode === "login" ? "Teacher login" : "Create a teacher account"}
      subtitle="For college lecturers, school teachers and private tutors."
    >
      <div className="mb-5 flex gap-2" role="tablist">
        <button role="tab" aria-selected={mode === "login"} onClick={() => setMode("login")} className="tab">Log in</button>
        <button role="tab" aria-selected={mode === "register"} onClick={() => setMode("register")} className="tab">New account</button>
      </div>
      {error && <p className="alert alert-error mb-4" role="alert">{error}</p>}
      <form onSubmit={submit} className="space-y-4">
        {mode === "register" && (
          <div>
            <label htmlFor="f-name" className="label">Your name</label>
            <input id="f-name" value={form.name} onChange={set("name")} required className="input" placeholder="Meera Rao" />
            <p className="hint">Students see this on your invite link.</p>
          </div>
        )}
        <div>
          <label htmlFor="f-email" className="label">Email</label>
          <input id="f-email" type="email" autoComplete="email" value={form.email} onChange={set("email")} required className="input" placeholder="you@example.com" />
        </div>
        <div>
          <label htmlFor="f-password" className="label">Password</label>
          <input id="f-password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={form.password} onChange={set("password")} required minLength={mode === "register" ? 10 : undefined} className="input" />
          {mode === "register" && <p className="hint">At least 10 characters. A short phrase is easiest to remember.</p>}
        </div>
        {mode === "register" && codeRequired && (
          <div>
            <label htmlFor="f-invite" className="label">Teacher sign-up code</label>
            <input id="f-invite" value={form.invite_code} onChange={set("invite_code")} required className="input" />
            <p className="hint">Whoever runs Daily 10 for your institution shares this.</p>
          </div>
        )}
        <button type="submit" disabled={loading} className="btn btn-sky btn-block btn-lg">
          {loading ? "One moment…" : mode === "login" ? "Log in" : "Create account"}
        </button>
      </form>
      <p className="mt-5 text-center font-semibold text-ink-soft">
        Student?{" "}
        <Link href="/auth/student" className="font-extrabold text-brand underline decoration-2 underline-offset-2">Student login</Link>
      </p>
    </AuthShell>
  );
}
