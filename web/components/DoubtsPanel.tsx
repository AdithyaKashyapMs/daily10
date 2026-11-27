"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { isStudent } from "@/lib/session";
import { ASK_EVENT, useStudyContext } from "@/lib/studyContext";
import Chat from "@/components/chat/Chat";
import Icon from "@/components/Icon";

// Pages where the panel is available. The full-screen chat (/assistant) doesn't need it.
const STUDENT_PAGES = ["/home", "/today", "/progress", "/settings", "/papers", "/notes"];

/**
 * "Ask a doubt": a chat that slides in from the right on student pages. It lives in the root
 * layout, so the conversation survives moving between pages, and it knows what's on screen.
 * Wide screens dock it beside the page; phones get it as a full-height sheet.
 */
export default function DoubtsPanel() {
  const path = usePathname() ?? "";
  const context = useStudyContext();
  const [student, setStudent] = useState(false);
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false); // keep the chat once opened, so closing doesn't lose it
  const [name, setName] = useState("there");
  const [ask, setAsk] = useState<{ text: string; n: number } | null>(null);
  const here = STUDENT_PAGES.some((p) => path.startsWith(p));

  useEffect(() => {
    setStudent(isStudent());
  }, [path]);

  useEffect(() => {
    if (student && mounted) api.profile().then((p) => setName(p.name || "there")).catch(() => {});
  }, [student, mounted]);

  useEffect(() => {
    function onAsk(e: Event) {
      const prompt = (e as CustomEvent<{ prompt?: string }>).detail?.prompt;
      setMounted(true);
      setOpen(true);
      if (prompt) setAsk((a) => ({ text: prompt, n: (a?.n ?? 0) + 1 }));
    }
    window.addEventListener(ASK_EVENT, onAsk);
    return () => window.removeEventListener(ASK_EVENT, onAsk);
  }, []);

  const visible = student && here && open;
  useEffect(() => {
    document.documentElement.dataset.dock = visible ? "open" : "";
    if (!visible) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [visible]);

  if (!student || !here) return null;

  return (
    <>
      {!open && (
        <button
          type="button"
          onClick={() => { setMounted(true); setOpen(true); }}
          className="fixed bottom-6 right-6 z-40 hidden items-center gap-2 rounded-full bg-ink px-4 py-3 text-sm font-semibold text-paper shadow-lg transition hover:opacity-90 md:inline-flex"
        >
          <Icon name="sparkle" size={18} /> Ask a doubt
        </button>
      )}

      {mounted && (
        <aside
          aria-label="Ask a doubt"
          aria-hidden={!open}
          className={`fixed inset-x-0 bottom-0 top-0 z-50 flex flex-col border-l border-line bg-surface shadow-2xl transition-transform duration-200 lg:left-auto lg:top-14 lg:z-30 lg:w-[var(--dock-width)] lg:shadow-none ${open ? "translate-x-0" : "pointer-events-none translate-x-full"}`}
        >
          <header className="safe-top flex shrink-0 items-center gap-2 border-b border-line px-4 py-3">
            <span className="grid h-8 w-8 place-items-center rounded-full bg-plum-soft text-plum"><Icon name="sparkle" size={17} /></span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold leading-tight">Ask a doubt</p>
              <p className="truncate text-xs text-ink-soft">{context ? `Looking at: ${context.topic}` : "Answers from your college's notes"}</p>
            </div>
            <Link href="/assistant" onClick={() => setOpen(false)} className="rounded-lg p-2 text-ink-soft hover:bg-paper" aria-label="Open full screen" title="Full screen">
              <Icon name="expand" size={17} />
            </Link>
            <button type="button" onClick={() => setOpen(false)} className="rounded-lg p-2 text-ink-soft hover:bg-paper" aria-label="Close">
              <Icon name="close" size={18} />
            </button>
          </header>
          <div className="flex min-h-0 flex-1 flex-col px-4 pb-2 pt-3">
            <Chat role="student" name={name} compact embedded context={context} ask={ask} />
          </div>
        </aside>
      )}
    </>
  );
}
