"use client";

import { useParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, type GenerateStats } from "@/lib/api";
import { useFaculty } from "@/lib/session";
import FacultyShell from "@/components/FacultyShell";
import Snappy from "@/components/Snappy";

const NOTE_TYPES = ".pdf,.docx,.pptx,.txt,.html,.png,.jpg,.jpeg,.webp,image/*";
const isImage = (f: File) => f.type.startsWith("image/") || /\.(png|jpe?g|webp|gif|bmp|tiff?|heic)$/i.test(f.name);

function DropZone({ label, hint, multiple, onFiles, tint }: { label: string; hint: string; multiple: boolean; onFiles: (f: File[]) => void; tint: string }) {
  const [dragging, setDragging] = useState(false);
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => { e.preventDefault(); setDragging(false); onFiles(Array.from(e.dataTransfer.files)); }}
      className={`sticker-lg flex flex-col items-center gap-2 border-dashed p-6 text-center transition-colors ${dragging ? "bg-sky-soft" : tint}`}
    >
      <Snappy pose="papers" size={100} bob={false} />
      <span className="font-display text-xl font-extrabold">{label}</span>
      <span className="text-sm font-semibold text-ink-soft">{hint}</span>
      <div className="mt-1 flex flex-wrap justify-center gap-2">
        <label className="btn btn-white btn-sm cursor-pointer">
          Choose files
          <input type="file" accept={NOTE_TYPES} multiple={multiple} className="sr-only" onChange={(e) => { onFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
        </label>
        <label className="btn btn-white btn-sm cursor-pointer sm:hidden">
          Take a photo
          <input type="file" accept="image/*" capture="environment" className="sr-only" onChange={(e) => { onFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
        </label>
      </div>
      <span className="hidden text-xs text-muted sm:block">or paste a screenshot here with ⌘/Ctrl + V</span>
    </div>
  );
}

/** Chosen files; images show a thumbnail and can be reordered, since they are read as pages in order. */
function FileList({ files, onChange }: { files: File[]; onChange: (f: File[]) => void }) {
  const urls = useMemo(() => files.map((f) => (isImage(f) && !/heic$/i.test(f.name) ? URL.createObjectURL(f) : null)), [files]);
  useEffect(() => () => urls.forEach((u) => u && URL.revokeObjectURL(u)), [urls]);
  const move = (i: number, d: number) => {
    const next = [...files];
    [next[i], next[i + d]] = [next[i + d], next[i]];
    onChange(next);
  };
  const images = files.filter(isImage).length;
  if (!files.length) return null;
  return (
    <div>
      <ul className="space-y-1.5">
        {files.map((f, i) => (
          <li key={`${f.name}-${i}`} className="sticker-flat flex items-center gap-2 px-2 py-1.5 text-sm font-semibold">
            {urls[i] ? <img src={urls[i]!} alt="" className="h-10 w-10 shrink-0 rounded-md border border-line object-cover" /> : <span className="grid h-10 w-10 shrink-0 place-items-center rounded-md bg-paper text-xs text-muted">{f.name.split(".").pop()?.toUpperCase()}</span>}
            <span className="min-w-0 flex-1 truncate">{images > 1 && isImage(f) ? <span className="mr-1 text-muted">p{files.slice(0, i + 1).filter(isImage).length}</span> : null}{f.name}</span>
            <button onClick={() => move(i, -1)} disabled={i === 0} aria-label={`Move ${f.name} up`} className="px-1 text-ink-soft disabled:opacity-30">↑</button>
            <button onClick={() => move(i, 1)} disabled={i === files.length - 1} aria-label={`Move ${f.name} down`} className="px-1 text-ink-soft disabled:opacity-30">↓</button>
            <button onClick={() => onChange(files.filter((_, j) => j !== i))} aria-label={`Remove ${f.name}`} className="px-1 text-tomato">✕</button>
          </li>
        ))}
      </ul>
      {images > 0 && (
        <p className="hint">
          {images > 1 ? `The ${images} images are read as one document, in this order. ` : ""}
          Photos and screenshots are read by AI (about 5 seconds each), diagrams included. Check the topics afterwards.
        </p>
      )}
    </div>
  );
}

export default function UploadPage() {
  const me = useFaculty();
  const { code } = useParams<{ code: string }>();
  const [notes, setNotes] = useState<File[]>([]);
  const [paper, setPaper] = useState<File[]>([]);
  const [syllabus, setSyllabus] = useState<File[]>([]);
  const [replace, setReplace] = useState(false);
  // Where a pasted screenshot goes: the last section the pointer was over (notes by default).
  const pasteTo = useRef<"notes" | "paper" | "syllabus">("notes");

  useEffect(() => {
    function onPaste(e: ClipboardEvent) {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA")) return;
      const imgs = Array.from(e.clipboardData?.files ?? []).filter((f) => f.type.startsWith("image/"));
      if (!imgs.length) return;
      e.preventDefault();
      const stamp = new Date().toTimeString().slice(0, 8).replace(/:/g, "");
      const named = imgs.map((f, i) => new File([f], `screenshot-${stamp}${imgs.length > 1 ? `-${i + 1}` : ""}.png`, { type: f.type }));
      if (pasteTo.current === "paper") setPaper((p) => [...p, ...named]);
      else if (pasteTo.current === "syllabus") setSyllabus((p) => [...p, ...named]);
      else setNotes((n) => [...n, ...named]);
    }
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, []);
  const [year, setYear] = useState("");
  const [limit, setLimit] = useState(5);
  const [busy, setBusy] = useState<"" | "notes" | "paper" | "syllabus" | "generate">("");
  const [msg, setMsg] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [stats, setStats] = useState<GenerateStats | null>(null);

  async function run(kind: "notes" | "paper" | "syllabus" | "generate", fn: () => Promise<string>) {
    setBusy(kind);
    setMsg(null);
    try {
      setMsg({ kind: "ok", text: await fn() });
    } catch (e) {
      setMsg({ kind: "error", text: (e as Error).message });
    } finally {
      setBusy("");
    }
  }

  return (
    <FacultyShell subject={code}>
      <h1 className="font-display text-3xl font-semibold tracking-tight">Upload & generate</h1>
      <p className="mt-1 font-semibold text-ink-soft">Notes become daily topics. Past papers tell students which topics are asked most.</p>
      {msg && <p className={`alert mt-4 ${msg.kind === "ok" ? "alert-ok" : "alert-error"}`} role="status">{msg.text}</p>}

      <section className="sticker mt-6 flex flex-col gap-3 p-5" onPointerEnter={() => (pasteTo.current = "syllabus")}>
        <div>
          <h2 className="font-display text-2xl font-extrabold">No notes? Start from the syllabus</h2>
          <p className="font-semibold text-ink-soft">
            Each item in the syllabus becomes a daily topic, unit by unit. When you press Generate, the AI writes study
            notes for every topic that has none, then the questions. Students see that those notes were written by AI, and their
            questions go live only after a second AI model agrees with them.
          </p>
        </div>
        <DropZone label="Drop the syllabus here" hint="PDF, Word, photos or screenshots of the syllabus pages" multiple tint="bg-mint-soft"
          onFiles={(f) => setSyllabus((prev) => [...prev, ...f])} />
        <FileList files={syllabus} onChange={setSyllabus} />
        <label className="flex items-center gap-2.5 font-semibold">
          <input type="checkbox" className="h-4 w-4 accent-[var(--brand)]" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
          Replace this course&apos;s current topics (only while no student has practised them)
        </label>
        <button
          disabled={!me || !syllabus.length || !!busy}
          onClick={() => run("syllabus", async () => {
            const r = await api.uploadSyllabus(code, syllabus, replace);
            setSyllabus([]);
            return `Read ${r.units} units into ${r.topics_added} daily topics. Next: Generate below.`;
          })}
          className="btn btn-mint self-start"
        >
          {busy === "syllabus" ? "Reading the syllabus…" : "Make daily topics from the syllabus"}
        </button>
      </section>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section className="flex flex-col gap-3" onPointerEnter={() => (pasteTo.current = "notes")}>
          <h2 className="font-display text-2xl font-extrabold">1 · Lecture notes</h2>
          <DropZone label="Drop notes here" hint="PDF (scanned too), Word, PowerPoint, text, photos or screenshots · in syllabus order" multiple tint="bg-sun-soft" onFiles={(f) => setNotes((prev) => [...prev, ...f])} />
          <FileList files={notes} onChange={setNotes} />
          <button
            disabled={!me || !notes.length || !!busy}
            onClick={() => run("notes", async () => {
              const r = await api.uploadNotes(code, notes);
              setNotes([]);
              return `Added ${r.topics_added} daily topics.`;
            })}
            className="btn btn-primary"
          >
            {busy === "notes" ? (notes.some(isImage) ? "Reading pages… (about 5 s per image)" : "Reading notes…") : `Add ${notes.length || ""} file${notes.length === 1 ? "" : "s"}`}
          </button>
        </section>

        <section className="flex flex-col gap-3" onPointerEnter={() => (pasteTo.current = "paper")}>
          <h2 className="font-display text-2xl font-extrabold">2 · Past exam papers</h2>
          <DropZone label="Drop one paper here" hint="A PDF or Word file, or photos/screenshots of its pages · year read from the file name" multiple tint="bg-plum-soft"
            onFiles={(f) => setPaper((prev) => (f.every(isImage) && prev.every(isImage) ? [...prev, ...f] : f.slice(0, 1)))} />
          <FileList files={paper} onChange={setPaper} />
          <div>
            <label htmlFor="p-year" className="label">Year (optional)</label>
            <input id="p-year" inputMode="numeric" value={year} onChange={(e) => setYear(e.target.value.replace(/\D/g, "").slice(0, 4))} className="input" placeholder="2024" />
          </div>
          <button
            disabled={!me || !paper.length || !!busy}
            onClick={() => run("paper", async () => {
              const r = await api.uploadPaper(code, paper, year ? Number(year) : undefined);
              setPaper([]);
              return `Found ${r.questions_found} questions and matched them to topics.`;
            })}
            className="btn btn-sky"
          >
            {busy === "paper" ? (paper.some(isImage) ? "Reading the paper…" : "Matching questions…") : "Add past paper"}
          </button>
        </section>
      </div>

      <section className="sticker-lg mt-8 overflow-hidden">
        <div className="block-mint flex items-end gap-3 border-b border-line px-5 pt-3">
          <Snappy pose="pencil" size={80} bob={false} />
          <h2 className="pb-4 font-display text-2xl font-extrabold">3 · Generate summaries & questions</h2>
        </div>
        <div className="flex flex-col gap-3 p-5">
          <p className="font-semibold text-ink-soft">
            For each topic, the AI writes a short summary, key points and written questions at this course&apos;s marks, each with a
            marking scheme. Every marking point must quote the notes, or the question is rejected automatically; the rest go live.
            Topics from a syllabus get their notes written first.
          </p>
          <div className="flex flex-wrap items-end gap-3">
            <div className="w-40">
              <label htmlFor="g-limit" className="label">Topics this batch</label>
              <input id="g-limit" type="number" min={1} max={50} value={limit} onChange={(e) => setLimit(Number(e.target.value))} className="input" />
            </div>
            <button
              disabled={!me || !!busy}
              onClick={() => run("generate", async () => {
                const s = await api.generate(code, limit);
                setStats(s);
                return s.topics ? `Done: ${s.topics} topics.` : "Every topic already has questions.";
              })}
              className="btn btn-mint"
            >
              {busy === "generate" ? "Generating… (about 20 s per topic)" : "✨ Generate"}
            </button>
          </div>
          <button
            disabled={!me || !!busy}
            onClick={() => run("generate", async () => {
              const c = await api.check(code);
              return c.checked ? `AI check: ${c.passed} passed, ${c.flagged} flagged for a closer look${c.errors ? `, ${c.errors} couldn't be checked` : ""}.` : "No unchecked drafts.";
            })}
            className="btn btn-white self-start"
          >
            🔎 Run AI check on drafts
          </button>
          <p className="hint">A different AI model answers each question blind, from your notes only, and flags ones that look wrong or ambiguous.</p>
          {stats && (
            <div className="flex flex-wrap gap-2">
              {(stats.published ?? 0) > 0 && <span className="chip bg-mint-soft">{stats.published} questions live for students</span>}
              {(stats.notes_written ?? 0) > 0 && <span className="chip bg-sky-soft">{stats.notes_written} topics got AI-written notes</span>}
              {(stats.held_for_check ?? 0) > 0 && <span className="chip bg-sun-soft">{stats.held_for_check} waiting for the AI check</span>}
              {stats.draft > 0 && <span className="chip bg-sun-soft">{stats.draft} to review</span>}
              <span className="chip bg-tomato-soft">{stats.auto_rejected} auto-rejected</span>
              {(stats.model_answers ?? 0) > 0 && <span className="chip bg-plum-soft">{stats.model_answers} model answers to review</span>}
              {stats.simple_explanations > 0 && (
                <span className="chip bg-sky-soft">{stats.simple_explanations} simple explanations to review</span>
              )}
              {stats.failed_topics > 0 && <span className="chip bg-tomato-soft">{stats.failed_topics} topics failed (try again)</span>}
            </div>
          )}
          <p className="hint">Free AI tiers have daily limits, so generate in batches of about 5.</p>
        </div>
      </section>
    </FacultyShell>
  );
}
