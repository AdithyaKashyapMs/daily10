"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, type Profile } from "@/lib/api";
import ExplainStylePicker from "@/components/ExplainStylePicker";
import ThemePicker from "@/components/ThemePicker";
import { clearStudent, useStudent } from "@/lib/session";
import { Loading, StudentFrame } from "@/components/BottomNav";
import PasswordInput from "@/components/PasswordInput";

function SettingsInner() {
  const ready = useStudent();
  const router = useRouter();
  const welcome = useSearchParams()?.get("welcome") === "1";
  const [profile, setProfile] = useState<Profile | null>(null);
  const [invite, setInvite] = useState("");
  const [time, setTime] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [pw, setPw] = useState({ open: false, current: "", next: "", busy: false });

  const load = useCallback(async () => {
    if (!ready) return;
    try {
      const p = await api.profile();
      setProfile(p);
      setTime(p.notify_time);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [ready]);

  useEffect(() => {
    load();
  }, [load]);

  // Accepts the code or the whole link a teacher shared ("https://…/join/AbC123…").
  function openInvite(e: React.FormEvent) {
    e.preventDefault();
    const code = invite.trim().split("/join/").pop()?.split(/[?#/\s]/)[0] ?? "";
    if (code) router.push(`/join/${encodeURIComponent(code)}`);
  }

  async function saveStyle(style: "simple" | "direct") {
    try {
      await api.updateProfile({ explain_style: style });
      setProfile((p) => (p ? { ...p, explain_style: style } : p));
      setSaved(style === "simple" ? "New topics will start with the simple explanation." : "New topics will start with the full notes.");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function saveTime() {
    try {
      await api.updateReminder(time);
      setSaved(`Reminder set for ${time} every day.`);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function setReminders(on: boolean) {
    try {
      await api.updateProfile({ email_reminders: on });
      setProfile((p) => (p ? { ...p, email_reminders: on } : p));
      setSaved(on ? "Reminder emails are on." : "Reminder emails are off.");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function changePassword(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setPw((p) => ({ ...p, busy: true }));
    try {
      await api.changePassword(pw.current, pw.next);
      setPw({ open: false, current: "", next: "", busy: false });
      setSaved("Password changed.");
    } catch (err) {
      setError((err as Error).message);
      setPw((p) => ({ ...p, busy: false }));
    }
  }

  async function logOut(everywhere: boolean) {
    await api.studentLogout(everywhere).catch(() => {});
    clearStudent();
    router.replace("/");
  }

  if (!profile) return error ? <p className="alert alert-error">{error}</p> : <Loading label="Loading…" />;

  return (
    <>
      {welcome && (
        <div className="sticker bg-mint-soft p-4">
          <p className="font-display text-xl font-extrabold">Welcome, {profile.name.split(" ")[0]}! 👋</p>
          <p className="mt-1 font-semibold">On another phone, just log in with {profile.email ?? "your email"} again.</p>
          <p className="mt-1 font-semibold">Next: open the invite link your teacher sent, or paste it below.</p>
        </div>
      )}
      {saved && <p className="alert alert-ok" role="status">{saved}</p>}
      {error && <p className="alert alert-error">{error}</p>}

      <section className="sticker flex flex-col gap-3 p-5">
        <h2 className="font-display text-2xl font-extrabold">My courses</h2>
        {profile.subjects.length === 0 && <p className="font-semibold text-ink-soft">None yet.</p>}
        {profile.subjects.map((s) => (
          <div key={s.code} className="sticker-flat flex items-baseline justify-between gap-3 bg-sky-soft px-3 py-2 font-bold">
            <span>{s.name}</span>
            <span className="shrink-0 text-xs text-ink-soft">
              exam {new Date(s.exam_date + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" })}
              {s.exam_set_by_faculty ? " · set by your teacher" : ""}
            </span>
          </div>
        ))}
        <form onSubmit={openInvite} className="flex flex-col gap-2 pt-1">
          <label htmlFor="invite" className="label">Join a course</label>
          <div className="flex gap-2">
            <input id="invite" value={invite} onChange={(e) => setInvite(e.target.value)} className="input min-w-0 flex-1"
              placeholder="Paste your teacher's link or code" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
            <button type="submit" disabled={!invite.trim()} className="btn btn-primary">Open</button>
          </div>
          <p className="hint">Courses are private: your teacher shares a link to join theirs.</p>
        </form>
      </section>

      <section className="sticker flex flex-col gap-3 p-5">
        <h2 className="font-display text-2xl font-extrabold">How new topics start</h2>
        <ExplainStylePicker value={profile.explain_style} onChange={saveStyle} />
        <p className="hint">You can switch between the two on every card. After a few days, Daily 10 also adjusts to how your answers go.</p>
      </section>

      <section className="sticker flex flex-col gap-3 p-5">
        <h2 className="font-display text-2xl font-extrabold">Appearance</h2>
        <ThemePicker />
        <p className="hint">Dark mode is easier on the eyes for late-night revision.</p>
      </section>

      <section className="sticker flex flex-col gap-3 bg-sun-soft p-5">
        <h2 className="font-display text-2xl font-extrabold">Daily reminder</h2>
        <div className="flex gap-2">
          <input type="time" aria-label="Reminder time" value={time} onChange={(e) => setTime(e.target.value)} className="input flex-1" />
          <button onClick={saveTime} disabled={time === profile.notify_time} className="btn btn-white">Save</button>
        </div>
        <label className="flex cursor-pointer items-center gap-2.5 font-semibold">
          <input type="checkbox" className="h-4 w-4 accent-[var(--brand)]" checked={profile.email_reminders}
            onChange={(e) => setReminders(e.target.checked)} />
          Email me a reminder{profile.email ? ` at ${profile.email}` : ""}
        </label>
        <p className="hint">One short email a day at this time, with what today covers. Never on days you&apos;ve already studied.</p>
      </section>

      <section className="sticker flex flex-col gap-3 p-5">
        <div>
          <p className="font-bold text-ink-soft">Signed in as</p>
          <p className="font-bold">{profile.email ?? profile.name}</p>
        </div>
        {pw.open ? (
          <form onSubmit={changePassword} className="space-y-3">
            <div>
              <label htmlFor="pw-current" className="label">Current password</label>
              <PasswordInput id="pw-current" value={pw.current} onChange={(v) => setPw((p) => ({ ...p, current: v }))} autoComplete="current-password" />
            </div>
            <div>
              <label htmlFor="pw-next" className="label">New password</label>
              <PasswordInput id="pw-next" value={pw.next} onChange={(v) => setPw((p) => ({ ...p, next: v }))} autoComplete="new-password" minLength={8} />
              <p className="hint">At least 8 characters.</p>
            </div>
            <div className="flex gap-2">
              <button type="submit" disabled={pw.busy || !pw.current || pw.next.length < 8} className="btn btn-primary flex-1">
                {pw.busy ? "Saving…" : "Save password"}
              </button>
              <button type="button" onClick={() => setPw({ open: false, current: "", next: "", busy: false })} className="btn btn-white">Cancel</button>
            </div>
          </form>
        ) : (
          <button onClick={() => setPw((p) => ({ ...p, open: true }))} className="btn btn-white btn-block">Change password</button>
        )}
        <button onClick={() => logOut(false)} className="btn btn-white btn-block">Log out</button>
        <button onClick={() => logOut(true)} className="text-sm font-bold text-ink-soft underline">Log out on all my devices</button>
      </section>
    </>
  );
}

export default function Settings() {
  return (
    <StudentFrame>
      <h1 className="font-display text-3xl font-semibold tracking-tight">Me</h1>
      <Suspense fallback={<Loading label="Loading…" />}>
        <SettingsInner />
      </Suspense>
    </StudentFrame>
  );
}
