// A small query builder over Firestore, shaped like the Supabase one the test logic was written for.
// It signs in with a Firebase SERVICE ACCOUNT, which ignores the security rules. That is why the answer
// keys can be closed to every app user. Only use it AFTER the caller has been checked.
import { FIRESTORE, HttpError, toFields, toValue } from "../_shared/firebase.ts";

// deno-lint-ignore-file no-explicit-any
let cached = { token: "", expires: 0 };

const b64url = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const encode = (o: unknown) => b64url(new TextEncoder().encode(JSON.stringify(o)));

async function serviceToken(): Promise<string> {
  const now = Math.floor(Date.now() / 1000);
  if (cached.token && now < cached.expires - 60) return cached.token;
  const raw = Deno.env.get("FIREBASE_SERVICE_ACCOUNT");
  if (!raw) throw new HttpError(500, "Tests are not set up on the server yet (missing service account).");
  const account = JSON.parse(raw);
  const pem = account.private_key.replace(/-----[^-]+-----|\s/g, "");
  const key = await crypto.subtle.importKey(
    "pkcs8", Uint8Array.from(atob(pem), (c) => c.charCodeAt(0)),
    { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["sign"]);
  const unsigned = encode({ alg: "RS256", typ: "JWT" }) + "." + encode({
    iss: account.client_email, scope: "https://www.googleapis.com/auth/datastore",
    aud: "https://oauth2.googleapis.com/token", iat: now, exp: now + 3600,
  });
  const signature = new Uint8Array(await crypto.subtle.sign("RSASSA-PKCS1-v1_5", key, new TextEncoder().encode(unsigned)));
  const r = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion: `${unsigned}.${b64url(signature)}`,
    }),
  });
  if (!r.ok) throw new HttpError(500, "The server could not sign in to the database.");
  const d = await r.json();
  cached = { token: d.access_token, expires: now + Number(d.expires_in ?? 3600) };
  return cached.token;
}

