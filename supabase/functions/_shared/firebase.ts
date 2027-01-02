// Firebase checks and Firestore reads/writes for the Supabase functions.
// Every Firestore call uses the USER'S own token, so the Firestore security rules decide what each user may do.
export const PROJECT_ID = "airweight-f372b";
export const FIRESTORE = `https://firestore.googleapis.com/v1/projects/${PROJECT_ID}/databases/(default)/documents`;

export class HttpError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export interface Caller {
  uid: string;
  token: string;
  role: string;
  profile: Record<string, unknown>;
}

// deno-lint-ignore no-explicit-any
function fromValue(v: any): unknown {
  if (v == null || "nullValue" in v) return null;
  if ("booleanValue" in v) return v.booleanValue;
  if ("integerValue" in v) return Number(v.integerValue);
  if ("doubleValue" in v) return v.doubleValue;
  if ("stringValue" in v) return v.stringValue;
  if ("timestampValue" in v) return v.timestampValue;
  if ("mapValue" in v) return fromFields(v.mapValue.fields);
  if ("arrayValue" in v) return (v.arrayValue.values ?? []).map(fromValue);
  return null;
}

// deno-lint-ignore no-explicit-any
function fromFields(fields: Record<string, any> = {}): Record<string, unknown> {
  return Object.fromEntries(Object.entries(fields).map(([k, x]) => [k, fromValue(x)]));
}

// deno-lint-ignore no-explicit-any
export function toValue(v: any): unknown {
  if (v === null || v === undefined) return { nullValue: null };
  if (typeof v === "boolean") return { booleanValue: v };
  if (typeof v === "number") return Number.isInteger(v) ? { integerValue: String(v) } : { doubleValue: v };
  if (typeof v === "string") return { stringValue: v };
  if (Array.isArray(v)) return { arrayValue: { values: v.map(toValue) } };
  return { mapValue: { fields: Object.fromEntries(Object.entries(v).map(([k, x]) => [k, toValue(x)])) } };
}

// deno-lint-ignore no-explicit-any
export function toFields(obj: Record<string, any>) {
  return { fields: Object.fromEntries(Object.entries(obj).map(([k, x]) => [k, toValue(x)])) };
}

// deno-lint-ignore no-explicit-any
function toRow(doc: any): Record<string, unknown> {
  return { id: String(doc.name).split("/").pop(), ...fromFields(doc.fields) };
}

function headers(token: string) {
  return { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };
}

// Checks the Firebase login with Google, then loads the profile.
export async function verifyUser(idToken: string, apiKey: string): Promise<Caller> {
  if (!idToken) throw new HttpError(401, "Please log in again.");
  const r = await fetch(`https://identitytoolkit.googleapis.com/v1/accounts:lookup?key=${apiKey}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ idToken }),
  });
  if (!r.ok) throw new HttpError(401, "Please log in again.");
  const user = (await r.json()).users?.[0];
  if (!user || !user.emailVerified) throw new HttpError(401, "Please log in again.");
  const profile = await getDoc(`profiles/${user.localId}`, idToken);
  if (!profile || profile.disabled) throw new HttpError(403, "This account cannot do that.");
  return { uid: user.localId, token: idToken, role: String(profile.role), profile };
}

export function requireRole(caller: Caller, ...roles: string[]) {
  if (!roles.includes(caller.role)) throw new HttpError(403, "You are not allowed to do that.");
}

export async function getDoc(path: string, token: string) {
  const r = await fetch(`${FIRESTORE}/${path}`, { headers: headers(token) });
  if (r.status === 404) return null;
  if (r.status === 403) throw new HttpError(403, "You are not allowed to do that.");
  if (!r.ok) throw new HttpError(502, "Could not read the database. Please try again.");
  return toRow(await r.json());
}

export async function findWhere(collection: string, field: string, value: string, token: string) {
  const body = {
    structuredQuery: {
      from: [{ collectionId: collection }],
      where: { fieldFilter: { field: { fieldPath: field }, op: "EQUAL", value: toValue(value) } },
    },
  };
  const r = await fetch(`${FIRESTORE}:runQuery`, { method: "POST", headers: headers(token), body: JSON.stringify(body) });
  if (!r.ok) throw new HttpError(502, "Could not read the database. Please try again.");
  // deno-lint-ignore no-explicit-any
  return (await r.json()).filter((item: any) => item.document).map((item: any) => toRow(item.document));
}

// deno-lint-ignore no-explicit-any
export async function addDoc(collection: string, data: Record<string, any>, token: string) {
  const r = await fetch(`${FIRESTORE}/${collection}`, { method: "POST", headers: headers(token), body: JSON.stringify(toFields(data)) });
  if (!r.ok) throw new HttpError(500, "Could not save. Please try again.");
  return toRow(await r.json());
}

// deno-lint-ignore no-explicit-any
export async function patchDoc(path: string, data: Record<string, any>, token: string) {
  const mask = Object.keys(data).map((k) => `updateMask.fieldPaths=${encodeURIComponent(k)}`).join("&");
  const r = await fetch(`${FIRESTORE}/${path}?${mask}`, { method: "PATCH", headers: headers(token), body: JSON.stringify(toFields(data)) });
  if (!r.ok) throw new HttpError(500, "Could not save. Please try again.");
  return toRow(await r.json());
}

export async function deleteDoc(path: string, token: string) {
  const r = await fetch(`${FIRESTORE}/${path}`, { method: "DELETE", headers: headers(token) });
  if (!r.ok && r.status !== 404) throw new HttpError(500, "Could not delete. Please try again.");
}
