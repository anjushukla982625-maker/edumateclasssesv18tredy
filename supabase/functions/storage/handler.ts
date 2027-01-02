// Storage actions for the app. Runs on Supabase; the Backblaze connection is in _shared/b2.ts.
// Login is checked with Firebase, and database rows live in Firestore.
import { verifyUser, requireRole, findWhere, getDoc, addDoc, patchDoc, deleteDoc, HttpError, type Caller } from "../_shared/firebase.ts";
import { fileSize, downloadUrl, uploadUrl, removeFile, pingStorage } from "../_shared/b2.ts";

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
const LOGO_KEY = /^branding\/logo\.(png|jpg|jpeg)$/;
const DOC_ID = /^[A-Za-z0-9_-]{1,128}$/;
const AVATAR_KEY = /^avatars\/([A-Za-z0-9_-]{1,128})\.(jpg|jpeg|png)$/;

const extOf = (name: string) => name.split(".").pop()!.toLowerCase();
const now = () => new Date().toISOString();
const FIREBASE_API_KEY = () => Deno.env.get("FIREBASE_API_KEY") ?? "";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, content-type, apikey",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

function reply(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...CORS } });
}

function bearer(req: Request): string {
  return (req.headers.get("authorization") ?? "").replace(/^Bearer\s+/i, "");
}

// deno-lint-ignore no-explicit-any
async function uploadSlot(caller: Caller, b: any) {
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
    requireRole(caller, "driver");
    key = `branding/logo.${ext}`;
  } else if (kind === "avatar") {
    key = `avatars/${caller.uid}.${ext}`;
  } else {
    requireRole(caller, "teacher");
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

// deno-lint-ignore no-explicit-any
async function confirmUpload(caller: Caller, b: any) {
  const kind = String(b.kind ?? "");
  const key = String(b.key ?? "");
  const size = await fileSize(key);
  if (size === null) throw new HttpError(404, "The upload did not reach storage. Please try again.");

  if (kind === "logo") {
    requireRole(caller, "driver");
    const ext = extOf(key);
    if (!["png", "jpg", "jpeg"].includes(ext) || key !== `branding/logo.${ext}`) throw new HttpError(400, "Bad logo key.");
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
    if (!KIND_EXT.avatar.includes(ext) || key !== `avatars/${caller.uid}.${ext}`) throw new HttpError(403, "Not your picture.");
    if (size > MAX_BYTES.avatar) {
      await removeFile(key);
      throw new HttpError(413, "That picture is too big (max 5 MB).");
    }
    const old = await getDoc(`profiles/${caller.uid}`, caller.token);
    await patchDoc(`profiles/${caller.uid}`, { avatar_key: key }, caller.token);
    if (old?.avatar_key && old.avatar_key !== key &&
        String(old.avatar_key).startsWith(`avatars/${caller.uid}.`)) {
      await removeFile(String(old.avatar_key)).catch(() => {});
    }
    return { ok: true, key };
  }

  requireRole(caller, "teacher");
  const title = String(b.title ?? "").trim();
  if (!title || title.length > 200) throw new HttpError(400, "Enter a title (up to 200 characters).");

  if (kind === "pdf") {
    if (!PDF_KEY.test(key)) throw new HttpError(400, "Bad file key.");
    if (size > MAX_BYTES.pdf) {
      await removeFile(key);
      throw new HttpError(413, "That file is too big (max 50 MB).");
    }
    try {
      await addDoc("pdfs", { title, b2_key: key, uploaded_by: caller.uid, created_at: now() }, caller.token);
    } catch (ex) {
      await removeFile(key);
      throw ex;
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
    try {
      await addDoc("videos", { title, subject, b2_key: key, created_at: now() }, caller.token);
    } catch (ex) {
      await removeFile(key);
      throw ex;
    }
    return { ok: true, key };
  }

  throw new HttpError(400, "Unknown file kind.");
}

// deno-lint-ignore no-explicit-any
async function deleteFile(caller: Caller, b: any) {
  requireRole(caller, "teacher");
  const table = String(b.table ?? "");
  if (table !== "pdfs" && table !== "videos") throw new HttpError(400, "Unknown table.");
  const id = String(b.id ?? "");
  if (!DOC_ID.test(id)) throw new HttpError(400, "Bad id.");

  const row = await getDoc(`${table}/${id}`, caller.token);
  if (!row) throw new HttpError(404, "Already deleted.");
  const key = String(row.b2_key);

  await deleteDoc(`${table}/${id}`, caller.token);

  const [pdfUses, videoUses] = await Promise.all([
    findWhere("pdfs", "b2_key", key, caller.token),
    findWhere("videos", "b2_key", key, caller.token),
  ]);
  if (pdfUses.length === 0 && videoUses.length === 0) await removeFile(key);
  return { ok: true };
}

// deno-lint-ignore no-explicit-any
async function checkFiles(caller: Caller, b: any) {
  requireRole(caller, "teacher");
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

// deno-lint-ignore no-explicit-any
async function signLink(req: Request, b: any) {
  const key = typeof b.key === "string" ? b.key : "";
  if (!key || key.length > 300 || key.includes("..")) throw new HttpError(400, "No file given.");

  let allowed = false;
  let pdfId: string | null = null;
  let caller: Caller | null = null;

  if (LOGO_KEY.test(key)) {
    allowed = true;
  } else {
    caller = await verifyUser(bearer(req), FIREBASE_API_KEY());
    if (key.startsWith("avatars/")) {
      // Read the owner's profile by id. A search by avatar_key is refused for students,
      // because the rules only let them read their own and teachers' profiles.
      const owner = AVATAR_KEY.exec(key)?.[1];
      if (owner) {
        const profile = await getDoc(`profiles/${owner}`, caller.token).catch((ex) => {
          if (ex instanceof HttpError && ex.status === 403) return null;
          throw ex;
        });
        allowed = profile?.avatar_key === key;
      }
    } else {
      const pdf = (await findWhere("pdfs", "b2_key", key, caller.token))[0];
      if (pdf) {
        allowed = true;
        pdfId = String(pdf.id);
      } else {
        allowed = (await findWhere("videos", "b2_key", key, caller.token)).length > 0;
      }
    }
  }
  if (!allowed) throw new HttpError(404, "File not found.");
  if ((await fileSize(key)) === null) {
    throw new HttpError(404, "This file is missing from storage. Ask your teacher to upload it again.");
  }
  if (pdfId !== null && caller) {
    await addDoc("downloads", { pdf_id: pdfId, user_id: caller.uid, downloaded_at: now() }, caller.token);
  }
  return { url: await downloadUrl(key) };
}

export async function handle(req: Request): Promise<Response> {
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  if (req.method !== "POST") return reply({ error: "Use POST." }, 405);

  try {
    // deno-lint-ignore no-explicit-any
    const body: any = await req.json().catch(() => ({}));
    const action = String(body.action ?? "");

    if (action === "sign-link") return reply(await signLink(req, body));

    const caller = await verifyUser(bearer(req), FIREBASE_API_KEY());
    switch (action) {
      case "upload-url": return reply(await uploadSlot(caller, body));
      case "confirm-upload": return reply(await confirmUpload(caller, body));
      case "delete-file": return reply(await deleteFile(caller, body));
      case "check-files": return reply(await checkFiles(caller, body));
      case "check-storage": return reply(await storageStatus());
      default: return reply({ error: "Unknown action." }, 400);
    }
  } catch (ex) {
    if (ex instanceof HttpError) return reply({ error: ex.message }, ex.status);
    console.error(ex);
    return reply({ error: "Something went wrong on the server. Please try again." }, 500);
  }
}