async function call(url: string, method = "GET", body?: unknown): Promise<Response> {
  return await fetch(url, {
    method,
    headers: { Authorization: `Bearer ${await serviceToken()}`, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function fromValue(v: any): any {
  if ("booleanValue" in v) return v.booleanValue;
  if ("integerValue" in v) return Number(v.integerValue);
  if ("doubleValue" in v) return v.doubleValue;
  if ("stringValue" in v) return v.stringValue;
  if ("timestampValue" in v) return v.timestampValue;
  if ("mapValue" in v) return fromFields(v.mapValue.fields);
  if ("arrayValue" in v) return (v.arrayValue.values ?? []).map(fromValue);
  return null;
}
const fromFields = (f: any = {}): any => Object.fromEntries(Object.entries(f).map(([k, v]) => [k, fromValue(v)]));
const toRow = (doc: any) => {
  const name = String(doc.name).split("/").pop()!;
  return { id: name, ...fromFields(doc.fields), _doc: name };
};

// Fixed document names stop the same score, answer or exit being saved twice.
const DOC_NAME: Record<string, (r: any) => string> = {
  scores: (r) => `${r.user_id}_${r.test_id}`,
  test_attempt_answers: (r) => `${r.attempt_id}_${r.question_id}`,
  test_exits: (r) => `${r.attempt_id}_${r.exit_number}`,
  test_question_keys: (r) => String(r.question_id),
};
const NUMBERED = new Set(["test_sets", "test_questions"]);
const DEFAULTS: Record<string, Record<string, unknown>> = { test_sets: { published: false, archived: false } };
const CHILDREN: Record<string, [string, string][]> = {
  test_sets: [["test_questions", "test_id"]],
  test_questions: [["test_question_keys", "question_id"]],
};

class Query implements PromiseLike<any> {
  private op = "select";
  private filters: [string, "eq" | "in", any][] = [];
  private sorts: [string, boolean][] = [];
  private payload: any;
  private one = false;
  private head = false;
  private table: string;

  constructor(table: string) {
    this.table = table;
  }

  select(_columns?: string, options?: { head?: boolean; count?: string }) {
    if (options?.head) this.head = true;
    return this;
  }
  insert(rows: any) { this.op = "insert"; this.payload = rows; return this; }
  update(values: any) { this.op = "update"; this.payload = values; return this; }
  delete() { this.op = "delete"; return this; }
  eq(field: string, value: unknown) { this.filters.push([field, "eq", value]); return this; }
  in(field: string, values: unknown[]) { this.filters.push([field, "in", values]); return this; }
  order(field: string, o?: { ascending?: boolean }) { this.sorts.push([field, o?.ascending !== false]); return this; }
  single() { this.one = true; return this; }
  maybeSingle() { this.one = true; return this; }

  private async get(name: string) {
    const r = await call(`${FIRESTORE}/${this.table}/${encodeURIComponent(name)}`);
    if (r.status === 404) return null;
    if (!r.ok) throw new Error(`read ${r.status}`);
    return toRow(await r.json());
  }

  private async query(where: [string, string, unknown][]) {
    const filters = where.map(([field, op, value]) => ({
      fieldFilter: { field: { fieldPath: field }, op, value: toValue(value) },
    }));
    const structuredQuery: any = { from: [{ collectionId: this.table }] };
    if (filters.length === 1) structuredQuery.where = filters[0];
    else if (filters.length) structuredQuery.where = { compositeFilter: { op: "AND", filters } };
    const r = await call(`${FIRESTORE}:runQuery`, "POST", { structuredQuery });
    if (!r.ok) throw new Error(`query ${r.status} ${await r.text()}`);
    return (await r.json()).filter((x: any) => x.document).map((x: any) => toRow(x.document));
  }

  private async rows(): Promise<any[]> {
    const matches = (row: any) => this.filters.every(([f, op, v]) => op === "eq" ? row[f] === v : v.includes(row[f]));
    const byId = this.filters.find(([f]) => f === "id");
    let rows: any[];
    if (byId) {
      const ids: unknown[] = byId[1] === "eq" ? [byId[2]] : byId[2];
      rows = (await Promise.all(ids.map((i) => this.get(String(i))))).filter(Boolean);
      return rows.filter((row) => this.filters.every(([f, op, v]) => f === "id" || (op === "eq" ? row[f] === v : v.includes(row[f]))));
    }
    rows = await this.query(this.filters.filter(([, op]) => op === "eq").map(([f, , v]) => [f, "EQUAL", v]));
    rows = rows.filter(matches);
    return rows.sort((a, b) => {
      for (const [f, up] of this.sorts) {
        if (a[f] === b[f]) continue;
        return (a[f] > b[f] ? 1 : -1) * (up ? 1 : -1);
      }
      return 0;
    });
  }

  private async create(row: any) {
    const data = { created_at: new Date().toISOString(), ...DEFAULTS[this.table], ...row };
    if (NUMBERED.has(this.table)) data.id = crypto.getRandomValues(new Uint32Array(1))[0] + 1;
    const name = DOC_NAME[this.table]?.(data) ?? String(data.id ?? crypto.randomUUID());
    const r = await call(`${FIRESTORE}/${this.table}?documentId=${encodeURIComponent(name)}`, "POST", toFields(data));
    if (!r.ok) throw new Error(`create ${r.status}`);
    return toRow(await r.json());
  }

  private async remove(table: string, rows: any[]) {
    for (const row of rows) {
      for (const [child, field] of CHILDREN[table] ?? []) {
        const q = new Query(child).eq(field, row.id);
        await this.remove(child, await q.rows());
      }
      const r = await call(`${FIRESTORE}/${table}/${encodeURIComponent(row._doc)}`, "DELETE");
      if (!r.ok) throw new Error(`delete ${r.status}`);
    }
  }

  private async run() {
    if (this.op === "insert") {
      const made = [];
      for (const row of Array.isArray(this.payload) ? this.payload : [this.payload]) made.push(await this.create(row));
      return { data: this.one ? made[0] : made, error: null };
    }
    const rows = await this.rows();
    if (this.op === "update") {
      const mask = Object.keys(this.payload).map((k) => `updateMask.fieldPaths=${k}`).join("&");
      for (const row of rows) {
        const r = await call(`${FIRESTORE}/${this.table}/${encodeURIComponent(row._doc)}?${mask}`, "PATCH", toFields(this.payload));
        if (!r.ok) throw new Error(`update ${r.status}`);
      }
      return { data: null, error: null };
    }
    if (this.op === "delete") {
      await this.remove(this.table, rows);
      return { data: null, error: null };
    }
    return { data: this.head ? null : this.one ? rows[0] ?? null : rows, count: rows.length, error: null };
  }

  then<A = any, B = never>(ok?: ((v: any) => A | PromiseLike<A>) | null, bad?: ((e: unknown) => B | PromiseLike<B>) | null) {
    return this.run().catch((e) => {
      if (e instanceof HttpError) throw e;
      console.error(e);
      return { data: null, count: null, error: e };
    }).then(ok, bad);
  }
}

export const admin = { from: (table: string) => new Query(table) };
