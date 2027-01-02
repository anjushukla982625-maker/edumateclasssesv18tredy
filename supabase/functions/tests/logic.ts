// Test sets: builder (teacher), start and submit (student), exit logging, cheating flags.
import { admin } from "./db.ts";
import { HttpError } from "../_shared/firebase.ts";
import { aiCheck } from "../_shared/ai.ts";

export interface Caller {
  user: { id: string };
  role: string;
  className: string | null;
}

function requireRole(c: Caller, ...roles: string[]) {
  if (!roles.includes(c.role)) throw new HttpError(403, "You are not allowed to do that.");
}

const TYPES = ["mcq", "fill_blank", "short", "match", "true_false"];
const LETTERS = ["a", "b", "c", "d"];
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const clean = (s: unknown, max: number) => String(s ?? "").trim().slice(0, max);
const norm = (s: unknown) => String(s ?? "").trim().toLowerCase().replace(/\s+/g, " ");
const round2 = (n: number) => Math.round(n * 100) / 100;

// Positive number with at most 2 decimal places (e.g. 2, 2.5, 0.75). Returns null if invalid.
function money(v: unknown, max: number): number | null {
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0 || n > max) return null;
  if (Math.abs(n * 100 - Math.round(n * 100)) > 1e-9) return null;
  return Math.round(n * 100) / 100;
}

