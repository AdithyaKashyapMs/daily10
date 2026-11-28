// Typed client for the Daily 10 API. Requests go to /api/study/*, which Next.js proxies
// to the FastAPI backend (see next.config.ts).

import { clearFaculty, clearStudent } from "@/lib/session";

export type GlossaryTerm = { term: string; meaning: string };

// The "explain simply" layer of a topic: shown to students only after faculty approve it.
export type SimpleLayer = { explanation: string; analogy: string; glossary: GlossaryTerm[] };

export type Level = "warmup" | "core" | "exam";

export type Card = {
  topic_id: number;
  subject: string;
  title: string;
  summary: string;
  key_points: string[];
  source: string;
  exam_weight: number;
  simple: SimpleLayer | null;
  start_simple: boolean;
  ai_notes?: boolean; // notes written by AI from the syllabus (no teacher notes yet)
};

export type SessionQuestion = {
  id: number;
  topic: string;
  prompt: string;
  marks: number; // 2 (define), 5 (explain) or 10 (full exam answer)
  words: number; // about how long a full answer is
  minutes: number; // about how long to write it in points
  level: Level;
  kind: "new" | "review";
  answered: boolean;
};

// The marking scheme: what an examiner gives marks for (each point backed by the notes).
export type RubricPoint = { point: string; marks: number; keywords: string[]; evidence?: string };

export type PastQuestion = { id?: number; text: string; year: number | null; marks: number | null; outline?: string; has_answer?: boolean };

// A model answer for a past exam question, in the shape examiners reward (see daily10/generate.py).
export type DiagramKind = "flow" | "cycle" | "layers" | "tree" | "table";
export type Diagram = { kind: DiagramKind; title: string; items: string[]; root: string; columns: string[]; rows: string[][]; draw_tip: string };
export type ModelAnswer = {
  introduction: string;
  diagrams: Diagram[];
  sections: { heading: string; points: string[] }[];
  example: string;
  conclusion: string;
  marks_plan: { part: string; marks: number }[];
  keywords: string[];
  mnemonic: { phrase: string; stands_for: string[]; tip: string } | null;
  evidence: string[];
};
export type AnswerMeta = { marks: number; words: number; minutes: number };
export type PastPaperItem = { id: number; text: string; marks: number; years: number[]; asked: number; topic: string | null; has_answer: boolean; written: boolean };
export type PastPaperSubject = { code: string; name: string; questions: PastPaperItem[] };
export type PastPaper = AnswerMeta & {
  id: number; text: string; subject: string; topic: string | null; years: number[];
  answer: ModelAnswer | null; pending: boolean; mine: string;
};
export type ModelAnswerReview = AnswerMeta & {
  id: number; text: string; year: number | null; topic_id: number | null; topic: string | null;
  status: "" | "draft" | "approved" | "rejected"; check: string; answer: ModelAnswer | null; asked?: number;
};

export type Session = {
  day: string;
  student: string;
  card: Card | null;
  questions: SessionQuestion[];
  past_question: PastQuestion | null;
  notes: string[];
  completed: boolean;
  minutes: number;
  behind: { subject: string; topics: number } | null;
  tested_out?: boolean;
};

// "Keep going" (the next topic now) or "Practise my mistakes": runs like a mini session.
export type Extra = { kind: "topic" | "mistakes"; card: Card | null; questions: SessionQuestion[] };
export type OutlineSaved = AnswerMeta & { saved: boolean; topic: string | null; key_points: string[]; summary: string; model_answer: ModelAnswer | null };

// How one answer was marked, point by point (see daily10/grade.py).
export type MarkedPoint = RubricPoint & { status: "full" | "partial" | "missing"; scored: number; quote: string };

export type AnswerResult = {
  marks: number;
  scored: number;
  share: number;
  passed: boolean; // 60% of the marks or more: comes back later; below that, tomorrow
  correct: boolean;
  points: MarkedPoint[];
  missed: string[];
  mistakes: string[];
  structure: string;
  tip: string;
  mode: "ai" | "self";
  source: "typed" | "photo" | "self";
  transcript?: string; // what the photo was read as
  model_answer: string;
  evidence: string;
  next_review: string;
  session_completed: boolean;
  simple: SimpleLayer | null; // only after a low score, if the topic has an approved simple layer
  fixed: boolean; // passed now, failed last time
  often_missed: boolean; // most of the class scores low on this one
  retry: boolean;
  previous_scored: number | null; // marks last time, to beat
};

