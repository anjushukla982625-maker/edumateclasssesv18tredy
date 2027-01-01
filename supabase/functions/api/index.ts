import { aiCheck } from "../_shared/ai.ts";
import { createTest, addTestQuestion, publishTest, listTests, startTest, submitTestSet, logExit, listTestQuestions, deleteTestQuestion, listTestAnswers, markTestAnswer, deleteTest, archiveTest } from "../_shared/tests.ts";
import { admin, handle, HttpError, requireRole, requireUser, type Caller } from "../_shared/common.ts";
import { fileSize, pingStorage, removeFile, uploadUrl } from "../_shared/b2.ts";

const MAX_BYTES: Record<string, number> = {
  pdf: 50 * 1024 * 1024,
  video: 500 * 1024 * 1024,
  avatar: 5 * 1024 * 1024,
  logo: 5 * 1024 * 1024,
};
const KIND_EXT: Record<string, string[]> = {
  pdf: ["pdf"],
  video: ["mp4", "m4v", "mov", "webm"],
  avatar: ["jpg", "jpeg", "png"],
  logo: ["png", "jpg", "jpeg"],
};
const CONTENT_TYPE: Record<string, string> = {
  pdf: "application/pdf", mp4: "video/mp4", m4v: "video/mp4", mov: "video/quicktime",
  webm: "video/webm", jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png",
};
const FOLDER = /^[a-z0-9_-]{1,40}$/;
const FILENAME = /^[A-Za-z0-9._-]{1,120}$/;
const PDF_KEY = /^[a-z0-9_-]{1,40}\/[A-Za-z0-9._-]{1,120}$/;
const VIDEO_KEY = /^videos\/[0-9a-f]{32}\.(mp4|m4v|mov|webm)$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const LETTERS = ["a", "b", "c", "d"];

const extOf = (name: string) => name.split(".").pop()?.toLowerCase() ?? "";
const json = (body: unknown) => Response.json(body);

// ---------- Upload step 1: give the app a one-time upload link ----------
async function uploadSlot(c: Caller, b: any) {
  const kind = String(b.kind ?? "");
  if (!KIND_EXT[kind]) throw new HttpError(400, "Unknown file kind.");
  const filename = String(b.filename ?? "");
  if (!FILENAME.test(filename) || filename.includes("..")) {
    throw new HttpError(400, "File names may only use letters, numbers, dots, dashes and underscores.");
  }
  const ext = extOf(filename);
  if (!KIND_EXT[kind].includes(ext)) throw new HttpError(400, `That file type is not allowed for ${kind}.`);

  let key: string;
  if (kind === "logo") {
    requireRole(c, "driver");
    key = `branding/logo.${ext}`;
  } else if (kind === "avatar") {
    key = `avatars/${c.user.id}.${ext}`;
  } else {
    requireRole(c, "teacher");
    if (kind === "video") {
      key = `videos/${crypto.randomUUID().replace(/-/g, "")}.${ext}`;
    } else {
      const folder = String(b.folder ?? "general").trim().toLowerCase();
      if (!FOLDER.test(folder)) throw new HttpError(400, "Folder: use lowercase letters, numbers, - or _.");
      key = `${folder}/${filename}`;
      if (!PDF_KEY.test(key)) throw new HttpError(400, "Bad file name.");
      if ((await fileSize(key)) !== null) {
        throw new HttpError(409, "A file with this name is already in storage. Rename it and try again.");
      }
    }
  }
  return { key, url: await uploadUrl(key, CONTENT_TYPE[ext]), contentType: CONTENT_TYPE[ext] };
}

