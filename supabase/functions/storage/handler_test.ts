// Offline tests. Login checks and Firestore calls are faked; nothing reaches Backblaze or Google.
// Small local assertion, so the tests need no downloaded library.
function assertEquals(actual: unknown, expected: unknown) {
  if (actual !== expected) throw new Error(`expected ${String(expected)} but got ${String(actual)}`);
}

Deno.env.set("FIREBASE_API_KEY", "test-key");
// Dummy storage settings so that _shared/b2.ts loads. No storage request is made.
for (const [k, v] of [["B2_BUCKET", "test"], ["B2_ENDPOINT", "https://s3.test"], ["B2_KEY_ID", "id"], ["B2_APP_KEY", "secret"]]) {
  Deno.env.set(k, v);
}
const { handle } = await import("./handler.ts");

const PROFILES: Record<string, Record<string, unknown>> = {
  teacher1: { role: "teacher", disabled: false, full_name: "T" },
  student1: { role: "student", disabled: false, full_name: "S", institution: "tuition", class_name: "Class 10" },
  gone: { role: "student", disabled: true },
};

const USERS: Record<string, { uid: string; verified?: boolean }> = {
  tok_teacher: { uid: "teacher1" },
  tok_student: { uid: "student1" },
  tok_gone: { uid: "gone" },
  tok_unverified: { uid: "student1", verified: false },
};

// deno-lint-ignore no-explicit-any
function toFields(obj: Record<string, any>) {
  const f: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(obj)) {
    if (typeof v === "boolean") f[k] = { booleanValue: v };
    else if (v == null) f[k] = { nullValue: null };
    else f[k] = { stringValue: String(v) };
  }
  return f;
}

// deno-lint-ignore no-explicit-any
function fakeGoogle(input: any, init?: RequestInit): Response {
  const u = String(input);
  if (u.includes("identitytoolkit")) {
    const { idToken } = JSON.parse(String(init?.body));
    const user = USERS[idToken];
    if (!user) return new Response("{}", { status: 400 });
    return Response.json({ users: [{ localId: user.uid, emailVerified: user.verified !== false }] });
  }
  if (u.includes("/profiles/")) {
    const uid = u.split("/profiles/")[1];
    const p = PROFILES[uid];
    if (!p) return new Response("{}", { status: 404 });
    return Response.json({ name: `x/profiles/${uid}`, fields: toFields(p) });
  }
  if (u.endsWith(":runQuery")) return Response.json([{ readTime: "t" }]);
  return new Response("{}", { status: 500 });
}

async function call(body: unknown, token: string | null) {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const req = new Request("https://x.test/functions/v1/storage", { method: "POST", headers, body: JSON.stringify(body) });
  const res = await handle(req);
  return { status: res.status, body: await res.json() };
}

async function withGoogle(fn: () => Promise<void>) {
  const real = globalThis.fetch;
  globalThis.fetch = ((input: unknown, init?: RequestInit) => Promise.resolve(fakeGoogle(input, init))) as typeof fetch;
  try {
    await fn();
  } finally {
    globalThis.fetch = real;
  }
}

Deno.test("no login token is refused", () => withGoogle(async () => {
  assertEquals((await call({ action: "check-storage" }, null)).status, 401);
}));

Deno.test("a wrong token is refused", () => withGoogle(async () => {
  assertEquals((await call({ action: "check-storage" }, "bad")).status, 401);
}));

Deno.test("an unverified email is refused", () => withGoogle(async () => {
  assertEquals((await call({ action: "upload-url", kind: "pdf" }, "tok_unverified")).status, 401);
}));

Deno.test("a removed student is refused", () => withGoogle(async () => {
  assertEquals((await call({ action: "check-files", keys: [] }, "tok_gone")).status, 403);
}));

Deno.test("a student cannot get an upload link for a PDF", () => withGoogle(async () => {
  assertEquals((await call({ action: "upload-url", kind: "pdf", folder: "maths", filename: "a.pdf" }, "tok_student")).status, 403);
}));

Deno.test("a file type that is not allowed is refused", () => withGoogle(async () => {
  assertEquals((await call({ action: "upload-url", kind: "pdf", folder: "maths", filename: "a.exe" }, "tok_teacher")).status, 400);
}));

