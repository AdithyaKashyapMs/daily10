"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { clearFaculty, clearStudent, getFaculty, isStudent } from "@/lib/session";
import { SnappyHead } from "./Snappy";
import { ThemeButton } from "./ThemePicker";

export default function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [role, setRole] = useState<"student" | "faculty" | null>(null);

  // Re-check who is signed in on every route change.
  useEffect(() => {
    setRole(getFaculty() ? "faculty" : isStudent() ? "student" : null);
  }, [pathname]);

  async function signOut() {
    if (getFaculty()) await api.facultyLogout().catch(() => {});
    if (isStudent()) await api.studentLogout().catch(() => {});
    clearFaculty();
    clearStudent();
    setRole(null);
    router.replace("/");
  }

  return (
    <nav className="safe-top sticky top-0 z-40 border-b border-line bg-surface/90 backdrop-blur">
      <div className="flex h-14 items-center justify-between gap-3 px-4 sm:px-6">
        <Link href={role === "faculty" ? "/faculty" : role === "student" ? "/home" : "/"} className="flex items-center gap-2" aria-label="Daily 10 home">
          <SnappyHead size={30} />
          <span className="font-display text-lg font-semibold leading-none">Daily 10</span>
        </Link>
        <div className="flex items-center gap-2 sm:gap-3">
          <ThemeButton />
          {role === "faculty" && (
            <Link href="/faculty" className="btn btn-white btn-sm hidden sm:inline-flex">My courses</Link>
          )}
          {role ? (
            <button onClick={signOut} className="btn btn-white btn-sm">Log out</button>
          ) : (
            <>
              <Link href="/auth/student" className="btn btn-primary btn-sm">Student login</Link>
              <Link href="/auth/faculty" className="btn btn-white btn-sm">Teachers</Link>
            </>
          )}
        </div>
      </div>
    </nav>
  );
}