// ---------- Upload step 2: confirm the file arrived and save its record ----------
async function confirmUpload(c: Caller, b: any) {
  const kind = String(b.kind ?? "");
  const key = String(b.key ?? "");
  const size = await fileSize(key);
  if (size === null) throw new HttpError(404, "The upload did not reach storage. Please try again.");

  if (kind === "logo") {
    requireRole(c, "driver");
    const ext = extOf(key);
    if (!["png", "jpg", "jpeg"].includes(ext) || key !== `branding/logo.${ext}`) {
      throw new HttpError(400, "Bad logo key.");
    }
    if (size > MAX_BYTES.logo) {
      await removeFile(key);
      throw new HttpError(413, "That logo is too big (max 5 MB).");
    }
    for (const other of ["png", "jpg", "jpeg"]) {
      if (other !== ext) await removeFile(`branding/logo.${other}`).catch(() => {});
    }
    return { ok: true, key };
  }

  if (kind === "avatar") {
    const ext = extOf(key);
    if (!KIND_EXT.avatar.includes(ext) || key !== `avatars/${c.user.id}.${ext}`) {
      throw new HttpError(403, "Not your picture.");
    }
    if (size > MAX_BYTES.avatar) {
      await removeFile(key);
      throw new HttpError(413, "That picture is too big (max 5 MB).");
    }
    const { data: old } = await admin.from("profiles").select("avatar_key").eq("id", c.user.id).maybeSingle();
    const { error } = await admin.from("profiles").update({ avatar_key: key }).eq("id", c.user.id);
    if (error) throw new HttpError(500, "Could not save your picture. Please try again.");
    if (old?.avatar_key && old.avatar_key !== key) await removeFile(old.avatar_key).catch(() => {});
    return { ok: true, key };
  }

  requireRole(c, "teacher");
  const title = String(b.title ?? "").trim();
  if (!title || title.length > 200) throw new HttpError(400, "Enter a title (up to 200 characters).");

  if (kind === "pdf") {
    if (!PDF_KEY.test(key)) throw new HttpError(400, "Bad file key.");
    if (size > MAX_BYTES.pdf) {
      await removeFile(key);
      throw new HttpError(413, "That file is too big (max 50 MB).");
    }
    const { error } = await admin.from("pdfs").insert({ title, b2_key: key, uploaded_by: c.user.id });
    if (error) {
      await removeFile(key);
      throw new HttpError(500, "Could not save the PDF. Please try again.");
    }
    return { ok: true, key };
  }

  if (kind === "video") {
    if (!VIDEO_KEY.test(key)) throw new HttpError(400, "Bad file key.");
    if (size > MAX_BYTES.video) {
      await removeFile(key);
      throw new HttpError(413, "That video is too big (max 500 MB).");
    }
    const subject = String(b.subject ?? "").trim().slice(0, 60) || null;
    const { error } = await admin.from("videos").insert({ title, subject, b2_key: key });
    if (error) {
      await removeFile(key);
      throw new HttpError(500, "Could not save the video. Please try again.");
    }
    return { ok: true, key };
  }

  throw new HttpError(400, "Unknown file kind.");
}

// ---------- Delete a PDF or video. The file is removed only if nothing else uses it. ----------
async function deleteFile(c: Caller, b: any) {
  requireRole(c, "teacher");
  const table = String(b.table ?? "");
  if (table !== "pdfs" && table !== "videos") throw new HttpError(400, "Unknown table.");
  const id = Number(b.id);
  if (!Number.isInteger(id) || id <= 0) throw new HttpError(400, "Bad id.");

  const { data: row } = await admin.from(table).select("b2_key").eq("id", id).maybeSingle();
  if (!row) throw new HttpError(404, "Already deleted.");
  const key = String((row as any).b2_key);

  const { error } = await admin.from(table).delete().eq("id", id);
  if (error) throw new HttpError(500, "Could not delete. Please try again.");

  const [pdfUses, videoUses] = await Promise.all([
    admin.from("pdfs").select("id", { count: "exact", head: true }).eq("b2_key", key),
    admin.from("videos").select("id", { count: "exact", head: true }).eq("b2_key", key),
  ]);
  if (!pdfUses.count && !videoUses.count) await removeFile(key);
  return { ok: true };
}

// ---------- Teacher: check which stored files are really there ----------
async function checkFiles(c: Caller, b: any) {
  requireRole(c, "teacher");
  const keys: string[] = Array.isArray(b.keys) ? b.keys.slice(0, 200).map(String) : [];
  const exists: Record<string, boolean> = {};
  await Promise.all(keys.map(async (k) => (exists[k] = (await fileSize(k)) !== null)));
  return { exists };
}

async function storageStatus() {
  try {
    await pingStorage();
    return { connected: true, message: "Connected to storage" };
  } catch {
    return { connected: false, message: "Storage is not reachable right now." };
  }
}

