"use client";

// What a student has on screen right now (topic, question), so the doubts panel can answer
// "why is this wrong?" without the student retyping it. Pages set it; the panel reads it.

import { useSyncExternalStore } from "react";

export type StudyContext = {
  subject: string;
  topic: string;
  /** The question on screen, if any. */
  question?: string;
  /** null while the question is unanswered. */
  correct?: boolean | null;
  chosen?: string;
  rightAnswer?: string;
  /** A written question: its marks, the student's answer (if shared) and whether it was marked. */
  written?: { marks: number; mine: string; revealed: boolean };
};

let current: StudyContext | null = null;
const listeners = new Set<() => void>();

export function setStudyContext(c: StudyContext | null) {
  if (JSON.stringify(c) === JSON.stringify(current)) return;
  current = c;
  listeners.forEach((f) => f());
}

export function useStudyContext(): StudyContext | null {
  return useSyncExternalStore(
    (f) => {
      listeners.add(f);
      return () => listeners.delete(f);
    },
    () => current,
    () => null,
  );
}

export const ASK_EVENT = "daily10:ask";

/** Open the doubts panel, optionally sending a message straight away. */
export function openDoubts(prompt?: string) {
  window.dispatchEvent(new CustomEvent(ASK_EVENT, { detail: { prompt } }));
}

const clip = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

/** The note appended to a message so the assistant knows what the student is looking at. */
export function contextNote(c: StudyContext): string {
  const parts = [`${c.subject}`, `topic "${clip(c.topic, 120)}"`];
  if (c.question && c.written) {
    parts.push(`past exam question (${c.written.marks} marks): "${clip(c.question, 400)}"`);
    parts.push(c.written.mine.trim() ? `my answer: "${clip(c.written.mine.trim(), 1800)}"` : "I haven't written my answer yet");
    if (!c.written.revealed) parts.push("I haven't seen the model answer, so guide me rather than writing the whole answer");
  } else if (c.question) {
    parts.push(`written question: "${clip(c.question, 400)}"`);
    if (c.correct == null) parts.push("I haven't written my answer yet, so give me a hint, not the answer");
    else parts.push(`my answer was marked ${c.correct ? "well" : "low"}: ${clip(c.rightAnswer ?? "", 400)}`);
  }
  return `\n\n[On screen: ${parts.join(" · ")}]`;
}

const NOTE = /\n\n\[On screen: ([\s\S]*)\]$/;

/** Split a stored message into what the student typed and a short label for its context. */
export function splitContext(message: string): { text: string; about: string | null } {
  const m = message.match(NOTE);
  if (!m) return { text: message, about: null };
  const topic = m[1].match(/topic "([^"]*)"/)?.[1];
  return { text: message.slice(0, m.index), about: topic ?? m[1].split(" · ")[0] };
}

/** One-tap doubts that fit what's on screen. */
export function contextPrompts(c: StudyContext | null): string[] {
  if (!c) return [];
  if (c.written) {
    return c.written.mine.trim()
      ? ["Check my answer and tell me what I missed", "How would an examiner mark my answer?", "Give me a mnemonic for this"]
      : ["How should I structure this answer?", "Which diagram should I draw?", "Give me a mnemonic for this"];
  }
  if (c.question && c.correct == null) return ["Give me a hint", "Explain the idea this question is testing", "Explain this topic simply"];
  if (c.question && c.correct === false) return ["Which points did I miss, and how do I remember them?", "Explain it another way, step by step", "Give me a similar question to practise"];
  if (c.question) return ["How could I write this for full marks?", "Give me a mnemonic for this", "Quiz me on this topic"];
  return ["Explain this topic simply", "Give me a real-world example", "What should I remember for the exam?", "Quiz me on this topic"];
}