Deno.test("a file name with path tricks is refused", () => withGoogle(async () => {
  assertEquals((await call({ action: "upload-url", kind: "pdf", folder: "maths", filename: "../a.pdf" }, "tok_teacher")).status, 400);
}));

Deno.test("a folder name with capitals or slashes is refused", () => withGoogle(async () => {
  assertEquals((await call({ action: "upload-url", kind: "pdf", folder: "Maths/x", filename: "a.pdf" }, "tok_teacher")).status, 400);
}));

Deno.test("only drivers can upload the logo", () => withGoogle(async () => {
  assertEquals((await call({ action: "upload-url", kind: "logo", filename: "logo.png" }, "tok_teacher")).status, 403);
}));

Deno.test("deleting needs a teacher and a valid id and table", () => withGoogle(async () => {
  assertEquals((await call({ action: "delete-file", table: "pdfs", id: "abc" }, "tok_student")).status, 403);
  assertEquals((await call({ action: "delete-file", table: "pdfs", id: "a/../b" }, "tok_teacher")).status, 400);
  assertEquals((await call({ action: "delete-file", table: "profiles", id: "abc" }, "tok_teacher")).status, 400);
}));

Deno.test("a download link needs a login", () => withGoogle(async () => {
  assertEquals((await call({ action: "sign-link", key: "maths/a.pdf" }, null)).status, 401);
}));

Deno.test("a key with .. is refused", () => withGoogle(async () => {
  assertEquals((await call({ action: "sign-link", key: "../secret" }, "tok_student")).status, 400);
}));

Deno.test("an unknown action is refused", () => withGoogle(async () => {
  assertEquals((await call({ action: "drop-everything" }, "tok_teacher")).status, 400);
}));

Deno.test("GET is not allowed", async () => {
  assertEquals((await handle(new Request("https://x.test/", { method: "GET" }))).status, 405);
});

Deno.test("CORS preflight works for the browser preview", async () => {
  const res = await handle(new Request("https://x.test/", { method: "OPTIONS" }));
  assertEquals(res.status, 204);
  assertEquals(res.headers.get("Access-Control-Allow-Origin"), "*");
});

// Avatar links. The fake profile read below refuses what firestore.rules would refuse a student.
const { s3 } = await import("../_shared/b2.ts");

// Storage is faked as empty, so an allowed key stops at "missing from storage"
// and a refused one at "File not found". This avoids signing a real link.
async function avatarAccess(key: string, token: string) {
  const realSend = s3.send;
  // deno-lint-ignore no-explicit-any
  (s3 as any).send = () => Promise.reject(new Error("not there"));
  PROFILES.teacher1.avatar_key = "avatars/teacher1.png";
  PROFILES.student1.avatar_key = "avatars/student1.jpg";
  PROFILES.student2 = { role: "student", disabled: false, avatar_key: "avatars/student2.png" };
  const real = globalThis.fetch;
  globalThis.fetch = ((input: unknown, init?: RequestInit) => {
    const uid = String(input).split("/profiles/")[1];
    const auth = new Headers(init?.headers).get("authorization");
    if (uid && auth === "Bearer tok_student" && uid !== "student1" && PROFILES[uid]?.role !== "teacher") {
      return Promise.resolve(new Response("{}", { status: 403 }));
    }
    return Promise.resolve(fakeGoogle(input, init));
  }) as typeof fetch;
  try {
    const res = await call({ action: "sign-link", key }, token);
    if (String(res.body.error).startsWith("This file is missing")) return "allowed";
    return res.body.error === "File not found." ? "refused" : `${res.status} ${res.body.error}`;
  } finally {
    globalThis.fetch = real;
    s3.send = realSend;
  }
}

Deno.test("a student can load their own and a teacher's picture", async () => {
  assertEquals(await avatarAccess("avatars/student1.jpg", "tok_student"), "allowed");
  assertEquals(await avatarAccess("avatars/teacher1.png", "tok_student"), "allowed");
});

Deno.test("a student cannot load another student's picture, but a teacher can", async () => {
  assertEquals(await avatarAccess("avatars/student2.png", "tok_student"), "refused");
  assertEquals(await avatarAccess("avatars/student2.png", "tok_teacher"), "allowed");
});

Deno.test("a picture key that is not on the owner's profile is refused", async () => {
  assertEquals(await avatarAccess("avatars/teacher1.jpg", "tok_student"), "refused");
});