// ---------- Teacher: add a question. Answers are stored where students cannot read them. ----------
async function addQuestion(c: Caller, b: any) {
  requireRole(c, "teacher");
  const question = String(b.question ?? "").trim();
  if (!question || question.length > 500) throw new HttpError(400, "Enter the question (up to 500 characters).");
  const type = b.question_type === "short" ? "short" : "mcq";

  let row: Record<string, unknown>;
  let answer: string | null = null;
  let answerText: string | null = null;

  if (type === "mcq") {
    const opts = LETTERS.map((l) => String(b[`option_${l}`] ?? "").trim());
    if (opts.some((o) => !o || o.length > 200)) throw new HttpError(400, "Fill in all four options.");
    const ans = String(b.answer ?? "").toLowerCase();
    if (!LETTERS.includes(ans)) throw new HttpError(400, "Choose the correct option.");
    row = { question, question_type: "mcq", option_a: opts[0], option_b: opts[1], option_c: opts[2], option_d: opts[3] };
    answer = ans;
  } else {
    answerText = String(b.answer_text ?? "").trim();
    if (!answerText || answerText.length > 300) throw new HttpError(400, "Enter the correct answer.");
    row = { question, question_type: "short", option_a: null, option_b: null, option_c: null, option_d: null };
  }

  if (b.id) {
    const id = Number(b.id);
    const { data: found, error: upErr } = await admin.from("questions").update(row).eq("id", id).select("id").maybeSingle();
    if (upErr || !found) throw new HttpError(500, "Could not update the question.");
    const { error: keyErr } = await admin.from("question_answers")
      .upsert({ question_id: id, answer, answer_text: answerText });
    if (keyErr) throw new HttpError(500, "Could not update the answer. Save it again.");
    return { id };
  }

  const { data, error } = await admin.from("questions").insert(row).select("id").single();
  if (error) throw new HttpError(500, "Could not save the question. Please try again.");
  const { error: e2 } = await admin.from("question_answers")
    .insert({ question_id: data.id, answer, answer_text: answerText });
  if (e2) {
    await admin.from("questions").delete().eq("id", data.id);
    throw new HttpError(500, "Could not save the answer. Please try again.");
  }
  return { id: data.id };
}

// ---------- Student: submit a test. Graded on the server. Safe to retry with the same attempt_id. ----------
async function submitTest(c: Caller, b: any) {
  requireRole(c, "student");
  const attemptId = String(b.attempt_id ?? "");
  if (!UUID.test(attemptId)) throw new HttpError(400, "Bad attempt id.");
  const answers: Record<string, unknown> = b.answers && typeof b.answers === "object" ? b.answers : {};

  // A retry returns the saved result, so the AI is not asked twice.
  const saved = await savedResult(c.user.id, attemptId);
  if (saved) return saved;

  const { data: qs, error } = await admin
    .from("questions")
    .select("id, question, question_type, option_a, option_b, option_c, option_d")
    .order("id");
  if (error) throw new HttpError(500, "Could not load the test. Please try again.");
  if (!qs?.length) throw new HttpError(400, "No questions yet.");

  // Each student gets each question once.
  const { data: done, error: doneErr } = await admin.from("attempt_answers")
    .select("question_id").eq("user_id", c.user.id);
  if (doneErr) throw new HttpError(500, "Could not load the test. Please try again.");
  const doneIds = new Set((done ?? []).map((d: any) => d.question_id));
  const asked = Array.isArray(b.question_ids) ? new Set(b.question_ids.map(Number)) : null;
  const todo = qs.filter((q: any) => !doneIds.has(q.id) && (!asked || asked.has(q.id)));
  if (!todo.length) throw new HttpError(400, "You have already answered these questions.");

  const { data: keys } = await admin.from("question_answers").select("question_id, answer, answer_text");
  const keyBy = new Map((keys ?? []).map((k: any) => [k.question_id, k]));
  const norm = (s: unknown) => String(s ?? "").trim().toLowerCase().replace(/\s+/g, " ");

  const rows = await Promise.all(todo.map(async (q: any) => {
    const k: any = keyBy.get(q.id) ?? { answer: null, answer_text: null };
    let given = String(answers[String(q.id)] ?? "").trim().slice(0, 500);
    let expected = "";
    let ai_ok: boolean | null = false;
    let ai_reason = "";
    if (q.question_type === "short") {
      const variants = String(k.answer_text ?? "").split("/").map(norm).filter(Boolean);
      expected = String(k.answer_text ?? "").split("/")[0].trim();
      if (variants.includes(norm(given))) ai_ok = true;
      else if (given) {
        const res = await aiCheck(q.question, String(k.answer_text ?? ""), given);
        ai_ok = res.ok;
        ai_reason = res.reason;
      }
    } else {
      const g = given.toLowerCase();
      ai_ok = !!k.answer && g === k.answer;
      given = LETTERS.includes(g) ? `${g.toUpperCase()}) ${q[`option_${g}`]}` : "";
      if (k.answer) expected = `${k.answer.toUpperCase()}) ${q[`option_${k.answer}`]}`;
    }
    return {
      attempt_id: attemptId, user_id: c.user.id, question_id: q.id, question_type: q.question_type ?? "mcq",
      question: q.question, given, expected, ai_ok, ai_reason,
    };
  }));

  const { error: insErr } = await admin.from("scores").insert({
    user_id: c.user.id, attempt_id: attemptId,
    score: rows.filter((r) => r.ai_ok).length, total: rows.length,
  });
  if (!insErr) {
    const { error: ansErr } = await admin.from("attempt_answers").insert(rows);
    if (ansErr) {
      await admin.from("scores").delete().eq("attempt_id", attemptId);
      throw new HttpError(500, "Could not save your answers. Tap Retry save.");
    }
  }
  const result = await savedResult(c.user.id, attemptId);
  if (!result) throw new HttpError(500, "Could not save your score. Tap Retry save.");
  return result;
}