// Marking was unavailable: the student marks their own answer against the scheme.
export type NeedsSelfMark = { needs_self_mark: true; rubric: RubricPoint[]; model_answer: string; marks: number; tip: string };
export type AnswerReply = AnswerResult | NeedsSelfMark;

export type SubjectProgress = {
  subject: string;
  code: string;
  exam_date: string;
  topics: number;
  covered: number;
  coverage: number;
  days_to_exam: number;
  accuracy: number | null; // average share of the marks in this subject
  last_studied: string | null; // ISO date
  pace: "ahead" | "on_track" | "behind" | "done" | "exam_passed";
  ready_topics: number; // topics with approved questions not done yet; 0 = nothing to study yet
};

export type Progress = {
  student: string;
  subjects: SubjectProgress[];
  streak_days: number;
  streak_freezes: number;
  best_streak: number;
  froze_on: string[];
  active_this_week: number;
  welcome_back: boolean;
  accuracy: number | null;
  answers: number;
  weak_topics: { topic: string; misses: number; accuracy: number | null }[];
  mistakes_to_practise: number;
  mistakes_fixed: number;
  done_today: boolean;
  streak_state: "kept" | "at_risk" | "broken" | "new";
  last_7_days: { day: string; active: boolean; froze: boolean }[];
};

export type Home = Progress & {
  today: {
    subject: string | null;
    subject_code: string | null;
    topic: string | null;
    completed: boolean;
    reviews: number;
    minutes: number;
    days_away: number | null;
  };
};

export type ExplainStyle = "" | "simple" | "direct";

export type Profile = {
  name: string;
  email: string | null;
  notify_time: string;
  explain_style: ExplainStyle;
  email_reminders: boolean;
  subjects: { code: string; name: string; exam_date: string; exam_set_by_faculty: boolean }[];
  needs_profile: boolean;
};

