"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Icon, { type IconName } from "@/components/Icon";
import { openDoubts } from "@/lib/studyContext";

type Tab = { href: string; label: string; short?: string; icon: IconName; ask?: boolean };

// Phones have room for five tabs, so notes and exam answers share one "Library" tab there,
// and Progress is reached from Home (which shows the same numbers, briefly).
const PHONE_TABS: (Tab & { match: string[] })[] = [
  { href: "/home", label: "Home", icon: "home", match: ["/home", "/progress"] },
  { href: "/today", label: "Today", icon: "today", match: ["/today"] },
  { href: "/notes", label: "Library", icon: "library", match: ["/notes", "/papers"] },
  { href: "/assistant", label: "Ask", icon: "chat", ask: true, match: ["/assistant"] },
  { href: "/settings", label: "Me", icon: "me", match: ["/settings"] },
];

const TABS: Tab[] = [
  { href: "/home", label: "Home", icon: "home" },
  { href: "/today", label: "Today", icon: "today" },
  { href: "/notes", label: "Notes", icon: "library" },
  { href: "/papers", label: "Exam answers", icon: "papers" },
  { href: "/assistant", label: "Ask", icon: "chat", ask: true },
  { href: "/progress", label: "Progress", icon: "progress" },
  { href: "/settings", label: "Me", icon: "me" },
];

/** Phone tab bar. "Ask" opens the doubts panel over the current page instead of leaving it. */
export function BottomNav() {
  const path = usePathname();
  const onChatPage = path?.startsWith("/assistant");
  return (
    <nav className="safe-bottom sticky bottom-0 z-30 border-t border-line bg-surface/95 backdrop-blur md:hidden">
      <ul className="mx-auto grid max-w-md grid-cols-5">
        {PHONE_TABS.map((t) => {
          const active = t.match.some((m) => path?.startsWith(m));
          const cls = `flex w-full flex-col items-center gap-0.5 pb-1 pt-2 text-[11px] font-semibold ${active ? "text-brand" : "text-muted"}`;
          return (
            <li key={t.href}>
              {t.ask && !onChatPage ? (
                <button type="button" onClick={() => openDoubts()} className={cls}>
                  <Icon name={t.icon} size={22} /> {t.label}
                </button>
              ) : (
                <Link href={t.href} aria-current={active ? "page" : undefined} className={cls}>
                  <Icon name={t.icon} size={22} strokeWidth={active ? 2.1 : 1.75} /> {t.short ?? t.label}
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** Desktop side navigation for students. */
export function StudentSideNav() {
  const path = usePathname();
  return (
    <aside className="hidden w-56 shrink-0 border-r border-line bg-surface md:block">
      <nav className="sticky top-14 flex flex-col gap-1 p-3">
        {TABS.filter((t) => !t.ask).map((t) => {
          const active = path?.startsWith(t.href);
          return (
            <Link key={t.href} href={t.href} aria-current={active ? "page" : undefined}
              className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-semibold ${active ? "bg-brand-soft text-brand-strong" : "text-ink-soft hover:bg-paper hover:text-ink"}`}>
              <Icon name={t.icon} size={18} /> {t.label}
            </Link>
          );
        })}
        <div className="my-2 border-t border-line" />
        <button type="button" onClick={() => openDoubts()}
          className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-semibold text-ink-soft hover:bg-paper hover:text-ink">
          <Icon name="sparkle" size={18} className="text-plum" /> Ask a doubt
        </button>
        <Link href="/assistant" className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-semibold ${path?.startsWith("/assistant") ? "bg-brand-soft text-brand-strong" : "text-ink-soft hover:bg-paper hover:text-ink"}`}>
          <Icon name="history" size={18} /> All chats
        </Link>
      </nav>
    </aside>
  );
}

/** Page frame for student screens: side nav on desktop, a focused column, tab bar on phones. */
export function StudentFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="student-shell flex min-h-[calc(100dvh-56px)]">
      <StudentSideNav />
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-4 px-4 py-6 md:py-10">{children}</div>
        <BottomNav />
      </div>
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-3 py-16 text-sm text-ink-soft" role="status">
      <span className="h-7 w-7 animate-spin rounded-full border border-line border-t-brand" />
      {label}
    </div>
  );
}

/** On phones, Notes and Exam answers share a tab: this switches between them. */
export function LibrarySwitch({ active }: { active: "notes" | "papers" }) {
  return (
    <div className="flex gap-1.5 md:hidden" role="tablist" aria-label="Library">
      <Link href="/notes" role="tab" aria-selected={active === "notes"} className="tab">Notes</Link>
      <Link href="/papers" role="tab" aria-selected={active === "papers"} className="tab">Exam answers</Link>
    </div>
  );
}