async function savedResult(userId: string, attemptId: string) {
  const { data: s } = await admin.from("scores").select("score, total")
    .eq("attempt_id", attemptId).eq("user_id", userId).maybeSingle();
  if (!s) return null;
  const { data: rows } = await admin.from("attempt_answers").select("*")
    .eq("attempt_id", attemptId).eq("user_id", userId).order("id");
  const review = (rows ?? []).map((r: any) => ({
    question: r.question, right: r.teacher_ok ?? r.ai_ok, your: r.given || "not answered",
    correct: r.expected, reason: r.ai_reason,
    short: r.question_type === "short", checked: r.teacher_ok !== null,
  }));
  return { score: s.score, total: s.total, review };
}

// ---------- Teacher: final marking. The score is recounted from all answers. ----------
async function reviewAnswer(c: Caller, b: any) {
  requireRole(c, "teacher");
  if (typeof b.correct !== "boolean") throw new HttpError(400, "Choose right or wrong.");
  const { data: row, error } = await admin.from("attempt_answers")
    .update({ teacher_ok: b.correct }).eq("id", Number(b.answer_id)).select("attempt_id").maybeSingle();
  if (error || !row) throw new HttpError(500, "Could not save the mark.");
  const { data: rows, error: e2 } = await admin.from("attempt_answers")
    .select("ai_ok, teacher_ok").eq("attempt_id", row.attempt_id);
  if (e2 || !rows) throw new HttpError(500, "Could not update the score. Try again.");
  const score = rows.filter((r: any) => r.teacher_ok ?? r.ai_ok).length;
  const { error: e3 } = await admin.from("scores").update({ score }).eq("attempt_id", row.attempt_id);
  if (e3) throw new HttpError(500, "Could not update the score. Try again.");
  return { score };
}

// ---------- Teacher: list and delete questions ----------
async function listQuestions(c: Caller) {
  requireRole(c, "teacher");
  const { data: qs, error } = await admin.from("questions")
    .select("id, question, question_type, option_a, option_b, option_c, option_d").order("id");
  const { data: keys, error: e2 } = await admin.from("question_answers").select("question_id, answer, answer_text");
  if (error || e2) throw new HttpError(500, "Could not load the questions.");
  const by = new Map((keys ?? []).map((k: any) => [k.question_id, k]));
  return { questions: (qs ?? []).map((q: any) => ({ ...q, answer: by.get(q.id)?.answer, answer_text: by.get(q.id)?.answer_text })) };
}

async function deleteQuestion(c: Caller, b: any) {
  requireRole(c, "teacher");
  const { error } = await admin.from("questions").delete().eq("id", Number(b.id));
  if (error) throw new HttpError(500, "Could not delete the question.");
  return { ok: true };
}

// ---------- Router ----------
Deno.serve(handle(async (req) => {
  if (req.method !== "POST") throw new HttpError(405, "Use POST.");
  const body = await req.json().catch(() => ({}));
  const c = await requireUser(req);

  switch (body.action) {
    case "upload-url":     return json(await uploadSlot(c, body));
    case "confirm-upload": return json(await confirmUpload(c, body));
    case "delete-file":    return json(await deleteFile(c, body));
    case "check-files":    return json(await checkFiles(c, body));
    case "check-storage":  return json(await storageStatus());
    case "add-question":   return json(await addQuestion(c, body));
    case "submit-test":    return json(await submitTest(c, body));
    case "review-answer":  return json(await reviewAnswer(c, body));
    case "list-questions": return json(await listQuestions(c));
    case "delete-question": return json(await deleteQuestion(c, body));
    case "create-test":       return json(await createTest(c, body));
    case "publish-test":      return json(await publishTest(c, body));
    case "add-test-question": return json(await addTestQuestion(c, body));
    case "list-tests":        return json(await listTests(c));
    case "start-test":        return json(await startTest(c, body));
    case "submit-test-set":   return json(await submitTestSet(c, body));
    case "log-exit":          return json(await logExit(c, body));
    case "list-test-questions": return json(await listTestQuestions(c, body));
    case "delete-test-question": return json(await deleteTestQuestion(c, body));
    case "delete-test": return json(await deleteTest(c, body));
    case "archive-test": return json(await archiveTest(c, body));
    case "list-test-answers": return json(await listTestAnswers(c, body));
    case "mark-test-answer":  return json(await markTestAnswer(c, body));
    default: throw new HttpError(400, "Unknown action.");
  }
}));
