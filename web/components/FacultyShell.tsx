"use client";

import Sidebar from "./Sidebar";
import { useFaculty } from "@/lib/session";

/** Sidebar + content column for faculty pages; subject pages get subject-specific links. */
export default function FacultyShell({ subject, children }: { subject?: string; children: React.ReactNode }) {
  const me = useFaculty();
  const common = [
    { href: "/faculty", label: "My courses" },
    { href: "/faculty/assistant", label: "✨ Copilot" },
  ];
  const subjectLinks = subject
    ? [
        { href: `/faculty/${subject}/class`, label: "Class: what needs you" },
        { href: `/faculty/${subject}`, label: "Topics & invite" },
        { href: `/faculty/${subject}/upload`, label: "Upload & generate" },
        { href: `/faculty/${subject}/review`, label: "Review questions" },
      ]
    : [];
  const links = [
    ...common,
    ...subjectLinks,
    { href: "/faculty/account", label: "My account" },
  ];
  return (
    <div className="flex min-h-[calc(100dvh-56px)] flex-col md:flex-row">
      <Sidebar links={links} />
      <div className="min-w-0 flex-1 px-4 py-8 sm:px-8">
        {children}
      </div>
    </div>
  );
}
