"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useFaculty } from "@/lib/session";
import FacultyShell from "@/components/FacultyShell";
import PasswordInput from "@/components/PasswordInput";
import ThemePicker from "@/components/ThemePicker";

export default function FacultyAccount() {
  const me = useFaculty();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      await api.changeFacultyPassword(current, next);
      setCurrent("");
      setNext("");
      setMsg({ ok: true, text: "Password changed. Your other devices have been signed out." });
    } catch (err) {
      setMsg({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <FacultyShell>
      <h1 className="font-display text-3xl font-semibold tracking-tight">My account</h1>
      {me && <p className="mt-1 text-ink-soft">{me.name} · {me.email}</p>}

      <div className="mt-6 grid max-w-3xl gap-5 md:grid-cols-2">
        <form onSubmit={save} className="sticker flex flex-col gap-3 p-5">
          <h2 className="font-semibold">Change password</h2>
          {msg && <p className={`alert ${msg.ok ? "alert-ok" : "alert-error"}`}>{msg.text}</p>}
          <div>
            <label htmlFor="cur" className="label">Current password</label>
            <PasswordInput id="cur" value={current} onChange={setCurrent} autoComplete="current-password" />
          </div>
          <div>
            <label htmlFor="new" className="label">New password</label>
            <PasswordInput id="new" value={next} onChange={setNext} autoComplete="new-password" minLength={10} />
            <p className="hint">At least 10 characters.</p>
          </div>
          <button type="submit" disabled={busy || !current || next.length < 10} className="btn btn-primary">{busy ? "Saving…" : "Save password"}</button>
        </form>

        <section className="sticker flex flex-col gap-3 p-5">
          <h2 className="font-semibold">Appearance</h2>
          <ThemePicker />
        </section>
      </div>
    </FacultyShell>
  );
}
