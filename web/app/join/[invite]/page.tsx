"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type CourseInvite } from "@/lib/api";
import { isStudent } from "@/lib/session";
import AuthShell from "@/components/AuthShell";

function inDays(n: number) {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
}

// Where an invite link lands. Public: it shows the course and its teacher, then the student
// signs in (or signs up) and comes straight back here to join. Courses can't be found any other way.
export default function JoinCourse() {
  const { invite } = useParams<{ invite: string }>();
  const router = useRouter();
  const [course, setCourse] = useState<CourseInvite | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [exam, setExam] = useState(inDays(60));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setSignedIn(isStudent());
    api.joinInfo(invite).then(setCourse).catch((e) => setError((e as Error).message));
  }, [invite]);

  async function join() {
    setBusy(true);
    setError("");
    try {
      await api.join(invite, course?.exam_date ? undefined : exam);
      router.replace("/home");
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  const next = encodeURIComponent(`/join/${invite}`);
  return (
    <AuthShell
      block="block-mint"
      pose="wave"
      bubble={course?.teacher ? `${course.teacher} invited you!` : "You've been invited!"}
      tagline="Ten minutes a day, written practice, and answers marked point by point."
      title={course ? `Join ${course.name}` : error ? "Invite link not valid" : "Opening your invite…"}
      subtitle={course && (
        <>
          {course.teacher ? <>Taught by {course.teacher}</> : null}
          {course.topics ? <> · {course.topics} topic{course.topics === 1 ? "" : "s"}</> : null}
        </>
      )}
    >
      {error && <p className="alert alert-error mb-4" role="alert">{error}</p>}
      {course && (
        signedIn ? (
          <div className="space-y-4">
            {course.exam_date ? (
              <p className="font-semibold">
                Exam on {new Date(course.exam_date + "T00:00:00").toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })}.
                Your daily plan is built around it.
              </p>
            ) : (
              <div>
                <label htmlFor="exam" className="label">When is your exam (or test)?</label>
                <input id="exam" type="date" min={inDays(1)} value={exam} onChange={(e) => setExam(e.target.value)} className="input" />
                <p className="hint">Your daily plan is built around this date. You can change it later.</p>
              </div>
            )}
            <button onClick={join} disabled={busy} className="btn btn-primary btn-block btn-lg">
              {busy ? "Joining…" : `Join ${course.name}`}
            </button>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="font-semibold">Sign in or create a free account to join. You&apos;ll come straight back here.</p>
            <Link href={`/auth/student?mode=register&next=${next}`} className="btn btn-primary btn-block btn-lg">Create an account</Link>
            <Link href={`/auth/student?next=${next}`} className="btn btn-white btn-block">I already have an account</Link>
          </div>
        )
      )}
    </AuthShell>
  );
}