// Same seed always gives the same order, so a student sees the same layout on retry and grading matches it.
function hash(str: string): number {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
function rng(seed: number) {
  let a = seed;
  return () => {
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function shuffled<T>(items: T[], seed: string): T[] {
  const r = rng(hash(seed));
  const a = items.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(r() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}
function mcqOrder(q: any, attemptId: string): number[] {
  return q.shuffle_options === false ? [0, 1, 2, 3] : shuffled([0, 1, 2, 3], `${attemptId}:${q.id}`);
}

async function loadTest(id: number) {
  if (!Number.isInteger(id) || id <= 0) throw new HttpError(400, "Bad test id.");
  const { data } = await admin.from("test_sets").select("*").eq("id", id).maybeSingle();
  if (!data) throw new HttpError(404, "Test not found.");
  return data;
}

async function loadForStudent(c: Caller, id: number) {
  const t = await loadTest(id);
  if (!t.published) throw new HttpError(404, "Test not found.");
  if (t.class_name && t.class_name !== c.className) throw new HttpError(403, "This test is for another class.");
  return t;
}

function attemptOf(b: any): string {
  const id = String(b.attempt_id ?? "");
  if (!UUID.test(id)) throw new HttpError(400, "Bad attempt id.");
  return id;
}

// ---------- Teacher: create a test set ----------
export async function createTest(c: Caller, b: any) {
  requireRole(c, "teacher");
  const title = clean(b.title, 150);
  if (!title) throw new HttpError(400, "Enter a title.");
  const total = money(b.total_marks, 1000);
  if (total === null) throw new HttpError(400, "Total marks must be a number from 0.01 to 1000 (up to 2 decimals).");
  const minutes = Number(b.time_limit_minutes);
  if (!Number.isInteger(minutes) || minutes < 1 || minutes > 300) {
    throw new HttpError(400, "Time limit must be 1 to 300 minutes.");
  }
  const cheat = b.cheating ?? {};
  const flag = Number(cheat.flag_after ?? 1);
  const auto = Number(cheat.auto_submit_after ?? 2);
  if (!Number.isInteger(flag) || flag < 1 || !Number.isInteger(auto) || auto < flag) {
    throw new HttpError(400, "Auto-submit must be the same as or after the flag.");
  }
  const { data, error } = await admin.from("test_sets").insert({
    title,
    subject: clean(b.subject, 60) || null,
    class_name: clean(b.class_name, 40) || null,
    total_marks: total,
    time_limit_minutes: minutes,
    created_by: c.user.id,
    cheating_check_enabled: cheat.enabled !== false,
    flag_after_exits: flag,
    auto_submit_after_exits: auto,
  }).select("id").single();
  if (error) throw new HttpError(500, "Could not create the test. Please try again.");
  return { id: data.id };
}

async function refuseIfTaken(testId: number) {
  const { count, error } = await admin.from("scores").select("id", { count: "exact", head: true }).eq("test_id", testId);
  if (error) throw new HttpError(500, "Could not check the test. Please try again.");
  if (count) throw new HttpError(400, "Students have already taken this test. Create a new test instead.");
}

async function refuseIfDone(userId: string, testId: number) {
  const { count, error } = await admin.from("scores").select("id", { count: "exact", head: true })
    .eq("test_id", testId).eq("user_id", userId);
  if (error) throw new HttpError(500, "Could not check the test. Please try again.");
  if (count) throw new HttpError(400, "You have already taken this test.");
}

// ---------- Teacher: add a question (answer stored where students cannot read it) ----------
export async function addTestQuestion(c: Caller, b: any) {
  requireRole(c, "teacher");
  const test = await loadTest(Number(b.test_id));
  if (test.published) throw new HttpError(400, "Unpublish the test before changing its questions.");
  await refuseIfTaken(test.id);
  const type = String(b.question_type ?? "");
  if (!TYPES.includes(type)) throw new HttpError(400, "Unknown question type.");
  const prompt = clean(b.prompt, 1000);
  if (!prompt) throw new HttpError(400, "Enter the question.");
  const marks = money(b.marks, Number(test.total_marks));
  if (marks === null) throw new HttpError(400, `Marks must be a number from 0.01 to ${test.total_marks} (up to 2 decimals).`);
  const { data: existing } = await admin.from("test_questions").select("marks, position").eq("test_id", test.id);
  const used = round2((existing ?? []).reduce((s: number, q: any) => s + Number(q.marks), 0));
  if (round2(used + marks) > Number(test.total_marks) + 1e-9) {
    throw new HttpError(400, `Only ${round2(Number(test.total_marks) - used)} marks are left for this test.`);
  }

  let options: unknown = null;
  let key: Record<string, unknown> = {};
  if (type === "mcq") {
    const opts = (Array.isArray(b.options) ? b.options : []).slice(0, 4).map((o: unknown) => clean(o, 200));
    if (opts.length !== 4 || opts.some((o: string) => !o)) throw new HttpError(400, "Fill in all four options.");
    const ans = String(b.answer ?? "").toLowerCase();
    if (!LETTERS.includes(ans)) throw new HttpError(400, "Choose the correct option.");
    options = opts;
    key = { answer: ans };
  } else if (type === "true_false") {
    const ans = String(b.answer ?? "").toLowerCase();
    if (ans !== "true" && ans !== "false") throw new HttpError(400, "Choose true or false.");
    key = { answer: ans };
  } else if (type === "fill_blank" || type === "short") {
    const list = Array.isArray(b.accepted_answers) ? b.accepted_answers : String(b.accepted_answers ?? "").split("/");
    const accepted = list.map((a: unknown) => clean(a, 200)).filter(Boolean);
    if (!accepted.length) throw new HttpError(400, "Enter at least one correct answer.");
    key = { accepted_answers: accepted, marking_points: clean(b.marking_points, 1000) || null };
  } else {
    // match: right[i] is the correct partner of left[i]
    const left = (Array.isArray(b.left) ? b.left : []).map((x: unknown) => clean(x, 200));
    const right = (Array.isArray(b.right) ? b.right : []).map((x: unknown) => clean(x, 200));
    if (left.length < 2 || left.length !== right.length || [...left, ...right].some((x) => !x)) {
      throw new HttpError(400, "Add at least two pairs and fill every box.");
    }
    options = { left, right };
  }

  const { data: q, error } = await admin.from("test_questions").insert({
    test_id: test.id,
    position: 1 + Math.max(0, ...(existing ?? []).map((q: any) => Number(q.position))),
    question_type: type,
    prompt,
    options,
    marks,
    shuffle_options: b.shuffle_options !== false,
    required: b.required !== false,
  }).select("id").single();
  if (error) throw new HttpError(500, "Could not save the question. Please try again.");

  const { error: keyErr } = await admin.from("test_question_keys").insert({
    question_id: q.id,
    answer: (key.answer as string) ?? null,
    accepted_answers: (key.accepted_answers as string[]) ?? null,
    marking_points: (key.marking_points as string) ?? null,
  });
  if (keyErr) {
    await admin.from("test_questions").delete().eq("id", q.id);
    throw new HttpError(500, "Could not save the answer. Please try again.");
  }
  return { id: q.id };
}

// ---------- Teacher: publish (marks must add up to the total first) ----------
export async function publishTest(c: Caller, b: any) {
  requireRole(c, "teacher");
  const test = await loadTest(Number(b.test_id));
  const publish = b.publish === true;
  if (publish && test.archived) throw new HttpError(400, "Restore the test before publishing it.");
  if (publish) {
    const { data: qs } = await admin.from("test_questions").select("marks").eq("test_id", test.id);
    const sum = round2((qs ?? []).reduce((s: number, q: any) => s + Number(q.marks), 0));
    if (Math.abs(sum - Number(test.total_marks)) > 1e-9) {
      throw new HttpError(400, `The questions add up to ${sum} marks, but the test total is ${test.total_marks}.`);
    }
  }
  const { error } = await admin.from("test_sets").update({ published: publish }).eq("id", test.id);
  if (error) throw new HttpError(500, "Could not update the test.");
  return { published: publish };
}

// ---------- Teacher sees all tests; student sees published tests for their class ----------
export async function listTests(c: Caller) {
  if (c.role === "teacher") {
    const { data } = await admin.from("test_sets").select("*").order("created_at", { ascending: false });
    return { tests: data ?? [] };
  }
  requireRole(c, "student");
  const { data } = await admin.from("test_sets")
    .select("id, title, subject, class_name, total_marks, time_limit_minutes, published")
    .eq("published", true).order("created_at", { ascending: false });
  const mine = (data ?? []).filter((t: any) => !t.class_name || t.class_name === c.className);
  const { data: taken } = await admin.from("scores").select("test_id").eq("user_id", c.user.id);
  const done = new Set((taken ?? []).map((s: any) => s.test_id));
  return { tests: mine.map((t: any) => ({ ...t, done: done.has(t.id) })) };
}

// ---------- Student: start a test. Answers are never sent; choices are shuffled per student. ----------
export async function startTest(c: Caller, b: any) {
  requireRole(c, "student");
  const test = await loadForStudent(c, Number(b.test_id));
  const attemptId = attemptOf(b);
  await refuseIfDone(c.user.id, test.id);

  const { data: qs, error } = await admin.from("test_questions").select("*")
    .eq("test_id", test.id).order("position").order("id");
  if (error) throw new HttpError(500, "Could not load the test. Please try again.");
  if (!qs?.length) throw new HttpError(400, "This test has no questions yet.");

  const questions = qs.map((q: any) => {
    const base = { id: q.id, position: q.position, question_type: q.question_type, prompt: q.prompt, marks: q.marks, required: q.required !== false };
    if (q.question_type === "mcq") {
      const order = mcqOrder(q, attemptId);
      return { ...base, options: order.map((i) => q.options[i]) };
    }
    if (q.question_type === "match") {
      const right = q.shuffle_options === false ? q.options.right
        : shuffled(q.options.right, `${attemptId}:${q.id}`);
      return { ...base, left: q.options.left, right };
    }
    return base;
  });
  return {
    test: { id: test.id, title: test.title, total_marks: test.total_marks, time_limit_minutes: test.time_limit_minutes },
    questions,
  };
}

// ---------- Grading ----------
function optionText(q: any, letter: string | null): string {
  if (!letter) return "";
  const i = LETTERS.indexOf(letter);
  return i < 0 ? "" : `${letter.toUpperCase()}) ${q.options[i]}`;
}

async function gradeOne(q: any, k: any, given: any, attemptId: string) {
  const marks = q.marks;
  if (q.question_type === "mcq") {
    const g = String(given ?? "").toLowerCase();
    const shown = LETTERS.indexOf(g);
    if (shown < 0) return { earned: 0, correct: false, your: "not answered", expected: optionText(q, k.answer), feedback: "" };
    const orig = mcqOrder(q, attemptId)[shown];
    const correct = LETTERS[orig] === k.answer;
    return { earned: correct ? marks : 0, correct, your: `${g.toUpperCase()}) ${q.options[orig]}`, expected: optionText(q, k.answer), feedback: "" };
  }
  if (q.question_type === "true_false") {
    const correct = norm(given) === k.answer;
    return { earned: correct ? marks : 0, correct, your: norm(given) || "not answered", expected: String(k.answer ?? ""), feedback: "" };
  }
  if (q.question_type === "fill_blank" || q.question_type === "short") {
    const accepted: string[] = k.accepted_answers ?? [];
    const text = clean(given, 500);
    const expected = accepted[0] ?? "";
    if (!text) return { earned: 0, correct: false, your: "not answered", expected, feedback: "" };
    if (accepted.map(norm).includes(norm(text))) return { earned: marks, correct: true, your: text, expected, feedback: "" };
    if (q.question_type === "fill_blank") return { earned: 0, correct: false, your: text, expected, feedback: "" };
    // Short answer: AI checks meaning, using the teacher's marking points
    const points = `${accepted.join(" / ")}${k.marking_points ? `. Marking points: ${k.marking_points}` : ""}`;
    const ai = await aiCheck(q.prompt, points, text);
    return { earned: ai.ok === true ? marks : 0, correct: ai.ok === true, needsReview: ai.ok === null, your: text, expected, feedback: ai.reason ?? "" };
  }
  // match: each correct pair earns an equal share of the marks
  const left: string[] = q.options.left;
  const right: string[] = q.options.right;
  const ans = given && typeof given === "object" ? given : {};
  let hit = 0;
  const your = left.map((l, i) => {
    const g = clean(ans[String(i)], 200);
    if (norm(g) === norm(right[i])) hit++;
    return `${l} → ${g || "not answered"}`;
  });
  return {
    earned: round2(marks * (hit / left.length)),
    correct: hit === left.length,
    your: your.join("; "),
    expected: left.map((l, i) => `${l} → ${right[i]}`).join("; "),
    feedback: "",
  };
}

async function savedSet(userId: string, attemptId: string) {
  const { data: s } = await admin.from("scores").select("score, total")
    .eq("attempt_id", attemptId).eq("user_id", userId).maybeSingle();
  if (!s) return null;
  const { data: rows } = await admin.from("test_attempt_answers")
    .select("question_prompt, marks, earned, correct, your_answer, correct_answer, feedback")
    .eq("attempt_id", attemptId);
  return {
    score: s.score,
    total: s.total,
    review: (rows ?? []).map((r: any) => ({
      question: r.question_prompt, marks: r.marks, earned: Number(r.earned),
      right: r.correct, your: r.your_answer, correct: r.correct_answer, feedback: r.feedback ?? "",
    })),
  };
}

async function submitSet(c: Caller, test: any, attemptId: string, answers: any, autoSubmitted: boolean) {
  // A retry gets the saved result; nothing is graded or saved twice.
  const saved = await savedSet(c.user.id, attemptId);
  if (saved) return saved;

  const { count, error: exitErr } = await admin.from("test_exits").select("id", { count: "exact", head: true })
    .eq("attempt_id", attemptId);
  if (exitErr) throw new HttpError(500, "Could not check the test. Tap Retry.");
  const exits = count ?? 0;
  const flagged = !!test.cheating_check_enabled && exits >= test.flag_after_exits;

  await refuseIfDone(c.user.id, test.id);
  const { data: qs, error } = await admin.from("test_questions").select("*")
    .eq("test_id", test.id).order("position").order("id");
  if (error || !qs?.length) throw new HttpError(500, "Could not load the test. Please try again.");
  const { data: keys } = await admin.from("test_question_keys").select("*")
    .in("question_id", qs.map((q: any) => q.id));
  const keyBy = new Map((keys ?? []).map((k: any) => [k.question_id, k]));

  const rows: any[] = [];
  let earned = 0;
  for (const q of qs) {
    const g = await gradeOne(q, keyBy.get(q.id) ?? {}, answers?.[String(q.id)], attemptId);
    earned += g.earned;
    rows.push({
      attempt_id: attemptId, user_id: c.user.id, question_id: q.id,
      question_prompt: q.prompt, marks: q.marks, earned: g.earned, correct: g.correct,
      needs_review: (g as any).needsReview ?? false,
      your_answer: g.your, correct_answer: g.expected, feedback: g.feedback ?? "",
    });
  }
  const score = round2(earned);

  const { error: insErr } = await admin.from("scores").insert({
    user_id: c.user.id, attempt_id: attemptId, score, total: test.total_marks,
    test_id: test.id, exit_count: exits, flagged, auto_submitted: autoSubmitted,
  });
  if (insErr) {
    const again = await savedSet(c.user.id, attemptId);
    if (again) return again;
    throw new HttpError(500, "Could not save your score. Tap Retry.");
  }
  const { error: ansErr } = await admin.from("test_attempt_answers").insert(rows);
  if (ansErr) {
    await admin.from("test_attempt_answers").delete().eq("attempt_id", attemptId);
    await admin.from("scores").delete().eq("attempt_id", attemptId);
    throw new HttpError(500, "Could not save your answers. Tap Retry.");
  }
  return {
    score, total: test.total_marks,
    review: rows.map((r) => ({
      question: r.question_prompt, marks: r.marks, earned: r.earned,
      right: r.correct, your: r.your_answer, correct: r.correct_answer, feedback: r.feedback,
    })),
  };
}

// ---------- Student: submit normally (full result shown) ----------
export async function submitTestSet(c: Caller, b: any) {
  requireRole(c, "student");
  const test = await loadForStudent(c, Number(b.test_id));
  const attemptId = attemptOf(b);
  const answers = b.answers && typeof b.answers === "object" ? b.answers : {};
  return await submitSet(c, test, attemptId, answers, false);
}

// ---------- Student: a leave from the test screen. Counted silently. ----------
// The student is never told about flags. On the auto-submit count the test is submitted with the answers sent.
export async function logExit(c: Caller, b: any) {
  requireRole(c, "student");
  const test = await loadForStudent(c, Number(b.test_id));
  const attemptId = attemptOf(b);

  const { data: done } = await admin.from("scores").select("id").eq("attempt_id", attemptId).maybeSingle();
  if (done) return { ok: true };

  const { count } = await admin.from("test_exits").select("id", { count: "exact", head: true })
    .eq("attempt_id", attemptId);
  const n = (count ?? 0) + 1;
  const { error } = await admin.from("test_exits").insert({
    attempt_id: attemptId, user_id: c.user.id, test_id: test.id, exit_number: n,
  });
  if (error) throw new HttpError(500, "Could not record this.");

  if (test.cheating_check_enabled && n >= test.auto_submit_after_exits) {
    const answers = b.answers && typeof b.answers === "object" ? b.answers : {};
    await submitSet(c, test, attemptId, answers, true);
    return { ok: true, submitted: true };
  }
  return { ok: true };
}

// ---------- Teacher: list questions with their answers (for review) ----------
export async function listTestQuestions(c: Caller, b: any) {
  requireRole(c, "teacher");
  const test = await loadTest(Number(b.test_id));
  const { data: qs } = await admin.from("test_questions").select("*")
    .eq("test_id", test.id).order("position").order("id");
  const ids = (qs ?? []).map((q: any) => q.id);
  const { data: keys } = ids.length
    ? await admin.from("test_question_keys").select("*").in("question_id", ids)
    : { data: [] as any[] };
  const keyBy = new Map((keys ?? []).map((k: any) => [k.question_id, k]));
  return {
    questions: (qs ?? []).map((q: any) => {
      const k: any = keyBy.get(q.id) ?? {};
      let answer = "";
      if (q.question_type === "mcq") answer = optionText(q, k.answer);
      else if (q.question_type === "true_false") answer = String(k.answer ?? "");
      else if (q.question_type === "match") {
        answer = (q.options.left as string[]).map((l, i) => `${l} → ${q.options.right[i]}`).join("; ");
      } else answer = (k.accepted_answers ?? []).join(" / ");
      return { id: q.id, question_type: q.question_type, prompt: q.prompt, marks: Number(q.marks), answer_text: answer,
        required: q.required !== false, shuffle_options: q.shuffle_options !== false, options: q.options,
        answer_raw: k.answer ?? null, accepted: k.accepted_answers ?? [], marking_points: k.marking_points ?? "" };
    }),
  };
}

// ---------- Teacher: delete a question (only before the test is published) ----------
export async function deleteTestQuestion(c: Caller, b: any) {
  requireRole(c, "teacher");
  const qid = Number(b.question_id);
  if (!Number.isInteger(qid) || qid <= 0) throw new HttpError(400, "Bad question id.");
  const { data: q } = await admin.from("test_questions").select("test_id").eq("id", qid).maybeSingle();
  if (!q) throw new HttpError(404, "Question not found.");
  const test = await loadTest(Number(q.test_id));
  if (test.published) throw new HttpError(400, "Unpublish the test before changing its questions.");
  await refuseIfTaken(test.id);
  const { error } = await admin.from("test_questions").delete().eq("id", qid);
  if (error) throw new HttpError(500, "Could not delete the question.");
  return { ok: true };
}

// ---------- Teacher: see short answers and give the final marks ----------
export async function listTestAnswers(c: Caller, b: any) {
  requireRole(c, "teacher");
  const test = await loadTest(Number(b.test_id));
  const { data: qs } = await admin.from("test_questions").select("id").eq("test_id", test.id).eq("question_type", "short");
  const ids = (qs ?? []).map((q: any) => q.id);
  if (!ids.length) return { answers: [] };
  const { data, error } = await admin.from("test_attempt_answers").select("*").in("question_id", ids)
    .order("needs_review", { ascending: false });
  if (error) throw new HttpError(500, "Could not load the answers.");
  const users = [...new Set((data ?? []).map((r: any) => r.user_id))];
  const { data: people } = users.length
    ? await admin.from("profiles").select("id, full_name").in("id", users) : { data: [] as any[] };
  const names = new Map((people ?? []).map((p: any) => [p.id, p.full_name]));
  return { answers: (data ?? []).map((r: any) => ({ ...r, name: names.get(r.user_id) ?? "Student" })) };
}

export async function markTestAnswer(c: Caller, b: any) {
  requireRole(c, "teacher");
  const attemptId = attemptOf(b);
  const qid = Number(b.question_id);
  const { data: row } = await admin.from("test_attempt_answers").select("marks")
    .eq("attempt_id", attemptId).eq("question_id", qid).maybeSingle();
  if (!row) throw new HttpError(404, "Answer not found.");
  const max = Number(row.marks);
  const earned = Number(b.earned) === 0 ? 0 : money(b.earned, max);
  if (b.earned === "" || b.earned == null || earned === null) throw new HttpError(400, `Marks must be from 0 to ${max}.`);
  const { error } = await admin.from("test_attempt_answers")
    .update({ earned, correct: earned === max, needs_review: false, feedback: "Checked by teacher" })
    .eq("attempt_id", attemptId).eq("question_id", qid);
  if (error) throw new HttpError(500, "Could not save the marks.");
  const { data: all, error: e2 } = await admin.from("test_attempt_answers").select("earned").eq("attempt_id", attemptId);
  if (e2 || !all) throw new HttpError(500, "Could not update the score. Save again.");
  const score = round2(all.reduce((s: number, r: any) => s + Number(r.earned), 0));
  const { error: e3 } = await admin.from("scores").update({ score }).eq("attempt_id", attemptId);
  if (e3) throw new HttpError(500, "Could not update the score. Save again.");
  return { score };
}


// ---------- Teacher: delete a test (only if no student has taken it) ----------
export async function deleteTest(c: Caller, b: any) {
  requireRole(c, "teacher");
  const test = await loadTest(Number(b.test_id));
  const [scores, exits] = await Promise.all([
    admin.from("scores").select("id", { count: "exact", head: true }).eq("test_id", test.id),
    admin.from("test_exits").select("id", { count: "exact", head: true }).eq("test_id", test.id),
  ]);
  if (scores.error || exits.error) throw new HttpError(500, "Could not check the test. Please try again.");
  if ((scores.count ?? 0) > 0 || (exits.count ?? 0) > 0) {
    throw new HttpError(400, "Students have already taken this test, so it can't be deleted. Archive it instead.");
  }
  const { error } = await admin.from("test_sets").delete().eq("id", test.id);
  if (error) throw new HttpError(500, "Could not delete the test. Please try again.");
  return { ok: true };
}

// ---------- Teacher: archive or restore a test (archived tests are never shown to students) ----------
export async function archiveTest(c: Caller, b: any) {
  requireRole(c, "teacher");
  const test = await loadTest(Number(b.test_id));
  const archive = b.archive === true;
  const { error } = await admin.from("test_sets")
    .update({ archived: archive, published: archive ? false : test.published })
    .eq("id", test.id);
  if (error) throw new HttpError(500, "Could not update the test.");
  return { archived: archive };
}
