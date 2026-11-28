"use client";

import { useEffect, useState } from "react";
import { api, type Invite } from "@/lib/api";

// The course's join link. Courses are private: this link is the only way a student gets in, so
// it sits at the top of the course. Resetting it stops old copies working (students already in stay).
export default function InviteCard({ code }: { code: string }) {
  const [invite, setInvite] = useState<Invite | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.invite(code).then(setInvite).catch((e) => setError((e as Error).message));
  }, [code]);

  // The API builds the link from STUDY_APP_URL; on this device, the address bar is the truth.
  const url = invite ? `${window.location.origin}/join/${invite.invite_code}` : "";

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Couldn't copy. Select the link and copy it yourself.");
    }
  }

  async function reset() {
    if (!confirm("Make a new link? The old one stops working. Students who already joined stay in.")) return;
    try {
      setInvite(await api.resetInvite(code));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <section className="sticker mt-6 flex flex-col gap-3 bg-mint-soft p-4">
      <div>
        <h2 className="font-semibold">Invite students</h2>
        <p className="hint">Share this link on WhatsApp, by email or in class. Anyone with it can join this course.</p>
      </div>
      {error && <p className="alert alert-error">{error}</p>}
      {invite && (
        <div className="flex flex-wrap gap-2">
          <input readOnly value={url} onFocus={(e) => e.target.select()} aria-label="Invite link" className="input min-w-0 flex-1 font-mono text-sm" />
          <button onClick={copy} className="btn btn-primary">{copied ? "Copied ✓" : "Copy link"}</button>
          <button onClick={reset} className="btn btn-white">New link</button>
        </div>
      )}
      {invite && <p className="hint">Or students can type the code <span className="font-mono font-bold">{invite.invite_code}</span> in the app.</p>}
    </section>
  );
}