export type Subject = {
  code: string;
  name: string;
  department: string;
  semester: number;
  topics: number;
  exam_date: string | null;
  created_by: number | null;
  question_marks: number[]; // e.g. [6, 8, 10]; default [2, 5, 10]
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export type FacultyInfo = { id?: number; name: string; email: string; department: string };

export type TopicState = "not_started" | "learning" | "struggling" | "strong";
export type StudentDetail = {
  id: number; name: string; email: string | null; subject: string; start_date: string; exam_date: string;
  days_to_exam: number; covered: number; topics: number; behind_schedule: boolean; topics_behind: number;
  accuracy: number | null; answers: number; last_active: string | null; days_inactive: number | null;
  active_last_7: number; past_answers_written: number;
  activity: { day: string; answers: number; correct: number }[];
  topics_detail: { topic_id: number; position: number; title: string; learned_on: string | null; attempts: number;
    accuracy: number | null; to_relearn: number; state: TopicState; exam_weight: number }[];
  recent_answers: { day: string; question: string; correct: boolean; retry: boolean }[];
};
export type LibraryTopic = { id: number; number: number; title: string; summary: string; exam_weight: number; learned_on: string | null; next: boolean };
export type LibrarySubject = { code: string; name: string; topics: LibraryTopic[] };
/** What a student sees on an invite link before joining. */
export type CourseInvite = { code: string; name: string; teacher: string | null; topics: number; exam_date: string | null };
/** A course's join link, for the teacher to share. */
export type Invite = { code: string; invite_code: string; url: string };
export type TopicPage = {
  id: number; number: number; of: number; subject: string; subject_code: string; title: string; summary: string;
  key_points: string[]; simple: SimpleLayer | null; source: string; notes: string; exam_weight: number; ai_notes?: boolean;
  learned_on: string | null; previous_id: number | null; next_id: number | null;
  past_questions: { id: number; text: string; year: number | null; marks: number; has_answer: boolean }[];
};
export type SearchHit = { topic_id: number; topic: string; subject: string; snippet: string };
export type TopicRow = {
  id: number;
  position: number;
  title: string;
  source: string;
  exam_weight: number;
  questions: Partial<Record<"draft" | "approved" | "rejected" | "auto_rejected", number>>;
  simple_status: "" | "draft" | "approved" | "rejected";
  unit: string; // syllabus unit, for topics read from a syllabus
  ai_notes: boolean; // notes written by AI from the syllabus
  has_notes: boolean;
  awaiting_check: number; // questions waiting for the second model (AI-written notes)
};
export type ReviewQuestion = {
  id: number;
  topic: string;
  topic_id: number;
  prompt: string;
  marks: number;
  rubric: RubricPoint[];
  model_answer: string;
  tip: string;
  evidence: string;
  level: Level;
  status: string;
  status_reason: string;
  reports: number;
};
export type Explanation = {
  topic_id: number;
  position: number;
  title: string;
  summary: string;
  simple_explanation: string;
  analogy: string;
  glossary: GlossaryTerm[];
  status: "draft" | "approved" | "rejected";
};
export type ExplanationReview = {
  status: "approved" | "rejected" | "draft";
  simple_explanation?: string;
  analogy?: string;
  glossary?: GlossaryTerm[];
};
export type ClassAction = {
  kind: "blocked" | "soon" | "reported" | "inactive" | "weak" | "exam_gap" | "never";
  urgent: boolean;
  text: string;
  href?: string;
  count?: number;
};
export type ClassStudent = {
  id: number;
  name: string;
  coverage: number;
  topics_left: number;
  accuracy: number | null;
  answers: number;
  last_active: string | null;
  behind_schedule: boolean;
  inactive: boolean;
  exam_date: string;
};
export type ClassInsights = {
  subject: string;
  as_of: string;
  actions: ClassAction[];
  blocked_topics: { topic_id: number; position: number; title: string; students_waiting: number; drafts: number }[];
  exam_gaps: { topic_id: number; title: string; exam_weight: number }[];
  summary: {
    students: number;
    average_coverage: number | null;
    average_accuracy: number | null;
    behind_schedule: number;
    inactive_7_days: number;
  };
  weakest_topics: { topic_id: number; title: string; accuracy: number | null; attempts: number; students_learned: number }[];
  hardest_questions: { id: number; prompt: string; accuracy: number; attempts: number; status: string }[];
  students: ClassStudent[];
};
export type TopicPreview = {
  card: Card;
  questions: ReviewQuestion[];
  simple_status: string;
  drafts: number;
};

export type GenerateStats = {
  topics: number;
  published?: number; // went live straight away (auto-publish)
  draft: number;
  auto_rejected: number;
  failed_topics: number;
  simple_explanations: number;
  levels_tagged?: number;
  model_answers?: number;
  reused?: number;
  notes_written?: number; // syllabus topics that got AI-written notes
  held_for_check?: number; // their questions still waiting for the second model
};

// Every request carries the session cookie (same origin) and the CSRF header the API requires for
// cookie-authenticated changes (see daily10/web_session.py). No token ever passes through JS.
async function call<T>(method: string, path: string, body?: unknown, role?: "student" | "faculty"): Promise<T> {
  let res: Response;
  const headers: Record<string, string> = { "x-requested-with": "daily10" };
  if (body && !(body instanceof FormData)) headers["content-type"] = "application/json";
  try {
    res = await fetch(`/api/study${path}`, {
      method,
      headers,
      body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : Array.isArray(data.detail) ? data.detail[0]?.msg ?? "Invalid input" : JSON.stringify(data.detail);
    } catch {}
    // A 401 on a signed-in call: the session expired or was logged out everywhere.
    if (res.status === 401 && role && typeof window !== "undefined") {
      if (role === "student") clearStudent();
      else clearFaculty();
      // From an invite link, come back to it after signing in.
      const back = window.location.pathname.startsWith("/join/") ? `?next=${encodeURIComponent(window.location.pathname)}` : "";
      window.location.replace(role === "student" ? `/auth/student${back}` : "/auth/faculty");
    }
    if (res.status === 429) detail = detail || "Too many attempts. Please wait a few minutes.";
    throw new ApiError(res.status, detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

const student = <T,>(method: string, path: string, body?: unknown) => call<T>(method, path, body, "student");
const faculty = <T,>(method: string, path: string, body?: unknown) => call<T>(method, path, body, "faculty");

export type SignedIn = { needs_profile: boolean; student: Profile };
export type ResetSent = { sent: boolean; expires_minutes: number };

export const api = {
  // Student accounts
  register: (b: { name: string; email: string; password: string; notify_time: string }) =>
    call<SignedIn>("POST", "/students/auth/register", b),
  login: (email: string, password: string) => call<SignedIn>("POST", "/students/auth/login", { email, password }),
  forgotPassword: (email: string) => call<ResetSent>("POST", "/students/auth/forgot-password", { email }),
  resetPassword: (token: string, password: string) =>
    call<SignedIn>("POST", "/students/auth/reset-password", { token, password }),
  changePassword: (current_password: string, new_password: string) =>
    student("POST", "/students/me/password", { current_password, new_password }),
  studentLogout: (everywhere = false) => call("POST", "/students/auth/logout", { everywhere }),

  // Signed-in student
  profile: () => student<Profile>("GET", "/students/me"),
  updateProfile: (b: { name?: string; notify_time?: string; explain_style?: "simple" | "direct"; email_reminders?: boolean }) =>
    student("PATCH", "/students/me", b),
  updateReminder: (notify_time: string) => student("PATCH", "/students/me", { notify_time }),
  // Courses are private: a student gets in only through the teacher's invite link (/join/<code>).
  joinInfo: (invite: string) => call<CourseInvite>("GET", `/join/${encodeURIComponent(invite)}`),
  join: (invite_code: string, exam_date?: string) => student<CourseInvite>("POST", "/students/me/join", { invite_code, exam_date }),
  setMyExamDate: (subject_code: string, exam_date: string) => student("POST", "/students/me/enroll", { subject_code, exam_date }),
  today: () => student<Session>("GET", "/students/me/today"),
  answer: (question_id: number, text: string, retry = false) =>
    student<AnswerReply>("POST", "/students/me/answers", { question_id, text, retry }),
  selfMark: (question_id: number, text: string, covered: number[], partly: number[], retry = false) =>
    student<AnswerResult>("POST", "/students/me/answers", { question_id, text, covered, partly, retry }),
  answerPhoto: (question_id: number, photo: File, retry = false) => {
    const form = new FormData();
    form.append("question_id", String(question_id));
    form.append("retry", String(retry));
    form.append("file", photo);
    return student<AnswerReply>("POST", "/students/me/answers/photo", form);
  },
  testOut: () => student<Session>("POST", "/students/me/today/test-out"),
  extra: (kind: "topic" | "mistakes", subject_code?: string) =>
    student<Extra>("POST", "/students/me/extra", { kind, subject_code }),
  chooseSubject: (subject_code: string) => student<Session>("POST", "/students/me/today/subject", { subject_code }),
  saveOutline: (past_question_id: number, text: string) =>
    student<OutlineSaved>("POST", "/students/me/outlines", { past_question_id, text }),
  report: (question_id: number) => student<{ reports: number; hidden: boolean }>("POST", `/questions/${question_id}/report`),
  progress: () => student<Progress>("GET", "/students/me/progress"),
  home: () => student<Home>("GET", "/students/me/home"),
  pastPapers: () => student<PastPaperSubject[]>("GET", "/students/me/past-papers"),
  library: () => student<LibrarySubject[]>("GET", "/students/me/topics"),
  libraryTopic: (id: number) => student<TopicPage>("GET", `/students/me/topics/${id}`),
  searchNotes: (q: string) => student<SearchHit[]>("GET", `/students/me/search?q=${encodeURIComponent(q)}`),
  pastPaper: (id: number) => student<PastPaper>("GET", `/students/me/past-papers/${id}`),

  // Faculty
  signupInfo: () => call<{ code_required: boolean }>("GET", "/faculty/signup"),
  facultyRegister: (b: { name: string; email: string; password: string; department: string; invite_code: string }) =>
    call<{ faculty: FacultyInfo }>("POST", "/faculty/register", b),
  facultyLogin: (email: string, password: string) => call<{ faculty: FacultyInfo }>("POST", "/faculty/login", { email, password }),
  facultyLogout: () => call("POST", "/faculty/logout"),
  subjects: () => faculty<Subject[]>("GET", "/subjects"),
  createSubject: (b: { code: string; name: string; exam_date?: string | null }) =>
    faculty<{ code: string; name: string }>("POST", "/subjects", b),
  invite: (code: string) => faculty<Invite>("GET", `/subjects/${code}/invite`),
  resetInvite: (code: string) => faculty<Invite>("POST", `/subjects/${code}/invite/reset`),
  setExamDate: (code: string, exam_date: string | null) => faculty("PATCH", `/subjects/${code}`, { exam_date }),
  setMarks: (code: string, question_marks: number[]) =>
    faculty<{ question_marks: number[] }>("PATCH", `/subjects/${code}`, { question_marks }),
  uploadSyllabus: (code: string, files: File[], replace: boolean) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("replace", String(replace));
    return faculty<{ units: number; topics_added: number }>("POST", `/subjects/${code}/syllabus`, fd);
  },
  insights: (code: string) => faculty<ClassInsights>("GET", `/subjects/${code}/insights`),
  approveChecked: (code: string) => faculty<{ approved: number[] }>("POST", `/subjects/${code}/approve-checked`),
  setStatuses: (question_ids: number[], status: "approved" | "rejected" | "draft") =>
    faculty<{ changed: number }>("POST", "/questions/status", { question_ids, status }),
  reportedLive: (code: string) => faculty<ReviewQuestion[]>("GET", `/subjects/${code}/questions?status=approved&reported=true`),
  renameTopic: (id: number, title: string) => faculty("PATCH", `/topics/${id}`, { title }),
  previewTopic: (id: number) => faculty<TopicPreview>("GET", `/topics/${id}/preview`),
  uploadNotes: (code: string, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return faculty<{ topics_added: number }>("POST", `/subjects/${code}/notes`, fd);
  },
  uploadPaper: (code: string, files: File[], year?: number) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    if (year) fd.append("year", String(year));
    return faculty<{ questions_found: number }>("POST", `/subjects/${code}/past-papers`, fd);
  },
  generate: (code: string, limit: number) => faculty<GenerateStats>("POST", `/subjects/${code}/generate?limit=${limit}`),
  check: (code: string) =>
    faculty<{ checked: number; passed: number; flagged: number; errors: number }>("POST", `/subjects/${code}/check`),
  topics: (code: string) => faculty<TopicRow[]>("GET", `/subjects/${code}/topics`),
  questions: (code: string, status?: string) =>
    faculty<ReviewQuestion[]>("GET", `/subjects/${code}/questions${status ? `?status=${status}` : ""}`),
  setStatus: (id: number, status: "approved" | "rejected" | "draft") => faculty("POST", `/questions/${id}/status`, { status }),
  setLevel: (id: number, level: Level) => faculty<ReviewQuestion>("POST", `/questions/${id}/level`, { level }),
  explanations: (code: string, status?: string) =>
    faculty<Explanation[]>("GET", `/subjects/${code}/explanations${status ? `?status=${status}` : ""}`),
  reviewExplanation: (topicId: number, body: ExplanationReview) =>
    faculty<Explanation>("POST", `/topics/${topicId}/explanation`, body),
  changeFacultyPassword: (current_password: string, new_password: string) =>
    faculty<{ ok: boolean }>("POST", "/faculty/me/password", { current_password, new_password }),
  studentDetail: (code: string, id: number) => faculty<StudentDetail>("GET", `/subjects/${code}/students/${id}`),
  modelAnswers: (code: string, status?: string) =>
    faculty<ModelAnswerReview[]>("GET", `/subjects/${code}/model-answers${status ? `?status=${status}` : ""}`),
  reviewModelAnswer: (id: number, status: "approved" | "rejected" | "draft", answer?: ModelAnswer) =>
    faculty<ModelAnswerReview>("POST", `/past-questions/${id}/model-answer`, { status, answer }),
  regenerateModelAnswer: (id: number) => faculty<ModelAnswerReview>("POST", `/past-questions/${id}/model-answer/regenerate`),
  generateModelAnswers: (code: string, limit?: number) =>
    faculty<{ model_answers: number; reused: number; failed: number; no_topic: number }>("POST", `/subjects/${code}/model-answers/generate${limit ? `?limit=${limit}` : ""}`),
};
